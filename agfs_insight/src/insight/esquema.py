"""Esquema do Insight: tabelas, listas de opções, validações, colunas ocultas e perfis de acesso."""
from __future__ import annotations
import re

from agfsdev.acesso import Perfis
from agfsdev.banco import Banco, Repositorio

from .qualidade import TIPOS as TIPOS_QUALIDADE
from .previsao import MODELOS_NOMES

CATEGORIAS_RECEITA = ["Vendas", "Serviços"]
CATEGORIAS_DESPESA = ["Fornecedores", "Folha", "Aluguel", "Marketing", "Software", "Impostos", "Outros"]
AREAS = ["BI", "Planejamento", "Dados", "Financeiro", "Ciência de Dados"]

TABELAS: dict[str, dict] = {
    "clientes": dict(colunas={"nome": "TEXT", "documento": "TEXT", "documento_hash": "TEXT", "segmento": "TEXT", "cidade": "TEXT", "uf": "TEXT", "email": "TEXT", "consentimento": "TEXT", "anonimizado": "TEXT"}, obrigatorias=["nome"]),
    "lancamentos": dict(colunas={"data": "TEXT", "periodo": "TEXT", "tipo": "TEXT", "categoria": "TEXT", "centro_custo": "TEXT", "descricao": "TEXT", "valor": "REAL", "vencimento": "TEXT", "pagamento": "TEXT", "cliente_id": "INTEGER", "criado_por": "TEXT"},
                        obrigatorias=["data", "tipo", "categoria", "valor"]),
    "fechamentos": dict(colunas={"periodo": "TEXT", "fechado_por": "TEXT", "observacao": "TEXT"}, obrigatorias=["periodo"], unicas=["periodo"]),
    "orcamento": dict(colunas={"periodo": "TEXT", "tipo": "TEXT", "categoria": "TEXT", "valor": "REAL", "versao": "INTEGER", "status": "TEXT", "justificativa": "TEXT", "criado_por": "TEXT", "aprovado_por": "TEXT", "aprovado_em": "TEXT"},
                      obrigatorias=["periodo", "tipo", "categoria", "valor"]),
    "indicadores": dict(colunas={"codigo": "TEXT", "nome": "TEXT", "area": "TEXT", "definicao": "TEXT", "formula": "TEXT", "unidade": "TEXT", "sentido": "TEXT", "fonte": "TEXT", "responsavel": "TEXT", "frequencia": "TEXT",
                                 "status": "TEXT", "versao": "INTEGER", "criado_por": "TEXT", "aprovado_por": "TEXT", "aprovado_em": "TEXT"}, obrigatorias=["codigo", "nome", "area", "unidade", "sentido", "fonte"]),
    "medicoes": dict(colunas={"indicador": "TEXT", "periodo": "TEXT", "valor": "REAL", "fonte_dado": "TEXT", "criado_por": "TEXT"}, obrigatorias=["indicador", "periodo", "valor"]),
    "metas": dict(colunas={"indicador": "TEXT", "periodo": "TEXT", "valor": "REAL", "responsavel": "TEXT", "status": "TEXT", "criado_por": "TEXT", "aprovado_por": "TEXT", "aprovado_em": "TEXT"}, obrigatorias=["indicador", "periodo", "valor"]),
    "planos_acao": dict(colunas={"referencia": "TEXT", "acao": "TEXT", "responsavel": "TEXT", "prazo": "TEXT", "status": "TEXT", "criado_por": "TEXT"}, obrigatorias=["acao", "responsavel", "prazo"]),
    "dicionario": dict(colunas={"tabela": "TEXT", "coluna": "TEXT", "descricao": "TEXT", "classificacao": "TEXT", "base_legal": "TEXT", "responsavel_dado": "TEXT", "criado_por": "TEXT"}, obrigatorias=["tabela", "coluna", "descricao", "classificacao"]),
    "regras_qualidade": dict(colunas={"nome": "TEXT", "tabela": "TEXT", "coluna": "TEXT", "tipo": "TEXT", "parametro": "TEXT", "limite_minimo": "REAL", "peso": "REAL", "ativa": "TEXT", "criado_por": "TEXT"}, obrigatorias=["nome", "tabela", "coluna", "tipo"]),
    "execucoes_qualidade": dict(colunas={"executado_em": "TEXT", "regra_id": "INTEGER", "tabela": "TEXT", "coluna": "TEXT", "tipo": "TEXT", "pct": "REAL", "passou": "TEXT", "executado_por": "TEXT"}),
    "experimentos": dict(colunas={"nome": "TEXT", "objetivo": "TEXT", "serie": "TEXT", "modelo": "TEXT", "horizonte": "INTEGER", "janelas": "INTEGER", "mae": "REAL", "rmse": "REAL", "mape": "REAL", "baseline": "TEXT", "baseline_mape": "REAL",
                                  "status": "TEXT", "criado_por": "TEXT", "aprovado_por": "TEXT", "aprovado_em": "TEXT", "observacoes": "TEXT"}, obrigatorias=["nome", "serie", "modelo"]),
}

OPCOES = {
    "clientes": {"segmento": ["Varejo", "Atacado", "Serviços"], "consentimento": ["sim", "nao"], "anonimizado": ["sim"]},
    "lancamentos": {"tipo": ["receita", "despesa"], "categoria": CATEGORIAS_RECEITA + CATEGORIAS_DESPESA},
    "orcamento": {"tipo": ["receita", "despesa"], "categoria": CATEGORIAS_RECEITA + CATEGORIAS_DESPESA, "status": ["rascunho", "aprovado"]},
    "indicadores": {"area": AREAS, "sentido": ["maior", "menor"], "fonte": ["calculado", "medicao"], "status": ["rascunho", "ativo", "aposentado"], "frequencia": ["mensal"]},
    "metas": {"status": ["rascunho", "aprovada"]},
    "planos_acao": {"status": ["aberta", "em_andamento", "concluida", "cancelada"]},
    "dicionario": {"classificacao": ["publico", "interno", "pessoal", "sensivel"]},
    "regras_qualidade": {"tipo": list(TIPOS_QUALIDADE), "ativa": ["sim", "nao"]},
    "experimentos": {"modelo": list(MODELOS_NOMES), "status": ["rascunho", "validado", "producao", "aposentado"]},
}

_DATA = re.compile(r"\d{4}-\d{2}-\d{2}")
_PERIODO = re.compile(r"\d{4}-(0[1-9]|1[0-2])")


def _data_ok(v) -> bool:
    from .financeiro import data
    return bool(_DATA.fullmatch(str(v))) and data(v) is not None


def _periodo_ok(v) -> bool:
    return bool(_PERIODO.fullmatch(str(v)))


VALIDAR = {
    "lancamentos": {"data": _data_ok, "vencimento": _data_ok, "pagamento": _data_ok, "valor": lambda v: float(v) > 0},
    "orcamento": {"periodo": _periodo_ok, "valor": lambda v: float(v) >= 0},
    "metas": {"periodo": _periodo_ok},
    "medicoes": {"periodo": _periodo_ok},
    "fechamentos": {"periodo": _periodo_ok},
    "planos_acao": {"prazo": _data_ok},
    "indicadores": {"codigo": lambda v: bool(re.fullmatch(r"[A-Z][A-Z0-9_]{1,29}", str(v)))},
}

OCULTAR = {"clientes": ["documento_hash"]}

# ---------- perfis ----------
LEITURA_GERAL = [f"{t}.ler" for t in TABELAS if t not in ("execucoes_qualidade",)] + ["execucoes_qualidade.ler"]
_PAINEIS = ["painel.executivo", "painel.bi", "painel.planejamento", "painel.dados", "painel.financeiro", "painel.cientista"]

PERFIS = {
    "admin": ["*"],
    "diretoria": LEITURA_GERAL + _PAINEIS + ["auditoria.ver", "metas.aprovar", "orcamento.aprovar", "indicadores.aprovar", "experimentos.aprovar", "fechamentos.apagar", "relatorios.exportar", "qualidade.ver"],
    "gerente_bi": ["indicadores.*", "medicoes.*", "metas.ler", "metas.aprovar", "experimentos.ler", "experimentos.aprovar", "dicionario.ler", "lancamentos.ler", "orcamento.ler", "clientes.ler",
                   "painel.executivo", "painel.bi", "painel.planejamento", "painel.financeiro", "painel.dados", "painel.cientista", "relatorios.exportar", "qualidade.ver"],
    "gestor_planejamento": ["metas.ler", "metas.criar", "metas.editar", "metas.aprovar", "orcamento.ler", "orcamento.criar", "orcamento.editar", "orcamento.aprovar", "planos_acao.*", "indicadores.ler", "medicoes.ler",
                            "lancamentos.ler", "painel.executivo", "painel.planejamento", "painel.financeiro", "relatorios.exportar"],
    "gestor_dados": ["dicionario.*", "regras_qualidade.*", "execucoes_qualidade.ler", "indicadores.ler", "indicadores.aprovar", "medicoes.ler", "clientes.ler", "clientes.criar", "clientes.editar", "clientes.apagar", "lgpd.anonimizar", "qualidade.executar", "qualidade.ver",
                     "painel.executivo", "painel.dados", "painel.bi", "relatorios.exportar"],
    "gestor_financeiro": ["lancamentos.*", "fechamentos.ler", "fechamentos.criar", "orcamento.ler", "orcamento.criar", "orcamento.editar", "orcamento.aprovar", "clientes.ler", "clientes.criar", "clientes.editar", "indicadores.ler", "metas.ler", "medicoes.ler",
                          "painel.executivo", "painel.financeiro", "painel.planejamento", "relatorios.exportar"],
    "cientista_dados": ["experimentos.ler", "experimentos.criar", "experimentos.editar", "lancamentos.ler", "medicoes.ler", "indicadores.ler", "dicionario.ler", "regras_qualidade.ler", "execucoes_qualidade.ler",
                        "previsao.ver", "previsao.registrar", "painel.executivo", "painel.cientista", "painel.dados", "relatorios.exportar"],
}

# quem aprova precisa poder gravar a mudança de situação (a regra dos quatro olhos continua valendo: ninguém aprova o que criou)
for _perfil, _perms in PERFIS.items():
    for _p in list(_perms):
        if _p.endswith(".aprovar") and _p.replace(".aprovar", ".editar") not in _perms and not _p.startswith("*"):
            _perms.append(_p.replace(".aprovar", ".editar"))

DESCRICAO_PERFIS = {
    "admin": "Administração técnica. Acesso total (use com parcimônia).",
    "diretoria": "Leitura de tudo, painéis e aprovações finais (metas, orçamento, indicadores, modelos).",
    "gerente_bi": "Dono do catálogo de indicadores e dos painéis. Aprova metas e modelos.",
    "gestor_planejamento": "Metas, orçamento e planos de ação. Aprova itens criados por outras pessoas.",
    "gestor_dados": "Dicionário de dados, regras de qualidade e LGPD (anonimização).",
    "gestor_financeiro": "Lançamentos, fechamento de período e orçamento.",
    "cientista_dados": "Experimentos e previsões. Só lê os dados; não aprova o próprio modelo.",
}


def criar_repositorios(banco: Banco) -> dict[str, Repositorio]:
    repos = {}
    for nome, cfg in TABELAS.items():
        r = Repositorio(banco, nome, cfg["colunas"], obrigatorias=cfg.get("obrigatorias", []), unicas=cfg.get("unicas", []))
        r.criar_tabela()
        repos[nome] = r
    return repos


def criar_perfis() -> Perfis:
    return Perfis(PERFIS)
