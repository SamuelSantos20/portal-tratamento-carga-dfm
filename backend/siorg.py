"""Recognize and preserve SIORG reports; never infer their load mapping."""
import csv
import re
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import BadZipFile

from openpyxl import load_workbook

from backend.engine_secao10 import normalize_col_name, SpreadsheetRecognitionError

COMMON = (
    'ug_emitente', 'ug_emitente_nome', 'documento_habil',
    'centro_custos_codigo', 'centro_custos_nome', 'siorg_emitente',
    'siorg_acc', 'qtde_dh_distintos',
)
LAYOUTS = {
    'tb_siorg_custos_dh': ('linha_origem', *COMMON, 'detacusto_dh_rs'),
    'tb_siorg_corrigir': (*COMMON, 'total'),
}
LABELS = {
    'siorg_original': 'SIORG • relatório original',
    'tb_siorg_custos_dh': 'SIORG • custos por documento',
    'tb_siorg_corrigir': 'SIORG • registros a corrigir',
}


def values(row):
    result = [str(value) if value is not None else '' for value in row]
    while result and not result[-1].strip():
        result.pop()
    return result


def signature(first, second):
    a = [normalize_col_name(v) for v in first]
    b = [normalize_col_name(v) for v in second]
    for table, layout in LAYOUTS.items():
        if len(a) == len(layout) and set(a) == set(layout):
            return table, 1, 'Cabeçalhos correspondem às colunas informadas para dfm.' + table + '.'
    if (len(a) == 7 and len(b) == 7
            and a[:4] == ['dh_ug_emitente_codigo', 'dh_ug_emitente_nome', 'documento_habil', 'centro_custos']
            and 'orgao_emit' in a[4] and 'siorg' in a[4]
            and 'acc' in b[4] and 'siorg' in b[4]
            and b[5:] == ['qtde_dh_distintos', 'detacusto_dh_r']):
        return 'siorg_original', 2, 'Sete colunas e dois níveis de cabeçalho do relatório SIORG.'
    return None


def inspect_siorg(contents, filename):
    extension = Path(filename).suffix.lower()
    if extension not in {'.xlsx', '.csv'}:
        return None
    opened = None
    try:
        if extension == '.xlsx':
            opened = load_workbook(BytesIO(contents), read_only=True, data_only=True, keep_links=False)
            sheet = opened.active
            iterator = iter(sheet.values)
        else:
            try:
                content = contents.decode('utf-8-sig')
            except UnicodeDecodeError:
                content = contents.decode('cp1252')
            delimiter = max((';', ',', '\t'), key=lambda sep: content.split('\n', 1)[0].count(sep))
            iterator = csv.reader(StringIO(content), delimiter=delimiter)
        first = values(next(iterator, ()))
        second = values(next(iterator, ()))
        match = signature(first, second)
        if not match:
            return None
        layout, depth, reason = match
        if opened and len(opened.sheetnames) != 1:
            raise SpreadsheetRecognitionError('Para arquivar o SIORG, use um arquivo com uma única aba.')
        raw = depth == 2
        width = len(first)
        header_rows = [first, second] if raw else [first]
        sample = []
        count = 0

        def inspect(row):
            nonlocal count
            if not any(cell.strip() for cell in row):
                return
            if len(row) > width:
                raise SpreadsheetRecognitionError('Há uma linha SIORG com mais colunas que o cabeçalho; confira o arquivo.')
            count += 1
            if len(sample) < 15:
                sample.append(row + [''] * (width-len(row)))

        if not raw:
            inspect(second)
        for row in iterator:
            clean = values(row)
            inspect(clean)
        if not count:
            raise SpreadsheetRecognitionError('O arquivo SIORG contém cabeçalho, mas nenhuma linha de conteúdo.')
        return {
            'table_name': layout, 'table_label': LABELS[layout], 'file_code': '06',
            'rule_title': 'Relatório original preservado' if raw else 'Arquivo estruturado em modo de arquivo',
            'status': 'SUCESSO', 'archive_only': True,
            'raw_layout': raw, 'filename': filename, 'applied_to_db': False,
            'structural_analysis': {'detection_method': 'estrutura_validada', 'reasons': [reason]},
            'preview_header_rows': header_rows, 'preview_rows': sample,
            'metrics': {'total_linhas_lidas': count},
             'treatment': {"error": (
                "CSV para carga bloqueado: o relatório bruto não tem nome de centro de custos "
                "nem o leiaute separado de registros a corrigir. Baixe o original; use a origem oficial "
                "com os campos exigidos pela tabela de destino."
            )} if raw else None,
        }
    except SpreadsheetRecognitionError:
        raise
    except (ValueError, OSError, UnicodeError, csv.Error, BadZipFile, KeyError):
        # Let the normal importer report invalid non-SIORG workbooks.
        return None
    finally:
        if opened:
            opened.close()
