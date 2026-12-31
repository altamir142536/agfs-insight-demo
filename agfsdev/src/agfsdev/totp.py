"""Verificação em duas etapas (2FA) com códigos de 6 dígitos que mudam a cada 30 segundos (TOTP, RFC 6238).
Compatível com Google Authenticator, Microsoft Authenticator, Authy e similares."""
from __future__ import annotations
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote


def gerar_segredo(bytes_: int = 20) -> str:
    """Cria o segredo (texto base32) que será guardado no servidor e mostrado ao usuário uma única vez, em QR Code."""
    return base64.b32encode(secrets.token_bytes(bytes_)).decode().rstrip("=")


def codigo_totp(segredo: str, instante: float | None = None, digitos: int = 6, passo: int = 30, algoritmo: str = "sha1") -> str:
    """Calcula o código de uso único do instante informado (padrão: agora)."""
    chave = base64.b32decode(segredo.upper() + "=" * (-len(segredo) % 8))
    contador = int((time.time() if instante is None else instante) // passo)
    h = hmac.new(chave, struct.pack(">Q", contador), getattr(hashlib, algoritmo)).digest()
    i = h[-1] & 0x0F
    n = (struct.unpack(">I", h[i:i + 4])[0] & 0x7FFFFFFF) % (10 ** digitos)
    return str(n).zfill(digitos)


def totp_valido(segredo: str, codigo: str, janela: int = 1, instante: float | None = None, digitos: int = 6) -> bool:
    """Confere o código digitado, aceitando `janela` passos de tolerância para cada lado (relógios levemente diferentes)."""
    agora = time.time() if instante is None else instante
    codigo = (codigo or "").strip().replace(" ", "")
    return any(hmac.compare_digest(codigo_totp(segredo, agora + k * 30, digitos), codigo) for k in range(-janela, janela + 1))


def uri_otpauth(segredo: str, conta: str, emissor: str) -> str:
    """Monta o endereço otpauth:// que o aplicativo autenticador lê pelo QR Code."""
    return f"otpauth://totp/{quote(emissor)}:{quote(conta)}?secret={segredo}&issuer={quote(emissor)}"


def codigos_de_recuperacao(qtd: int = 8) -> list[str]:
    """Gera códigos de recuperação de uso único (guarde apenas o hash deles)."""
    return [f"{secrets.token_hex(2)}-{secrets.token_hex(2)}" for _ in range(qtd)]
