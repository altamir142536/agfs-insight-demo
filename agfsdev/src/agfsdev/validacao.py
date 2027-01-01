"""Validação de campos. Todas as funções retornam True/False, sem levantar exceção, e aceitam texto com ou sem máscara."""
from __future__ import annotations
import re
import ipaddress
from datetime import datetime
from urllib.parse import urlparse


def apenas_digitos(valor) -> str:
    """Remove tudo que não for dígito. Ex.: '123.456-7' -> '1234567'."""
    return re.sub(r"\D", "", str(valor or ""))


def em_branco(valor) -> bool:
    """True se o valor for None, vazio ou só espaços."""
    return valor is None or str(valor).strip() == ""


def preenchido(valor) -> bool:
    """O contrário de em_branco."""
    return not em_branco(valor)


def campos_obrigatorios(dados: dict, obrigatorios: list[str], nomes: dict | None = None) -> list[str]:
    """Devolve a lista de mensagens para cada campo obrigatório vazio. Lista vazia = tudo certo."""
    nomes = nomes or {}
    return [f"O campo '{nomes.get(c, c)}' é obrigatório." for c in obrigatorios if em_branco(dados.get(c))]


def tamanho_entre(valor, minimo: int = 0, maximo: int = 10**9) -> bool:
    """True se o tamanho do texto (sem espaços nas pontas) estiver entre mínimo e máximo."""
    return minimo <= len(str(valor or "").strip()) <= maximo


def so_letras(valor) -> bool:
    """True se tiver apenas letras (com acentos) e espaços."""
    return bool(re.fullmatch(r"[A-Za-zÀ-ÿ ]+", str(valor or "").strip()))


def numero_valido(valor) -> bool:
    """True se for número em formato brasileiro (1.234,56) ou simples (1234.56)."""
    t = str(valor or "").strip()
    if not t:
        return False
    return bool(re.fullmatch(r"-?\d{1,3}(\.\d{3})*(,\d+)?", t) or re.fullmatch(r"-?\d+([.,]\d+)?", t))


def cpf_valido(cpf) -> bool:
    """Valida CPF pelos dois dígitos verificadores. Rejeita sequências repetidas (111.111.111-11)."""
    d = apenas_digitos(cpf)
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        dv = (soma * 10) % 11 % 10
        if dv != int(d[n]):
            return False
    return True


def _valor_cnpj(c: str) -> int:
    return ord(c) - 48          # '0'-'9' -> 0-9; 'A' -> 17 ... (regra do CNPJ alfanumérico)


def cnpj_valido(cnpj) -> bool:
    """Valida CNPJ numérico ou alfanumérico (em vigor desde julho de 2026). Os 2 últimos caracteres são sempre dígitos."""
    c = re.sub(r"[^0-9A-Za-z]", "", str(cnpj or "")).upper()
    if len(c) != 14 or not re.fullmatch(r"[0-9A-Z]{12}\d{2}", c) or c == c[0] * 14:
        return False
    for n in (12, 13):
        pesos = [(i % 8) + 2 for i in range(n)][::-1]
        soma = sum(_valor_cnpj(c[i]) * pesos[i] for i in range(n))
        resto = soma % 11
        dv = 0 if resto < 2 else 11 - resto
        if dv != int(c[n]):
            return False
    return True


def email_valido(email) -> bool:
    """Valida o formato básico de e-mail (não confirma que a caixa existe)."""
    return bool(re.fullmatch(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}", str(email or "").strip()))


def telefone_valido(tel) -> bool:
    """Valida telefone brasileiro com DDD: fixo (10 dígitos) ou celular (11 dígitos, começando em 9). Aceita +55."""
    d = apenas_digitos(tel)
    if d.startswith("55") and len(d) in (12, 13):
        d = d[2:]
    if len(d) not in (10, 11) or not (11 <= int(d[:2]) <= 99):
        return False
    if len(d) == 11:
        return d[2] == "9"
    return d[2] in "2345"


def cep_valido(cep) -> bool:
    """CEP com 8 dígitos e que não seja zerado."""
    d = apenas_digitos(cep)
    return len(d) == 8 and d != "0" * 8


def placa_valida(placa) -> bool:
    """Placa antiga (ABC-1234) ou Mercosul (ABC1D23)."""
    p = re.sub(r"[^0-9A-Za-z]", "", str(placa or "")).upper()
    return bool(re.fullmatch(r"[A-Z]{3}\d{4}", p) or re.fullmatch(r"[A-Z]{3}\d[A-Z]\d{2}", p))


def cartao_valido(numero) -> bool:
    """Valida número de cartão pelo algoritmo de Luhn (13 a 19 dígitos)."""
    d = apenas_digitos(numero)
    if not 13 <= len(d) <= 19:
        return False
    soma = 0
    for i, ch in enumerate(reversed(d)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        soma += n
    return soma % 10 == 0


def dv_modulo11_nfe(base43: str) -> int:
    """Dígito verificador (módulo 11, pesos 2 a 9) da chave de acesso da NF-e."""
    pesos = [2, 3, 4, 5, 6, 7, 8, 9]
    soma = sum(int(c) * pesos[i % 8] for i, c in enumerate(reversed(base43)))
    resto = soma % 11
    return 0 if resto < 2 else 11 - resto


def chave_nfe_valida(chave) -> bool:
    """Valida a chave de acesso de 44 dígitos (NF-e, NFC-e, CT-e) pelo dígito verificador."""
    d = apenas_digitos(chave)
    return len(d) == 44 and dv_modulo11_nfe(d[:43]) == int(d[43])


def ip_valido(ip) -> bool:
    """IPv4 ou IPv6 válido."""
    try:
        ipaddress.ip_address(str(ip).strip())
        return True
    except ValueError:
        return False


def mac_valido(mac) -> bool:
    """Endereço MAC no formato AA:BB:CC:DD:EE:FF ou AA-BB-CC-DD-EE-FF."""
    return bool(re.fullmatch(r"([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}", str(mac or "").strip()))


def url_valida(url, esquemas=("http", "https")) -> bool:
    """URL com esquema permitido e domínio."""
    try:
        u = urlparse(str(url).strip())
        return u.scheme in esquemas and bool(u.netloc)
    except ValueError:
        return False


def data_valida(texto, formato: str = "%d/%m/%Y") -> bool:
    """Data existente no formato dado (padrão dd/mm/aaaa). 31/02/2026 é inválida."""
    try:
        datetime.strptime(str(texto).strip(), formato)
        return True
    except ValueError:
        return False


def senha_forte(senha, minimo: int = 10) -> bool:
    """Senha com tamanho mínimo, maiúscula, minúscula, número e símbolo."""
    s = str(senha or "")
    return (len(s) >= minimo and bool(re.search(r"[a-z]", s)) and bool(re.search(r"[A-Z]", s))
            and bool(re.search(r"\d", s)) and bool(re.search(r"[^A-Za-z0-9]", s)))


UFS = {"AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE",
       "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO"}


def uf_valida(uf) -> bool:
    """Sigla de estado brasileiro válida."""
    return str(uf or "").strip().upper() in UFS


def chave_pix_valida(chave) -> bool:
    """Chave Pix: CPF, CNPJ, e-mail, telefone (+55...) ou chave aleatória (UUID)."""
    from .pix import tipo_chave_pix
    return tipo_chave_pix(chave) is not None
