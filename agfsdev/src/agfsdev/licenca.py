"""Licenciamento offline de software: você emite uma licença assinada; o programa do cliente confere com a chave pública.

A chave PRIVADA fica só com você. O programa leva apenas a chave PÚBLICA. Isto desencoraja cópia casual e permite prazo e máquina;
não impede um usuário determinado de alterar o próprio programa. Para controle forte, combine com validação em servidor."""
from __future__ import annotations
import base64
import hashlib
import json
import platform
import uuid
from datetime import date

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def gerar_par_de_chaves() -> tuple[str, str]:
    """Cria (chave_privada, chave_publica) em texto. Guarde a privada em cofre; embuta a pública no programa."""
    pk = Ed25519PrivateKey.generate()
    priv = pk.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    pub = pk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return _b64(priv), _b64(pub)


def identificador_da_maquina() -> str:
    """Identificador estável (hash) desta máquina. Muda se a placa de rede ou o nome do computador mudarem."""
    bruto = f"{uuid.getnode()}|{platform.node()}|{platform.system()}"
    return hashlib.sha256(bruto.encode()).hexdigest()[:16].upper()


def emitir_licenca(chave_privada: str, cliente: str, validade: date | None = None, maquina: str | None = None, recursos: list[str] | None = None) -> str:
    """Gera o texto da licença (assinado). `maquina` amarra ao identificador da máquina; `validade` define o último dia de uso."""
    dados = {"cliente": cliente, "validade": validade.isoformat() if validade else None, "maquina": maquina, "recursos": recursos or []}
    corpo = json.dumps(dados, sort_keys=True, ensure_ascii=False).encode()
    assinatura = Ed25519PrivateKey.from_private_bytes(_unb64(chave_privada)).sign(corpo)
    return _b64(corpo) + "." + _b64(assinatura)


def validar_licenca(texto: str, chave_publica: str, hoje: date | None = None, maquina: str | None = None) -> dict:
    """Confere assinatura, prazo e máquina. Devolve {'ok': bool, 'motivo': str, 'dados': dict}."""
    try:
        corpo_b64, ass_b64 = texto.strip().split(".")
        corpo = _unb64(corpo_b64)
        Ed25519PublicKey.from_public_bytes(_unb64(chave_publica)).verify(_unb64(ass_b64), corpo)
        dados = json.loads(corpo)
    except (ValueError, InvalidSignature):
        return {"ok": False, "motivo": "Licença inválida ou adulterada.", "dados": {}}
    hoje = hoje or date.today()
    if dados.get("validade") and hoje > date.fromisoformat(dados["validade"]):
        return {"ok": False, "motivo": f"Licença vencida em {dados['validade']}.", "dados": dados}
    if dados.get("maquina") and dados["maquina"] != (maquina or identificador_da_maquina()):
        return {"ok": False, "motivo": "Licença emitida para outro computador.", "dados": dados}
    return {"ok": True, "motivo": "Licença válida.", "dados": dados}
