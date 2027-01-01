"""Contas de usuário padrão de qualquer sistema: cadastro, login, sessão, troca e recuperação de senha, segundo fator e auditoria.

    from agfsdev.banco import Banco
    from agfsdev.contas import Contas, enviar_console
    contas = Contas(Banco("sistema.db"), sistema="Cesta Boa", enviar=enviar_console, pimenta=SEGREDO_DO_AMBIENTE)
    contas.cadastrar("ana", "ana@exemplo.com.br", "Abacate#2026x", nome="Ana Souza")
    sessao = contas.entrar("ana", "Abacate#2026x")            # {'token': ..., 'login': 'ana', 'perfil': 'usuario', ...}
    contas.validar_sessao(sessao["token"])
    contas.solicitar_recuperacao("ana@exemplo.com.br")        # envia um código de 8 caracteres por e-mail (30 minutos, uso único)
    contas.redefinir_senha("ana@exemplo.com.br", "K7QM-2XDF", "Outra#Senha-2026")

O que o código faz por segurança:
- Senha só como hash (PBKDF2-SHA256, 600 mil iterações) e, se você der a `pimenta`, misturada a um segredo que NÃO fica no banco.
- Política de senha (tamanho, senha comum, sequência, dados pessoais) e histórico: não reaproveita as últimas senhas.
- Mensagem única "Usuário ou senha incorretos", com tempo parecido para usuário inexistente (não revela quem tem conta).
- Bloqueio da conta após 5 erros seguidos (15 minutos). Erros contam também para o código do segundo fator.
- Recuperação: o pedido responde sempre igual (exista a conta ou não); código aleatório de 8 caracteres guardado só como hash;
  vale 30 minutos, uma vez, e queima depois de 5 tentativas erradas; no máximo 3 pedidos por hora por conta. Redefinir encerra todas as sessões.
- Sessões com token aleatório guardado só como hash, com validade. Troca de senha encerra as outras sessões.
- Segundo fator TOTP (aplicativo autenticador) com códigos de reserva (uso único) e proteção contra reuso do mesmo código.
- Nada de senha, código ou token vai para a auditoria.

Limites (leia): só SQLite é testado; o e-mail depende do SEU servidor SMTP; o limite de tentativas é por conta, não por IP (use o proxy ou
a API para isso); não há login social (Google etc.), WebAuthn/passkeys nem detecção de dispositivo; o código de recuperação por e-mail é
tão seguro quanto a caixa de e-mail da pessoa. Não é uma certificação nem um parecer jurídico (LGPD): consulte um profissional.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import time
from typing import Callable

from .banco import Banco, ErroDeDados
from .seguranca import hash_senha, verificar_senha
from .senhas import politica_senha, precisa_rehash
from .totp import codigo_totp, codigos_de_recuperacao, gerar_segredo, uri_otpauth
from .validacao import email_valido

LOGIN_OK = re.compile(r"^[a-z0-9][a-z0-9_.-]{2,31}$")
ALFABETO_CODIGO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"      # sem 0/O, 1/I/L: não confunde ao digitar
MSG_LOGIN = "Usuário ou senha incorretos."


class ErroConta(ValueError):
    """Dado inválido ou operação recusada. `codigo` identifica o caso (para a tela escolher o texto); a mensagem já é amigável."""

    def __init__(self, mensagem: str, codigo: str = "invalido", problemas: list[str] | None = None):
        super().__init__(mensagem)
        self.codigo, self.problemas = codigo, problemas or []


class ErroLogin(Exception):
    """Login recusado. A mensagem é sempre a mesma, de propósito."""

    def __init__(self, mensagem: str = MSG_LOGIN, codigo: str = "login"):
        super().__init__(mensagem)
        self.codigo = codigo


class Requer2FA(ErroLogin):
    """A senha está certa, mas falta o código do segundo fator. A tela deve pedir o código e chamar entrar() de novo."""

    def __init__(self):
        super().__init__("Informe o código do aplicativo autenticador.", "requer_2fa")


def enviar_console(destino: str, assunto: str, texto: str) -> None:
    """Enviador para DESENVOLVIMENTO: imprime a mensagem no terminal em vez de mandar e-mail. Nunca use em produção."""
    print(f"\n--- E-MAIL (simulado) para {destino} ---\nAssunto: {assunto}\n{texto}\n--- fim ---")


def enviador_smtp(servidor: str, porta: int, usuario: str, senha: str, remetente: str, seguranca: str = "starttls") -> Callable[[str, str, str], None]:
    """Cria o `enviar` que manda e-mail de verdade pelo seu servidor SMTP (usa agfsdev.comunicacao). A senha do SMTP deve vir do ambiente ou do Cofre."""
    from .comunicacao import enviar_email, montar_email

    def enviar(destino: str, assunto: str, texto: str) -> None:
        enviar_email(servidor, porta, usuario, senha, montar_email(remetente, destino, assunto, texto), seguranca=seguranca)
    return enviar


def _sha(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _hash_token(tipo: str, conta_id: int, valor: str) -> str:
    """Só o hash do token vai para o banco. Sessão é achada só pelo token (256 bits aleatórios); códigos curtos dependem também da conta."""
    return _sha(f"sessao:{valor}") if tipo == "sessao" else _sha(f"{tipo}:{conta_id}:{valor}")


class Contas:
    """Gestor de contas sobre um Banco SQLite. Cria as tabelas agfs_* sozinho (não mexe no `user_version` do seu banco)."""

    def __init__(self, banco: Banco, *, sistema: str = "Sistema", enviar: Callable[[str, str, str], None] | None = None,
                 pimenta: str | bytes | None = None, auditoria=None, relogio: Callable[[], float] = time.time,
                 iteracoes: int = 600_000, minimo_senha: int = 10, max_falhas: int = 5, bloqueio_s: int = 900,
                 validade_recuperacao_s: int = 1800, validade_sessao_s: int = 8 * 3600, exigir_confirmacao_email: bool = False,
                 historico: int = 5, validade_senha_dias: int | None = None):
        if pimenta is not None and len(pimenta) < 16:
            raise ValueError("A pimenta deve ter pelo menos 16 caracteres (use um segredo do ambiente).")
        self.banco, self.sistema, self._enviar, self.auditoria, self._agora = banco, sistema, enviar, auditoria, relogio
        self._pimenta = pimenta.encode() if isinstance(pimenta, str) else pimenta
        self.iteracoes, self.minimo_senha, self.max_falhas, self.bloqueio_s = iteracoes, minimo_senha, max_falhas, bloqueio_s
        self.validade_recuperacao_s, self.validade_sessao_s = validade_recuperacao_s, validade_sessao_s
        self.exigir_confirmacao_email, self.historico, self.validade_senha_dias = exigir_confirmacao_email, historico, validade_senha_dias
        self._falso = hash_senha("senha-falsa-para-igualar-o-tempo", iteracoes)
        self._criar_tabelas()

    # ---------------------------------------------------------------- infraestrutura
    def _criar_tabelas(self) -> None:
        with self.banco.transacao():
            self.banco.executar("""CREATE TABLE IF NOT EXISTS agfs_contas (
                id INTEGER PRIMARY KEY AUTOINCREMENT, login TEXT NOT NULL UNIQUE, email TEXT NOT NULL UNIQUE, nome TEXT NOT NULL DEFAULT '',
                perfil TEXT NOT NULL DEFAULT 'usuario', senha_hash TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1,
                email_confirmado INTEGER NOT NULL DEFAULT 0, falhas INTEGER NOT NULL DEFAULT 0, bloqueado_ate REAL NOT NULL DEFAULT 0,
                senha_alterada_em REAL NOT NULL, criado_em REAL NOT NULL, ultimo_login REAL,
                totp_segredo TEXT, totp_ativo INTEGER NOT NULL DEFAULT 0, totp_ultimo TEXT NOT NULL DEFAULT '')""")
            self.banco.executar("""CREATE TABLE IF NOT EXISTS agfs_tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT, conta_id INTEGER NOT NULL REFERENCES agfs_contas(id) ON DELETE CASCADE,
                tipo TEXT NOT NULL, hash TEXT NOT NULL, criado_em REAL NOT NULL, expira_em REAL NOT NULL,
                usado_em REAL, tentativas INTEGER NOT NULL DEFAULT 0)""")
            self.banco.executar("CREATE INDEX IF NOT EXISTS agfs_tokens_hash ON agfs_tokens(hash)")
            self.banco.executar("CREATE INDEX IF NOT EXISTS agfs_tokens_conta ON agfs_tokens(conta_id, tipo)")
            self.banco.executar("""CREATE TABLE IF NOT EXISTS agfs_senhas_antigas (
                conta_id INTEGER NOT NULL REFERENCES agfs_contas(id) ON DELETE CASCADE, hash TEXT NOT NULL, em REAL NOT NULL)""")

    def _auditar(self, usuario: str, acao: str, detalhe: str = "") -> None:
        if self.auditoria is not None:
            try:
                self.auditoria.registrar(usuario or "-", acao, detalhe)
            except Exception:       # noqa: BLE001 - falha na auditoria não pode derrubar o login
                pass

    def _pre(self, senha: str) -> str:
        if self._pimenta is None:
            return senha
        return base64.b64encode(hmac.new(self._pimenta, senha.encode("utf-8"), hashlib.sha256).digest()).decode("ascii")

    def _hash(self, senha: str) -> str:
        return hash_senha(self._pre(senha), self.iteracoes)

    def _conferir(self, senha: str, armazenado: str) -> bool:
        return verificar_senha(self._pre(senha), armazenado)

    def _achar(self, identificador: str) -> dict | None:
        ident = (identificador or "").strip().lower()
        if not ident or len(ident) > 254:
            return None
        linhas = self.banco.consultar("SELECT * FROM agfs_contas WHERE login = ? OR email = ?", (ident, ident))
        return linhas[0] if linhas else None

    @staticmethod
    def _publica(c: dict) -> dict:
        return {"id": c["id"], "login": c["login"], "email": c["email"], "nome": c["nome"], "perfil": c["perfil"], "ativo": bool(c["ativo"]),
                "email_confirmado": bool(c["email_confirmado"]), "totp_ativo": bool(c["totp_ativo"]), "criado_em": c["criado_em"],
                "ultimo_login": c["ultimo_login"]}

    def _mandar(self, destino: str, assunto: str, texto: str) -> None:
        if self._enviar is None:
            raise RuntimeError("Configure o parâmetro enviar= (enviador_smtp ou enviar_console) para enviar e-mails.")
        self._enviar(destino, f"[{self.sistema}] {assunto}", texto)

    def _novo_token(self, conta_id: int, tipo: str, validade_s: float, valor: str | None = None) -> str:
        valor = valor or secrets.token_urlsafe(32)
        agora = self._agora()
        self.banco.executar("INSERT INTO agfs_tokens (conta_id, tipo, hash, criado_em, expira_em) VALUES (?,?,?,?,?)",
                            (conta_id, tipo, _hash_token(tipo, conta_id, valor), agora, agora + validade_s))
        return valor

    def _gastar_token(self, conta_id: int, tipo: str, valor: str) -> bool:
        """Consome o token se existir, não tiver vencido nem sido usado. Uma só vez."""
        agora = self._agora()
        n = self.banco.executar("UPDATE agfs_tokens SET usado_em = ? WHERE conta_id = ? AND tipo = ? AND hash = ? AND usado_em IS NULL AND expira_em > ?",
                                (agora, conta_id, tipo, _hash_token(tipo, conta_id, valor), agora))
        return n == 1

    # ---------------------------------------------------------------- cadastro
    def validar_cadastro(self, login: str, email: str, senha: str, nome: str = "") -> list[str]:
        """Todos os problemas do formulário de uma vez (para a tela mostrar). Lista vazia = pode cadastrar."""
        ps = []
        if not LOGIN_OK.match((login or "").strip().lower()):
            ps.append("Usuário: 3 a 32 caracteres, só letras minúsculas, números, ponto, hífen e sublinhado.")
        if not email_valido((email or "").strip()):
            ps.append("E-mail inválido.")
        ps.extend(politica_senha(senha, login or "", email or "", nome or "", self.minimo_senha))
        return ps

    def cadastrar(self, login: str, email: str, senha: str, nome: str = "", perfil: str = "usuario") -> dict:
        """Cria a conta. Se `exigir_confirmacao_email`, manda o código de confirmação e a conta só entra depois de confirmar."""
        login, email, nome = (login or "").strip().lower(), (email or "").strip().lower(), (nome or "").strip()[:120]
        problemas = self.validar_cadastro(login, email, senha, nome)
        if problemas:
            raise ErroConta("Corrija os dados do cadastro.", "cadastro_invalido", problemas)
        agora = self._agora()
        try:
            with self.banco.transacao():
                if self.banco.consultar("SELECT 1 FROM agfs_contas WHERE login = ? OR email = ?", (login, email)):
                    raise ErroConta("Este usuário ou e-mail já está cadastrado.", "duplicado")
                h = self._hash(senha)
                cid = self.banco.inserir_sql(
                    "INSERT INTO agfs_contas (login, email, nome, perfil, senha_hash, email_confirmado, senha_alterada_em, criado_em) VALUES (?,?,?,?,?,?,?,?)",
                    (login, email, nome, perfil, h, 0 if self.exigir_confirmacao_email else 1, agora, agora))
                self.banco.executar("INSERT INTO agfs_senhas_antigas (conta_id, hash, em) VALUES (?,?,?)", (cid, h, agora))
        except ErroDeDados as erro:
            raise ErroConta("Este usuário ou e-mail já está cadastrado.", "duplicado") from erro
        self._auditar(login, "conta.cadastrada")
        if self.exigir_confirmacao_email:
            self._enviar_confirmacao(cid, email, nome or login)
        return self._publica(self.banco.consultar("SELECT * FROM agfs_contas WHERE id = ?", (cid,))[0])

    def _enviar_confirmacao(self, cid: int, email: str, nome: str) -> None:
        codigo = self._codigo_legivel()
        self._novo_token(cid, "confirmacao", 2 * 24 * 3600, codigo)
        self._mandar(email, "Confirme seu e-mail",
                     f"Olá, {nome}!\n\nSeu código de confirmação é: {codigo}\nEle vale por 2 dias.\n\nSe você não criou esta conta, ignore esta mensagem.")

    def confirmar_email(self, identificador: str, codigo: str) -> dict:
        """Confirma o e-mail com o código recebido. O código aceita letras minúsculas e o traço."""
        c = self._achar(identificador)
        cod = self._limpar_codigo(codigo)
        if not c or not self._tentar_codigo(c["id"], "confirmacao", cod):
            raise ErroConta("Código inválido ou vencido.", "codigo_invalido")
        self.banco.executar("UPDATE agfs_contas SET email_confirmado = 1 WHERE id = ?", (c["id"],))
        self._auditar(c["login"], "conta.email_confirmado")
        return self._publica(self.banco.consultar("SELECT * FROM agfs_contas WHERE id = ?", (c["id"],))[0])

    def reenviar_confirmacao(self, identificador: str) -> None:
        """Reenvia o código. Responde sempre igual (não revela se a conta existe)."""
        c = self._achar(identificador)
        if c and c["ativo"] and not c["email_confirmado"] and self._pode_pedir(c["id"], "confirmacao"):
            self._enviar_confirmacao(c["id"], c["email"], c["nome"] or c["login"])

    # ---------------------------------------------------------------- códigos de uso único
    @staticmethod
    def _codigo_legivel(n: int = 8) -> str:
        bruto = "".join(secrets.choice(ALFABETO_CODIGO) for _ in range(n))
        return f"{bruto[:4]}-{bruto[4:]}"

    @staticmethod
    def _limpar_codigo(codigo: str) -> str:
        return re.sub(r"[^A-Z0-9]", "", (codigo or "").upper())

    def _pode_pedir(self, cid: int, tipo: str, maximo: int = 3, janela_s: int = 3600) -> bool:
        n = self.banco.consultar("SELECT COUNT(*) AS n FROM agfs_tokens WHERE conta_id = ? AND tipo = ? AND criado_em > ?",
                                 (cid, tipo, self._agora() - janela_s))[0]["n"]
        return n < maximo

    def _tentar_codigo(self, cid: int, tipo: str, codigo_limpo: str) -> bool:
        """Confere um código guardado como `XXXX-XXXX`; 5 erros queimam os códigos pendentes dessa conta."""
        with self.banco.transacao():
            pendentes = self.banco.consultar("SELECT id, tentativas FROM agfs_tokens WHERE conta_id = ? AND tipo = ? AND usado_em IS NULL AND expira_em > ?",
                                             (cid, tipo, self._agora()))
            if not pendentes:
                return False
            if any(p["tentativas"] >= 5 for p in pendentes):
                return False
            formatado = f"{codigo_limpo[:4]}-{codigo_limpo[4:]}" if len(codigo_limpo) == 8 else codigo_limpo
            if self._gastar_token(cid, tipo, formatado):
                return True
            self.banco.executar("UPDATE agfs_tokens SET tentativas = tentativas + 1 WHERE conta_id = ? AND tipo = ? AND usado_em IS NULL", (cid, tipo))
            return False

    # ---------------------------------------------------------------- login e sessão
    def entrar(self, identificador: str, senha: str, codigo_2fa: str | None = None, validade_s: int | None = None) -> dict:
        """Entra com usuário (ou e-mail) e senha. Levanta ErroLogin (mensagem única) ou Requer2FA (falta o código do segundo fator)."""
        c = self._achar(identificador)
        agora = self._agora()
        if c is None:
            verificar_senha(self._pre(senha or ""), self._falso)         # gasta o mesmo tempo
            self._auditar((identificador or "")[:40], "login.falha", "desconhecido")
            raise ErroLogin()
        if not c["ativo"] or c["bloqueado_ate"] > agora:
            verificar_senha(self._pre(senha or ""), self._falso)
            self._auditar(c["login"], "login.recusado", "bloqueada" if c["ativo"] else "desativada")
            raise ErroLogin(codigo="bloqueada" if c["ativo"] else "desativada")
        if not self._conferir(senha or "", c["senha_hash"]):
            self._registrar_falha(c)
            raise ErroLogin()
        if c["totp_ativo"]:
            if not codigo_2fa:
                raise Requer2FA()
            if not self._conferir_2fa(c, codigo_2fa):
                self._registrar_falha(c)
                raise ErroLogin()
        if not c["email_confirmado"]:
            raise ErroConta("Confirme seu e-mail antes de entrar. Use o código que enviamos.", "email_nao_confirmado")
        novo_hash = self._hash(senha) if precisa_rehash(c["senha_hash"], self.iteracoes) else None
        with self.banco.transacao():
            self.banco.executar("UPDATE agfs_contas SET falhas = 0, bloqueado_ate = 0, ultimo_login = ?, senha_hash = COALESCE(?, senha_hash) WHERE id = ?",
                                (agora, novo_hash, c["id"]))
            token = self._novo_token(c["id"], "sessao", validade_s or self.validade_sessao_s)
        self._auditar(c["login"], "login.ok")
        vencida = bool(self.validade_senha_dias and (agora - c["senha_alterada_em"]) > self.validade_senha_dias * 86400)
        return {"token": "s." + token, "login": c["login"], "perfil": c["perfil"], "nome": c["nome"],
                "expira_em": agora + (validade_s or self.validade_sessao_s), "precisa_trocar_senha": vencida}

    def _registrar_falha(self, c: dict) -> None:
        falhas = c["falhas"] + 1
        bloquear = self._agora() + self.bloqueio_s if falhas >= self.max_falhas else 0
        self.banco.executar("UPDATE agfs_contas SET falhas = ?, bloqueado_ate = ? WHERE id = ?", (0 if bloquear else falhas, bloquear, c["id"]))
        self._auditar(c["login"], "login.bloqueio" if bloquear else "login.falha")

    def validar_sessao(self, token: str) -> dict:
        """Confere o token da sessão e devolve a conta (sem dados secretos). Levanta ErroLogin se inválido ou vencido."""
        if not isinstance(token, str) or not token.startswith("s."):
            raise ErroLogin("Sessão inválida.", "sessao")
        valor = token[2:]
        agora = self._agora()
        linhas = self.banco.consultar(
            "SELECT c.* FROM agfs_tokens t JOIN agfs_contas c ON c.id = t.conta_id WHERE t.tipo = 'sessao' AND t.hash = ? AND t.usado_em IS NULL AND t.expira_em > ? AND c.ativo = 1",
            (_hash_token("sessao", 0, valor), agora))
        if not linhas:
            raise ErroLogin("Sessão inválida ou vencida. Entre novamente.", "sessao")
        return self._publica(linhas[0])

    def sair(self, token: str) -> None:
        """Encerra esta sessão."""
        try:
            c = self.validar_sessao(token)
        except ErroLogin:
            return
        self.banco.executar("UPDATE agfs_tokens SET usado_em = ? WHERE tipo = 'sessao' AND hash = ? AND usado_em IS NULL", (self._agora(), _hash_token("sessao", 0, token[2:])))
        self._auditar(c["login"], "sessao.encerrada")

    def sair_de_todos(self, login: str) -> None:
        """Encerra todas as sessões da conta (todos os aparelhos)."""
        c = self._achar(login)
        if c:
            self._encerrar_sessoes(c["id"])
            self._auditar(c["login"], "sessao.todas_encerradas")

    def _encerrar_sessoes(self, cid: int) -> None:
        self.banco.executar("UPDATE agfs_tokens SET usado_em = ? WHERE conta_id = ? AND tipo = 'sessao' AND usado_em IS NULL", (self._agora(), cid))

    # ---------------------------------------------------------------- troca e recuperação de senha
    def _checar_nova_senha(self, c: dict, nova: str) -> None:
        problemas = politica_senha(nova, c["login"], c["email"], c["nome"], self.minimo_senha)
        antigas = self.banco.consultar("SELECT hash FROM agfs_senhas_antigas WHERE conta_id = ? ORDER BY em DESC LIMIT ?", (c["id"], self.historico))
        if any(self._conferir(nova, a["hash"]) for a in antigas):
            problemas.append(f"Não reutilize nenhuma das suas últimas {self.historico} senhas.")
        if problemas:
            raise ErroConta("A nova senha não atende à política.", "senha_fraca", problemas)

    def _gravar_senha(self, c: dict, nova: str) -> None:
        agora, h = self._agora(), self._hash(nova)
        with self.banco.transacao():
            self.banco.executar("UPDATE agfs_contas SET senha_hash = ?, senha_alterada_em = ?, falhas = 0, bloqueado_ate = 0 WHERE id = ?", (h, agora, c["id"]))
            self.banco.executar("INSERT INTO agfs_senhas_antigas (conta_id, hash, em) VALUES (?,?,?)", (c["id"], h, agora))
            self.banco.executar("DELETE FROM agfs_senhas_antigas WHERE conta_id = ? AND rowid NOT IN (SELECT rowid FROM agfs_senhas_antigas WHERE conta_id = ? ORDER BY em DESC LIMIT ?)",
                                (c["id"], c["id"], max(self.historico, 1) + 1))
            self._encerrar_sessoes(c["id"])

    def alterar_senha(self, login: str, atual: str, nova: str) -> None:
        """Troca a senha de quem já está logado. Exige a senha atual. Encerra todas as sessões (a pessoa entra de novo)."""
        c = self._achar(login)
        if c is None or not c["ativo"] or not self._conferir(atual or "", c["senha_hash"]):
            if c is not None:
                self._registrar_falha(c)
            raise ErroConta("A senha atual está incorreta.", "senha_atual")
        self._checar_nova_senha(c, nova)
        self._gravar_senha(c, nova)
        self._auditar(c["login"], "senha.alterada")
        self._avisar_troca(c)

    def _avisar_troca(self, c: dict) -> None:
        if self._enviar is None:
            return
        try:
            self._mandar(c["email"], "Sua senha foi alterada",
                         f"Olá, {c['nome'] or c['login']}.\n\nA senha da sua conta foi alterada. Se não foi você, use \"Esqueci a senha\" agora "
                         "e avise o suporte.")
        except Exception:       # noqa: BLE001 - o aviso é cortesia; não pode desfazer a troca
            pass

    def solicitar_recuperacao(self, identificador: str) -> None:
        """Pede a recuperação. SEMPRE devolve None e demora parecido, exista a conta ou não: a tela deve dizer "se a conta existir, enviamos um código"."""
        if self._enviar is None:
            raise RuntimeError("Configure o parâmetro enviar= (enviador_smtp ou enviar_console) para enviar e-mails.")
        c = self._achar(identificador)
        if c and c["ativo"] and self._pode_pedir(c["id"], "recuperacao"):
            codigo = self._codigo_legivel()
            self._novo_token(c["id"], "recuperacao", self.validade_recuperacao_s, codigo)
            self._auditar(c["login"], "senha.recuperacao_pedida")
            try:
                self._mandar(c["email"], "Recuperação de senha",
                             f"Olá, {c['nome'] or c['login']}!\n\nSeu código para criar uma nova senha é: {codigo}\n"
                             f"Ele vale por {self.validade_recuperacao_s // 60} minutos e só pode ser usado uma vez.\n\n"
                             "Se você não pediu, ignore esta mensagem: sua senha continua a mesma.")
            except RuntimeError:
                raise
            except Exception:       # noqa: BLE001 - falha de e-mail não pode revelar se a conta existe
                self._auditar(c["login"], "senha.recuperacao_email_falhou")
        elif c is None:
            self._gastar_tempo()

    def _gastar_tempo(self) -> None:
        verificar_senha("x", self._falso)

    def redefinir_senha(self, identificador: str, codigo: str, nova: str) -> None:
        """Define a nova senha com o código recebido por e-mail. Encerra todas as sessões e desbloqueia a conta."""
        c = self._achar(identificador)
        if c is None or not c["ativo"]:
            self._gastar_tempo()
            raise ErroConta("Código inválido ou vencido.", "codigo_invalido")
        self._checar_nova_senha(c, nova)            # antes de gastar o código: erro de política não queima o código
        if not self._tentar_codigo(c["id"], "recuperacao", self._limpar_codigo(codigo)):
            self._auditar(c["login"], "senha.recuperacao_codigo_errado")
            raise ErroConta("Código inválido ou vencido.", "codigo_invalido")
        self._gravar_senha(c, nova)
        self.banco.executar("UPDATE agfs_tokens SET usado_em = ? WHERE conta_id = ? AND tipo = 'recuperacao' AND usado_em IS NULL", (self._agora(), c["id"]))
        self._auditar(c["login"], "senha.redefinida")
        self._avisar_troca(c)

    # ---------------------------------------------------------------- segundo fator (TOTP)
    def iniciar_2fa(self, login: str) -> dict:
        """Gera o segredo e o endereço otpauth:// (vire QR code com agfsdev.documentos/qrcode). Só vale depois de confirmar_2fa()."""
        c = self._achar(login)
        if c is None:
            raise ErroConta("Conta não encontrada.", "inexistente")
        if c["totp_ativo"]:
            raise ErroConta("O segundo fator já está ativo.", "2fa_ativo")
        segredo = gerar_segredo()
        self.banco.executar("UPDATE agfs_contas SET totp_segredo = ?, totp_ultimo = '' WHERE id = ?", (segredo, c["id"]))
        return {"segredo": segredo, "uri": uri_otpauth(segredo, c["email"], self.sistema)}

    def confirmar_2fa(self, login: str, codigo: str) -> list[str]:
        """Liga o segundo fator se o código do aplicativo estiver certo. Devolve os códigos de reserva: MOSTRE UMA VEZ e peça que guardem."""
        c = self._achar(login)
        if c is None or not c["totp_segredo"] or c["totp_ativo"] or not self._totp_ok(c, codigo, gravar=False):
            raise ErroConta("Código incorreto. Confira a hora do celular e tente de novo.", "codigo_invalido")
        reservas = codigos_de_recuperacao(8)
        with self.banco.transacao():
            self.banco.executar("UPDATE agfs_contas SET totp_ativo = 1 WHERE id = ?", (c["id"],))
            self.banco.executar("DELETE FROM agfs_tokens WHERE conta_id = ? AND tipo = 'reserva'", (c["id"],))
            for r in reservas:
                self._novo_token(c["id"], "reserva", 10 * 365 * 86400, r)
        self._auditar(c["login"], "2fa.ativado")
        return reservas

    def desativar_2fa(self, login: str, senha: str) -> None:
        """Desliga o segundo fator. Exige a senha."""
        c = self._achar(login)
        if c is None or not self._conferir(senha or "", c["senha_hash"]):
            raise ErroConta("Senha incorreta.", "senha_atual")
        with self.banco.transacao():
            self.banco.executar("UPDATE agfs_contas SET totp_ativo = 0, totp_segredo = NULL WHERE id = ?", (c["id"],))
            self.banco.executar("DELETE FROM agfs_tokens WHERE conta_id = ? AND tipo = 'reserva'", (c["id"],))
        self._auditar(c["login"], "2fa.desativado")

    def _totp_ok(self, c: dict, codigo: str, gravar: bool = True) -> bool:
        cod = re.sub(r"\D", "", codigo or "")
        if len(cod) != 6 or not c["totp_segredo"]:
            return False
        agora = self._agora()
        valido = any(hmac.compare_digest(codigo_totp(c["totp_segredo"], agora + d * 30), cod) for d in (-1, 0, 1))
        if not valido or cod == c["totp_ultimo"]:          # o mesmo código não vale duas vezes
            return False
        if gravar:
            self.banco.executar("UPDATE agfs_contas SET totp_ultimo = ? WHERE id = ?", (cod, c["id"]))
        return True

    def _conferir_2fa(self, c: dict, codigo: str) -> bool:
        if self._totp_ok(c, codigo):
            return True
        limpo = re.sub(r"[^A-Za-z0-9]", "", codigo or "").upper()
        if len(limpo) < 6:
            return False
        candidatos = []
        for base in (codigo.strip(), limpo, f"{limpo[:4]}-{limpo[4:]}", f"{limpo[:5]}-{limpo[5:]}"):
            for variante in (base, base.lower(), base.upper()):
                if variante not in candidatos:
                    candidatos.append(variante)
        for formato in candidatos:
            if self._gastar_token(c["id"], "reserva", formato):
                self._auditar(c["login"], "2fa.reserva_usada")
                return True
        return False

    # ---------------------------------------------------------------- gestão (para a tela de administração)
    def obter(self, login: str) -> dict:
        c = self._achar(login)
        if c is None:
            raise ErroConta("Conta não encontrada.", "inexistente")
        return self._publica(c)

    def listar(self, busca: str = "", limite: int = 100, deslocamento: int = 0) -> list[dict]:
        like = f"%{(busca or '').strip().lower().replace('%', '').replace('_', '')}%"
        linhas = self.banco.consultar("SELECT * FROM agfs_contas WHERE login LIKE ? OR email LIKE ? OR lower(nome) LIKE ? ORDER BY login LIMIT ? OFFSET ?",
                                      (like, like, like, max(1, min(int(limite), 500)), max(0, int(deslocamento))))
        return [self._publica(c) for c in linhas]

    def definir_ativo(self, login: str, ativo: bool, por: str = "-") -> None:
        """Desativa ou reativa uma conta. Desativar encerra as sessões. Contas não são apagadas (a auditoria precisa do histórico)."""
        c = self._achar(login)
        if c is None:
            raise ErroConta("Conta não encontrada.", "inexistente")
        self.banco.executar("UPDATE agfs_contas SET ativo = ?, falhas = 0, bloqueado_ate = 0 WHERE id = ?", (1 if ativo else 0, c["id"]))
        if not ativo:
            self._encerrar_sessoes(c["id"])
        self._auditar(por, "conta.reativada" if ativo else "conta.desativada", c["login"])

    def definir_perfil(self, login: str, perfil: str, por: str = "-") -> None:
        c = self._achar(login)
        if c is None:
            raise ErroConta("Conta não encontrada.", "inexistente")
        self.banco.executar("UPDATE agfs_contas SET perfil = ? WHERE id = ?", (perfil, c["id"]))
        self._auditar(por, "conta.perfil_alterado", f"{c['login']}:{perfil}")

    def desbloquear(self, login: str, por: str = "-") -> None:
        c = self._achar(login)
        if c is None:
            raise ErroConta("Conta não encontrada.", "inexistente")
        self.banco.executar("UPDATE agfs_contas SET falhas = 0, bloqueado_ate = 0 WHERE id = ?", (c["id"],))
        self._auditar(por, "conta.desbloqueada", c["login"])

    def limpar_vencidos(self) -> int:
        """Apaga tokens vencidos ou usados há mais de 30 dias. Rode de vez em quando (por exemplo, ao iniciar o sistema)."""
        agora = self._agora()
        return self.banco.executar("DELETE FROM agfs_tokens WHERE expira_em < ? OR (usado_em IS NOT NULL AND usado_em < ?)", (agora - 30 * 86400, agora - 30 * 86400))

    def verificador(self) -> Callable[[str, str], bool]:
        """Adaptador para o DialogoLogin do Qt: devolve (usuario, senha) -> bool. Não serve para contas com segundo fator (use JanelaAcesso)."""
        def conferir(usuario: str, senha: str) -> bool:
            try:
                self.entrar(usuario, senha)
                return True
            except (ErroLogin, ErroConta):
                return False
        return conferir
