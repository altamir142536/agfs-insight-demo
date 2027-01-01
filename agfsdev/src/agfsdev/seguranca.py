"""Segurança: hash de senha, criptografia de texto, tokens e hash de arquivo."""
from __future__ import annotations
import base64
import hashlib
import hmac
import os
import secrets
import string


def hash_senha(senha: str, iteracoes: int = 600_000) -> str:
    """Gera o hash seguro (PBKDF2-SHA256 com sal aleatório). Guarde o texto devolvido no banco, nunca a senha."""
    sal = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", senha.encode(), sal, iteracoes)
    return f"pbkdf2_sha256${iteracoes}${base64.b64encode(sal).decode()}${base64.b64encode(h).decode()}"


def verificar_senha(senha: str, armazenado: str) -> bool:
    """Confere a senha contra o hash guardado, em tempo constante."""
    try:
        _, it, sal, h = armazenado.split("$")
        novo = hashlib.pbkdf2_hmac("sha256", senha.encode(), base64.b64decode(sal), int(it))
        return hmac.compare_digest(novo, base64.b64decode(h))
    except Exception:
        return False


def gerar_senha(tamanho: int = 16) -> str:
    """Senha aleatória forte (letras, números e símbolos)."""
    alfabeto = string.ascii_letters + string.digits + "!@#$%&*?-_"
    while True:
        s = "".join(secrets.choice(alfabeto) for _ in range(tamanho))
        if any(c.islower() for c in s) and any(c.isupper() for c in s) and any(c.isdigit() for c in s) and any(c in "!@#$%&*?-_" for c in s):
            return s


def gerar_token(bytes_: int = 32) -> str:
    """Token aleatório seguro para URLs e APIs."""
    return secrets.token_urlsafe(bytes_)


def _chave(senha: str, sal: bytes) -> bytes:
    return base64.urlsafe_b64encode(hashlib.pbkdf2_hmac("sha256", senha.encode(), sal, 390_000, 32))


def criptografar_texto(texto: str, senha: str) -> str:
    """Criptografa texto com senha (Fernet/AES). O resultado é texto seguro para guardar ou enviar."""
    from cryptography.fernet import Fernet
    sal = os.urandom(16)
    return base64.urlsafe_b64encode(sal + Fernet(_chave(senha, sal)).encrypt(texto.encode())).decode()


def descriptografar_texto(token: str, senha: str) -> str:
    """Desfaz criptografar_texto. Levanta ValueError se a senha estiver errada."""
    from cryptography.fernet import Fernet, InvalidToken
    bruto = base64.urlsafe_b64decode(token.encode())
    sal, dados = bruto[:16], bruto[16:]
    try:
        return Fernet(_chave(senha, sal)).decrypt(dados).decode()
    except InvalidToken as e:
        raise ValueError("Senha incorreta ou dado corrompido.") from e


def hash_arquivo(caminho: str, algoritmo: str = "sha256") -> str:
    """Hash do conteúdo de um arquivo (para conferir integridade)."""
    h = hashlib.new(algoritmo)
    with open(caminho, "rb") as f:
        while bloco := f.read(1 << 20):
            h.update(bloco)
    return h.hexdigest()
