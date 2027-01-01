"""Inscrição Estadual (IE) por UF.

SP, PR e PE foram conferidos com as páginas oficiais das respectivas Secretarias da Fazenda. As demais UFs seguem o roteiro de crítica
do Sintegra e foram conferidas com exemplos públicos (não oficiais); só entram em `UFS_SUPORTADAS` as que reproduzem o exemplo.
A validação confere formato e dígitos;
NÃO prova que a inscrição existe ou está ativa.
"""
from __future__ import annotations
import re

_dig = lambda s: re.sub(r"\D", "", s or "")  # noqa: E731


def _soma(digitos: str, pesos: list[int]) -> int:
    return sum(int(d) * p for d, p in zip(digitos, pesos))


def _pesos_desc(n: int, ini: int) -> list[int]:
    return list(range(ini, ini - n, -1))


def _m11_a(soma: int) -> int:
    """11 - resto; 10 e 11 viram 0."""
    d = 11 - soma % 11
    return 0 if d >= 10 else d


def _m11_b(soma: int) -> int:
    """resto 0 ou 1 vira 0; senão 11 - resto."""
    r = soma % 11
    return 0 if r <= 1 else 11 - r


def _simples(n: int, regra, prefixo=None, comp=9):
    def f(d: str) -> bool:
        if len(d) != comp or (prefixo and not d.startswith(prefixo)):
            return False
        return int(d[-1]) == regra(_soma(d[:-1], _pesos_desc(comp - 1, comp)))
    return f


def _sp(d: str) -> bool:
    if len(d) != 12:
        return False
    d1 = _soma(d[:8], [1, 3, 4, 5, 6, 7, 8, 10]) % 11 % 10
    d2 = _soma(d[:11], [3, 2, 10, 9, 8, 7, 6, 5, 4, 3, 2]) % 11 % 10
    return d1 == int(d[8]) and d2 == int(d[11])


def _pr(d: str) -> bool:
    if len(d) != 10:
        return False
    def dv(b):
        pesos = [2, 3, 4, 5, 6, 7]
        t = sum(int(x) * pesos[i % 6] for i, x in enumerate(reversed(b)))
        r = 11 - t % 11
        return 0 if r >= 10 else r
    d1 = dv(d[:8])
    return d1 == int(d[8]) and dv(d[:8] + str(d1)) == int(d[9])


def _pe(d: str) -> bool:
    if len(d) != 9:
        return False
    d1 = _m11_b(_soma(d[:7], _pesos_desc(7, 8)))
    d2 = _m11_b(_soma(d[:7] + str(d1), _pesos_desc(8, 9)))
    return d1 == int(d[7]) and d2 == int(d[8])


def _dois_dv_11a(d: str, comp: int, p1: list[int], p2: list[int]) -> bool:
    if len(d) != comp:
        return False
    d1 = _m11_a(_soma(d[:comp - 2], p1))
    d2 = _m11_a(_soma(d[:comp - 2] + str(d1), p2))
    return d1 == int(d[-2]) and d2 == int(d[-1])


def _ac(d):
    return d.startswith("01") and _dois_dv_11a(d, 13, [4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])


def _df(d):
    return d.startswith("07") and _dois_dv_11a(d, 13, [4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])


def _al(d):
    return len(d) == 9 and d.startswith("24") and (_soma(d[:8], _pesos_desc(8, 9)) * 10 % 11) % 10 == int(d[8])


def _rn(d):
    if len(d) not in (9, 10) or not d.startswith("20"):
        return False
    return (_soma(d[:-1], _pesos_desc(len(d) - 1, len(d))) * 10 % 11) % 10 == int(d[-1])


def _ap(d):
    if len(d) != 9 or not d.startswith("03"):
        return False
    n = int(d[:8])
    p, dd = (5, 0) if n <= 3017000 else (9, 1) if n <= 3019022 else (0, 0)
    r = 11 - (p + _soma(d[:8], _pesos_desc(8, 9))) % 11
    return (dd if r == 11 else 0 if r == 10 else r) == int(d[8])


def _am(d):
    if len(d) != 9:
        return False
    s = _soma(d[:8], _pesos_desc(8, 9))
    return (11 - s if s < 11 else _m11_b(s)) == int(d[8])


def _ba(d):
    if len(d) not in (8, 9):
        return False
    ref = int(d[0] if len(d) == 8 else d[1])
    mod = 10 if ref in (0, 1, 2, 3, 4, 5, 8) else 11
    def dv(soma):
        r = soma % mod
        if mod == 10:
            return 0 if r == 0 else 10 - r
        return 0 if r <= 1 else 11 - r
    n = len(d) - 2
    d2 = dv(_soma(d[:n], _pesos_desc(n, n + 1)))
    d1 = dv(_soma(d[:n] + str(d2), _pesos_desc(n + 1, n + 2)))
    return d1 == int(d[-2]) and d2 == int(d[-1])


def _go(d):
    if len(d) != 9 or d[:2] not in ("10", "11", "15"):
        return False
    r = _soma(d[:8], _pesos_desc(8, 9)) % 11
    dv = 0 if r == 0 else (1 if 10103105 <= int(d[:8]) <= 10119997 else 0) if r == 1 else 11 - r
    return dv == int(d[8])


def _mt(d):
    return len(d) == 11 and _m11_b(_soma(d[:10], [3, 2, 9, 8, 7, 6, 5, 4, 3, 2])) == int(d[10])


def _mg(d):
    if len(d) != 13:
        return False
    s = 0
    for i, ch in enumerate(d[:3] + "0" + d[3:11]):
        p = int(ch) * (1 if i % 2 == 0 else 2)
        s += p // 10 + p % 10
    d1 = (10 - s % 10) % 10
    d2 = _m11_b(_soma(d[:11] + str(d1), [3, 2, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2]))
    return d1 == int(d[11]) and d2 == int(d[12])


def _rj(d):
    return len(d) == 8 and _m11_b(_soma(d[:7], [2, 7, 6, 5, 4, 3, 2])) == int(d[7])


def _rs(d):
    return len(d) == 10 and _m11_a(_soma(d[:9], [2, 9, 8, 7, 6, 5, 4, 3, 2])) == int(d[9])


def _ro(d):
    if len(d) != 14:
        return False
    r = 11 - _soma(d[:13], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) % 11
    return (r - 10 if r >= 10 else r) == int(d[13])


def _rr(d):
    return len(d) == 9 and d.startswith("24") and _soma(d[:8], list(range(1, 9))) % 9 == int(d[8])


def _to(d):
    if len(d) != 11 or d[2:4] not in ("01", "02", "03", "99"):
        return False
    return _m11_b(_soma(d[:2] + d[4:10], _pesos_desc(8, 9))) == int(d[10])


_REGRAS = {
    "SP": _sp, "PR": _pr, "PE": _pe, "AC": _ac, "AL": _al, "AP": _ap, "AM": _am, "BA": _ba, "CE": _simples(9, _m11_a),
    "DF": _df, "ES": _simples(9, _m11_b), "GO": _go, "MA": _simples(9, _m11_b, "12"), "MT": _mt, "MS": _simples(9, _m11_b, "28"),
    "MG": _mg, "PA": _simples(9, _m11_b, "15"), "PB": _simples(9, _m11_a), "PI": _simples(9, _m11_b), "RJ": _rj, "RN": _rn, "RS": _rs,
    "RO": _ro, "RR": _rr, "SC": _simples(9, _m11_b), "SE": _simples(9, _m11_a), "TO": _to,
}

# Exemplos públicos usados para conferir cada regra (ver tests/test_ie.py). Só UFs com exemplo conferido ficam habilitadas.
EXEMPLOS = {
    "SP": "110042490114", "PR": "1234567850", "PE": "032141840", "AL": "240000048", "CE": "060000015", "PB": "060000015",
    "SE": "271234563", "MS": "281234566", "MA": "120000385", "RR": "240061536", "AP": "030123459", "SC": "251040852",
    "TO": "29010227836", "RN": "200400401", "PI": "012345679", "MT": "00130000019", "DF": "0730000100109", "GO": "109876547",
    "MG": "0623079040081", "RS": "2243658792", "AC": "0100482300112", "BA": "100000306", "RO": "00000000625213",
    "PA": "159999995", "ES": "999999990", "AM": "999999990", "RJ": "99999993",
}
UFS_SUPORTADAS: tuple = tuple(sorted(uf for uf in EXEMPLOS if _REGRAS[uf](EXEMPLOS[uf])))


def ie_valida(inscricao: str, uf: str) -> bool:
    """Confere formato e dígitos da Inscrição Estadual da UF. 'ISENTO' é aceito como válido."""
    if (inscricao or "").strip().upper() == "ISENTO":
        return True
    uf = (uf or "").upper()
    if uf not in UFS_SUPORTADAS:
        raise ValueError(f"UF {uf!r} ainda não suportada. Suportadas: {', '.join(UFS_SUPORTADAS)}")
    d = _dig(inscricao)
    return d.isdigit() and _REGRAS[uf](d)


def ufs_suportadas() -> tuple:
    """Lista as UFs cuja regra foi conferida com exemplos públicos."""
    return UFS_SUPORTADAS
