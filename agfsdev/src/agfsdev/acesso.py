"""Perfis e permissões (quem pode o quê) e trilha de auditoria (quem fez o quê, e quando), com selo contra adulteração."""
from __future__ import annotations
import functools
import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timezone


class PermissaoNegada(PermissionError):
    """Levantada quando o usuário não tem a permissão exigida."""


class Perfis:
    """Mapa de perfis para permissões. Use '*' para tudo e 'modulo.*' para todas as ações de um módulo.

        perfis = Perfis({'admin': ['*'], 'caixa': ['venda.criar', 'venda.ver'], 'gerente': ['venda.*', 'relatorio.ver']})
        perfis.pode('caixa', 'venda.criar')  # True"""

    def __init__(self, mapa: dict[str, list[str]]):
        self.mapa = {k: set(v) for k, v in mapa.items()}

    def pode(self, perfil: str, permissao: str) -> bool:
        """Diz se o perfil tem a permissão."""
        p = self.mapa.get(perfil, set())
        return "*" in p or permissao in p or (permissao.split(".")[0] + ".*") in p

    def exigir(self, perfil: str, permissao: str) -> None:
        """Levanta PermissaoNegada se o perfil não tem a permissão."""
        if not self.pode(perfil, permissao):
            raise PermissaoNegada(f"O perfil '{perfil}' não tem a permissão '{permissao}'.")


def exigir_permissao(perfis: Perfis, permissao: str, obter_perfil):
    """Decorador: só executa a função se `obter_perfil()` (função sua) tiver a permissão."""
    def deco(fn):
        @functools.wraps(fn)
        def envolta(*a, **k):
            perfis.exigir(obter_perfil(), permissao)
            return fn(*a, **k)
        return envolta
    return deco


class Auditoria:
    """Registro de eventos em SQLite, encadeados por hash: alterar ou apagar uma linha antiga quebra a corrente.

    Use `conferir()` para acusar. Não grave dados pessoais completos no detalhe (use mascarar_cpf etc.)."""

    def __init__(self, caminho: str = "auditoria.db"):
        self.con = sqlite3.connect(caminho, check_same_thread=False)      # usável por várias threads (ex.: FastAPI); a trava abaixo mantém a corrente íntegra
        self._trava = threading.RLock()
        self.con.execute("CREATE TABLE IF NOT EXISTS auditoria (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                         "quando TEXT, usuario TEXT, acao TEXT, detalhe TEXT, anterior TEXT, selo TEXT)")
        self.con.commit()

    @staticmethod
    def _selo(anterior: str, quando: str, usuario: str, acao: str, detalhe: str) -> str:
        return hashlib.sha256("|".join([anterior, quando, usuario, acao, detalhe]).encode()).hexdigest()

    def registrar(self, usuario: str, acao: str, detalhe: str | dict = "") -> int:
        """Grava um evento e devolve o número dele."""
        if isinstance(detalhe, dict):
            detalhe = json.dumps(detalhe, ensure_ascii=False, sort_keys=True)
        with self._trava:
            ult = self.con.execute("SELECT selo FROM auditoria ORDER BY id DESC LIMIT 1").fetchone()
            anterior = ult[0] if ult else ""
            quando = datetime.now(timezone.utc).isoformat(timespec="seconds")
            cur = self.con.execute("INSERT INTO auditoria (quando, usuario, acao, detalhe, anterior, selo) VALUES (?,?,?,?,?,?)",
                                   (quando, usuario, acao, detalhe, anterior, self._selo(anterior, quando, usuario, acao, detalhe)))
            self.con.commit()
            return cur.lastrowid

    def listar(self, usuario: str | None = None, limite: int = 100) -> list[dict]:
        """Lista os eventos mais recentes (opcionalmente de um usuário)."""
        sql, args = "SELECT id, quando, usuario, acao, detalhe FROM auditoria", ()
        if usuario:
            sql, args = sql + " WHERE usuario = ?", (usuario,)
        linhas = self.con.execute(sql + " ORDER BY id DESC LIMIT ?", args + (limite,)).fetchall()
        return [dict(zip(("id", "quando", "usuario", "acao", "detalhe"), r)) for r in linhas]

    def conferir(self) -> list[int]:
        """Devolve os números dos eventos cuja corrente de hash está quebrada (lista vazia = íntegro).

        Apagar só o último evento não é detectável sem uma cópia externa do último selo."""
        quebrados, anterior = [], ""
        linhas = self.con.execute("SELECT id, quando, usuario, acao, detalhe, anterior, selo FROM auditoria ORDER BY id")
        for i, q, u, a, d, ant, selo in linhas:
            if ant != anterior or selo != self._selo(ant, q, u, a, d):
                quebrados.append(i)
            anterior = selo
        return quebrados

    def ultimo_selo(self) -> str:
        """Selo do último evento: guarde uma cópia fora do banco para detectar também a remoção das últimas linhas."""
        r = self.con.execute("SELECT selo FROM auditoria ORDER BY id DESC LIMIT 1").fetchone()
        return r[0] if r else ""

    def fechar(self) -> None:
        """Fecha o banco."""
        self.con.close()
