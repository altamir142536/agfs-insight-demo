"""Cálculo dos indicadores do catálogo. Os 'calculados' saem dos lançamentos; os demais vêm da tabela `medicoes`."""
from __future__ import annotations
from datetime import date

from . import financeiro as fin

CALCULADOS = ("RECEITA", "DESPESA", "RESULTADO", "MARGEM", "INADIMPLENCIA", "PMR", "CLIENTES_ATIVOS", "TICKET_MEDIO")


def calcular(codigo: str, periodo: str, lancs: list[dict], medicoes: list[dict], hoje: date) -> float | None:
    """Valor do indicador no período, ou None se não houver dado. Margem e inadimplência saem em fração (0,12 = 12%)."""
    if codigo in ("RECEITA", "DESPESA", "RESULTADO", "MARGEM"):
        r = fin.resultado_mensal(lancs, [periodo])[0]
        return {"RECEITA": r["receita"], "DESPESA": r["despesa"], "RESULTADO": r["resultado"], "MARGEM": r["margem"]}[codigo] if r["receita"] or r["despesa"] else None
    if codigo == "INADIMPLENCIA":
        return fin.inadimplencia(lancs, periodo, hoje)
    if codigo == "PMR":
        return fin.pmr(lancs, periodo)
    if codigo in ("CLIENTES_ATIVOS", "TICKET_MEDIO"):
        rec = [l for l in lancs if l.get("tipo") == "receita" and l.get("periodo") == periodo]
        clientes = {l.get("cliente_id") for l in rec if l.get("cliente_id")}
        if not clientes:
            return None
        return float(len(clientes)) if codigo == "CLIENTES_ATIVOS" else sum(fin._v(l) for l in rec) / len(clientes)
    for m in medicoes:
        if m.get("indicador") == codigo and m.get("periodo") == periodo:
            return float(m["valor"])
    return None
