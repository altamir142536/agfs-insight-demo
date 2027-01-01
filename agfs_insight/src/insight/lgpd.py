"""LGPD: minimização do documento (CPF/CNPJ). O número inteiro NUNCA é gravado: guardamos só uma versão mascarada (para exibir)
e um hash com segredo (para detectar duplicidade sem poder reverter)."""
from __future__ import annotations
import hashlib
import hmac
import re

from agfsdev.validacao import cnpj_valido, cpf_valido


def so_digitos(doc) -> str:
    return re.sub(r"\D", "", str(doc or ""))


def tipo_do_documento(doc) -> str | None:
    """'cpf' ou 'cnpj' se o número for válido (dígitos verificadores corretos); senão None."""
    d = so_digitos(doc)
    if len(d) == 11 and cpf_valido(d):
        return "cpf"
    if len(d) == 14 and cnpj_valido(d):
        return "cnpj"
    return None


def mascarar(doc) -> str:
    """CPF: ***.456.789-**   CNPJ: **.***.678/0001-**  (só o miolo aparece)."""
    d = so_digitos(doc)
    if len(d) == 11:
        return f"***.{d[3:6]}.{d[6:9]}-**"
    if len(d) == 14:
        return f"**.***.{d[5:8]}/{d[8:12]}-**"
    return "***"


def hash_documento(doc, segredo: str) -> str:
    """HMAC-SHA256 do número (só dígitos) com o segredo da instalação. Sem o segredo, não dá para testar CPFs 'de cabeça'."""
    return hmac.new(segredo.encode(), so_digitos(doc).encode(), hashlib.sha256).hexdigest()[:32]
