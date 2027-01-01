"""Boleto bancário de cobrança (47 dígitos na linha digitável, 44 no código de barras): validação, conversão e geração do PDF.
ATENÇÃO: a emissão com registro é feita pelo banco (API de cobrança). Aqui ficam o formato, os dígitos verificadores e a visualização."""
from __future__ import annotations
from datetime import date, timedelta
from decimal import Decimal
from .validacao import apenas_digitos

BASE_FATOR = date(1997, 10, 7)
BASE_FATOR_NOVO = date(2025, 2, 22)      # o fator voltou a 1000 em 22/02/2025


def dv_modulo10(campo: str) -> int:
    """Dígito verificador módulo 10 (pesos 2 e 1 alternados, da direita para a esquerda)."""
    soma, peso = 0, 2
    for c in reversed(campo):
        p = int(c) * peso
        soma += p // 10 + p % 10
        peso = 1 if peso == 2 else 2
    return (10 - soma % 10) % 10


def dv_modulo11_boleto(campo: str) -> int:
    """Dígito verificador geral do código de barras (módulo 11, pesos 2 a 9; resultados 0, 10 e 11 viram 1)."""
    soma = sum(int(c) * ((i % 8) + 2) for i, c in enumerate(reversed(campo)))
    dv = 11 - soma % 11
    return 1 if dv in (0, 10, 11) else dv


def fator_vencimento(venc: date) -> int:
    """Número de dias usado no boleto no lugar da data. Reinicia em 1000 a partir de 22/02/2025."""
    if venc >= BASE_FATOR_NOVO:
        return 1000 + (venc - BASE_FATOR_NOVO).days
    return (venc - BASE_FATOR).days


def vencimento_do_fator(fator: int, referencia: date | None = None) -> date:
    """Converte o fator em data, escolhendo o ciclo mais próximo da data de referência (padrão: hoje)."""
    referencia = referencia or date.today()
    opcoes = [BASE_FATOR + timedelta(days=fator), BASE_FATOR_NOVO + timedelta(days=fator - 1000)]
    return min(opcoes, key=lambda d: abs((d - referencia).days))


def gerar_codigo_barras(banco: str, moeda: str, vencimento: date | None, valor, campo_livre: str) -> str:
    """Monta o código de barras de 44 dígitos. campo_livre tem 25 dígitos (definido pelo banco)."""
    cl = apenas_digitos(campo_livre)
    if len(cl) != 25:
        raise ValueError("O campo livre deve ter 25 dígitos.")
    fator = f"{fator_vencimento(vencimento):04d}" if vencimento else "0000"
    cents = int((Decimal(str(valor)) * 100).quantize(Decimal(1))) if valor else 0
    base = f"{banco:0>3}{moeda}{fator}{cents:010d}{cl}"
    return base[:4] + str(dv_modulo11_boleto(base)) + base[4:]


def barras_para_linha(barras: str) -> str:
    """Converte 44 dígitos do código de barras na linha digitável de 47 dígitos."""
    b = apenas_digitos(barras)
    if len(b) != 44:
        raise ValueError("O código de barras deve ter 44 dígitos.")
    c1, c2, c3 = b[0:4] + b[19:24], b[24:34], b[34:44]
    return c1 + str(dv_modulo10(c1)) + c2 + str(dv_modulo10(c2)) + c3 + str(dv_modulo10(c3)) + b[4] + b[5:19]


def linha_para_barras(linha: str) -> str:
    """Converte a linha digitável de 47 dígitos em código de barras de 44 dígitos."""
    l = apenas_digitos(linha)
    if len(l) != 47:
        raise ValueError("A linha digitável deve ter 47 dígitos.")
    return l[0:4] + l[32] + l[33:47] + l[4:9] + l[10:20] + l[21:31]


def linha_digitavel_valida(linha: str) -> bool:
    """Confere os três dígitos verificadores dos campos e o dígito geral."""
    l = apenas_digitos(linha)
    if len(l) != 47:
        return False
    for ini, fim in ((0, 9), (10, 20), (21, 31)):
        if dv_modulo10(l[ini:fim]) != int(l[fim]):
            return False
    b = linha_para_barras(l)
    return dv_modulo11_boleto(b[:4] + b[5:]) == int(b[4])


def codigo_barras_valido(barras: str) -> bool:
    """Confere o dígito verificador geral do código de barras de 44 dígitos."""
    b = apenas_digitos(barras)
    return len(b) == 44 and dv_modulo11_boleto(b[:4] + b[5:]) == int(b[4])


def formatar_linha_digitavel(linha: str) -> str:
    """Põe pontos e espaços: 00190.00009 01234.567893 ..."""
    l = apenas_digitos(linha)
    return f"{l[:5]}.{l[5:10]} {l[10:15]}.{l[15:21]} {l[21:26]}.{l[26:32]} {l[32]} {l[33:]}"


def ler_boleto(linha: str, referencia: date | None = None) -> dict:
    """Extrai banco, valor e vencimento de uma linha digitável válida."""
    if not linha_digitavel_valida(linha):
        raise ValueError("Linha digitável inválida.")
    b = linha_para_barras(linha)
    fator = int(b[5:9])
    return {"banco": b[:3], "moeda": b[3], "valor": Decimal(int(b[9:19])) / 100,
            "vencimento": vencimento_do_fator(fator, referencia) if fator else None}


def gerar_pdf_boleto(caminho: str, beneficiario: str, pagador: str, linha_digitavel: str, valor, vencimento: date,
                     documento: str = "", instrucoes: str = "") -> str:
    """Gera um PDF de visualização do boleto, com a linha digitável e o código de barras (padrão Interleaved 2 of 5)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    from reportlab.graphics.barcode.common import I2of5
    from .formatacao import formatar_moeda, formatar_data
    c = canvas.Canvas(caminho, pagesize=A4)
    w, h = A4
    y = h - 30 * mm
    c.setFont("Helvetica-Bold", 14)
    c.drawString(20 * mm, y, "Boleto de cobrança (visualização)")
    c.setFont("Helvetica", 10)
    linhas = [("Beneficiário", beneficiario), ("Pagador", pagador), ("Documento", documento),
              ("Vencimento", formatar_data(vencimento)), ("Valor", formatar_moeda(valor))]
    for rot, val in linhas:
        y -= 8 * mm
        c.setFont("Helvetica-Bold", 10); c.drawString(20 * mm, y, rot + ":")
        c.setFont("Helvetica", 10); c.drawString(50 * mm, y, str(val))
    y -= 12 * mm
    c.setFont("Helvetica-Bold", 12)
    c.drawString(20 * mm, y, formatar_linha_digitavel(linha_digitavel))
    if instrucoes:
        y -= 10 * mm; c.setFont("Helvetica", 9); c.drawString(20 * mm, y, instrucoes[:110])
    barras = linha_para_barras(linha_digitavel)
    I2of5(barras, barWidth=0.33 * mm, barHeight=13 * mm, checksum=0).drawOn(c, 20 * mm, y - 25 * mm)
    c.setFont("Helvetica-Oblique", 8)
    c.drawString(20 * mm, 20 * mm, "Documento de visualização. O pagamento só vale com o boleto registrado pelo banco.")
    c.save()
    return caminho
