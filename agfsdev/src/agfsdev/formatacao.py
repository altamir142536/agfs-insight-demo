"""Formatação, máscaras e conversões de texto para o padrão brasileiro."""
from __future__ import annotations
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from .validacao import apenas_digitos


def formatar_cpf(cpf) -> str:
    """12345678909 -> 123.456.789-09 (se não tiver 11 dígitos, devolve como veio)."""
    d = apenas_digitos(cpf)
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}" if len(d) == 11 else str(cpf)


def formatar_cnpj(cnpj) -> str:
    """Formata CNPJ numérico ou alfanumérico: 11222333000181 -> 11.222.333/0001-81."""
    c = re.sub(r"[^0-9A-Za-z]", "", str(cnpj or "")).upper()
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}" if len(c) == 14 else str(cnpj)


def formatar_cep(cep) -> str:
    """01310100 -> 01310-100."""
    d = apenas_digitos(cep)
    return f"{d[:5]}-{d[5:]}" if len(d) == 8 else str(cep)


def formatar_telefone(tel) -> str:
    """11987654321 -> (11) 98765-4321; 1133334444 -> (11) 3333-4444."""
    d = apenas_digitos(tel)
    if d.startswith("55") and len(d) in (12, 13):
        d = d[2:]
    if len(d) == 11:
        return f"({d[:2]}) {d[2:7]}-{d[7:]}"
    if len(d) == 10:
        return f"({d[:2]}) {d[2:6]}-{d[6:]}"
    return str(tel)


def parse_moeda(texto) -> Decimal:
    """'R$ 1.234,56' -> Decimal('1234.56'). Levanta ValueError se não for número."""
    t = re.sub(r"[R$\s]", "", str(texto))
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return Decimal(t)
    except Exception as e:
        raise ValueError(f"Valor monetário inválido: {texto!r}") from e


def formatar_moeda(valor, simbolo: bool = True) -> str:
    """Decimal('1234.5') -> 'R$ 1.234,50'."""
    v = Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}" if simbolo else s


def formatar_numero(valor, casas: int = 2) -> str:
    """1234.567 -> '1.234,57'."""
    return formatar_moeda(Decimal(str(valor)).quantize(Decimal(10) ** -casas, rounding=ROUND_HALF_UP), simbolo=False) if casas == 2 \
        else f"{float(valor):,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_percentual(valor, casas: int = 2) -> str:
    """0.1234 -> '12,34%'."""
    return formatar_numero(float(valor) * 100, casas) + "%"


def formatar_data(d, formato: str = "%d/%m/%Y") -> str:
    """date/datetime ou texto ISO (aaaa-mm-dd) -> dd/mm/aaaa."""
    if isinstance(d, str):
        d = datetime.fromisoformat(d)
    return d.strftime(formato)


def parse_data(texto: str, formato: str = "%d/%m/%Y") -> date:
    """'28/02/2026' -> date(2026, 2, 28)."""
    return datetime.strptime(texto.strip(), formato).date()


_UN = ["zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze",
       "treze", "quatorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove"]
_DEZ = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa"]
_CEN = ["", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos", "setecentos", "oitocentos", "novecentos"]


def _ate_999(n: int) -> str:
    if n == 100:
        return "cem"
    c, r = divmod(n, 100)
    partes = []
    if c:
        partes.append(_CEN[c])
    if r:
        if r < 20:
            partes.append(_UN[r])
        else:
            d, u = divmod(r, 10)
            partes.append(_DEZ[d] + (f" e {_UN[u]}" if u else ""))
    return " e ".join(partes)


def numero_por_extenso(n: int) -> str:
    """Número inteiro até 999.999.999.999 por extenso. 1500 -> 'mil e quinhentos'."""
    if n == 0:
        return "zero"
    escalas = [(10**9, "bilhão", "bilhões"), (10**6, "milhão", "milhões"), (1000, "mil", "mil")]
    partes, resto = [], n
    for valor, sing, plur in escalas:
        q, resto = divmod(resto, valor)
        if q:
            partes.append("mil" if valor == 1000 and q == 1 else f"{_ate_999(q)} {sing if q == 1 else plur}")
    if resto:
        partes.append(_ate_999(resto))
    if len(partes) > 1:
        ultimo = partes[-1]
        simples = resto and (resto < 100 or resto % 100 == 0)
        if simples or (not resto):
            return ", ".join(partes[:-1]) + " e " + ultimo if resto else ", ".join(partes)
        return ", ".join(partes)
    return partes[0]


def valor_por_extenso(valor) -> str:
    """Decimal('1234.56') -> 'mil, duzentos e trinta e quatro reais e cinquenta e seis centavos'."""
    v = Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    reais, cent = int(v), int((v - int(v)) * 100)
    partes = []
    if reais:
        sufixo = "real" if reais == 1 else ("de reais" if reais % 10**6 == 0 else "reais")
        partes.append(f"{numero_por_extenso(reais)} {sufixo}")
    if cent:
        partes.append(f"{numero_por_extenso(cent)} {'centavo' if cent == 1 else 'centavos'}")
    return " e ".join(partes) if partes else "zero real"


def remover_acentos(texto: str) -> str:
    """'Ação' -> 'Acao'."""
    return "".join(c for c in unicodedata.normalize("NFD", str(texto)) if unicodedata.category(c) != "Mn")


def slugify(texto: str) -> str:
    """'Relatório de Vendas 2026!' -> 'relatorio-de-vendas-2026' (bom para nomes de arquivo e URLs)."""
    return re.sub(r"[^a-z0-9]+", "-", remover_acentos(texto).lower()).strip("-")


def truncar(texto: str, limite: int, sufixo: str = "…") -> str:
    """Corta o texto no limite, sem estourar o tamanho."""
    texto = str(texto)
    return texto if len(texto) <= limite else texto[: max(0, limite - len(sufixo))] + sufixo


def mascarar_cpf(cpf) -> str:
    """LGPD: 123.456.789-09 -> ***.456.789-**."""
    d = apenas_digitos(cpf)
    return f"***.{d[3:6]}.{d[6:9]}-**" if len(d) == 11 else "***"


def mascarar_email(email: str) -> str:
    """maria@empresa.com -> m***@empresa.com."""
    if "@" not in str(email):
        return "***"
    u, d = str(email).split("@", 1)
    return f"{u[:1]}***@{d}"


def mascarar_cartao(numero) -> str:
    """4111111111111111 -> **** **** **** 1111."""
    d = apenas_digitos(numero)
    return "**** **** **** " + d[-4:] if len(d) >= 4 else "****"


def idade(nascimento: date, hoje: date | None = None) -> int:
    """Idade em anos completos."""
    hoje = hoje or date.today()
    return hoje.year - nascimento.year - ((hoje.month, hoje.day) < (nascimento.month, nascimento.day))
