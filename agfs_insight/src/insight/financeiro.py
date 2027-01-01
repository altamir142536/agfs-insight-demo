"""Finanças: resultado, fluxo de caixa, DRE, orçado x realizado, aging, inadimplência e caixa projetado.

Funções puras. Recebem listas de dicionários (linhas da tabela `lancamentos`) e devolvem listas ou números.
Datas são texto ISO ("2026-11-30"). Períodos são "AAAA-MM". Valores monetários são float em reais.
"""
from __future__ import annotations
from datetime import date, datetime

GRUPOS_DRE = {"Impostos": "deducoes", "Fornecedores": "custos", "Folha": "operacional", "Aluguel": "operacional",
              "Marketing": "operacional", "Software": "operacional", "Outros": "operacional"}
FAIXAS_AGING = [("A vencer", None, 0), ("1 a 30 dias", 1, 30), ("31 a 60 dias", 31, 60), ("61 a 90 dias", 61, 90), ("Mais de 90 dias", 91, None)]


def data(texto) -> date | None:
    """'2026-11-30' (ou com hora) vira date. Vazio ou inválido vira None."""
    if not texto:
        return None
    try:
        return datetime.strptime(str(texto)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def periodo_de(texto) -> str:
    return str(texto)[:7]


def meses(inicio: str, fim: str) -> list[str]:
    """meses('2026-10', '2027-01') -> ['2026-10', '2026-11', '2026-12', '2027-01']"""
    a, m = int(inicio[:4]), int(inicio[5:7])
    fa, fm = int(fim[:4]), int(fim[5:7])
    saida = []
    while (a, m) <= (fa, fm):
        saida.append(f"{a:04d}-{m:02d}")
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return saida


def somar_meses(periodo: str, n: int) -> str:
    idx = int(periodo[:4]) * 12 + int(periodo[5:7]) - 1 + n
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


def _v(l: dict) -> float:
    try:
        return float(l.get("valor") or 0)
    except (TypeError, ValueError):
        return 0.0


def resultado_mensal(lancs: list[dict], periodos: list[str]) -> list[dict]:
    """Por mês de competência: receita, despesa, resultado e margem (resultado / receita; None sem receita)."""
    saida = []
    for p in periodos:
        rec = sum(_v(l) for l in lancs if l.get("periodo") == p and l.get("tipo") == "receita")
        des = sum(_v(l) for l in lancs if l.get("periodo") == p and l.get("tipo") == "despesa")
        saida.append({"periodo": p, "receita": rec, "despesa": des, "resultado": rec - des, "margem": (rec - des) / rec if rec else None})
    return saida


def saldo_de_caixa(lancs: list[dict], ate: date, saldo_inicial: float = 0.0) -> float:
    """Saldo = saldo inicial + tudo que foi recebido - tudo que foi pago, até a data (inclusive)."""
    s = saldo_inicial
    for l in lancs:
        pg = data(l.get("pagamento"))
        if pg and pg <= ate:
            s += _v(l) if l.get("tipo") == "receita" else -_v(l)
    return s


def fluxo_de_caixa(lancs: list[dict], periodos: list[str], saldo_inicial: float = 0.0) -> list[dict]:
    """Regime de caixa: conta pelo mês do PAGAMENTO. `saldo_inicial` é o saldo antes do primeiro mês da lista."""
    saida, acumulado = [], saldo_inicial
    for p in periodos:
        ent = sum(_v(l) for l in lancs if l.get("tipo") == "receita" and str(l.get("pagamento") or "")[:7] == p)
        sai = sum(_v(l) for l in lancs if l.get("tipo") == "despesa" and str(l.get("pagamento") or "")[:7] == p)
        acumulado += ent - sai
        saida.append({"periodo": p, "entradas": ent, "saidas": sai, "saldo_do_mes": ent - sai, "saldo_acumulado": acumulado})
    return saida


def dre(lancs: list[dict], periodos: list[str]) -> list[dict]:
    """DRE simplificada (regime de competência) somando os períodos informados.
    Linhas: Receita bruta, Deduções, Receita líquida, Custos, Lucro bruto, Despesas operacionais, Resultado operacional e margem."""
    sel = [l for l in lancs if l.get("periodo") in set(periodos)]
    bruta = sum(_v(l) for l in sel if l.get("tipo") == "receita")
    grupos = {"deducoes": 0.0, "custos": 0.0, "operacional": 0.0}
    for l in sel:
        if l.get("tipo") == "despesa":
            grupos[GRUPOS_DRE.get(l.get("categoria"), "operacional")] += _v(l)
    liquida = bruta - grupos["deducoes"]
    bruto = liquida - grupos["custos"]
    oper = bruto - grupos["operacional"]
    return [{"linha": "Receita bruta", "valor": bruta}, {"linha": "(-) Deduções (impostos)", "valor": -grupos["deducoes"]},
            {"linha": "Receita líquida", "valor": liquida}, {"linha": "(-) Custos", "valor": -grupos["custos"]},
            {"linha": "Lucro bruto", "valor": bruto}, {"linha": "(-) Despesas operacionais", "valor": -grupos["operacional"]},
            {"linha": "Resultado operacional", "valor": oper}, {"linha": "Margem operacional (%)", "valor": oper / bruta if bruta else None}]


def orcamento_vigente(orcamento: list[dict]) -> list[dict]:
    """Para cada (período, tipo, categoria): a linha APROVADA de maior versão. Rascunhos não contam."""
    melhor: dict[tuple, dict] = {}
    for o in orcamento:
        if o.get("status") != "aprovado":
            continue
        k = (o.get("periodo"), o.get("tipo"), o.get("categoria"))
        if k not in melhor or int(o.get("versao") or 1) > int(melhor[k].get("versao") or 1):
            melhor[k] = o
    return list(melhor.values())


def orcado_vs_realizado(orcamento: list[dict], lancs: list[dict], periodos: list[str], tolerancia: float = 0.10) -> list[dict]:
    """Compara o orçamento aprovado com o realizado por (tipo, categoria), somando os períodos.
    Situação: receita abaixo do orçado, ou despesa acima do orçado, por mais que a tolerância = 'fora'; senão 'ok'."""
    ps = set(periodos)
    orc: dict[tuple, float] = {}
    for o in orcamento_vigente(orcamento):
        if o.get("periodo") in ps:
            k = (o["tipo"], o["categoria"])
            orc[k] = orc.get(k, 0.0) + _v(o)
    real: dict[tuple, float] = {}
    for l in lancs:
        if l.get("periodo") in ps:
            k = (l.get("tipo"), l.get("categoria"))
            real[k] = real.get(k, 0.0) + _v(l)
    saida = []
    for k in sorted(set(orc) | set(real)):
        o, r = orc.get(k, 0.0), real.get(k, 0.0)
        desvio = r - o
        pct = desvio / o if o else None
        if k[0] == "receita":
            fora = o > 0 and r < o * (1 - tolerancia)
        else:
            fora = (o > 0 and r > o * (1 + tolerancia)) or (o == 0 and r > 0)
        saida.append({"tipo": k[0], "categoria": k[1], "orcado": o, "realizado": r, "desvio": desvio, "desvio_pct": pct, "situacao": "fora" if fora else "ok"})
    return saida


def aging(lancs: list[dict], hoje: date, tipo: str = "receita") -> list[dict]:
    """Títulos em aberto (sem pagamento) por faixa de atraso, contados em dias após o vencimento."""
    saida = [{"faixa": f, "valor": 0.0, "quantidade": 0} for f, _, _ in FAIXAS_AGING]
    for l in lancs:
        if l.get("tipo") != tipo or data(l.get("pagamento")):
            continue
        venc = data(l.get("vencimento"))
        if venc is None:
            continue
        atraso = (hoje - venc).days
        for i, (_, lo, hi) in enumerate(FAIXAS_AGING):
            if (lo is None or atraso >= lo) and (hi is None or atraso <= hi):
                saida[i]["valor"] += _v(l)
                saida[i]["quantidade"] += 1
                break
    return saida


def inadimplencia(lancs: list[dict], periodo: str, hoje: date) -> float | None:
    """Dos títulos de receita que VENCEM no mês e já venceram até hoje: quanto (em valor) continua sem pagamento. Fração (0,05 = 5%)."""
    base = [l for l in lancs if l.get("tipo") == "receita" and str(l.get("vencimento") or "")[:7] == periodo and (data(l.get("vencimento")) or hoje) <= hoje]
    total = sum(_v(l) for l in base)
    if not total:
        return None
    return sum(_v(l) for l in base if not data(l.get("pagamento"))) / total


def pmr(lancs: list[dict], periodo: str) -> float | None:
    """Prazo médio de recebimento em dias (da emissão ao pagamento), ponderado pelo valor, das receitas do período já pagas."""
    pares = [(_v(l), (data(l["pagamento"]) - data(l["data"])).days) for l in lancs
             if l.get("tipo") == "receita" and l.get("periodo") == periodo and data(l.get("pagamento")) and data(l.get("data"))]
    total = sum(v for v, _ in pares)
    return sum(v * d for v, d in pares) / total if total else None


def taxa_de_recebimento(lancs: list[dict], hoje: date, dias_minimos: int = 60) -> float:
    """Histórico: dos títulos vencidos há mais de `dias_minimos`, que fração (em valor) acabou paga. Sem histórico, devolve 0,9."""
    base = [l for l in lancs if l.get("tipo") == "receita" and (data(l.get("vencimento")) or hoje) <= hoje - __import__("datetime").timedelta(days=dias_minimos)]
    total = sum(_v(l) for l in base)
    return sum(_v(l) for l in base if data(l.get("pagamento"))) / total if total else 0.9


def caixa_projetado(lancs: list[dict], hoje: date, saldo_inicial: float = 0.0, horizonte: int = 3) -> dict:
    """Caixa dos próximos meses a partir dos títulos EM ABERTO e ainda não vencidos (os vencidos ficam de fora, de forma conservadora).
    A entrada de cada mês é o valor a receber multiplicado pela taxa histórica de recebimento. Não é uma previsão de vendas futuras."""
    taxa = taxa_de_recebimento(lancs, hoje)
    saldo = saldo_de_caixa(lancs, hoje, saldo_inicial)
    atual = hoje.strftime("%Y-%m")
    linhas, acum = [], saldo
    for k in range(horizonte):
        p = somar_meses(atual, k)
        ent = sum(_v(l) for l in lancs if l.get("tipo") == "receita" and not data(l.get("pagamento")) and str(l.get("vencimento") or "")[:7] == p and (data(l.get("vencimento")) or hoje) >= hoje) * taxa
        sai = sum(_v(l) for l in lancs if l.get("tipo") == "despesa" and not data(l.get("pagamento")) and str(l.get("vencimento") or "")[:7] == p and (data(l.get("vencimento")) or hoje) >= hoje)
        acum += ent - sai
        linhas.append({"periodo": p, "entradas_previstas": ent, "saidas_previstas": sai, "saldo_projetado": acum})
    vencidos = sum(_v(l) for l in lancs if l.get("tipo") == "receita" and not data(l.get("pagamento")) and (data(l.get("vencimento")) or hoje) < hoje)
    return {"saldo_atual": saldo, "taxa_de_recebimento": taxa, "vencidos_em_aberto": vencidos, "meses": linhas}
