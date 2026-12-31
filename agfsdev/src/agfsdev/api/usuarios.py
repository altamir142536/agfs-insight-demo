"""Usuários, senhas, perfis e tokens de acesso para a API.

    from agfsdev.api.usuarios import GestorUsuarios
    from agfsdev.acesso import Perfis
    gestor = GestorUsuarios(banco, segredo=SEGREDO_COM_32_OU_MAIS_CARACTERES, perfis=Perfis({"admin": ["*"], "leitor": ["clientes.ler"]}))
    gestor.criar("ana", "uma-senha-longa-123", "admin")
    token = gestor.autenticar("ana", "uma-senha-longa-123")

Decisões:
- Senha com PBKDF2-SHA256 (agfsdev.seguranca). Nunca guardada nem registrada em claro.
- Token assinado com HMAC-SHA256, com validade. A cada uso confere no banco se o usuário continua ativo e se a "versão" bate;
  trocar a senha, desativar o usuário ou sair invalida todos os tokens dele.
- Mensagem de erro única para usuário inexistente, senha errada e conta bloqueada (não revela quais usuários existem).
- Bloqueio da conta após falhas seguidas (padrão: 5 falhas, 15 minutos).
Limites: sem recuperação de senha por e-mail, sem 2FA nesta camada (veja agfsdev.totp) e sem tokens de renovação.
"""
import base64
import hmac
import hashlib
import json
import re
import secrets
import time
from typing import Optional

from ..acesso import Perfis
from ..banco import Banco, ConflitoDeDados, ErroDeDados
from ..seguranca import hash_senha, verificar_senha

MSG_LOGIN = "Usuário ou senha incorretos, ou conta temporariamente bloqueada."
_LOGIN = re.compile(r"^[a-z0-9_.@-]{3,60}$")


class ErroDeLogin(Exception):
    """Falha de autenticação. A mensagem é genérica de propósito."""


class ErroDeToken(Exception):
    """Token ausente, adulterado, vencido ou revogado."""


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _desb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class GestorUsuarios:
    def __init__(self, banco: Banco, segredo: str, perfis: Optional[Perfis] = None, iteracoes: int = 600_000, validade_s: int = 8 * 3600,
                 max_falhas: int = 5, bloqueio_s: int = 900, tamanho_minimo_senha: int = 10):
        if not isinstance(segredo, str) or len(segredo) < 32:
            raise ValueError("O segredo deve ter pelo menos 32 caracteres. Gere um com agfsdev.seguranca.gerar_token().")
        self.banco = banco
        self._segredo = segredo.encode()
        self.perfis = perfis or Perfis({})
        self.iteracoes, self.validade_s, self.max_falhas, self.bloqueio_s = iteracoes, validade_s, max_falhas, bloqueio_s
        self.tamanho_minimo_senha = tamanho_minimo_senha
        self._hash_falso = hash_senha("senha-falsa-para-igualar-o-tempo", iteracoes)
        banco.executar("CREATE TABLE IF NOT EXISTS usuarios (id INTEGER PRIMARY KEY AUTOINCREMENT, login TEXT NOT NULL UNIQUE, senha_hash TEXT NOT NULL, "
                       "perfil TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1, falhas INTEGER NOT NULL DEFAULT 0, bloqueado_ate REAL NOT NULL DEFAULT 0, "
                       "versao INTEGER NOT NULL DEFAULT 1, criado_em TEXT NOT NULL DEFAULT (datetime('now')))")

    # ----- cadastro -----
    def _conferir_senha(self, login: str, senha: str) -> None:
        if not isinstance(senha, str) or len(senha) < self.tamanho_minimo_senha:
            raise ErroDeDados(f"A senha deve ter pelo menos {self.tamanho_minimo_senha} caracteres.")
        if senha.lower() == login.lower():
            raise ErroDeDados("A senha não pode ser igual ao login.")

    def criar(self, login: str, senha: str, perfil: str) -> dict:
        login = (login or "").strip().lower()
        if not _LOGIN.match(login):
            raise ErroDeDados("Login inválido: use de 3 a 60 caracteres entre letras minúsculas, números e . _ @ -")
        if self.perfis.mapa and perfil not in self.perfis.mapa:
            raise ErroDeDados(f"Perfil desconhecido: {perfil!r}")
        self._conferir_senha(login, senha)
        try:
            self.banco.executar("INSERT INTO usuarios (login, senha_hash, perfil) VALUES (?,?,?)", (login, hash_senha(senha, self.iteracoes), perfil))
        except Exception as erro:
            if "UNIQUE" in str(erro):
                raise ConflitoDeDados("Já existe um usuário com esse login.") from erro
            raise
        return self.obter(login)

    def obter(self, login: str) -> dict:
        """Dados públicos do usuário (sem o hash da senha)."""
        linhas = self.banco.consultar("SELECT id, login, perfil, ativo, criado_em FROM usuarios WHERE login = ?", ((login or "").strip().lower(),))
        if not linhas:
            raise LookupError("Usuário não encontrado.")
        return linhas[0]

    def alterar_senha(self, login: str, nova: str) -> None:
        """Troca a senha e invalida todos os tokens do usuário."""
        self._conferir_senha(login, nova)
        if not self.banco.executar("UPDATE usuarios SET senha_hash = ?, versao = versao + 1, falhas = 0, bloqueado_ate = 0 WHERE login = ?",
                                   (hash_senha(nova, self.iteracoes), login.strip().lower())):
            raise LookupError("Usuário não encontrado.")

    def desativar(self, login: str) -> None:
        """Bloqueia o acesso do usuário agora e invalida os tokens dele."""
        if not self.banco.executar("UPDATE usuarios SET ativo = 0, versao = versao + 1 WHERE login = ?", (login.strip().lower(),)):
            raise LookupError("Usuário não encontrado.")

    def revogar_tokens(self, login: str) -> None:
        """'Sair de todos os aparelhos'."""
        self.banco.executar("UPDATE usuarios SET versao = versao + 1 WHERE login = ?", (login.strip().lower(),))

    # ----- entrada -----
    def autenticar(self, login: str, senha: str) -> str:
        """Devolve um token se login e senha estiverem certos. Senão, ErroDeLogin com mensagem genérica."""
        login = (login or "").strip().lower()
        linhas = self.banco.consultar("SELECT * FROM usuarios WHERE login = ?", (login,))
        usuario = linhas[0] if linhas else None
        agora = time.time()
        # sempre faz um cálculo de hash, para o tempo de resposta não revelar se o usuário existe
        confere = verificar_senha(senha or "", usuario["senha_hash"] if usuario else self._hash_falso)
        if not usuario or not usuario["ativo"] or usuario["bloqueado_ate"] > agora:
            raise ErroDeLogin(MSG_LOGIN)
        if not confere:
            falhas = usuario["falhas"] + 1
            bloqueio = agora + self.bloqueio_s if falhas >= self.max_falhas else 0
            self.banco.executar("UPDATE usuarios SET falhas = ?, bloqueado_ate = ? WHERE id = ?", (0 if bloqueio else falhas, bloqueio, usuario["id"]))
            raise ErroDeLogin(MSG_LOGIN)
        self.banco.executar("UPDATE usuarios SET falhas = 0, bloqueado_ate = 0 WHERE id = ?", (usuario["id"],))
        return self._emitir(usuario)

    def _emitir(self, usuario: dict) -> str:
        carga = {"s": usuario["login"], "p": usuario["perfil"], "v": usuario["versao"], "e": int(time.time()) + self.validade_s, "j": secrets.token_hex(8)}
        corpo = _b64(json.dumps(carga, separators=(",", ":")).encode())
        return f"{corpo}.{_b64(hmac.new(self._segredo, corpo.encode(), hashlib.sha256).digest())}"

    def verificar(self, token: str) -> dict:
        """Confere um token. Devolve {'login', 'perfil', 'sessao', 'expira_em'} ou levanta ErroDeToken."""
        try:
            corpo, assinatura = (token or "").split(".")
            esperado = _b64(hmac.new(self._segredo, corpo.encode(), hashlib.sha256).digest())
            if not hmac.compare_digest(assinatura, esperado):
                raise ErroDeToken("Token inválido.")
            carga = json.loads(_desb64(corpo))
        except ErroDeToken:
            raise
        except Exception as erro:
            raise ErroDeToken("Token inválido.") from erro
        if carga.get("e", 0) < time.time():
            raise ErroDeToken("Token vencido. Entre de novo.")
        linhas = self.banco.consultar("SELECT perfil, ativo, versao FROM usuarios WHERE login = ?", (carga.get("s"),))
        if not linhas or not linhas[0]["ativo"] or linhas[0]["versao"] != carga.get("v"):
            raise ErroDeToken("Token revogado. Entre de novo.")
        return {"login": carga["s"], "perfil": linhas[0]["perfil"], "sessao": carga["j"], "expira_em": carga["e"]}

    def pode(self, identidade: dict, permissao: str) -> bool:
        """O perfil do usuário tem essa permissão? (ex.: 'clientes.criar')"""
        return self.perfis.pode(identidade["perfil"], permissao)
