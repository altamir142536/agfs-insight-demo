"""Datas e dias úteis (com feriados nacionais brasileiros)."""
from __future__ import annotations
from datetime import date, timedelta


def pascoa(ano: int) -> date:
    """Data da Páscoa (algoritmo de Meeus/Jones/Butcher)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes, dia = divmod(h + l - 7 * m + 114, 31)
    return date(ano, mes, dia + 1)


def feriados_nacionais(ano: int, incluir_facultativos: bool = False) -> dict[date, str]:
    """Feriados nacionais do ano. O dia 20/11 (Consciência Negra) é feriado nacional desde 2024.
    Com incluir_facultativos=True entram Carnaval e Corpus Christi."""
    p = pascoa(ano)
    f = {date(ano, 1, 1): "Confraternização Universal", p - timedelta(days=2): "Sexta-feira Santa", date(ano, 4, 21): "Tiradentes",
         date(ano, 5, 1): "Dia do Trabalho", date(ano, 9, 7): "Independência", date(ano, 10, 12): "Nossa Senhora Aparecida",
         date(ano, 11, 2): "Finados", date(ano, 11, 15): "Proclamação da República", date(ano, 12, 25): "Natal"}
    if ano >= 2024:
        f[date(ano, 11, 20)] = "Consciência Negra"
    if incluir_facultativos:
        f[p - timedelta(days=48)] = "Segunda de Carnaval"
        f[p - timedelta(days=47)] = "Terça de Carnaval"
        f[p + timedelta(days=60)] = "Corpus Christi"
    return f


def eh_dia_util(d: date, extras: set[date] | None = None) -> bool:
    """True se não for sábado, domingo, feriado nacional ou data extra (feriado local)."""
    return d.weekday() < 5 and d not in feriados_nacionais(d.year) and d not in (extras or set())


def proximo_dia_util(d: date, extras: set[date] | None = None) -> date:
    """O próprio dia, se for útil; senão o próximo dia útil. Usado para vencimentos."""
    while not eh_dia_util(d, extras):
        d += timedelta(days=1)
    return d


def adicionar_dias_uteis(d: date, n: int, extras: set[date] | None = None) -> date:
    """Soma (ou subtrai, com n negativo) dias úteis."""
    passo = 1 if n >= 0 else -1
    while n != 0:
        d += timedelta(days=passo)
        if eh_dia_util(d, extras):
            n -= passo
    return d


def dias_uteis_entre(inicio: date, fim: date, extras: set[date] | None = None) -> int:
    """Quantidade de dias úteis entre duas datas (inclui o início, exclui o fim)."""
    return sum(1 for i in range((fim - inicio).days) if eh_dia_util(inicio + timedelta(days=i), extras))


def ultimo_dia_do_mes(ano: int, mes: int) -> date:
    """Último dia do mês."""
    return (date(ano + (mes == 12), mes % 12 + 1, 1)) - timedelta(days=1)


def somar_meses(d: date, meses: int) -> date:
    """Soma meses mantendo o dia (ou o último dia do mês, se não existir)."""
    total = d.year * 12 + d.month - 1 + meses
    ano, mes = divmod(total, 12)
    mes += 1
    return date(ano, mes, min(d.day, ultimo_dia_do_mes(ano, mes).day))
