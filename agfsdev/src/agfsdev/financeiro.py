"""Cálculos financeiros com Decimal (sem erro de arredondamento): juros, parcelas, multa e mora."""
from __future__ import annotations
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

_C = Decimal("0.01")


def arredondar(valor, casas: int = 2) -> Decimal:
    """Arredonda para o centavo do jeito comercial (0,005 sobe)."""
    return Decimal(str(valor)).quantize(Decimal(10) ** -casas, rounding=ROUND_HALF_UP)


def juros_compostos(capital, taxa_mensal, meses: int) -> Decimal:
    """Montante = capital x (1 + taxa)^meses. A taxa é decimal (0,02 = 2%)."""
    return arredondar(Decimal(str(capital)) * (1 + Decimal(str(taxa_mensal))) ** meses)


def parcela_price(valor, taxa_mensal, n: int) -> Decimal:
    """Parcela fixa do financiamento Price (tabela francesa)."""
    v, i = Decimal(str(valor)), Decimal(str(taxa_mensal))
    if i == 0:
        return arredondar(v / n)
    return arredondar(v * i / (1 - (1 + i) ** -n))


def tabela_price(valor, taxa_mensal, n: int) -> list[dict]:
    """Planilha de amortização Price: parcela, juros, amortização e saldo mês a mês."""
    saldo, i, p = Decimal(str(valor)), Decimal(str(taxa_mensal)), parcela_price(valor, taxa_mensal, n)
    linhas = []
    for k in range(1, n + 1):
        juros = arredondar(saldo * i)
        amort = p - juros if k < n else saldo
        parc = amort + juros
        saldo = arredondar(saldo - amort)
        linhas.append({"n": k, "parcela": arredondar(parc), "juros": juros, "amortizacao": arredondar(amort), "saldo": saldo})
    return linhas


def tabela_sac(valor, taxa_mensal, n: int) -> list[dict]:
    """Planilha SAC: amortização constante e parcelas decrescentes."""
    v, i = Decimal(str(valor)), Decimal(str(taxa_mensal))
    amort = arredondar(v / n)
    saldo, linhas = v, []
    for k in range(1, n + 1):
        a = amort if k < n else saldo
        juros = arredondar(saldo * i)
        saldo = arredondar(saldo - a)
        linhas.append({"n": k, "parcela": arredondar(a + juros), "juros": juros, "amortizacao": arredondar(a), "saldo": saldo})
    return linhas


def dividir_parcelas(valor, n: int) -> list[Decimal]:
    """Divide um valor em n parcelas que SOMAM exatamente o total (a diferença de centavos vai para a primeira parcela)."""
    v = arredondar(valor)
    base = (v / n).quantize(_C, rounding="ROUND_DOWN")
    ps = [base] * n
    ps[0] += v - base * n
    return ps


def multa_e_mora(valor, vencimento: date, pagamento: date, multa=Decimal("0.02"), mora_mensal=Decimal("0.01")) -> dict:
    """Multa de 2% mais juros de mora de 1% ao mês (pró-rata por dia), os valores usuais para contas em atraso."""
    v = Decimal(str(valor))
    dias = max((pagamento - vencimento).days, 0)
    if dias == 0:
        return {"dias_atraso": 0, "multa": Decimal("0.00"), "mora": Decimal("0.00"), "total": arredondar(v)}
    m = arredondar(v * Decimal(str(multa)))
    j = arredondar(v * Decimal(str(mora_mensal)) / 30 * dias)
    return {"dias_atraso": dias, "multa": m, "mora": j, "total": arredondar(v + m + j)}


def variacao_percentual(antes, depois) -> Decimal:
    """(depois - antes) / antes, em decimal. 100 -> 120 = 0,20."""
    a = Decimal(str(antes))
    if a == 0:
        raise ZeroDivisionError("O valor inicial não pode ser zero.")
    return (Decimal(str(depois)) - a) / a


def desconto(valor, percentual) -> Decimal:
    """Valor depois de um desconto percentual (0,1 = 10%)."""
    return arredondar(Decimal(str(valor)) * (1 - Decimal(str(percentual))))
