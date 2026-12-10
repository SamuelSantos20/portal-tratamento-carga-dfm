"""Regressões do Tratador sem banco, dados reais ou serviços externos."""
import csv
import io
import unittest

from backend.engine_secao10 import process_table_secao10
from backend.siorg import inspect_siorg


class Tratamentos(unittest.TestCase):

    def verificar(self, head, rows):
        output = io.StringIO(newline="")
        writer = csv.writer(output, delimiter=";")
        writer.writerows([head, *rows])
        return process_table_secao10(output.getvalue().encode(), "entrada.csv")

    def test_material_null_arredondamento_e_ordem(self):
        r = self.verificar(
            ["Ano Lançamento", "UG Executora", "ug_executora_nome", "MATERIAL EM ESTOQUE", "MATERIAL PERMANENTE"],
            [[2025, " 012345 ", ' Material "X" ', "", "1234,565"]])
        self.assertEqual(r["status"], "SUCESSO")
        self.assertEqual(r["export_headers"], ["ano","ug_beneficiada_acc","ug_beneficiada_nome","saldo_material_estoque","saldo_material_permanente"])
        self.assertEqual(next(csv.reader(io.StringIO(r["csv_content"].split("\r\n",1)[1]), delimiter=";")),
                         ["2025","012345",'Material "X"',"","1234.57"])

    def test_invalido_nao_vira_zero(self):
        r = self.verificar(
            ["ano", "ug_executora", "ug_executora_nome", "saldo_material_estoque", "saldo_material_permanente"],
            [[2026, "012345", "UG", "texto", "NaN"]])
        self.assertEqual(r["status"],"ERRO")
        self.assertIsNone(r["csv_content"])
        self.assertEqual(r["validation_error_count"],2)

    def test_ref_mensal_independe_do_exercicio_e_usa_beneficiada(self):
        h=["ano_emissao","Mês Referência ACC","ug_responsavel","ug_responsavel_nome",
           "ug_beneficiada_acc","ug_beneficiada_nome","ug_emitente","ug_emitente_nome",
           "atividades_geral","centro_custos","detacusto_dh_rs"]
        x=["2026","JAN/2027","'-8,0","SEM INFORMACAO","012345","UG BENEFICIADA","654321","UG EMITENTE","Atividade","590101","1"]
        r=self.verificar(h,[x])
        d=dict(zip(r["preview_headers"],r["preview_rows"][0]))
        self.assertEqual(r["status"],"SUCESSO")
        self.assertEqual([d[k] for k in ["ano_emissao","ano_referencia_acc","mes_referencia_ordem","mes_referencia_data","ug_responsavel","ug_responsavel_nome"]],
                         ["2026","2027","202701","2027-01-01","012345","UG BENEFICIADA"])
        for line, missing in [([*x[:5],"",*x[6:]], False),(["", *x[1:]],True),([x[0],"XXX/2027",*x[2:]],True)]:
            bad=self.verificar(h,[line])
            self.assertEqual(bad["csv_content"] is None,missing)
            if not missing:
                self.assertEqual(bad["preview_rows"][0][6],"-8,0")
                self.assertEqual(bad["metrics"]["sentinelas_restantes_ug"],1)

    def test_pares_de_acao_e_natureza_do_tesouro(self):
        h=["DH - Ano Emissão","UG Beneficiada ACC","","DH - UG Emitente","","UG Responsável","",
           "Ação Governo","","MACROATIVIDADES MB","Atividades Geral 2026","Centro Custos","Natureza Despesa Detalhada","","DetaCusto DH - R$"]
        x=[2026,"012345","Beneficiada","654321","Emitente","'-8","Inválida",
           "0Z00","Nome da ação","Macro","Atividade","590101","33903007","Nome da natureza","25,1200"]
        r=self.verificar(h,[x])
        d=next(csv.DictReader(io.StringIO(r["csv_content"]),delimiter=";"))
        self.assertEqual((d["ug_responsavel"],d["ug_responsavel_nome"],d["acao_governo_nome"],d["natureza_despesa_nome"]),
                         ("654321","Emitente","Nome da ação","Nome da natureza"))

    def test_siorg_bruto_arquivado_sem_csv_para_carga(self):
        csv_text=("DH UG Emitente Código;DH UG Emitente Nome;Documento Hábil;Centro Custos;Órgão Emit SIORG;000185;000185\n"
                  ";;;;ACC SIORG;Qtde. DH Distintos;DetaCusto DH R$\n012345;UG;123;456;000185;1;1\n")
        r=inspect_siorg(csv_text.encode(),"relatorio.csv")
        self.assertTrue(r["archive_only"])
        self.assertIn("error", r["treatment"])
        self.assertNotIn("csv_content", r["treatment"])


if __name__=="__main__":
    unittest.main()
