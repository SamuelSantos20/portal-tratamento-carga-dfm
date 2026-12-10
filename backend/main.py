"""
API Backend FastAPI — Sistema de Tratamento e Carga de Planilhas (Schema dfm)
Gerencia o fluxo em 3 etapas:
  1. Importação e Reconhecimento Automático (Arquivos 01 a 05)
  2. Tratamento Automático, Higienização de UGs e Conciliação Financeira
  3. Envio Transacional ao Banco de Dados (PostgreSQL schema dfm + SQLite Local)
"""

from contextlib import closing
import logging
import re
import os
from typing import Any, Dict, Optional
from uuid import uuid4
from threading import Lock
from datetime import datetime
from fastapi import Body, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from backend.database import (
    DEFAULT_CSVS,
    TREATED_EXPORT_DIR,
    get_conn,
    get_pg_config,
    init_db_schema,
    load_table_rows,
    seed_initial_data_if_needed,
)
from backend.arquivos import register_export, register_load, list_exports
from backend.siorg import inspect_siorg, LABELS as SIORG_LABELS
from backend.engine_secao10 import (
    TABLE_SCHEMAS,
    SpreadsheetRecognitionError,
    process_table_secao10,
)

app = FastAPI(
    title="Portal de Integração e Governança de Dados — Tratamento e Carga de Planilhas (Schema dfm)",
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Cache em memória do último lote tratado em prévia (Step 2 -> Step 3)
STAGED_BATCHES: Dict[str, Dict[str, Any]] = {}
COMMIT_LOCK = Lock()


@app.on_event("startup")
def on_startup() -> None:
    seed_initial_data_if_needed()


@app.get("/api/status")
def get_system_status():
    conn = get_conn()
    init_db_schema(conn)
    cur = conn.cursor()
    cur.execute("SELECT * FROM controle_atualizacao ORDER BY nome_tabela")
    controle = [dict(r) for r in cur.fetchall()]

    table_counts = {}
    for tname in TABLE_SCHEMAS:
        try:
            cur.execute(f"SELECT COUNT(*) FROM {tname}")
            table_counts[tname] = int(cur.fetchone()[0] or 0)
        except Exception:
            table_counts[tname] = 0

    conn.close()
    pg_cfg = get_pg_config()
    return {
        "controle_atualizacao": controle,
        "table_counts": table_counts,
        "schemas": TABLE_SCHEMAS,
        "pg_config": {
            "enabled": pg_cfg.get("enabled", False),
            "host": pg_cfg.get("host", "localhost"),
            "port": pg_cfg.get("port", 5432),
            "database": pg_cfg.get("database", "DFM_70"),
            "user": pg_cfg.get("user", "postgres"),
            "schema": pg_cfg.get("schema", "dfm"),
        },
    }


@app.post("/api/secao10/process")
async def upload_and_process_secao10(
    file: UploadFile = File(...),
    target_table: Optional[str] = Form(None),
    default_ano_emissao: Optional[str] = Form(None),
    apply_to_db: bool = Form(False),
):
    """
    Etapa 1 -> Etapa 2: Recebe a planilha bruta (.csv, .xlsx), identifica automaticamente
    qual das 5 tabelas (01 a 05) corresponde ao arquivo, higieniza UGs, remove linhas de total
    e calcula a conciliação financeira.
    Não altera a tabela de destino: a gravação exige confirmação na Etapa 2.
    """
    if apply_to_db:
        raise HTTPException(status_code=400, detail="Confira o lote antes de gravar.")
    file_bytes = await file.read()
    return await run_in_threadpool(
        prepare_upload, file_bytes, file.filename or "upload.csv", target_table, default_ano_emissao
    )


def prepare_upload(file_bytes, filename, target_table, default_ano_emissao):
    try:
        siorg = inspect_siorg(file_bytes, filename)
    except SpreadsheetRecognitionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if siorg:
        if target_table and target_table not in {'AUTO', siorg['table_name']}:
            raise HTTPException(status_code=422, detail='O arquivo não corresponde à base indicada.')
        name = os.path.basename(siorg['filename'])
        extension = os.path.splitext(name)[1].lower()
        batch = uuid4().hex
        saved = f"06_{siorg['table_name']}_{batch}_ORIGINAL{extension}"
        with closing(get_conn()) as archive:
            dest = os.path.join(TREATED_EXPORT_DIR, saved)
            try:
                with open(dest, 'wb') as f:
                    f.write(file_bytes)
                register_export(archive, lote=batch, tabela=siorg['table_name'], origem=name,
                                saida=saved, linhas=siorg['metrics']['total_linhas_lidas'],
                                tratado_em=datetime.now().isoformat(timespec='seconds'))
            except Exception:
                if os.path.isfile(dest):
                    os.remove(dest)
                raise
        return {**siorg, 'filename': name, 'download_filename': saved, 'treated_filename': None}
    conn = get_conn()
    init_db_schema(conn)

    try:
        t_arg = target_table if (target_table and target_table != "AUTO") else None
        result = process_table_secao10(
            file_bytes=file_bytes,
            filename=filename,
            target_table=t_arg,
            default_ano_emissao=default_ano_emissao,
        )
    except SpreadsheetRecognitionError as exc:
        conn.close()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        conn.close()
        raise HTTPException(status_code=400, detail=str(exc))

    os.makedirs(TREATED_EXPORT_DIR, exist_ok=True)
    batch_id = uuid4().hex
    valid_export = result["status"] == "SUCESSO" and bool(result["treated_rows"]) and not result["validation_errors"]
    out_filename = f"{result['file_code']}_{result['table_name']}_{batch_id}_TRATADO_PG.csv" if valid_export else None
    db_update_info = {
        "linhas_anteriores_removidas": 0,
        "linhas_inseridas": 0,
        "protocolo": None,
        "pg_synced": False,
        "pg_message": "",
    }
    applied = False

    try:
        if valid_export:
            with open(os.path.join(TREATED_EXPORT_DIR, out_filename), "w", encoding="utf-8", newline="") as f:
                f.write(result["csv_content"])
            register_export(conn, lote=batch_id, tabela=result["table_name"],
                            origem=os.path.basename(result["filename"]), saida=out_filename,
                            linhas=len(result["treated_rows"]), tratado_em=datetime.now().isoformat(timespec="seconds"))
        with COMMIT_LOCK:
            STAGED_BATCHES[result["table_name"]] = {
                "result": result, "out_filename": out_filename, "batch_id": batch_id,
            }
    finally:
        conn.close()

    return {
        "table_name": result["table_name"],
        "file_code": result["file_code"],
        "short_name": result["short_name"],
        "table_label": result["table_label"],
        "rule_title": result["rule_title"],
        "rule_summary": result["rule_summary"],
        "structural_analysis": result["structural_analysis"],
        "filename": result["filename"],
        "download_filename": out_filename,
        "applied_to_db": applied,
        "batch_id": batch_id,
        "db_update": db_update_info,
        "status": result["status"],
        "timestamp": result["timestamp"],
        "metrics": result["metrics"],
        "reconciliation": result["reconciliation"],
        "sample_transformations": result["sample_transformations"],
        "validation_errors": result["validation_errors"],
        "validation_error_count": result["validation_error_count"],
        "preview_headers": result["preview_headers"],
        "export_headers": result["export_headers"],
        "preview_rows": result["preview_rows"],
    }


@app.post("/api/secao10/commit/{table_name}")
def commit_staged_batch(table_name: str, payload: Dict[str, Any] = Body(...)):
    with COMMIT_LOCK:
        return _commit_staged_batch(table_name, payload)

def _commit_staged_batch(table_name, payload):
    """
    Etapa 2 -> Etapa 3: Confirma e envia os dados tratados em staging para o banco
    (SQLite local + PostgreSQL schema dfm se ativo) e gera o protocolo de carga.
    """
    if table_name not in TABLE_SCHEMAS:
        raise HTTPException(status_code=400, detail=f"Tabela inválida: {table_name}")

    staged = STAGED_BATCHES.get(table_name)
    if not staged or staged["batch_id"] != payload.get("batch_id"):
        raise HTTPException(status_code=409, detail="Esta prévia não está mais ativa. Importe o arquivo novamente.")

    result = staged["result"]
    if result["status"] != "SUCESSO" or result["validation_errors"] or not result["treated_rows"]:
        raise HTTPException(status_code=422, detail="Lote vazio ou com erros: a gravação foi bloqueada.")
    out_filename = staged["out_filename"]
    soma_orig = sum(r["soma_original"] for r in result["reconciliation"])
    soma_trat = sum(r["soma_tratada"] for r in result["reconciliation"])

    conn = get_conn()
    try:
        db_update_info = load_table_rows(
            conn=conn,
            table_name=table_name,
            rows=result["treated_rows"],
            filename=result["filename"] or out_filename,
            metrics=result["metrics"],
            soma_orig=soma_orig,
            soma_trat=soma_trat,
        )
        try:
            register_load(conn, lote=staged["batch_id"], protocolo=db_update_info.get("protocolo"),
                          carregado_em=datetime.now().isoformat(timespec="seconds"))
        except Exception:
            # The source-table transaction is already committed. Don't invite
            # a duplicate reload because a local archive label failed.
            conn.rollback()
            logging.getLogger(__name__).exception("Falha ao atualizar o catálogo local")
    finally:
        conn.close()

    STAGED_BATCHES.pop(table_name, None)
    return {
        "table_name": table_name,
        "file_code": result["file_code"],
        "short_name": result["short_name"],
        "table_label": result["table_label"],
        "filename": result["filename"],
        "download_filename": out_filename,
        "applied_to_db": True,
        "db_update": db_update_info,
        "metrics": result["metrics"],
        "reconciliation": result["reconciliation"],
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S") if "datetime" in globals() else result["timestamp"],
    }


@app.get("/api/secao10/exports")
def get_treated_exports(
    tabela: Optional[str] = Query(None),
    busca: str = Query("", max_length=200),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    if tabela and tabela not in TABLE_SCHEMAS and tabela not in SIORG_LABELS and tabela != 'siorg':
        raise HTTPException(status_code=400, detail="Base não reconhecida.")
    return list_exports(tabela=tabela, busca=busca.strip(), limit=limit, offset=offset)


@app.get("/api/secao10/download/{filename}")
def download_treated_file(filename: str):
    safe_name = os.path.basename(filename)
    fpath = os.path.join(TREATED_EXPORT_DIR, safe_name)
    preserved_xlsx = re.fullmatch(r"06_[a-z_]+_[0-9a-f]{32}_ORIGINAL\.xlsx", safe_name)
    if safe_name == filename and os.path.isfile(fpath) and (safe_name.lower().endswith(".csv") or preserved_xlsx):
        return FileResponse(fpath, media_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if preserved_xlsx else "text/csv"
        ), filename=safe_name)

    raise HTTPException(status_code=404, detail="Exportação indisponível. Importe a planilha novamente.")


@app.get("/api/explorer/{table_name}")
def explore_table(
    table_name: str,
    search: Optional[str] = Query(None),
    ano: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    if table_name not in TABLE_SCHEMAS:
        raise HTTPException(status_code=400, detail="Tabela inválida.")
    conn = get_conn()
    init_db_schema(conn)
    cur = conn.cursor()

    cols = TABLE_SCHEMAS[table_name]["columns"]
    where_clauses = ["1=1"]
    params = []

    if ano and ano != "TODOS":
        ano_col = "ano" if table_name == "tb_saldo_material_mb" else ("ano_emissao" if "ano_emissao" in cols else None)
        if ano_col:
            where_clauses.append(f"{ano_col} = ?")
            params.append(int(ano))

    if search and search.strip():
        q = f"%{search.strip()}%"
        text_cols = [c for c in cols if any(k in c for k in ("ug_", "acao", "macro", "atividade", "centro", "natureza", "pi", "ne"))]
        if text_cols:
            or_sql = " OR ".join(f"CAST({c} AS TEXT) LIKE ?" for c in text_cols)
            where_clauses.append(f"({or_sql})")
            params.extend([q] * len(text_cols))

    w_sql = " AND ".join(where_clauses)
    cur.execute(f"SELECT COUNT(*) FROM {table_name} WHERE {w_sql}", params)
    total_count = cur.fetchone()[0]

    cur.execute(
        f"SELECT {', '.join(cols)} FROM {table_name} WHERE {w_sql} LIMIT ? OFFSET ?",
        [*params, limit, offset],
    )
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {
        "table_name": table_name,
        "columns": cols,
        "total": total_count,
        "rows": rows,
    }


@app.get("/api/schema-sql", response_class=PlainTextResponse)
def get_postgresql_ddl():
    ddl_path = os.path.join(os.path.dirname(__file__), "schema_dfm.sql")
    with open(ddl_path, "r", encoding="utf-8") as f:
        return f.read()


FRONTEND_DIST = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend", "dist")
if os.path.isdir(FRONTEND_DIST):
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
