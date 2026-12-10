"""Identificação offline, adaptada do Treino_DFM.ipynb de Samuel.
Apenas perfis de cabeçalhos; nenhum dado das planilhas entra no pacote.
"""
from collections import Counter
import math
import re
import unicodedata

def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = " ".join(re.findall(r"[a-z0-9]+", texto))
    texto = re.sub(r"\bunidade gestora\b|\bunidade(?= executora| emitente| responsavel| beneficiada)", "ug", texto)
    return re.sub(r"\bano de emissao\b", "ano emissao", texto)

def perfil(colunas):
    return sorted({normalizar(c) for c in colunas} - {"", "id", "criado em"})

def treinar(exemplos):
    perfis = {rotulo: [perfil(colunas) for colunas in variantes] for rotulo, variantes in exemplos.items()}
    frequencias = Counter()
    for variantes in perfis.values():
        frequencias.update(set().union(*map(set, variantes)))
    pesos = {campo: round(1 + math.log((1 + len(perfis)) / (1 + f)), 8)
             for campo, f in sorted(frequencias.items())}
    return {"versao": 1, "exemplos": exemplos, "perfis": perfis, "pesos": pesos}

def avaliar(colunas, modelo):
    campos = set(perfil(colunas))
    pesos = modelo["pesos"]

    def similaridade(referencia):
        referencia = set(referencia)
        if not referencia or not campos:
            return 0.0
        intersecao = referencia & campos
        peso = sum(pesos[c] for c in intersecao)
        total = sum(pesos.get(c, 1.0) for c in referencia | campos)
        return peso / total

    candidatos = sorted(
        ((max(map(similaridade, variantes)), rotulo) for rotulo, variantes in modelo["perfis"].items()),
        reverse=True,
    )
    nota, rotulo = candidatos[0]
    margem = nota - (candidatos[1][0] if len(candidatos) > 1 else 0)
    reconhecido = nota >= 0.67 and margem >= 0.15
    # Os dois relatórios SIORG compartilham colunas. O 06B exige o valor de custo.
    if rotulo == "tb_siorg_custos_dh" and "detacusto dh rs" not in campos:
        reconhecido = False
    saida = {"formato_sugerido": rotulo if reconhecido else None,
             "similaridade": round(nota, 3), "margem": round(margem, 3)}
    if reconhecido:
        destino = modelo["exemplos"][rotulo][0]
        por_campo = {normalizar(c): c for c in destino if normalizar(c) in perfil(destino)}
        contagem = Counter(map(normalizar, colunas))
        saida["mapeamento_sugerido"] = {
            origem: por_campo[campo] for origem in colunas if (campo := normalizar(origem)) in por_campo
            and contagem[campo] == 1
        }
        saida["colunas_sem_mapeamento"] = [
            c for c in colunas if normalizar(c) not in {"id", "criado em"} and c not in saida["mapeamento_sugerido"]
        ]
    return saida

EXEMPLOS_COLAB = {'tb_provisoes': [['id',
                   'ano_emissao',
                   'ug_beneficiada_acc',
                   'ug_beneficiada_nome',
                   'ug_emitente',
                   'ug_emitente_nome',
                   'ug_executora',
                   'ug_executora_nome',
                   'ug_responsavel',
                   'ug_responsavel_nome',
                   'acao_governo',
                   'acao_governo_nome',
                   'provisao_rcb',
                   'destaque_rcb',
                   'rpnp_insc',
                   'provisao_liquidada',
                   'destaque_liquidado',
                   'rpnp_liq',
                   'provisao_a_liquidar',
                   'destaque_a_liquidar',
                   'rpnp_a_liq',
                   'criado_em',
                   'pi',
                   'pi_nome']],
 'tb_saldo_material_mb': [['id',
                           'ano',
                           'ug_executora',
                           'ug_executora_nome',
                           'ug_beneficiada_acc',
                           'ug_beneficiada_nome',
                           'saldo_material_estoque',
                           'saldo_material_permanente',
                           'criado_em']],
 'tb_custos_atividade': [['id',
                          'ano_emissao',
                          'ug_emitente',
                          'ug_emitente_nome',
                          'ug_responsavel',
                          'ug_responsavel_nome',
                          'macroatividade',
                          'macroatividades_mb',
                          'centro_custos',
                          'atividade_geral',
                          'valor_dh',
                          'criado_em',
                          'ug_beneficiada_acc',
                          'ug_beneficiada_nome',
                          'acao_governo',
                          'acao_governo_nome',
                          'natureza_despesa_detalhada',
                          'natureza_despesa_detalhada_nome']],
 'tb_custos_ugr_na_liq': [['id',
                           'ano_emissao',
                           'ug_emitente',
                           'ug_emitente_nome',
                           'ug_responsavel',
                           'ug_responsavel_nome',
                           'detacusto_dh_rs',
                           'criado_em',
                           'ug_beneficiada_acc',
                           'ug_beneficiada_nome',
                           'ne']],
 'tb_custos_atividade_mes': [['id',
                              'ano_emissao',
                              'ano_referencia_acc',
                              'mes_referencia_acc',
                              'mes_referencia_numero',
                              'mes_referencia_ordem',
                              'mes_referencia_data',
                              'ug_responsavel',
                              'ug_responsavel_nome',
                              'ug_beneficiada_acc',
                              'ug_beneficiada_nome',
                              'ug_emitente',
                              'ug_emitente_nome',
                              'acao_governo',
                              'acao_governo_nome',
                              'macroatividades_mb',
                              'atividades_geral',
                              'centro_custos',
                              'natureza_despesa_detalhada',
                              'natureza_despesa_detalhada_nome',
                              'detacusto_dh_rs']],
 'tb_siorg_custos_dh': [['ug_emitente',
                         'ug_emitente_nome',
                         'documento_habil',
                         'centro_custos_codigo',
                         'centro_custos_nome',
                         'siorg_emitente',
                         'siorg_acc',
                         'detacusto_dh_rs',
                         'linha_origem',
                         'qtde_dh_distintos']]}

MODELO_ORIGINAL = treinar(EXEMPLOS_COLAB)

# Model variant for source reports; standardized header names only.
VARIANTES_PORTAL = {'tb_provisoes': [['ano_lancamento',
                   'ug_executora',
                   'ug_responsavel',
                   'provisao_rcb',
                   'destaque_rcb',
                   'rpnp_insc',
                   'provisao_liquidada',
                   'destaque_liquidado',
                   'rpnp_liq',
                   'provisao_a_liquidar',
                   'destaque_a_liquidar',
                   'rpnp_a_liq'],
                  ['ano_emissao',
                   'ug_executora',
                   'ug_beneficiada_acc',
                   'acao_governo',
                   'provisao_rcb',
                   'destaque_rcb',
                   'rpnp_insc',
                   'provisao_liquidada',
                   'destaque_liquidado',
                   'rpnp_liq',
                   'provisao_a_liquidar',
                   'destaque_a_liquidar',
                   'rpnp_a_liq',
                   'ug_responsavel',
                   'pi',
                   'pi_nome']],
 'tb_saldo_material_mb': [['ano_lancamento',
                           'ug_executora',
                           'material_em_estoque',
                           'material_permanente'],
                          ['ano_lancamento',
                           'ug_executora',
                           'material_em_estoque',
                           'material_permanente']],
 'tb_custos_atividade': [['ano_emissao',
                          'ug_beneficiada_acc',
                          'ug_emitente',
                          'ug_responsavel',
                          'acao_governo',
                          'macroatividades_mb',
                          'centro_custos',
                          'natureza_despesa_detalhada'],
                         ['ano_emissao',
                          'ug_emitente',
                          'ug_responsavel',
                          'ug_beneficiada_acc',
                          'acao_governo',
                          'acao_governo_nome',
                          'macroatividades_mb',
                          'atividade_geral',
                          'centro_custos',
                          'natureza_despesa_detalhada',
                          'natureza_despesa_detalhada_nome',
                          'valor_dh']],
 'tb_custos_ugr_na_liq': [['ano_emissao',
                           'ug_responsavel',
                           'ug_emitente',
                           'ug_beneficiada_acc',
                           'ne',
                           'detacusto_dh_rs'],
                          ['ano_emissao',
                           'ug_responsavel',
                           'ug_emitente',
                           'ug_beneficiada_acc',
                           'ne',
                           'detacusto_dh_rs']],
 'tb_custos_atividade_mes': [['ano_emissao',
                              'mes_referencia_acc',
                              'ug_emitente',
                              'ug_responsavel',
                              'ug_beneficiada_acc',
                              'acao_governo',
                              'macroatividades_mb',
                              'atividades_geral',
                              'centro_custos',
                              'natureza_despesa_detalhada',
                              'detacusto_dh_rs'],
                             ['ano_emissao',
                              'mes_referencia',
                              'ug_responsavel',
                              'ug_beneficiada_acc',
                              'ug_emitente',
                              'acao_governo',
                              'acao_governo_nome',
                              'macroatividades_mb',
                              'atividades_geral',
                              'centro_custos',
                              'natureza_despesa_detalhada',
                              'natureza_despesa_detalhada_nome',
                              'detacusto_dh_rs']]}
MODELO_PORTAL = treinar({
    rotulo: exemplos + VARIANTES_PORTAL.get(rotulo, [])
    for rotulo, exemplos in EXEMPLOS_COLAB.items()
})
