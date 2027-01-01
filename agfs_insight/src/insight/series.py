"""Séries mensais a partir dos dados do sistema (para previsão)."""
from __future__ import annotations
from datetime import date

from . import kpis
from .financeiro import meses, somar_meses


def periodos_completos(inicio: str, hoje: date) -> list[str]:
    """Do primeiro mês até o último mês COMPLETO (o mês de hoje fica de fora: está incompleto)."""
    return meses(inicio, somar_meses(hoje.strftime("%Y-%m"), -1))


def serie_do_indicador(codigo: str, lancs: list[dict], medicoes: list[dict], hoje: date, inicio: str = "2024-01") -> tuple[list[str], list[float]]:
    """Valores mensais do indicador. Levanta ValueError se faltar algum mês (uma série furada enganaria o modelo)."""
    ps = periodos_completos(inicio, hoje)
    valores = []
    faltando = []
    for p in ps:
        v = kpis.calcular(codigo, p, lancs, medicoes, hoje)
        if v is None:
            faltando.append(p)
        valores.append(v)
    if faltando:
        raise ValueError(f"A série {codigo} não tem valor em {len(faltando)} mês(es), por exemplo {faltando[0]}. Preencha os meses antes de modelar.")
    return ps, [float(v) for v in valores]
