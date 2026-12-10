"""Catálogo local dos CSVs produzidos a partir de arquivos importados."""
from contextlib import closing
from pathlib import Path

from backend import database
from backend.engine_secao10 import TABLE_SCHEMAS
from backend.siorg import LABELS as SIORG_LABELS


def _ensure(conn):
    for catalog in ("arquivos_tratados_locais", "arquivos_siorg_locais"):
        conn.execute(f"""
        CREATE TABLE IF NOT EXISTS {catalog} (
            lote_id TEXT PRIMARY KEY,
            tabela TEXT NOT NULL,
            arquivo_origem TEXT NOT NULL,
            arquivo_saida TEXT NOT NULL UNIQUE,
            linhas INTEGER NOT NULL,
            tratado_em TEXT NOT NULL,
            protocolo TEXT,
            carregado_em TEXT
        )
    """)


def register_export(conn, *, lote, tabela, origem, saida, linhas, tratado_em):
    _ensure(conn)
    catalog = "arquivos_siorg_locais" if tabela in SIORG_LABELS else "arquivos_tratados_locais"
    conn.execute(f"""
        INSERT INTO {catalog}
        (lote_id,tabela,arquivo_origem,arquivo_saida,linhas,tratado_em)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (lote, tabela, origem, saida, linhas, tratado_em))
    conn.commit()


def register_load(conn, *, lote, protocolo, carregado_em):
    _ensure(conn)
    conn.execute(
        "UPDATE arquivos_tratados_locais SET protocolo = ?, carregado_em = ? WHERE lote_id = ?",
        (protocolo, carregado_em, lote),
    )
    conn.commit()


def list_exports(*, tabela, busca, limit, offset):
    filters, args = [], []
    if tabela == "siorg":
        filters.append("tabela IN (?, ?, ?)")
        args.extend(SIORG_LABELS)
    elif tabela:
        filters.append("tabela = ?")
        args.append(tabela)
    if busca:
        filters.append("(instr(lower(arquivo_origem),lower(?)) > 0 OR instr(lower(coalesce(protocolo,'')),lower(?)) > 0)")
        args.extend([busca, busca])
    where = " WHERE " + " AND ".join(filters) if filters else ""
    combined = "(SELECT * FROM arquivos_tratados_locais UNION ALL SELECT * FROM arquivos_siorg_locais)"
    with closing(database.get_conn()) as conn:
        _ensure(conn)
        total = conn.execute("SELECT count(*) FROM " + combined + where, args).fetchone()[0]
        rows = conn.execute(
            "SELECT * FROM " + combined + where
            + " ORDER BY tratado_em DESC, lote_id DESC LIMIT ? OFFSET ?",
            [*args, limit, offset],
        ).fetchall()
        return {"total": total, "items": [
            {
                **dict(row),
                "base": ("06" if row["tabela"] in SIORG_LABELS else TABLE_SCHEMAS[row["tabela"]]["file_code"]),
                "nome_base": (SIORG_LABELS[row["tabela"]] if row["tabela"] in SIORG_LABELS else TABLE_SCHEMAS[row["tabela"]]["short_name"]),
                "archive_only": row["tabela"] in SIORG_LABELS and not row["arquivo_saida"].endswith("_TRATADO_PG.csv"),
                "siorg_treated": row["tabela"] in SIORG_LABELS and row["arquivo_saida"].endswith("_TRATADO_PG.csv"),
                "disponivel": (Path(database.TREATED_EXPORT_DIR) / row["arquivo_saida"]).is_file(),
            } for row in rows
        ]}
