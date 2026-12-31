"""Conversão de tipos de dados: do texto "sujo" do mundo real (planilhas, formulários, CSV) para tipos Python.

Regras de ouro:
- Falhar com mensagem clara (`ConversaoErro`, que é um `ValueError`) em vez de adivinhar.
- Nunca converter em silêncio algo ambíguo sem avisar na documentação (veja `para_decimal`).
- `tentar(funcao, valor, padrao)` quando você prefere um valor padrão a uma exceção.
"""
from __future__ import annotations
import base64
import binascii
import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterable

VAZIOS = ("", "none", "null", "nan", "n/a", "na", "-", "—", "nulo", "vazio")
_SIM = {"1", "s", "sim", "y", "yes", "true", "verdadeiro", "v", "t", "x", "on", "ativo", "ativa"}
_NAO = {"0", "n", "nao", "não", "no", "false", "falso", "f", "off", "inativo", "inativa"}


class ConversaoErro(ValueError):
    """Valor que não pôde ser convertido. Traz o valor e o tipo pretendido."""

    def __init__(self, valor: Any, tipo: str, detalhe: str = ""):
        self.valor, self.tipo = valor, tipo
        super().__init__(f"Não foi possível converter {valor!r} para {tipo}" + (f": {detalhe}" if detalhe else ""))


def eh_vazio(valor: Any) -> bool:
    """None, texto em branco ou marcadores comuns de vazio ('nan', 'null', 'n/a', '-')."""
    return valor is None or (isinstance(valor, str) and valor.strip().lower() in VAZIOS) or (isinstance(valor, float) and valor != valor)


def tentar(funcao: Callable, valor: Any, padrao: Any = None, **kw) -> Any:
    """Chama `funcao(valor, **kw)`; se falhar com ConversaoErro/ValueError/TypeError, devolve `padrao`."""
    try:
        return funcao(valor, **kw)
    except (ConversaoErro, ValueError, TypeError):
        return padrao


# ---------------------------------------------------------------- números
def _limpar_numero(valor: str, formato: str) -> str:
    t = re.sub(r"(?i)r\$|us\$|\$|€|£|%|\s| ", "", valor.strip())
    negativo = False
    if t.startswith("(") and t.endswith(")"):                       # contabilidade: (1.234,56) é negativo
        negativo, t = True, t[1:-1]
    if t.endswith("-"):                                             # 123,45-  (alguns sistemas legados)
        negativo, t = True, t[:-1]
    if t.startswith("+"):
        t = t[1:]
    if t.startswith("-"):
        negativo, t = True, t[1:]
    if not t or not re.fullmatch(r"[\d.,]+", t):
        raise ValueError("caracteres inválidos")
    if formato == "br":
        mil, dec = ".", ","
    elif formato == "en":
        mil, dec = ",", "."
    elif "," in t and "." in t:
        dec = "," if t.rfind(",") > t.rfind(".") else "."
        mil = "." if dec == "," else ","
    elif "," in t:
        mil, dec = ("", ",") if t.count(",") == 1 else (",", "")           # 1,5 decimal; 1,234,567 milhar (inglês)
    elif "." in t:
        # 1.234 e 1.234.567 são milhares (padrão brasileiro); 1.5 é decimal
        mil, dec = (".", "") if (t.count(".") > 1 or re.fullmatch(r"\d{1,3}\.\d{3}", t)) else ("", ".")
    else:
        mil, dec = "", ""
    inteira, _, frac = (t.rpartition(dec) if dec and dec in t else (t, "", ""))
    if dec and dec in t and not inteira:
        inteira = "0"
    if mil and mil in inteira and not re.fullmatch(r"\d{1,3}(?:" + re.escape(mil) + r"\d{3})+", inteira):
        raise ValueError("separador de milhar fora do lugar")
    if (dec and dec in t and not frac) or (mil and mil in frac) or (dec and dec in frac):
        raise ValueError("número malformado")
    t = inteira.replace(mil, "") if mil else inteira
    if frac:
        t += "." + frac
    if not re.fullmatch(r"\d+(\.\d+)?", t):
        raise ValueError("número malformado")
    return ("-" if negativo else "") + t


def para_decimal(valor: Any, formato: str = "auto") -> Decimal:
    """'R$ 1.234,56' -> Decimal('1234.56'); '(10,50)' -> Decimal('-10.50'); '12%' -> Decimal('12').

    formato: 'br' (ponto = milhar, vírgula = decimal), 'en' (o contrário) ou 'auto'.
    No modo 'auto', um número com um único ponto e exatamente 3 dígitos depois ('1.234') é lido como MILHAR,
    como no padrão brasileiro. Se sua fonte é inglesa, use formato='en'."""
    if isinstance(valor, bool):
        raise ConversaoErro(valor, "decimal", "booleano não é número")
    if isinstance(valor, Decimal):
        return valor
    if isinstance(valor, int):
        return Decimal(valor)
    if isinstance(valor, float):
        if valor != valor or valor in (float("inf"), float("-inf")):
            raise ConversaoErro(valor, "decimal", "NaN/infinito")
        return Decimal(str(valor))
    if eh_vazio(valor) or not isinstance(valor, str):
        raise ConversaoErro(valor, "decimal", "valor vazio" if eh_vazio(valor) else "tipo não suportado")
    try:
        return Decimal(_limpar_numero(valor, formato))
    except (ValueError, InvalidOperation) as e:
        raise ConversaoErro(valor, "decimal", str(e)) from e


def para_float(valor: Any, formato: str = "auto") -> float:
    """Como `para_decimal`, devolvendo float. Para dinheiro prefira Decimal."""
    return float(para_decimal(valor, formato))


def para_int(valor: Any, formato: str = "auto", arredondar: bool = False) -> int:
    """'1.234' -> 1234; '12,0' -> 12. Se houver parte decimal e `arredondar` for False, falha (não perde dado em silêncio)."""
    d = para_decimal(valor, formato)
    if d != d.to_integral_value():
        if not arredondar:
            raise ConversaoErro(valor, "inteiro", "tem parte decimal")
        return int(d.quantize(Decimal(1), rounding="ROUND_HALF_UP"))
    return int(d)


def para_percentual(valor: Any, formato: str = "auto") -> Decimal:
    """Devolve FRAÇÃO: '12,5%' -> Decimal('0.125'). Sem o símbolo %, valores > 1 são lidos como pontos percentuais ('12' -> 0.12)
    e valores entre 0 e 1 como fração ('0,12' -> 0.12). Se quiser outra regra, passe o texto com o símbolo."""
    tem_simbolo = isinstance(valor, str) and "%" in valor
    d = para_decimal(valor, formato)
    return d / 100 if tem_simbolo or abs(d) > 1 else d


def para_moeda(valor: Any, casas: int = 2) -> Decimal:
    """Decimal com 2 casas (arredondamento comercial). 'R$ 10,005' -> Decimal('10.01')."""
    return para_decimal(valor).quantize(Decimal(10) ** -casas, rounding="ROUND_HALF_UP")


# ---------------------------------------------------------------- lógico
def para_bool(valor: Any, padrao: bool | None = None) -> bool:
    """'sim', 's', '1', 'true', 'verdadeiro', 'x', 'ativo' -> True; 'não', '0', 'false', 'inativo' -> False.
    Texto desconhecido falha, a menos que `padrao` seja informado."""
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, (int, float, Decimal)) and valor in (0, 1):
        return bool(valor)
    t = str(valor).strip().lower() if valor is not None else ""
    if t in _SIM:
        return True
    if t in _NAO:
        return False
    if padrao is not None:
        return padrao
    raise ConversaoErro(valor, "booleano", "use sim/não, true/false ou 1/0")


def para_sim_nao(valor: Any) -> str:
    """Qualquer valor lógico -> 'sim' ou 'não' (útil para campos de formulário)."""
    return "sim" if para_bool(valor) else "não"


# ---------------------------------------------------------------- datas e horas
_FORMATOS_DATA = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%y", "%Y%m%d", "%d %m %Y")
_MESES = {m: i + 1 for i, m in enumerate(["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"])}
_MESES.update({m[:3]: n for m, n in list(_MESES.items())})
_MESES["marco"] = 3


def para_data(valor: Any, dia_primeiro: bool = True) -> date:
    """Aceita date, datetime, 'aaaa-mm-dd', 'dd/mm/aaaa', 'dd/mm/aa', 'aaaammdd', '5 de março de 2026', 'mar/2026' (dia 1)
    e número serial do Excel (acima de 20000). `dia_primeiro=False` lê 'mm/dd/aaaa' (padrão americano)."""
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, (int, float, Decimal)) and not isinstance(valor, bool):
        if 20000 < valor < 80000:
            return (datetime(1899, 12, 30) + timedelta(days=float(valor))).date()
        raise ConversaoErro(valor, "data", "número fora da faixa de datas do Excel")
    if eh_vazio(valor):
        raise ConversaoErro(valor, "data", "valor vazio")
    t = str(valor).strip()
    t_iso = t.replace("T", " ").split(" ")[0] if re.match(r"\d{4}-\d{2}-\d{2}[T ]", t) else t
    formatos = _FORMATOS_DATA if dia_primeiro else ("%Y-%m-%d", "%m/%d/%Y", "%m-%d-%Y", "%m/%d/%y", "%Y/%m/%d", "%Y%m%d")
    for f in formatos:
        try:
            return datetime.strptime(t_iso, f).date()
        except ValueError:
            continue
    m = re.fullmatch(r"(?i)(\d{1,2})\s*(?:de\s+)?([a-zçã]+)\.?\s*(?:de\s+|/)?\s*(\d{4})", t)
    if m and m.group(2).lower() in _MESES:
        try:
            return date(int(m.group(3)), _MESES[m.group(2).lower()], int(m.group(1)))
        except ValueError:
            pass
    m = re.fullmatch(r"(?i)([a-zçã]+)[/\-\s](\d{4})", t)
    if m and m.group(1).lower() in _MESES:
        return date(int(m.group(2)), _MESES[m.group(1).lower()], 1)
    raise ConversaoErro(valor, "data", "formato não reconhecido")


def para_datetime(valor: Any) -> datetime:
    """Aceita datetime, date (meia-noite), ISO 8601 ('2026-12-12T09:14:00', com 'Z' ou fuso) e 'dd/mm/aaaa hh:mm[:ss]'."""
    if isinstance(valor, datetime):
        return valor
    if isinstance(valor, date):
        return datetime(valor.year, valor.month, valor.day)
    if isinstance(valor, (int, float)) and not isinstance(valor, bool) and 20000 < valor < 80000:
        return datetime(1899, 12, 30) + timedelta(days=float(valor))
    if eh_vazio(valor):
        raise ConversaoErro(valor, "data e hora", "valor vazio")
    t = str(valor).strip()
    try:
        return datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError:
        pass
    for f in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(t, f)
        except ValueError:
            continue
    raise ConversaoErro(valor, "data e hora", "formato não reconhecido")


def para_hora(valor: Any) -> time:
    """'14:30', '14:30:15', '14h30', '2:30 PM' -> time."""
    if isinstance(valor, time):
        return valor
    if isinstance(valor, datetime):
        return valor.time()
    if eh_vazio(valor):
        raise ConversaoErro(valor, "hora", "valor vazio")
    t = str(valor).strip().lower().replace("h", ":").rstrip(":")
    for f in ("%H:%M:%S", "%H:%M", "%I:%M %p", "%I:%M:%S %p", "%H"):
        try:
            return datetime.strptime(t, f).time()
        except ValueError:
            continue
    raise ConversaoErro(valor, "hora", "formato não reconhecido")


def para_periodo(valor: Any) -> str:
    """Devolve 'aaaa-mm' a partir de qualquer data aceita por `para_data` ('mar/2026', '03/2026', '2026-03-15')."""
    if isinstance(valor, str) and (m := re.fullmatch(r"\s*(\d{1,2})/(\d{4})\s*", valor)):
        mes = int(m.group(1))
        if not 1 <= mes <= 12:
            raise ConversaoErro(valor, "período", "mês inválido")
        return f"{m.group(2)}-{mes:02d}"
    return para_data(valor).strftime("%Y-%m")


def para_duracao(valor: Any) -> timedelta:
    """'1h30', '90min', '2d 3h', '45s', '01:30:00' -> timedelta."""
    if isinstance(valor, timedelta):
        return valor
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        return timedelta(seconds=valor)
    t = str(valor).strip().lower()
    if m := re.fullmatch(r"(\d+):(\d{2})(?::(\d{2}))?", t):
        return timedelta(hours=int(m.group(1)), minutes=int(m.group(2)), seconds=int(m.group(3) or 0))
    partes = re.findall(r"(\d+(?:[.,]\d+)?)\s*(d|h|min|m|s)", t)
    if not partes or re.sub(r"(\d+(?:[.,]\d+)?)\s*(d|h|min|m|s)|\s", "", t):
        if re.fullmatch(r"\d+h\d{1,2}", t):
            h, mi = t.split("h")
            return timedelta(hours=int(h), minutes=int(mi))
        raise ConversaoErro(valor, "duração", "use 1h30, 90min, 2d 3h ou 01:30:00")
    mult = {"d": 86400, "h": 3600, "min": 60, "m": 60, "s": 1}
    return timedelta(seconds=sum(float(n.replace(",", ".")) * mult[u] for n, u in partes))


# ---------------------------------------------------------------- texto e coleções
def para_texto(valor: Any, vazio_como: str = "") -> str:
    """None/NaN -> `vazio_como`; Decimal sem notação científica; bytes decodificados; demais por str()."""
    if valor is None or (isinstance(valor, float) and valor != valor):
        return vazio_como
    if isinstance(valor, bytes):
        return valor.decode("utf-8", errors="replace")
    if isinstance(valor, Decimal):
        return format(valor, "f")
    if isinstance(valor, float) and valor == int(valor) and abs(valor) < 1e15:
        return str(int(valor))
    return str(valor).strip() if isinstance(valor, str) else str(valor)


def para_lista(valor: Any, separador: str | None = None, tipo: Callable | None = None) -> list:
    """'a; b, c' -> ['a','b','c'] (separadores ; , | e quebra de linha, a menos que `separador` seja dado). `tipo` converte cada item."""
    if valor is None or eh_vazio(valor):
        return []
    if isinstance(valor, (list, tuple, set, frozenset)):
        itens = list(valor)
    else:
        texto = str(valor)
        itens = texto.split(separador) if separador else re.split(r"[;,|\n]", texto)
        itens = [i.strip() for i in itens if i.strip()]
    return [tipo(i) for i in itens] if tipo else itens


def para_cpf_cnpj_digitos(valor: Any) -> str:
    """Só os dígitos de um CPF/CNPJ (não valida; para validar use agfsdev.validacao)."""
    return re.sub(r"\D", "", para_texto(valor))


# ---------------------------------------------------------------- bytes e codificações
def para_base64(dados: bytes | str, url_seguro: bool = False) -> str:
    b = dados.encode("utf-8") if isinstance(dados, str) else dados
    return (base64.urlsafe_b64encode(b) if url_seguro else base64.b64encode(b)).decode("ascii")


def de_base64(texto: str, url_seguro: bool = False) -> bytes:
    try:
        t = texto.strip()
        t += "=" * (-len(t) % 4)
        return base64.urlsafe_b64decode(t) if url_seguro else base64.b64decode(t, validate=True)
    except (binascii.Error, ValueError) as e:
        raise ConversaoErro(texto[:20], "base64", str(e)) from e


def para_hex(dados: bytes | str) -> str:
    return (dados.encode("utf-8") if isinstance(dados, str) else dados).hex()


def de_hex(texto: str) -> bytes:
    try:
        return bytes.fromhex(re.sub(r"\s", "", texto))
    except ValueError as e:
        raise ConversaoErro(texto[:20], "hexadecimal", str(e)) from e


def decodificar_texto(dados: bytes) -> str:
    """bytes -> texto, tentando UTF-8 (com ou sem BOM), UTF-16 (se tiver BOM), Windows-1252 e Latin-1, nessa ordem."""
    if dados.startswith((b"\xff\xfe", b"\xfe\xff")):
        return dados.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return dados.decode(enc)
        except UnicodeDecodeError:
            continue
    return dados.decode("latin-1", errors="replace")


def para_base(numero: int, base: int) -> str:
    """Inteiro -> texto em base 2 a 36. `para_base(255, 16)` -> 'ff'."""
    if not 2 <= base <= 36:
        raise ValueError("base deve estar entre 2 e 36")
    if numero == 0:
        return "0"
    sinal, n, dig = "-" if numero < 0 else "", abs(numero), "0123456789abcdefghijklmnopqrstuvwxyz"
    saida = ""
    while n:
        n, r = divmod(n, base)
        saida = dig[r] + saida
    return sinal + saida


def de_base(texto: str, base: int) -> int:
    try:
        return int(texto.strip(), base)
    except ValueError as e:
        raise ConversaoErro(texto, f"inteiro em base {base}") from e


_ROMANOS = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]


def para_romano(n: int) -> str:
    if not 1 <= n <= 3999:
        raise ValueError("use um número de 1 a 3999")
    s = ""
    for v, r in _ROMANOS:
        while n >= v:
            s, n = s + r, n - v
    return s


def de_romano(texto: str) -> int:
    t = texto.strip().upper()
    if not re.fullmatch(r"M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})", t) or not t:
        raise ConversaoErro(texto, "número romano")
    return _de_romano(t)


def _de_romano(t: str) -> int:
    valores = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    total = 0
    for i, c in enumerate(t):
        v = valores[c]
        total += -v if i + 1 < len(t) and valores[t[i + 1]] > v else v
    return total


# ---------------------------------------------------------------- por nome do tipo, linhas e esquemas
TIPOS: dict[str, Callable] = {
    "texto": para_texto, "inteiro": para_int, "int": para_int, "decimal": para_decimal, "numero": para_float, "float": para_float,
    "moeda": para_moeda, "percentual": para_percentual, "booleano": para_bool, "bool": para_bool, "data": para_data,
    "datetime": para_datetime, "data_hora": para_datetime, "hora": para_hora, "periodo": para_periodo, "duracao": para_duracao, "lista": para_lista,
}


def converter(valor: Any, tipo: str | Callable, **kw) -> Any:
    """Converte pelo NOME do tipo ('inteiro', 'moeda', 'data', 'booleano', ...) ou por uma função sua."""
    f = tipo if callable(tipo) else TIPOS.get(str(tipo).lower())
    if f is None:
        raise ValueError(f"Tipo desconhecido: {tipo!r}. Use um de: {', '.join(sorted(TIPOS))}")
    return f(valor, **kw)


def converter_linha(linha: dict, esquema: dict[str, str | Callable], vazio_como_none: bool = True, estrito: bool = False) -> tuple[dict, dict[str, str]]:
    """Converte as colunas de um dicionário segundo `esquema` {coluna: tipo}. Devolve (linha_convertida, erros {coluna: mensagem}).
    Colunas fora do esquema passam sem mudança (ou são descartadas, se `estrito`). Vazio vira None (exceto para 'texto')."""
    saida, erros = {}, {}
    for col, val in linha.items():
        tipo = esquema.get(col)
        if tipo is None:
            if not estrito:
                saida[col] = val
            continue
        if vazio_como_none and eh_vazio(val) and tipo not in ("texto",):
            saida[col] = None
            continue
        try:
            saida[col] = converter(val, tipo)
        except (ValueError, TypeError) as e:
            saida[col], erros[col] = val, str(e)
    return saida, erros


def converter_linhas(linhas: Iterable[dict], esquema: dict[str, str | Callable], **kw) -> tuple[list[dict], list[dict]]:
    """Converte várias linhas. Devolve (boas, rejeitadas), onde cada rejeitada é {'linha': n (a partir de 1), 'erros': {...}, 'original': {...}}."""
    boas, ruins = [], []
    for n, l in enumerate(linhas, 1):
        nova, erros = converter_linha(l, esquema, **kw)
        (ruins.append({"linha": n, "erros": erros, "original": l}) if erros else boas.append(nova))
    return boas, ruins


def inferir_tipo(valores: Iterable[Any], minimo: float = 0.95) -> str:
    """Adivinha o tipo de uma coluna olhando os valores NÃO vazios: 'booleano', 'inteiro', 'decimal', 'data' ou 'texto'.
    Um tipo só vence se pelo menos `minimo` (95%) dos valores convertem. Zeros à esquerda ('00123') mantêm 'texto' (códigos)."""
    itens = [v for v in valores if not eh_vazio(v)]
    if not itens:
        return "texto"
    if any(isinstance(v, str) and re.fullmatch(r"0\d+", v.strip()) for v in itens):
        return "texto"
    for nome, f in (("booleano", _bool_explicito),
                    ("inteiro", para_int), ("decimal", para_decimal), ("data", para_data)):
        ok = sum(1 for v in itens if tentar(f, v, _FALHA) is not _FALHA)
        if ok / len(itens) >= minimo:
            return nome
    return "texto"


_FALHA = object()
_BOOL_EXPLICITO = {"sim", "não", "nao", "true", "false", "verdadeiro", "falso", "yes", "no"}


def _bool_explicito(v):
    if str(v).strip().lower() not in _BOOL_EXPLICITO:
        raise ValueError(v)
    return para_bool(v)


def inferir_esquema(linhas: list[dict], amostra: int = 500, minimo: float = 0.95) -> dict[str, str]:
    """{coluna: tipo} a partir das primeiras `amostra` linhas. Ótimo para uma primeira leitura de CSV desconhecido; confira o resultado."""
    if not linhas:
        return {}
    colunas = list(linhas[0].keys())
    return {c: inferir_tipo([l.get(c) for l in linhas[:amostra]], minimo) for c in colunas}


def para_json_seguro(valor: Any) -> Any:
    """Prepara qualquer valor para json.dumps: Decimal -> str exata, date/datetime -> ISO, set -> lista, bytes -> base64, timedelta -> segundos."""
    if isinstance(valor, Decimal):
        return format(valor, "f")
    if isinstance(valor, (datetime, date, time)):
        return valor.isoformat()
    if isinstance(valor, timedelta):
        return valor.total_seconds()
    if isinstance(valor, (set, frozenset)):
        return sorted(valor, key=str)
    if isinstance(valor, bytes):
        return para_base64(valor)
    if isinstance(valor, dict):
        return {str(k): para_json_seguro(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [para_json_seguro(v) for v in valor]
    return valor
