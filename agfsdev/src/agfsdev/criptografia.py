"""Criptografia de uso diário: dados, arquivos, cofre de segredos e assinatura de textos.

    from agfsdev import criptografia as c
    pacote = c.criptografar_bytes(b"segredo", "minha senha longa")
    c.descriptografar_bytes(pacote, "minha senha longa")          # b"segredo"
    c.criptografar_arquivo("contrato.pdf", "contrato.pdf.agfs", "minha senha longa")
    cofre = c.Cofre("cofre.agfs", "senha do cofre"); cofre.guardar("smtp", "senha-do-email"); cofre.obter("smtp")
    token = c.assinar_texto("ana@x.com", chave, validade_s=1800); c.verificar_assinatura(token, chave)

Como funciona: a senha vira uma chave com scrypt (lento de propósito, 32 MB de memória) e os dados são cifrados com AES-256-GCM,
que também detecta qualquer alteração. Cada pacote tem sal e nonce novos. Sem a senha não há como recuperar o conteúdo.
Limites: o arquivo inteiro é lido na memória (máximo de 256 MB); não é um sistema de chaves de empresa (HSM, KMS); não protege
um computador já infectado nem uma senha fraca. Requer o pacote `cryptography`.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import struct
import tempfile
import time
from pathlib import Path

MAGICO = b"AGFSENC1"
CUSTO_PADRAO = 15            # scrypt N = 2**15 (uso de memória ~32 MB)
CUSTO_MIN, CUSTO_MAX = 10, 17     # faixa aceita ao abrir um pacote (evita pacote malicioso pedir gigabytes de memória)
MAX_BYTES = 256 * 1024 * 1024
_CABECALHO = struct.Struct(">8sBBB16s12s")        # magia, custo, r, p, sal, nonce
_ERRO_ABRIR = "Senha incorreta ou arquivo corrompido."


def comparar_seguro(a: str | bytes, b: str | bytes) -> bool:
    """Compara dois valores em tempo constante (para tokens, códigos e assinaturas)."""
    a = a.encode() if isinstance(a, str) else a
    b = b.encode() if isinstance(b, str) else b
    return hmac.compare_digest(a, b)


def derivar_chave(senha: str, sal: bytes, tamanho: int = 32, custo: int = CUSTO_PADRAO) -> bytes:
    """Transforma uma senha em chave binária com scrypt. O mesmo (senha, sal, custo) dá sempre a mesma chave."""
    if not senha:
        raise ValueError("A senha não pode ser vazia.")
    if not CUSTO_MIN <= custo <= CUSTO_MAX:
        raise ValueError(f"Custo fora da faixa {CUSTO_MIN}-{CUSTO_MAX}.")
    return hashlib.scrypt(senha.encode("utf-8"), salt=sal, n=2 ** custo, r=8, p=1, dklen=tamanho, maxmem=256 * 1024 * 1024)


def criptografar_bytes(dados: bytes, senha: str, custo: int = CUSTO_PADRAO) -> bytes:
    """Cifra `dados` com a senha (scrypt + AES-256-GCM). O resultado é um pacote autocontido."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if len(dados) > MAX_BYTES:
        raise ValueError("Dados grandes demais (limite de 256 MB).")
    sal, nonce = os.urandom(16), os.urandom(12)
    cab = _CABECALHO.pack(MAGICO, custo, 8, 1, sal, nonce)
    return cab + AESGCM(derivar_chave(senha, sal, custo=custo)).encrypt(nonce, dados, cab)


def descriptografar_bytes(pacote: bytes, senha: str) -> bytes:
    """Abre um pacote de criptografar_bytes. Levanta ValueError se a senha estiver errada ou o pacote tiver sido alterado."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if len(pacote) < _CABECALHO.size + 16:
        raise ValueError(_ERRO_ABRIR)
    magia, custo, r, p, sal, nonce = _CABECALHO.unpack(pacote[:_CABECALHO.size])
    if magia != MAGICO or (r, p) != (8, 1) or not CUSTO_MIN <= custo <= CUSTO_MAX:
        raise ValueError(_ERRO_ABRIR)
    try:
        return AESGCM(derivar_chave(senha, sal, custo=custo)).decrypt(nonce, pacote[_CABECALHO.size:], pacote[:_CABECALHO.size])
    except InvalidTag as erro:
        raise ValueError(_ERRO_ABRIR) from erro


def criptografar_texto_agfs(texto: str, senha: str, custo: int = CUSTO_PADRAO) -> str:
    """Como criptografar_bytes, mas texto para texto (base64 seguro para guardar em banco, JSON ou e-mail)."""
    return base64.urlsafe_b64encode(criptografar_bytes(texto.encode("utf-8"), senha, custo)).decode("ascii")


def descriptografar_texto_agfs(token: str, senha: str) -> str:
    """Desfaz criptografar_texto_agfs."""
    try:
        bruto = base64.urlsafe_b64decode(token.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as erro:
        raise ValueError(_ERRO_ABRIR) from erro
    return descriptografar_bytes(bruto, senha).decode("utf-8")


def escrever_atomico(destino: str | Path, conteudo: bytes) -> None:
    """Grava em arquivo temporário e troca de nome no fim: nunca deixa um arquivo pela metade."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=destino.parent, prefix=".agfs-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(conteudo)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, destino)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def criptografar_arquivo(origem: str, destino: str, senha: str, custo: int = CUSTO_PADRAO) -> str:
    """Cifra um arquivo inteiro. Não apaga a origem (apague você, depois de conferir que consegue abrir o destino)."""
    if Path(origem).resolve() == Path(destino).resolve():
        raise ValueError("Origem e destino devem ser arquivos diferentes.")
    tamanho = Path(origem).stat().st_size
    if tamanho > MAX_BYTES:
        raise ValueError("Arquivo grande demais (limite de 256 MB).")
    escrever_atomico(destino, criptografar_bytes(Path(origem).read_bytes(), senha, custo))
    return str(destino)


def descriptografar_arquivo(origem: str, destino: str, senha: str) -> str:
    """Abre um arquivo criado por criptografar_arquivo. Com senha errada, não cria o destino."""
    if Path(origem).resolve() == Path(destino).resolve():
        raise ValueError("Origem e destino devem ser arquivos diferentes.")
    if Path(origem).stat().st_size > MAX_BYTES + 1024:
        raise ValueError("Arquivo grande demais.")
    escrever_atomico(destino, descriptografar_bytes(Path(origem).read_bytes(), senha))
    return str(destino)


# ---------------------------------------------------------------- assinatura de textos (tokens, links, convites)
def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _desb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def assinar_texto(texto: str, chave: str | bytes, validade_s: int | None = None, agora: float | None = None) -> str:
    """Assina um texto com HMAC-SHA256 e, se pedido, uma validade. O texto fica legível por quem tiver o token: assinar não é cifrar."""
    k = chave.encode() if isinstance(chave, str) else chave
    if len(k) < 16:
        raise ValueError("A chave de assinatura deve ter pelo menos 16 bytes.")
    expira = int((agora if agora is not None else time.time()) + validade_s) if validade_s else 0
    corpo = f"{_b64(texto.encode('utf-8'))}.{expira}"
    return f"{corpo}.{_b64(hmac.new(k, corpo.encode(), hashlib.sha256).digest())}"


def verificar_assinatura(token: str, chave: str | bytes, agora: float | None = None) -> str:
    """Devolve o texto original se a assinatura for válida e não tiver vencido. Senão levanta ValueError (sempre a mesma mensagem)."""
    k = chave.encode() if isinstance(chave, str) else chave
    try:
        corpo, _, mac = token.rpartition(".")
        texto_b64, expira_s = corpo.split(".")
        esperado = _b64(hmac.new(k, corpo.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(esperado, mac):
            raise ValueError
        expira = int(expira_s)
        if expira and (agora if agora is not None else time.time()) > expira:
            raise ValueError
        return _desb64(texto_b64).decode("utf-8")
    except (ValueError, TypeError, UnicodeDecodeError, base64.binascii.Error) as erro:
        raise ValueError("Assinatura inválida ou vencida.") from erro


def mascarar(texto: str, visiveis: int = 4, caractere: str = "*") -> str:
    """Esconde o começo e mostra só os últimos `visiveis` caracteres. Ex.: '1234567890' -> '******7890'."""
    texto = str(texto or "")
    if visiveis <= 0 or len(texto) <= visiveis:
        return caractere * len(texto)
    return caractere * (len(texto) - visiveis) + texto[-visiveis:]


class Cofre:
    """Arquivo cifrado com vários segredos (senhas de e-mail, chaves de API, tokens).

        with Cofre("cofre.agfs", "senha do cofre") as c:
            c.guardar("smtp", "xyz"); print(c.obter("smtp")); print(c.nomes())
    Cada gravação reescreve o arquivo inteiro de forma atômica. Dois programas ao mesmo tempo no mesmo cofre: o último a gravar vence.
    """

    def __init__(self, caminho: str, senha: str, custo: int = CUSTO_PADRAO):
        self.caminho, self._senha, self._custo = Path(caminho), senha, custo
        self._dados: dict[str, str] = {}
        if self.caminho.exists():
            self._dados = json.loads(descriptografar_bytes(self.caminho.read_bytes(), senha).decode("utf-8"))
        else:
            self._gravar()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._dados.clear()

    def _gravar(self) -> None:
        escrever_atomico(self.caminho, criptografar_bytes(json.dumps(self._dados, ensure_ascii=False).encode("utf-8"), self._senha, self._custo))

    def guardar(self, nome: str, valor: str) -> None:
        if not nome or not isinstance(valor, str):
            raise ValueError("Informe um nome e um valor em texto.")
        self._dados[nome] = valor
        self._gravar()

    def obter(self, nome: str, padrao: str | None = None) -> str | None:
        return self._dados.get(nome, padrao)

    def remover(self, nome: str) -> bool:
        if nome in self._dados:
            del self._dados[nome]
            self._gravar()
            return True
        return False

    def nomes(self) -> list[str]:
        return sorted(self._dados)

    def trocar_senha(self, nova: str) -> None:
        """Passa a cifrar com outra senha (o arquivo é regravado)."""
        if not nova:
            raise ValueError("A senha não pode ser vazia.")
        self._senha = nova
        self._gravar()
