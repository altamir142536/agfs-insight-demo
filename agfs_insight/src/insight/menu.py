"""Menu do Insight, por área. Cada item só aparece para quem tem a permissão (o servidor confere de novo em cada rota)."""
from __future__ import annotations
from agfsdev.menus import Menu, grupo, item, separador


def criar_menu(demo: bool = False) -> Menu:
    t = lambda nome: f"/app/{nome}"          # noqa: E731
    p = lambda nome: f"/app/painel/{nome}"   # noqa: E731
    itens = [
        grupo("Painéis",
              item("Visão executiva", url=p("executivo"), permissao="painel.executivo", id="p_exec"),
              item("BI", url=p("bi"), permissao="painel.bi", id="p_bi"),
              item("Planejamento", url=p("planejamento"), permissao="painel.planejamento", id="p_plan"),
              item("Dados", url=p("dados"), permissao="painel.dados", id="p_dados"),
              item("Financeiro", url=p("financeiro"), permissao="painel.financeiro", id="p_fin"),
              item("Ciência de dados", url=p("cientista"), permissao="painel.cientista", id="p_cd")),
        grupo("BI", item("Indicadores", url=t("indicadores"), permissao="indicadores.ler"), item("Medições", url=t("medicoes"), permissao="medicoes.ler")),
        grupo("Planejamento", item("Metas", url=t("metas"), permissao="metas.ler"), item("Orçamento", url=t("orcamento"), permissao="orcamento.ler"),
              item("Planos de ação", url=t("planos_acao"), permissao="planos_acao.ler")),
        grupo("Financeiro", item("Lançamentos", url=t("lancamentos"), permissao="lancamentos.ler"), item("Fechamentos", url=t("fechamentos"), permissao="fechamentos.ler"),
              item("Clientes", url=t("clientes"), permissao="clientes.ler")),
        grupo("Dados", item("Dicionário", url=t("dicionario"), permissao="dicionario.ler"), item("Regras de qualidade", url=t("regras_qualidade"), permissao="regras_qualidade.ler"),
              item("Execuções de qualidade", url=t("execucoes_qualidade"), permissao="execucoes_qualidade.ler")),
        grupo("Ciência de dados", item("Experimentos", url=t("experimentos"), permissao="experimentos.ler")),
        separador(),
        item("API (documentação)", url="/docs", id="docs", visivel=lambda: demo),
    ]
    return Menu("AGFS Insight", itens)
