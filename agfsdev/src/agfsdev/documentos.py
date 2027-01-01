"""Outros documentos brasileiros e códigos: PIS/PASEP/NIT, CNH, RENAVAM, GTIN (código de barras de produto)."""
from __future__ import annotations
import re


def _dig(s) -> str:
    return re.sub(r"\D", "", str(s or ""))


def pis_valido(numero: str) -> bool:
    """Valida PIS/PASEP/NIT (11 dígitos)."""
    d = _dig(numero)
    if len(d) != 11 or len(set(d)) == 1:
        return False
    r = 11 - sum(int(x) * p for x, p in zip(d[:10], [3, 2, 9, 8, 7, 6, 5, 4, 3, 2])) % 11
    return (0 if r >= 10 else r) == int(d[10])


def cnh_valida(numero: str) -> bool:
    """Valida o número de registro da CNH (11 dígitos)."""
    d = _dig(numero)
    if len(d) != 11 or len(set(d)) == 1:
        return False
    v = sum(int(d[i]) * (9 - i) for i in range(9))
    dsc = 0
    d1 = v % 11
    if d1 >= 10:
        d1, dsc = 0, 2
    v = sum(int(d[i]) * (1 + i) for i in range(9))
    x = v % 11
    d2 = x - dsc
    if d2 < 0:
        d2 += 11
    if d2 >= 10:
        d2 = 0
    return d1 == int(d[9]) and d2 == int(d[10])


def renavam_valido(numero: str) -> bool:
    """Valida o RENAVAM (9 a 11 dígitos; os menores são completados com zeros à esquerda)."""
    d = _dig(numero)
    if not 9 <= len(d) <= 11:
        return False
    d = d.zfill(11)
    soma = sum(int(x) * p for x, p in zip(reversed(d[:10]), [2, 3, 4, 5, 6, 7, 8, 9, 2, 3]))
    dv = soma * 10 % 11
    return (0 if dv == 10 else dv) == int(d[10])


def gtin_valido(codigo: str) -> bool:
    """Valida GTIN/EAN/UPC (8, 12, 13 ou 14 dígitos) pelo dígito verificador."""
    d = _dig(codigo)
    if len(d) not in (8, 12, 13, 14):
        return False
    soma = sum(int(x) * (3 if i % 2 == 0 else 1) for i, x in enumerate(reversed(d[:-1])))
    return (10 - soma % 10) % 10 == int(d[-1])


def gtin_completar(base: str) -> str:
    """Devolve o código completo a partir dos dígitos sem o verificador (7, 11, 12 ou 13 dígitos)."""
    d = _dig(base)
    if len(d) not in (7, 11, 12, 13):
        raise ValueError("Informe 7, 11, 12 ou 13 dígitos (sem o verificador).")
    soma = sum(int(x) * (3 if i % 2 == 0 else 1) for i, x in enumerate(reversed(d)))
    return d + str((10 - soma % 10) % 10)
