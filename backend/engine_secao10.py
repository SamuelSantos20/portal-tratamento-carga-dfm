"""
Motor Inteligente de Reconhecimento Estrutural, Tratamento e Validação de Planilhas
Identifica automaticamente a tabela alvo (Arquivos 01 a 05 do schema dfm) analisando
a estrutura da planilha, os nomes das colunas e o padrão dos dados nas células.
"""

import csv
import io
import os
import re
import unicodedata
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

try:
    import openpyxl
except ImportError:
    openpyxl = None

MESES_MAP = {
    "JAN": 1, "JANEIRO": 1, "01": 1, "1": 1,
    "FEV": 2, "FEVEREIRO": 2, "FEB": 2, "02": 2, "2": 2,
    "MAR": 3, "MARCO": 3, "MARÇO": 3, "03": 3, "3": 3,
    "ABR": 4, "ABRIL": 4, "APR": 4, "04": 4, "4": 4,
    "MAI": 5, "MAIO": 5, "MAY": 5, "05": 5, "5": 5,
    "JUN": 6, "JUNHO": 6, "06": 6, "6": 6,
    "JUL": 7, "JULHO": 7, "07": 7, "7": 7,
    "AGO": 8, "AGOSTO": 8, "AUG": 8, "08": 8, "8": 8,
    "SET": 9, "SETEMBRO": 9, "SEP": 9, "09": 9, "9": 9,
    "OUT": 10, "OUTUBRO": 10, "OCT": 10, "10": 10,
    "NOV": 11, "NOVEMBRO": 11, "11": 11,
    "DEZ": 12, "DEZEMBRO": 12, "DEC": 12, "12": 12,
}

NUMERO_PARA_SIGLA_MES = {
    1: "JAN", 2: "FEV", 3: "MAR", 4: "ABR", 5: "MAI", 6: "JUN",
    7: "JUL", 8: "AGO", 9: "SET", 10: "OUT", 11: "NOV", 12: "DEZ"
}

TABLE_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "tb_provisoes": {
        "file_code": "01",
        "short_name": "Provisões Recebidas",
        "label": "01 • dfm.tb_provisoes (Provisões Orçamentárias)",
        "columns": [
            "ano_emissao",
            "ug_beneficiada_acc", "ug_beneficiada_nome",
            "ug_emitente", "ug_emitente_nome",
            "ug_executora", "ug_executora_nome",
            "ug_responsavel", "ug_responsavel_nome",
            "acao_governo", "acao_governo_nome",
            "provisao_rcb", "destaque_rcb", "rpnp_insc",
            "provisao_liquidada", "destaque_liquidado", "rpnp_liq",
            "provisao_a_liquidar", "destaque_a_liquidar", "rpnp_a_liq",
            "pi", "pi_nome"
        ],
        "numeric_cols": [
            "provisao_rcb", "destaque_rcb", "rpnp_insc",
            "provisao_liquidada", "destaque_liquidado", "rpnp_liq",
            "provisao_a_liquidar", "destaque_a_liquidar", "rpnp_a_liq"
        ],
        "ug_pairs": [
            ("ug_beneficiada_acc", "ug_beneficiada_nome"),
            ("ug_emitente", "ug_emitente_nome"),
            ("ug_executora", "ug_executora_nome"),
            ("ug_responsavel", "ug_responsavel_nome"),
        ],
        "rule_title": "Arquivo 01 — dfm.tb_provisoes",
        "rule_summary": "Separar pares de UG. Substituir a UG Responsável inválida pelo código e nome da UG Executora da mesma linha."
    },
    "tb_saldo_material_mb": {
        "file_code": "02",
        "short_name": "Saldo de Material e Patrimônio",
        "label": "02 • dfm.tb_saldo_material_mb (Saldos de Material)",
        "columns": [
            "ano",
            "ug_executora", "ug_executora_nome",
            "ug_beneficiada_acc", "ug_beneficiada_nome",
            "saldo_material_estoque", "saldo_material_permanente"
        ],
        "numeric_cols": ["saldo_material_estoque", "saldo_material_permanente"],
        "ug_pairs": [
            ("ug_executora", "ug_executora_nome"),
            ("ug_beneficiada_acc", "ug_beneficiada_nome"),
        ],
        "rule_title": "Arquivo 02 — dfm.tb_saldo_material_mb",
        "rule_summary": "Usar a UG Executora da mesma linha no par UG Beneficiada. Preservar saldos vazios como NULL e arredondar os valores para duas casas decimais."
    },
    "tb_custos_atividade": {
        "file_code": "03",
        "short_name": "Custos por Atividade",
        "label": "03 • dfm.tb_custos_atividade (Custos por Macroatividade e Atividade)",
        "columns": [
            "ano_emissao",
            "ug_emitente", "ug_emitente_nome",
            "ug_responsavel", "ug_responsavel_nome",
            "macroatividade", "macroatividades_mb",
            "centro_custos", "atividade_geral",
            "valor_dh",
            "ug_beneficiada_acc", "ug_beneficiada_nome",
            "acao_governo", "acao_governo_nome",
            "natureza_despesa_detalhada", "natureza_despesa_detalhada_nome"
        ],
        "numeric_cols": ["valor_dh"],
        "ug_pairs": [
            ("ug_emitente", "ug_emitente_nome"),
            ("ug_responsavel", "ug_responsavel_nome"),
            ("ug_beneficiada_acc", "ug_beneficiada_nome"),
        ],
        "rule_title": "Arquivo 03 — dfm.tb_custos_atividade",
        "rule_summary": "Separar pares de UG + Quando UG Responsável contiver -8 ou sentinela negativa, substituir por ug_emitente e ug_emitente_nome da mesma linha. Colunas geradas (atividades_geral e detacusto_dh_rs) são calculadas pelo banco."
    },
    "tb_custos_ugr_na_liq": {
        "file_code": "04",
        "short_name": "Custos Liquidados por UGR",
        "label": "04 • dfm.tb_custos_ugr_na_liq (Custos Liquidados por UG e NE)",
        "columns": [
            "ano_emissao",
            "ug_emitente", "ug_emitente_nome",
            "ug_responsavel", "ug_responsavel_nome",
            "detacusto_dh_rs",
            "ug_beneficiada_acc", "ug_beneficiada_nome",
            "ne"
        ],
        "numeric_cols": ["detacusto_dh_rs"],
        "ug_pairs": [
            ("ug_emitente", "ug_emitente_nome"),
            ("ug_responsavel", "ug_responsavel_nome"),
            ("ug_beneficiada_acc", "ug_beneficiada_nome"),
        ],
        "rule_title": "Arquivo 04 — dfm.tb_custos_ugr_na_liq",
        "rule_summary": "Separar pares de UG + Quando UG Responsável contiver -8 ou sentinela negativa, substituir por ug_emitente e ug_emitente_nome da mesma linha e validar Nota de Empenho (NE)."
    },
    "tb_custos_atividade_mes": {
        "file_code": "05",
        "short_name": "Custos Mensais por Atividade",
        "label": "05 • dfm.tb_custos_atividade_mes (Custos por Atividade Mensal)",
        "columns": [
            "ano_emissao",
            "ano_referencia_acc", "mes_referencia_acc",
            "mes_referencia_numero", "mes_referencia_ordem", "mes_referencia_data",
            "ug_responsavel", "ug_responsavel_nome",
            "ug_beneficiada_acc", "ug_beneficiada_nome",
            "ug_emitente", "ug_emitente_nome",
            "acao_governo", "acao_governo_nome",
            "macroatividades_mb", "atividades_geral", "centro_custos",
            "natureza_despesa_detalhada", "natureza_despesa_detalhada_nome",
            "detacusto_dh_rs"
        ],
        "numeric_cols": ["detacusto_dh_rs"],
        "ug_pairs": [
            ("ug_responsavel", "ug_responsavel_nome"),
            ("ug_beneficiada_acc", "ug_beneficiada_nome"),
            ("ug_emitente", "ug_emitente_nome"),
        ],
        "rule_title": "Arquivo 05 — dfm.tb_custos_atividade_mes",
        "rule_summary": "Separar pares de UG + Quando UG Responsável for negativa/sentinela, substituir pelos dados da UG Beneficiada + Desmembrar referência MMM/AAAA nas 5 colunas temporais."
    },
}


# Use the actual DFM pgAdmin import column lists when available.
# Keep the full internal schema for the preview and local SQLite load.
PROVISOES_PG_COLUMNS = (
    "ano_emissao", "ug_executora", "ug_executora_nome",
    "ug_beneficiada_acc", "ug_beneficiada_nome", "acao_governo", "acao_governo_nome",
    "provisao_rcb", "destaque_rcb", "rpnp_insc", "provisao_liquidada",
    "destaque_liquidado", "rpnp_liq", "provisao_a_liquidar", "destaque_a_liquidar",
    "rpnp_a_liq", "ug_responsavel", "ug_responsavel_nome", "pi", "pi_nome",
)
SALDO_MATERIAL_PG_COLUMNS = (
    "ano", "ug_beneficiada_acc", "ug_beneficiada_nome",
    "saldo_material_estoque", "saldo_material_permanente",
)
CUSTOS_ATIVIDADE_PG_COLUMNS = (
    "ano_emissao", "ug_emitente", "ug_emitente_nome",
    "ug_responsavel", "ug_responsavel_nome", "ug_beneficiada_acc", "ug_beneficiada_nome",
    "acao_governo", "acao_governo_nome", "macroatividades_mb", "atividade_geral",
    "centro_custos", "natureza_despesa_detalhada", "natureza_despesa_nome", "valor_dh",
)
CUSTOS_UGR_PG_COLUMNS = (
    "ano_emissao", "ug_responsavel", "ug_responsavel_nome",
    "ug_emitente", "ug_emitente_nome", "ug_beneficiada_acc", "ug_beneficiada_nome",
    "ne", "detacusto_dh_rs",
)
PG_EXPORT_COLUMNS = {
    "tb_provisoes": PROVISOES_PG_COLUMNS,
    "tb_saldo_material_mb": SALDO_MATERIAL_PG_COLUMNS,
    "tb_custos_atividade": CUSTOS_ATIVIDADE_PG_COLUMNS,
    "tb_custos_ugr_na_liq": CUSTOS_UGR_PG_COLUMNS,
}
PG_SOURCE_ALIASES = {
    "tb_custos_atividade": {"natureza_despesa_nome": "natureza_despesa_detalhada_nome"},
}


def write_pg_csv(table_name, rows):
    source_columns = TABLE_SCHEMAS[table_name]["columns"]
    target_columns = PG_EXPORT_COLUMNS.get(table_name, source_columns)
    aliases = PG_SOURCE_ALIASES.get(table_name, {})
    positions = [source_columns.index(aliases.get(column, column)) for column in target_columns]
    csv_buf = io.StringIO(newline="")
    # CRLF forces csv.writer to quote either kind of embedded line ending.
    writer = csv.writer(csv_buf, delimiter=";", lineterminator="\r\n")
    writer.writerow(target_columns)
    for row in rows:
        if len(row) != len(source_columns):
            raise ValueError("A linha tratada não corresponde às colunas da base.")
        writer.writerow([row[i] for i in positions])
    return list(target_columns), csv_buf.getvalue()


def normalize_col_name(s: str) -> str:
    if not s:
        return ""
    s = str(s).strip().lower()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s


def is_sentinel_ug(code: Any, name: Any = "") -> bool:
    c = str(code or "").strip().strip("'\"")
    n = str(name or "").strip().strip("'\"").upper()
    if not c:
        return True
    if c.startswith("-"):
        return True
    try:
        val = float(c.replace(",", "."))
        if val <= 0:
            return True
    except ValueError:
        pass
    if c.upper() in ("SEM INFORMACAO", "SEM INFORMAÇÃO", "INVALIDO", "INVÁLIDO", "NULL", "NONE", "N/A"):
        return True
    if n in ("-8", "'-8", "SEM INFORMACAO", "SEM INFORMAÇÃO", "INVALIDO", "INVÁLIDO"):
        return True
    return False


def split_ug_cell(raw_val: str, companion_name: str = "") -> Tuple[str, str, bool]:
    val = str(raw_val or "").strip()
    comp = str(companion_name or "").strip()

    if comp and not is_sentinel_ug(val) and re.fullmatch(r"\d{5,6}", val):
        return val.zfill(6), comp, False

    m_sent = re.match(r"^['\"]?(-\d+(?:[.,]\d+)?)['\"]?\s*(?:[-–/|:;]\s*|\s+)(.+)$", val)
    if m_sent:
        return m_sent.group(1).strip(), m_sent.group(2).strip(), True

    m_ug = re.match(r"^['\"]?(\d{5,6})['\"]?\s*(?:[-–/|:;]\s*|\s+)(.+)$", val)
    if m_ug:
        code = m_ug.group(1).strip().zfill(6)
        name = m_ug.group(2).strip()
        return code, name, True

    clean_code = val.strip("'\"")
    if re.fullmatch(r"\d{5,6}\.0+", clean_code):
        clean_code = clean_code.split(".")[0]
    if re.fullmatch(r"\d{5,6}", clean_code):
        clean_code = clean_code.zfill(6)
    return clean_code, comp, False


def valid_ug_pair(code: str, name: str) -> bool:
    return bool(re.fullmatch(r"[0-9]{6}", code) and name.strip() and not is_sentinel_ug(code, name))


def negative_ug(code: str) -> bool:
    return bool(re.fullmatch(r"-[0-9]+(?:[.,][0-9]+)?", code.strip().strip("'\"")))


def parse_monetary(val: Any, round_2_decimals: bool = False, preserve_null: bool = False) -> Tuple[Optional[Decimal], str]:
    if val is None:
        return (None, "") if preserve_null else (Decimal("0"), "0")
    s = str(val).strip().strip("'\"")
    s = re.sub(r"^[Rr]\$\s*", "", s).strip()
    if s == "" or s.upper() == "NULL":
        return (None, "") if preserve_null else (Decimal("0"), "0")

    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1].strip()
    if re.fullmatch(r"-?[0-9]{1,3}(?:\.[0-9]{3})+,[0-9]+", s):
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?[0-9]{1,3}(?:,[0-9]{3})+\.[0-9]+", s):
        s = s.replace(",", "")
    elif re.fullmatch(r"-?[0-9]+,[0-9]+", s):
        s = s.replace(",", ".")
    if not re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,3})?", s):
        raise ValueError("valor monetário inválido")
    try:
        d = Decimal(s)
        if not d.is_finite() or abs(d) >= Decimal("1e14"):
            raise ValueError("valor excede numeric(18,4)")
        precision = Decimal("0.01" if round_2_decimals else "0.0001")
        fitted = d.quantize(precision, rounding=ROUND_HALF_UP)
        if abs(fitted) >= Decimal("1e14"):
            raise ValueError("valor arredondado excede numeric(18,4)")
    except InvalidOperation as exc:
        raise ValueError("valor monetário inválido") from exc
    return d, format(fitted, "f")


def parse_mes_referencia(
    raw_ref: str,
    raw_ano_ref: str = "",
    raw_mes_ref: str = ""
) -> Optional[Dict[str, Any]]:
    ano: Optional[int] = None
    mes_num: Optional[int] = None

    ref = str(raw_ref or "").strip().upper()
    if ref:
        m1 = re.match(r"^([A-ZÇ]{3,9}|\d{1,2})[\s/\-_]+(\d{4})$", ref)
        m2 = re.match(r"^(\d{4})[\s/\-_]*([A-ZÇ]{3,9}|\d{1,2})$", ref)
        if m1:
            m_tok, y_tok = m1.group(1), m1.group(2)
            ano = int(y_tok)
            mes_num = MESES_MAP.get(m_tok)
        elif m2:
            y_tok, m_tok = m2.group(1), m2.group(2)
            ano = int(y_tok)
            mes_num = MESES_MAP.get(m_tok)

    if not ref and raw_ano_ref and raw_mes_ref:
        try:
            ano = int(str(raw_ano_ref).strip())
            mes_num = MESES_MAP.get(str(raw_mes_ref).strip().upper())
        except ValueError:
            pass

    if ano is None or mes_num is None or not (1990 <= ano <= 2100) or not (1 <= mes_num <= 12):
        return None

    sigla = NUMERO_PARA_SIGLA_MES[mes_num]
    ordem = f"{ano:04d}{mes_num:02d}"
    data_str = f"{ano:04d}-{mes_num:02d}-01"
    return {
        "ano_referencia_acc": str(ano),
        "mes_referencia_acc": sigla,
        "mes_referencia_numero": str(mes_num),
        "mes_referencia_ordem": ordem,
        "mes_referencia_data": data_str,
    }


def is_totalization_row(row: List[str]) -> bool:
    non_empty = [str(c).strip() for c in row if str(c).strip() != ""]
    if not non_empty:
        return True
    if re.fullmatch(r"[0-9]{4}", str(row[0]).strip()):
        return False
    labels = {"total", "total_geral", "subtotal", "resultado", "totalizacao", "soma"}
    return any(normalize_col_name(c) in labels for c in row[:5] if str(c).strip())


def read_raw_rows_from_bytes(file_bytes: bytes, filename: str) -> List[List[str]]:
    ext = os.path.splitext(filename.lower())[1]
    if ext in (".xlsx", ".xlsm") and openpyxl is not None:
        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        ws = wb.active
        rows = []
        for r in ws.iter_rows(values_only=True):
            rows.append(["" if v is None else str(v).strip() for v in r])
        wb.close()
        return rows

    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = file_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = file_bytes.decode("utf-8", errors="replace")

    sample = text[:4096]
    delim = ";" if sample.count(";") >= sample.count(",") else ","
    if sample.count("\t") > max(sample.count(";"), sample.count(",")):
        delim = "\t"

    reader = csv.reader(io.StringIO(text), delimiter=delim)
    return [row for row in reader]


class SpreadsheetRecognitionError(ValueError):
    """The file has no single supported, structurally valid layout."""


HEADER_ALIASES = {
    'ano_de_emissao': 'ano_emissao',
    'dh_ano_emissao': 'ano_emissao',
    'dh_ug_emitente': 'ug_emitente',
    'provisao_a_liquidar_cred_disp_emp_a_liq': 'provisao_a_liquidar',
    'destaque_a_liquidar_cred_disp_emp_a_liq': 'destaque_a_liquidar',
    'unidade_executora': 'ug_executora',
    'unidade_emitente': 'ug_emitente',
    'unidade_responsavel': 'ug_responsavel',
    'unidade_beneficiada': 'ug_beneficiada',
    'unidade_gestora_executora': 'ug_executora',
    'unidade_gestora_emitente': 'ug_emitente',
    'unidade_gestora_responsavel': 'ug_responsavel',
    'unidade_gestora_beneficiada': 'ug_beneficiada',
    'provisao_recebida': 'provisao_rcb',
    'destaque_recebido': 'destaque_rcb',
    'rpnp_inscrito': 'rpnp_insc',
    'rpnp_liquidado': 'rpnp_liq',
    'rpnp_a_liquidar': 'rpnp_a_liq',
    'descricao_da_acao_de_governo': 'acao_governo_nome',
    'acao_de_governo': 'acao_governo',
    'codigo_do_pi': 'pi',
    'codigo_plano_interno': 'pi',
    'plano_interno_codigo': 'pi',
    'nome_plano_interno': 'pi_nome',
    'nome_do_pi': 'pi_nome',
    'plano_interno_nome': 'pi_nome',
    'detacusto_dh_r': 'detacusto_dh_rs',
    'centro_de_custos': 'centro_custos',
    'centro_de_custo': 'centro_custos',
    'mes_de_referencia': 'mes_referencia',
    'referencia_mensal': 'mes_referencia',
    'referencia_mmm_aaaa': 'mes_referencia',
    'ano_de_referencia': 'ano_referencia',
}


def canonical_dfm_header(value: str) -> str:
    key = normalize_col_name(value)
    if re.fullmatch(r'atividades?_gera(?:l|is)_20\d{2}', key):
        return 'atividades_geral'
    if re.match(r'^(provisao|destaque|rpnp)_', key):
        key = re.sub(r'_(?:r|rs)$', '', key)
    return HEADER_ALIASES.get(key, key)


def _candidate_headers(raw_rows):
    for idx, row in enumerate(raw_rows[:25]):
        headers = list(row)
        normalized = {canonical_dfm_header(h) for h in headers} - {''}
        if len(normalized) < 3:
            continue
        # In the Provisões export the upper label names a personalization
        # group, not the actual field. The lower heading distinguishes the
        # PI variant from the historical variant that has only Ação Governo.
        if set(TABLE_SCHEMAS['tb_provisoes']['numeric_cols']) <= normalized and idx + 1 < len(raw_rows):
            lower = list(raw_rows[idx + 1])
            pi_groups = [
                i for i, h in enumerate(headers)
                if canonical_dfm_header(h) == 'provisionado_teste_painel_scm'
                and i < len(lower) and canonical_dfm_header(lower[i]) == 'pi'
            ]
            if len(pi_groups) == 1 and all(
                i < len(lower) and normalize_col_name(lower[i]) == 'movim_liquido_r_item_informacao'
                for i, h in enumerate(headers)
                if canonical_dfm_header(h) in TABLE_SCHEMAS['tb_provisoes']['numeric_cols']
            ):
                headers[pi_groups[0]] = 'PI'
                yield idx, idx + 2, headers
                continue
        # Patrimônio traz grupos na primeira linha e seus rótulos na segunda.
        if ('saldo_contabil_do_material_da_mb' in normalized and idx + 1 < len(raw_rows)
                and {'material_em_estoque', 'material_permanente'} <= normalized):
            lower = list(raw_rows[idx + 1])
            lower_keys = {canonical_dfm_header(h) for h in lower}
            if 'ug_executora' in lower_keys and 'saldo_r_conta_contabil' in lower_keys:
                headers = [h if canonical_dfm_header(h) != 'saldo_contabil_do_material_da_mb' else ''
                           for h in headers]
                headers = [(h or (lower[i] if i < len(lower) else '')) for i,h in enumerate(headers)]
                yield idx, idx + 2, headers
                continue
        yield idx, idx + 1, headers


def _structural_candidates(keys):
    ug = bool(keys & {'ug', 'ug_executora', 'ug_exec', 'ug_beneficiada', 'ug_beneficiada_acc',
                      'ug_emitente', 'ug_emit', 'ug_responsavel', 'ugr'})
    money = bool(keys & {'valor_dh', 'detacusto_dh_rs', 'valor'})
    activity = bool(keys & {'atividade_geral', 'atividades_geral', 'atividade'})
    context = bool(keys & {'macroatividades_mb', 'macroatividade', 'centro_custos',
                           'centro_custo', 'centro_custos_codigo'})
    month = bool(keys & {'mes_referencia', 'mes_lancamento', 'competencia', 'referencia', 'mmm_aaaa',
                         'mes_referencia_acc', 'ano_referencia_acc', 'ano_referencia'})
    ne = bool(keys & {'ne', 'nota_empenho', 'nota_de_empenho'})
    siorg = bool(keys & {'siorg_acc', 'siorg_emitente', 'siorg_beneficiada'})
    prov = keys.intersection(TABLE_SCHEMAS['tb_provisoes']['numeric_cols'])
    estoque = bool(keys & {'saldo_material_estoque', 'material_em_estoque', 'estoque'})
    permanente = bool(keys & {'saldo_material_permanente', 'material_permanente', 'permanente'})
    out = {}
    if not ug:
        return out
    if siorg and ('documento_habil' in keys or 'centro_custos_codigo' in keys):
        return {'tb_siorg_custos_dh': 'Colunas de SIORG e documento hábil/centro de custos.'}
    if len(prov) == len(TABLE_SCHEMAS['tb_provisoes']['numeric_cols']):
        out['tb_provisoes'] = 'Nove medidas de provisão, destaque e restos a pagar identificadas.'
    if estoque and permanente:
        out['tb_saldo_material_mb'] = 'Colunas de estoque e material permanente identificadas.'
    if ne and money:
        out['tb_custos_ugr_na_liq'] = 'Nota de Empenho e valor de custo identificados.'
    if activity and context and money:
        out['tb_custos_atividade_mes' if month else 'tb_custos_atividade'] = (
            'Atividade, valor de custo e cabeçalho de referência mensal identificados.' if month else
            'Atividade e valor de custo; sem cabeçalho de referência mensal.')
    return out


def analyze_spreadsheet_structure(raw_rows: List[List[str]], filename: str = "") -> Dict[str, Any]:
    """Use Samuel's Colab model with a contract check; do not trust the filename."""
    from backend.modelo_cabecalhos import MODELO_ORIGINAL, MODELO_PORTAL, avaliar
    observed = []
    for idx, start, headers in _candidate_headers(raw_rows):
        keys = {canonical_dfm_header(h) for h in headers} - {''}
        structural = _structural_candidates(keys)
        if not structural:
            continue
        model = avaliar(headers, MODELO_ORIGINAL)
        if not model['formato_sugerido']:
            model = avaliar([canonical_dfm_header(h) for h in headers], MODELO_PORTAL)
        # Never classify a headed SIORG sheet into a differently named cost table.
        observed.append((idx, start, headers, structural, model))
    if not observed:
        raise SpreadsheetRecognitionError(
            'Não consegui identificar a planilha. Use o cabeçalho original de uma das bases 01 a 05.')
    all_matches = set().union(*(s.keys() for _, _, _, s, _ in observed))
    if len(all_matches) != 1:
        raise SpreadsheetRecognitionError(
            'Encontrei sinais de mais de um layout. Envie uma planilha de uma base por vez.')
    table = next(iter(all_matches))
    if table not in TABLE_SCHEMAS:
        raise SpreadsheetRecognitionError('Reconheci termos de SIORG, mas o cabeçalho não corresponde ao relatório 06 nem aos dois layouts de tabela previstos. Confira a estrutura do arquivo.')
    idx, start, headers, structural, model = min(observed, key=lambda it: it[0])
    suggested = model['formato_sugerido']
    if suggested and suggested != table:
        raise SpreadsheetRecognitionError(
            'O modelo e o cabeçalho indicam formatos diferentes. Confira a estrutura do arquivo original.')
    inferred_year = None
    labels = [canonical_dfm_header(x) for x in headers]
    for row in raw_rows[start:start + 10]:
        for i, label in enumerate(labels):
            if label in {'ano_emissao', 'ano', 'ano_lancamento'} and i < len(row) and re.fullmatch(r'20\d{2}', row[i].strip()):
                inferred_year = row[i].strip()
                break
        if inferred_year:
            break
    return {
        'detected_table': table, 'file_code': TABLE_SCHEMAS[table]['file_code'],
        'detection_method': 'modelo_cabecalhos' if suggested else 'estrutura_validada',
        'header_row_index': idx + 1, 'first_data_index': start,
        'raw_headers': headers, 'reasons': [structural[table]],
        'model_similarity': model['similaridade'], 'model_margin': model['margem'],
        'inferred_ano_emissao': inferred_year,
    }


def process_table_secao10(
    file_bytes: bytes,
    filename: str,
    target_table: Optional[str] = None,
    default_ano_emissao: Optional[str] = None,
    cc_lookup: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    raw_rows = read_raw_rows_from_bytes(file_bytes, filename)
    if not raw_rows:
        raise ValueError("O arquivo enviado está vazio.")

    structural_analysis = analyze_spreadsheet_structure(raw_rows, filename)
    data_start = structural_analysis["first_data_index"]
    raw_headers = structural_analysis["raw_headers"]
    norm_headers = [canonical_dfm_header(c) for c in raw_headers]

    table_name = structural_analysis["detected_table"]
    if table_name == "tb_provisoes" and data_start < len(raw_rows):
        lower = [canonical_dfm_header(cell) for cell in raw_rows[data_start]]
        measure_labels = {"movim_liquido_r_item_informacao"}
        if sum(label in measure_labels for label in lower) == len(TABLE_SCHEMAS[table_name]["numeric_cols"]):
            for i, label in enumerate(lower[:len(norm_headers)]):
                if label in {"acao_governo", "acao_governo_nome", "pi", "pi_nome", "plano_interno"} and (
                    norm_headers[i] in {"", "provisionado_teste_painel_scm"}
                ):
                    norm_headers[i] = label
            data_start += 1
    if target_table and target_table != "AUTO" and target_table != table_name:
        raise SpreadsheetRecognitionError("O arquivo não corresponde à base indicada.")

    schema_info = TABLE_SCHEMAS[table_name]
    out_columns = schema_info["columns"]
    numeric_cols = schema_info["numeric_cols"]

    total_data_rows_read = 0
    totalization_rows_removed = 0
    empty_provisoes_rows_removed = 0
    ug_splits_count = 0
    sentinel_replacements_count = 0
    remaining_ug_sentinels = 0
    sample_transformations: List[Dict[str, Any]] = []
    validation_errors: List[str] = []

    raw_financial_sums: Dict[str, Decimal] = {c: Decimal("0") for c in numeric_cols}
    treated_financial_sums: Dict[str, Decimal] = {c: Decimal("0") for c in numeric_cols}
    treated_rows: List[List[str]] = []

    col_idx_map: Dict[str, int] = {}
    for i, nh in enumerate(norm_headers):
        if nh and nh not in col_idx_map:
            col_idx_map[nh] = i

    def get_cell(row: List[str], *aliases: str, default: str = "") -> str:
        for al in aliases:
            nal = normalize_col_name(al)
            if nal in col_idx_map and col_idx_map[nal] < len(row):
                return row[col_idx_map[nal]].strip()
        return default

    def named_pair(row, code_aliases, name_aliases):
        code = get_cell(row, *code_aliases)
        name = get_cell(row, *name_aliases)
        if code and not name:
            for alias in code_aliases:
                index = col_idx_map.get(normalize_col_name(alias))
                if index is not None:
                    pos = index + 1
                    if pos < len(row) and pos < len(norm_headers) and not norm_headers[pos]:
                        name = row[pos].strip()
                    break
        return code, name

    def extract_ug_pair(row: List[str], code_aliases: Tuple[str, ...], name_aliases: Tuple[str, ...]) -> Tuple[str, str]:
        nonlocal ug_splits_count
        raw_code = get_cell(row, *code_aliases)
        raw_name = get_cell(row, *name_aliases)
        if not raw_name:
            for al in code_aliases:
                nal = normalize_col_name(al)
                if nal in col_idx_map:
                    c_i = col_idx_map[nal]
                    if c_i + 1 < len(row) and (c_i + 1 >= len(norm_headers) or norm_headers[c_i + 1] == ""):
                        raw_name = row[c_i + 1].strip()
                    break
        code, name, was_split = split_ug_cell(raw_code, raw_name)
        if was_split:
            ug_splits_count += 1
        return code, name

    if table_name == "tb_provisoes" and not {"pi", "plano_interno"} & col_idx_map.keys():
        structural_analysis["reasons"].append("O arquivo de origem não contém PI; PI e PI Nome ficam vazios.")
    def checked_money(raw, column, line, *, round_2_decimals=False, preserve_null=False):
        try:
            return parse_monetary(raw, round_2_decimals, preserve_null)
        except ValueError as exc:
            validation_errors.append(f"Linha {line}, {column}: {exc}.")
            return None, ""

    for r_idx, row in enumerate(raw_rows[data_start:], start=data_start + 1):
        if not any(c.strip() for c in row):
            continue
        total_data_rows_read += 1

        if is_totalization_row(row):
            totalization_rows_removed += 1
            continue

        # =====================================================================
        # ARQUIVO 01: dfm.tb_provisoes
        # =====================================================================
        if table_name == "tb_provisoes":
            ano_emissao = get_cell(row, "ano_emissao", "ano_lancamento", "ano", default=default_ano_emissao or "")
            ug_exec, ug_exec_nome = extract_ug_pair(
                row, ("ug_executora", "ug_exec"), ("ug_executora_nome", "nome_ug_executora")
            )
            ug_ben, ug_ben_nome = extract_ug_pair(
                row, ("ug_beneficiada_acc", "ug_beneficiada", "ug_ben"), ("ug_beneficiada_nome", "nome_ug_beneficiada")
            )
            ug_emit, ug_emit_nome = extract_ug_pair(
                row, ("ug_emitente", "ug_emit"), ("ug_emitente_nome", "nome_ug_emitente")
            )
            ug_resp, ug_resp_nome = extract_ug_pair(
                row, ("ug_responsavel", "ugr", "ug_resp"), ("ug_responsavel_nome", "nome_ug_responsavel")
            )

            # A source with no separate Beneficiada column uses the Executora
            # in the required destination pair (legacy 01 layout). Never
            # overwrite a Beneficiada provided in the source.
            has_separate_beneficiada = any(h in col_idx_map for h in ("ug_beneficiada_acc", "ug_beneficiada", "ug_ben"))
            if not has_separate_beneficiada and valid_ug_pair(ug_exec, ug_exec_nome):
                ug_ben, ug_ben_nome = ug_exec, ug_exec_nome
            if (not re.fullmatch(r"[0-9]{6}", ug_resp) or is_sentinel_ug(ug_resp)) and valid_ug_pair(ug_exec, ug_exec_nome):
                old_resp = f"{ug_resp} ({ug_resp_nome})"
                ug_resp, ug_resp_nome = ug_exec, ug_exec_nome
                sentinel_replacements_count += 1
                if len(sample_transformations) < 15:
                    sample_transformations.append({
                        "linha": r_idx,
                        "regra": "tb_provisoes: UG Responsável <- UG Executora",
                        "antes": old_resp,
                        "depois": f"{ug_resp} ({ug_resp_nome})"
                    })

            if not valid_ug_pair(ug_resp, ug_resp_nome):
                remaining_ug_sentinels += 1

            acao_gov, acao_gov_nome = named_pair(row, ("acao_governo", "acao"), ("acao_governo_nome", "nome_acao_governo"))
            pi_code, pi_nome = named_pair(row, ("pi", "plano_interno"), ("pi_nome", "nome_plano_interno"))
            if not pi_nome and " - " in pi_code:
                parts = pi_code.split(" - ", 1)
                pi_code, pi_nome = parts[0].strip(), parts[1].strip()

            num_strs = {}
            for nc in numeric_cols:
                raw_v = get_cell(row, nc)
                d_raw, s_fmt = checked_money(raw_v, nc, r_idx)
                if d_raw is not None:
                    raw_financial_sums[nc] += d_raw
                    treated_financial_sums[nc] += Decimal(s_fmt)
                num_strs[nc] = s_fmt

            treated_rows.append([
                ano_emissao,
                ug_ben, ug_ben_nome,
                ug_emit, ug_emit_nome,
                ug_exec, ug_exec_nome,
                ug_resp, ug_resp_nome,
                acao_gov, acao_gov_nome,
                num_strs["provisao_rcb"], num_strs["destaque_rcb"], num_strs["rpnp_insc"],
                num_strs["provisao_liquidada"], num_strs["destaque_liquidado"], num_strs["rpnp_liq"],
                num_strs["provisao_a_liquidar"], num_strs["destaque_a_liquidar"], num_strs["rpnp_a_liq"],
                pi_code, pi_nome
            ])

        # =====================================================================
        # ARQUIVO 02: dfm.tb_saldo_material_mb
        # =====================================================================
        elif table_name == "tb_saldo_material_mb":
            ano = get_cell(row, "ano", "ano_lancamento", "ano_emissao").strip()
            if any(h in col_idx_map for h in ("ug_executora", "ug_exec")):
                ug_exec, ug_exec_nome = extract_ug_pair(
                    row, ("ug_executora", "ug_exec"), ("ug_executora_nome", "nome_ug_executora", "nome_ug")
                )
            else:
                # Already-normalized base 02 uses Beneficiada in the output schema.
                ug_exec, ug_exec_nome = extract_ug_pair(
                    row, ("ug_beneficiada_acc", "ug_beneficiada", "ug"), ("ug_beneficiada_nome", "nome_ug")
                )
            ug_ben, ug_ben_nome = ug_exec, ug_exec_nome

            if not valid_ug_pair(ug_ben, ug_ben_nome):
                remaining_ug_sentinels += 1
                validation_errors.append(f"Linha {r_idx}: código ou nome da UG Executora não está válido.")

            raw_est = get_cell(row, "saldo_material_estoque", "material_em_estoque", "estoque")
            raw_perm = get_cell(row, "saldo_material_permanente", "material_permanente", "permanente")

            values = []
            for col, raw in zip(numeric_cols, (raw_est, raw_perm)):
                amount, formatted = checked_money(raw, col, r_idx, round_2_decimals=True, preserve_null=True)
                if amount is not None:
                    raw_financial_sums[col] += amount
                    treated_financial_sums[col] += Decimal(formatted)
                values.append(formatted)
            s_est, s_perm = values

            treated_rows.append([
                ano,
                ug_exec, ug_exec_nome,
                ug_ben, ug_ben_nome,
                s_est, s_perm
            ])

        # =====================================================================
        # ARQUIVO 03: dfm.tb_custos_atividade
        # =====================================================================
        elif table_name == "tb_custos_atividade":
            ano_emissao = get_cell(row, "ano_emissao", "ano_lancamento", "ano", default=default_ano_emissao or "")
            ug_emit, ug_emit_nome = extract_ug_pair(
                row, ("ug_emitente", "ug_emit"), ("ug_emitente_nome", "nome_ug_emitente")
            )
            ug_resp, ug_resp_nome = extract_ug_pair(
                row, ("ug_responsavel", "ugr", "ug_resp"), ("ug_responsavel_nome", "nome_ug_responsavel")
            )
            ug_ben, ug_ben_nome = extract_ug_pair(
                row, ("ug_beneficiada_acc", "ug_beneficiada"), ("ug_beneficiada_nome", "nome_ug_beneficiada")
            )

            if negative_ug(ug_resp) and valid_ug_pair(ug_emit, ug_emit_nome):
                old_resp = f"{ug_resp} ({ug_resp_nome})"
                ug_resp, ug_resp_nome = ug_emit, ug_emit_nome
                sentinel_replacements_count += 1
                if len(sample_transformations) < 15:
                    sample_transformations.append({
                        "linha": r_idx,
                        "regra": "tb_custos_atividade: UG Responsável <- UG Emitente",
                        "antes": old_resp,
                        "depois": f"{ug_resp} ({ug_resp_nome})"
                    })

            if is_sentinel_ug(ug_resp, ug_resp_nome) or is_sentinel_ug(ug_emit, ug_emit_nome) or is_sentinel_ug(ug_ben, ug_ben_nome):
                remaining_ug_sentinels += 1

            acao_gov, acao_gov_nome = named_pair(row, ("acao_governo", "acao"), ("acao_governo_nome", "nome_acao_governo"))
            macro_mb = get_cell(row, "macroatividades_mb", "macroatividade")
            macro_simple = get_cell(row, "macroatividade", "macroatividades_mb") or macro_mb
            ativ = get_cell(row, "atividade_geral", "atividades_geral", "atividade")
            cc = get_cell(row, "centro_custos", "centro_custo", "centro_custos_codigo")
            ndd, ndd_nome = named_pair(row, ("natureza_despesa_detalhada", "ndd"), ("natureza_despesa_detalhada_nome", "natureza_despesa_nome", "nome_ndd"))

            raw_val = get_cell(row, "valor_dh", "detacusto_dh_rs", "valor")
            d_val, s_val = checked_money(raw_val, numeric_cols[0], r_idx)
            raw_financial_sums["valor_dh"] += d_val or Decimal("0")
            treated_financial_sums["valor_dh"] += Decimal(s_val or "0")

            treated_rows.append([
                ano_emissao,
                ug_emit, ug_emit_nome,
                ug_resp, ug_resp_nome,
                macro_simple, macro_mb,
                cc, ativ,
                s_val,
                ug_ben, ug_ben_nome,
                acao_gov, acao_gov_nome,
                ndd, ndd_nome
            ])

        # =====================================================================
        # ARQUIVO 04: dfm.tb_custos_ugr_na_liq
        # =====================================================================
        elif table_name == "tb_custos_ugr_na_liq":
            ano_emissao = get_cell(row, "ano_emissao", "ano_lancamento", "ano", default=default_ano_emissao or "")
            ug_resp, ug_resp_nome = extract_ug_pair(
                row, ("ug_responsavel", "ugr", "ug_resp"), ("ug_responsavel_nome", "nome_ug_responsavel")
            )
            ug_emit, ug_emit_nome = extract_ug_pair(
                row, ("ug_emitente", "ug_emit"), ("ug_emitente_nome", "nome_ug_emitente")
            )
            ug_ben, ug_ben_nome = extract_ug_pair(
                row, ("ug_beneficiada_acc", "ug_beneficiada"), ("ug_beneficiada_nome", "nome_ug_beneficiada")
            )

            if negative_ug(ug_resp) and valid_ug_pair(ug_emit, ug_emit_nome):
                old_resp = f"{ug_resp} ({ug_resp_nome})"
                ug_resp, ug_resp_nome = ug_emit, ug_emit_nome
                sentinel_replacements_count += 1
                if len(sample_transformations) < 15:
                    sample_transformations.append({
                        "linha": r_idx,
                        "regra": "tb_custos_ugr_na_liq: UG Responsável <- UG Emitente",
                        "antes": old_resp,
                        "depois": f"{ug_resp} ({ug_resp_nome})"
                    })

            if is_sentinel_ug(ug_resp, ug_resp_nome) or is_sentinel_ug(ug_emit, ug_emit_nome) or is_sentinel_ug(ug_ben, ug_ben_nome):
                remaining_ug_sentinels += 1

            ne = get_cell(row, "ne", "nota_empenho", "nota_de_empenho")
            raw_val = get_cell(row, "detacusto_dh_rs", "valor_dh", "valor")
            d_val, s_val = checked_money(raw_val, numeric_cols[0], r_idx)
            raw_financial_sums["detacusto_dh_rs"] += d_val or Decimal("0")
            treated_financial_sums["detacusto_dh_rs"] += Decimal(s_val or "0")

            treated_rows.append([
                ano_emissao,
                ug_emit, ug_emit_nome,
                ug_resp, ug_resp_nome,
                s_val,
                ug_ben, ug_ben_nome,
                ne
            ])

        # =====================================================================
        # ARQUIVO 05: dfm.tb_custos_atividade_mes
        # =====================================================================
        elif table_name == "tb_custos_atividade_mes":
            ano_emissao = get_cell(row, "ano_emissao", "ano_lancamento")
            raw_mmm_aaaa = get_cell(row, "mes_referencia", "referencia", "mmm_aaaa", "competencia", "mes_lancamento")
            raw_ano_ref = get_cell(row, "ano_referencia_acc", "ano_referencia")
            raw_mes_ref = get_cell(row, "mes_referencia_acc")
            if raw_mmm_aaaa:
                ref_info = parse_mes_referencia(raw_mmm_aaaa)
            elif raw_ano_ref and raw_mes_ref and "/" not in raw_mes_ref:
                ref_info = parse_mes_referencia("", raw_ano_ref, raw_mes_ref)
            else:
                ref_info = parse_mes_referencia(raw_mes_ref)
            if not ref_info:
                validation_errors.append(f"Linha {r_idx}: referência mensal inválida; confira MÊS/ANO.")
                ref_info = dict.fromkeys(("ano_referencia_acc", "mes_referencia_acc", "mes_referencia_numero",
                                         "mes_referencia_ordem", "mes_referencia_data"), "")

            ug_resp, ug_resp_nome = extract_ug_pair(
                row, ("ug_responsavel", "ugr", "ug_resp"), ("ug_responsavel_nome", "nome_ug_responsavel")
            )
            ug_ben, ug_ben_nome = extract_ug_pair(
                row, ("ug_beneficiada_acc", "ug_beneficiada"), ("ug_beneficiada_nome", "nome_ug_beneficiada")
            )
            ug_emit, ug_emit_nome = extract_ug_pair(
                row, ("ug_emitente", "ug_emit"), ("ug_emitente_nome", "nome_ug_emitente")
            )

            if ug_resp and is_sentinel_ug(ug_resp):
                if valid_ug_pair(ug_ben, ug_ben_nome):
                    old_resp = f"{ug_resp} ({ug_resp_nome})"
                    ug_resp, ug_resp_nome = ug_ben, ug_ben_nome
                    sentinel_replacements_count += 1
                    if len(sample_transformations) < 15:
                        sample_transformations.append({
                            "linha": r_idx,
                            "regra": "tb_custos_atividade_mes: UG Responsável <- UG Beneficiada",
                            "antes": old_resp,
                            "depois": f"{ug_resp} ({ug_resp_nome})"
                        })

            if is_sentinel_ug(ug_resp, ug_resp_nome):
                remaining_ug_sentinels += 1

            acao_gov, acao_gov_nome = named_pair(row, ("acao_governo", "acao"), ("acao_governo_nome", "nome_acao_governo"))
            macro = get_cell(row, "macroatividades_mb", "macroatividade")
            ativ = get_cell(row, "atividades_geral", "atividade_geral", "atividade")
            cc = get_cell(row, "centro_custos", "centro_custo", "centro_custos_codigo")
            ndd, ndd_nome = named_pair(row, ("natureza_despesa_detalhada", "ndd"), ("natureza_despesa_detalhada_nome", "nome_ndd"))

            raw_val = get_cell(row, "detacusto_dh_rs", "valor_dh", "valor")
            d_val, s_val = checked_money(raw_val, numeric_cols[0], r_idx)
            raw_financial_sums["detacusto_dh_rs"] += d_val or Decimal("0")
            treated_financial_sums["detacusto_dh_rs"] += Decimal(s_val or "0")

            treated_rows.append([
                ano_emissao,
                ref_info["ano_referencia_acc"],
                ref_info["mes_referencia_acc"],
                ref_info["mes_referencia_numero"],
                ref_info["mes_referencia_ordem"],
                ref_info["mes_referencia_data"],
                ug_resp, ug_resp_nome,
                ug_ben, ug_ben_nome,
                ug_emit, ug_emit_nome,
                acao_gov, acao_gov_nome,
                macro, ativ, cc, ndd, ndd_nome, s_val
            ])

    if remaining_ug_sentinels:
        structural_analysis["reasons"].append(
            f"{remaining_ug_sentinels} linha(s) com UG ausente ou sentinela restante; confira a origem."
        )
    missing_year = sum(not re.fullmatch(r"[0-9]{4}", r[0]) for r in treated_rows)
    if missing_year:
        validation_errors.insert(0, f"{missing_year} registro(s) com exercício ausente ou inválido.")
    if table_name in {"tb_provisoes", "tb_saldo_material_mb"}:
        key_index = out_columns.index("ug_beneficiada_acc")
        missing_ug = sum(not r[key_index] for r in treated_rows)
        if missing_ug:
            validation_errors.insert(0, f"{missing_ug} registro(s) sem código da UG Beneficiada.")
    if not treated_rows:
        validation_errors.append("Nenhum registro de detalhe encontrado.")
    export_columns, csv_content = write_pg_csv(table_name, treated_rows if not validation_errors else [])
    if validation_errors:
        csv_content = None

    reconciliation = []
    for nc in numeric_cols:
        origin = raw_financial_sums[nc]
        treated = treated_financial_sums[nc]
        diff = treated - origin
        scale = Decimal("0.01" if table_name == "tb_saldo_material_mb" else "0.0001")
        reconciliation.append({
            "coluna": nc,
            "soma_original": float(origin.quantize(scale, rounding=ROUND_HALF_UP)),
            "soma_tratada": float(treated.quantize(scale, rounding=ROUND_HALF_UP)),
            "diferenca": float(diff.quantize(scale, rounding=ROUND_HALF_UP)),
            "status": "PENDENTE" if validation_errors else ("ARREDONDAMENTO" if diff else "OK")
        })

    status_final = "SUCESSO" if len(validation_errors) == 0 else "ERRO"

    return {
        "table_name": table_name,
        "file_code": schema_info["file_code"],
        "short_name": schema_info["short_name"],
        "table_label": schema_info["label"],
        "rule_title": schema_info["rule_title"],
        "rule_summary": schema_info["rule_summary"],
        "structural_analysis": structural_analysis,
        "filename": filename,
        "status": status_final,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "metrics": {
            "total_linhas_lidas": total_data_rows_read,
            "linhas_totalizacao_removidas": totalization_rows_removed,
            "linhas_sem_dados_removidas": empty_provisoes_rows_removed,
            "total_linhas_tratadas": len(treated_rows),
            "pares_ug_desmembrados": ug_splits_count,
            "sentinelas_substituidas": sentinel_replacements_count,
            "sentinelas_restantes_ug": remaining_ug_sentinels,
        },
        "reconciliation": reconciliation,
        "sample_transformations": sample_transformations,
        "validation_errors": validation_errors[:25],
        "validation_error_count": len(validation_errors),
        "preview_headers": out_columns,
        "export_headers": export_columns,
        "preview_rows": treated_rows[:50],
        "treated_rows": treated_rows,
        "csv_content": csv_content,
    }
