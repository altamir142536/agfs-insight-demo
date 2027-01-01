"""Painéis (dashboards) por área. Cada painel é montado com a AGFSDev (`Painel`) e lê o banco a cada abertura (com cache curto)."""
from __future__ import annotations
import time
from collections import defaultdict
from datetime import date
from typing import Callable

from agfsdev.dashboard import Painel
from agfsdev.graficos import formatador

from . import financeiro as fin
from . import kpis, planejamento as plan, previsao, qualidade, series
from .esquema import TABELAS


class _Carga:
    """Lê as tabelas grandes uma vez a cada poucos segundos, para um painel com vários itens não repetir a consulta."""

    def __init__(self, banco, ttl: float = 5.0):
        self.banco, self.ttl, self._t, self._d = banco, ttl, 0.0, None
        import threading
        self._trava = threading.Lock()

    def __call__(self) -> dict:
        with self._trava:
            if self._d is None or time.monotonic() - self._t > self.ttl:
                q = self.banco.consultar
                self._d = {"lanc": q("SELECT * FROM lancamentos"), "med": q("SELECT * FROM medicoes"), "cli": q("SELECT id, nome, segmento FROM clientes"), "ind": q("SELECT * FROM indicadores"),
                           "metas": q("SELECT * FROM metas"), "orc": q("SELECT * FROM orcamento"), "planos": q("SELECT * FROM planos_acao"), "dic": q("SELECT * FROM dicionario"),
                           "regras": q("SELECT * FROM regras_qualidade"), "exp": q("SELECT * FROM experimentos")}
                self._t = time.monotonic()
            return self._d


UNIDADES = {"R$": "moeda", "%": "percentual", "dias": "numero", "un": "inteiro", "pts": "numero"}


def _txt(valor, unidade: str) -> str:
    return "–" if valor is None else formatador(UNIDADES.get(unidade, "numero"))(valor)


def criar_paineis(banco, hoje_fn: Callable[[], date], inicio_series: str = "2024-01", aviso: str = "") -> dict[str, Painel]:
    carga = _Carga(banco)

    def hoje():
        return hoje_fn()

    def ref() -> str:
        return fin.somar_meses(hoje().strftime("%Y-%m"), -1)

    def kpi(cod: str, p: str):
        c = carga()
        return kpis.calcular(cod, p, c["lanc"], c["med"], hoje())

    def ultimos(n: int) -> list[str]:
        return fin.meses(fin.somar_meses(ref(), -(n - 1)), ref())

    def aprovadas_do_periodo(p: str) -> list[dict]:
        return [m for m in carga()["metas"] if m["periodo"] == p and m["status"] == "aprovada"]

    def situacao_metas(p: str) -> list[dict]:
        c = carga()
        inds = {i["codigo"]: i for i in c["ind"]}
        return plan.situacao_das_metas(c["metas"], inds, lambda cod, per: kpis.calcular(cod, per, c["lanc"], c["med"], hoje()))

    def tabela_metas(p: str) -> list[dict]:
        return [{"indicador": s["nome"], "meta": _txt(s["meta"], s["unidade"]), "realizado": _txt(s["realizado"], s["unidade"]),
                 "atingimento": "–" if s["atingimento"] is None else formatador("percentual")(s["atingimento"]), "situacao": s["situacao"], "responsavel": s["responsavel"]}
                for s in situacao_metas(p) if s["periodo"] == p]

    FMT_METAS = {"meta": "texto", "realizado": "texto", "atingimento": "texto"}
    desc = (aviso + " ").lstrip()
    paineis: dict[str, Painel] = {}

    # ---------------- Executivo ----------------
    p = Painel("Visão executiva", descricao=desc + "Resumo do último mês completo.", cache_s=20)
    for titulo, cod, fmt, melhor in (("Receita", "RECEITA", "moeda", "maior"), ("Resultado", "RESULTADO", "moeda", "maior"), ("Margem", "MARGEM", "percentual", "maior"),
                                      ("Inadimplência", "INADIMPLENCIA", "percentual", "menor"), ("NPS", "NPS", "numero", "maior"), ("Clientes ativos", "CLIENTES_ATIVOS", "inteiro", "maior")):
        p.indicador(titulo, (lambda c=cod: kpi(c, ref())), fmt, anterior=(lambda c=cod: kpi(c, fin.somar_meses(ref(), -1))), melhor=melhor)
    p.linha("Receita e despesa (12 meses)", lambda: [{"periodo": r["periodo"], "Receita": r["receita"], "Despesa": r["despesa"]} for r in fin.resultado_mensal(carga()["lanc"], ultimos(12))], "periodo", ["Receita", "Despesa"], "moeda")
    p.tabela("Metas do mês", lambda: tabela_metas(ref()), ["indicador", "meta", "realizado", "atingimento", "situacao", "responsavel"], formatos=FMT_METAS, limite=15)
    paineis["executivo"] = p

    # ---------------- BI ----------------
    p = Painel("BI: indicadores e clientes", descricao=desc + "Catálogo de indicadores, cobertura de metas e comportamento da receita.", cache_s=20)
    p.indicador("Indicadores ativos", lambda: sum(1 for i in carga()["ind"] if i["status"] == "ativo"), "inteiro")
    p.indicador("Rascunhos no catálogo", lambda: sum(1 for i in carga()["ind"] if i["status"] == "rascunho"), "inteiro", melhor="menor")
    p.indicador("Com meta aprovada no mês", lambda: len({m["indicador"] for m in aprovadas_do_periodo(ref())}) / max(1, sum(1 for i in carga()["ind"] if i["status"] == "ativo")), "percentual", nota="dos indicadores ativos")
    p.barras("Indicadores ativos por área", lambda: [{"area": a, "n": n} for a, n in sorted(_contar([i["area"] for i in carga()["ind"] if i["status"] == "ativo"]).items())], "area", "n", "inteiro")

    def top_clientes():
        c = carga()
        nomes = {x["id"]: x["nome"] for x in c["cli"]}
        ps = set(ultimos(12))
        tot: dict = defaultdict(float)
        for l in c["lanc"]:
            if l["tipo"] == "receita" and l["periodo"] in ps and l["cliente_id"]:
                tot[l["cliente_id"]] += float(l["valor"] or 0)
        return [{"cliente": nomes.get(k, "?").replace(" (simulado)", ""), "receita": v} for k, v in sorted(tot.items(), key=lambda kv: -kv[1])[:8]]
    p.barras("Maiores clientes (receita, 12 meses)", top_clientes, "cliente", "receita", "moeda", limite=8)

    def por_segmento():
        c = carga()
        seg = {x["id"]: x["segmento"] for x in c["cli"]}
        ps = set(ultimos(12))
        tot: dict = defaultdict(float)
        for l in c["lanc"]:
            if l["tipo"] == "receita" and l["periodo"] in ps:
                tot[seg.get(l["cliente_id"]) or "Sem segmento"] += float(l["valor"] or 0)
        return [{"segmento": k, "receita": v} for k, v in tot.items()]
    p.rosca("Receita por segmento (12 meses)", por_segmento, "segmento", "receita", "moeda")
    p.linha("Satisfação (NPS, 12 meses)", lambda: [{"periodo": q, "NPS": kpi("NPS", q)} for q in ultimos(12)], "periodo", "NPS")
    p.tabela("Catálogo de indicadores", lambda: [{"codigo": i["codigo"], "nome": i["nome"], "area": i["area"], "responsavel": i["responsavel"], "situacao": i["status"]} for i in carga()["ind"]], limite=20)
    paineis["bi"] = p

    # ---------------- Planejamento ----------------
    p = Painel("Planejamento: metas e orçamento", descricao=desc + "Metas contra realizado, desvios do orçamento e planos de ação.", cache_s=20)
    p.indicador("Metas no verde", lambda: (lambda s: sum(1 for x in s if x["semaforo"] == "verde") / len(s) if s else None)([x for x in situacao_metas(ref()) if x["periodo"] == ref()]), "percentual", nota="metas aprovadas do mês")
    p.indicador("Planos de ação atrasados", lambda: len(plan.planos_atrasados(carga()["planos"], hoje())), "inteiro", melhor="menor")
    p.indicador("Orçamentos aguardando aprovação", lambda: sum(1 for o in carga()["orc"] if o["status"] == "rascunho"), "inteiro", melhor="menor")
    p.tabela("Metas × realizado (último mês)", lambda: tabela_metas(ref()), ["indicador", "meta", "realizado", "atingimento", "situacao", "responsavel"], formatos=FMT_METAS, limite=15)

    def ovr() -> list[dict]:
        return fin.orcado_vs_realizado(carga()["orc"], carga()["lanc"], [ref()])
    p.tabela("Orçado × realizado (último mês)", lambda: [{"categoria": f"{'Receita' if r['tipo'] == 'receita' else 'Despesa'}: {r['categoria']}", "orcado": r["orcado"], "realizado": r["realizado"],
                                                          "desvio": "–" if r["desvio_pct"] is None else formatador("percentual")(r["desvio_pct"]), "situacao": "FORA da tolerância" if r["situacao"] == "fora" else "ok"} for r in ovr()],
             ["categoria", "orcado", "realizado", "desvio", "situacao"], formatos={"orcado": "moeda", "realizado": "moeda", "desvio": "texto"}, limite=15)
    p.barras("Desvio contra o orçamento (R$)", lambda: [{"item": f"{'Rec' if r['tipo'] == 'receita' else 'Desp'}: {r['categoria']}", "desvio": r["desvio"]} for r in sorted(ovr(), key=lambda r: -abs(r["desvio"]))[:8]], "item", "desvio", "moeda", limite=8)
    p.tabela("Planos de ação em atraso", lambda: [{"acao": x["acao"], "responsavel": x["responsavel"], "prazo": x["prazo"], "dias de atraso": x["dias_de_atraso"]} for x in plan.planos_atrasados(carga()["planos"], hoje())],
             ["acao", "responsavel", "prazo", "dias de atraso"], formatos={"dias de atraso": "inteiro"}, limite=10)
    paineis["planejamento"] = p

    # ---------------- Dados ----------------
    def qual() -> dict:
        c = carga()
        tabelas = {t: banco.consultar(f"SELECT * FROM {t}") for t in TABELAS if t != "execucoes_qualidade"}       # nomes vêm da lista fixa TABELAS
        return qualidade.executar(c["regras"], tabelas, hoje())

    def pessoais_sem_base() -> list[dict]:
        return [d for d in carga()["dic"] if d["classificacao"] in ("pessoal", "sensivel") and not (d["base_legal"] or "").strip()]

    p = Painel("Dados: qualidade e governança", descricao=desc + "Resultado das regras de qualidade e pendências de governança e LGPD.", cache_s=30)
    p.indicador("Qualidade geral", lambda: (qual()["pontuacao"] or 0), "percentual", nota="média ponderada das regras")
    p.indicador("Regras reprovadas", lambda: len(qual()["reprovadas"]), "inteiro", melhor="menor")
    p.indicador("Dados pessoais sem base legal", lambda: len(pessoais_sem_base()), "inteiro", melhor="menor")
    p.indicador("Clientes sem consentimento registrado", lambda: sum(1 for c in banco.consultar("SELECT consentimento FROM clientes") if not (c["consentimento"] or "").strip()), "inteiro", melhor="menor")
    p.barras("Qualidade por tabela", lambda: [{"tabela": t, "qualidade": v} for t, v in qual()["por_tabela"].items() if v is not None], "tabela", "qualidade", "percentual")
    p.tabela("Regras reprovadas", lambda: [{"regra": r["regra"], "tabela": r["tabela"], "conformidade": formatador("percentual")(r["pct"]), "minimo": formatador("percentual")(r["limite"]),
                                           "ids com problema": ", ".join(map(str, r["ids_com_problema"]))} for r in qual()["reprovadas"]],
             ["regra", "tabela", "conformidade", "minimo", "ids com problema"], formatos={"conformidade": "texto", "minimo": "texto"}, limite=15)
    p.tabela("Dado pessoal sem base legal (dicionário)", lambda: [{"tabela": d["tabela"], "coluna": d["coluna"], "classificacao": d["classificacao"], "responsavel": d["responsavel_dado"]} for d in pessoais_sem_base()], limite=10)
    p.tabela("Indicadores incompletos", lambda: [{"codigo": i["codigo"], "situacao": i["status"], "falta": ", ".join(c for c in ("definicao", "formula", "responsavel") if not (i[c] or "").strip())}
                                                 for i in carga()["ind"] if any(not (i[c] or "").strip() for c in ("definicao", "formula", "responsavel"))], limite=10)
    paineis["dados"] = p

    # ---------------- Financeiro ----------------
    def proj() -> dict:
        return fin.caixa_projetado(carga()["lanc"], hoje(), 0.0, 3)

    p = Painel("Financeiro: caixa, resultado e cobrança", descricao=desc + "Regime de competência para resultado e de caixa para fluxo. Saldo parte de zero (dados simulados).", cache_s=20)
    p.indicador("Saldo de caixa (acumulado)", lambda: proj()["saldo_atual"], "moeda")
    p.indicador("Receita do mês", lambda: kpi("RECEITA", ref()), "moeda", anterior=lambda: kpi("RECEITA", fin.somar_meses(ref(), -1)))
    p.indicador("Despesa do mês", lambda: kpi("DESPESA", ref()), "moeda", anterior=lambda: kpi("DESPESA", fin.somar_meses(ref(), -1)), melhor="menor")
    p.indicador("Inadimplência", lambda: kpi("INADIMPLENCIA", ref()), "percentual", anterior=lambda: kpi("INADIMPLENCIA", fin.somar_meses(ref(), -1)), melhor="menor")
    p.indicador("Prazo médio de recebimento", lambda: kpi("PMR", ref()), "numero", anterior=lambda: kpi("PMR", fin.somar_meses(ref(), -1)), melhor="menor", nota="dias")
    p.indicador("Vencidos em aberto", lambda: proj()["vencidos_em_aberto"], "moeda", melhor="menor")
    p.linha("Fluxo de caixa mensal (12 meses)", lambda: [{"periodo": r["periodo"], "Entradas": r["entradas"], "Saídas": r["saidas"]} for r in fin.fluxo_de_caixa(carga()["lanc"], ultimos(12))], "periodo", ["Entradas", "Saídas"], "moeda")
    p.barras("Contas a receber em aberto, por atraso", lambda: fin.aging(carga()["lanc"], hoje()), "faixa", "valor", "moeda")
    p.tabela("DRE do último mês", lambda: [{"linha": r["linha"], "valor": formatador("percentual" if "(%)" in r["linha"] else "moeda")(r["valor"]) if r["valor"] is not None else "-"} for r in fin.dre(carga()["lanc"], [ref()])], ["linha", "valor"])
    p.tabela("Caixa projetado (só títulos já lançados e não vencidos; despesas futuras ainda não lançadas não entram)", lambda: [{"periodo": m["periodo"], "entradas previstas": m["entradas_previstas"], "saidas previstas": m["saidas_previstas"], "saldo projetado": m["saldo_projetado"]} for m in proj()["meses"]],
             ["periodo", "entradas previstas", "saidas previstas", "saldo projetado"], formatos={"entradas previstas": "moeda", "saidas previstas": "moeda", "saldo projetado": "moeda"})
    paineis["financeiro"] = p

    # ---------------- Cientista de Dados ----------------
    def serie_receita():
        c = carga()
        return series.serie_do_indicador("RECEITA", c["lanc"], c["med"], hoje(), inicio_series)

    def ranking() -> list[dict]:
        return previsao.comparar(serie_receita()[1])

    def hist_prev() -> list[dict]:
        periodos, y = serie_receita()
        rk = ranking()
        pts = previsao.prever(y, 6, rk[0]["modelo"])
        corte = 18
        linhas = [{"periodo": per, "Histórico": v, "Previsão": (y[-1] if per == periodos[-1] else None)} for per, v in zip(periodos[-corte:], y[-corte:])]
        for per, pt in zip(fin.meses(fin.somar_meses(periodos[-1], 1), fin.somar_meses(periodos[-1], 6)), pts):
            linhas.append({"periodo": per, "Histórico": None, "Previsão": pt["previsto"]})
        return linhas

    p = Painel("Ciência de dados: previsão e experimentos", descricao=desc + "Previsão da receita com teste em dados passados (backtest). A faixa e a previsão são estimativas, não promessas.", cache_s=30)
    p.indicador("Erro do melhor modelo (MAPE)", lambda: ranking()[0]["mape"], "percentual", melhor="menor", nota="teste em 6 meses")
    p.indicador("Ganho sobre o baseline", lambda: ranking()[0]["ganho_sobre_baseline"] or 0, "percentual", nota="queda do erro vs. repetir o passado")
    p.indicador("Experimentos em produção", lambda: sum(1 for e in carga()["exp"] if e["status"] == "producao"), "inteiro")
    p.linha("Receita: histórico e previsão (6 meses)", hist_prev, "periodo", ["Histórico", "Previsão"], "moeda")
    p.tabela("Ranking de modelos (teste em 6 meses)", lambda: [{"modelo": r["modelo"], "erro MAPE": r["mape"], "erro MAE (R$)": r["mae"], "ganho sobre baseline": r["ganho_sobre_baseline"] if r["ganho_sobre_baseline"] is not None else "–"} for r in ranking()],
             ["modelo", "erro MAPE", "erro MAE (R$)", "ganho sobre baseline"], formatos={"erro MAPE": "percentual", "erro MAE (R$)": "moeda", "ganho sobre baseline": "percentual"})
    p.tabela("Experimentos registrados", lambda: [{"nome": e["nome"], "serie": e["serie"], "modelo": e["modelo"], "erro MAPE": e["mape"], "baseline": e["baseline_mape"], "situacao": e["status"], "autor": e["criado_por"]} for e in carga()["exp"]],
             ["nome", "serie", "modelo", "erro MAPE", "baseline", "situacao", "autor"], formatos={"erro MAPE": "percentual", "baseline": "percentual"}, limite=15)
    p.linha("Erro da previsão de receita (medição mensal)", lambda: [{"periodo": q, "Erro": kpi("ERRO_PREVISAO", q)} for q in ultimos(12)], "periodo", "Erro", "percentual")
    paineis["cientista"] = p
    return paineis


def _contar(itens: list) -> dict:
    d: dict = defaultdict(int)
    for i in itens:
        d[i] += 1
    return dict(d)
