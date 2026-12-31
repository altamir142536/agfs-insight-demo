"""Banco de dados com SQLite: transações, migrações versionadas e um repositório CRUD seguro.

    from agfsdev.banco import Banco, Repositorio
    banco = Banco("loja.db")
    clientes = Repositorio(banco, "clientes", {"nome": "TEXT", "cpf": "TEXT", "compras": "REAL"}, obrigatorias=["nome"], unicas=["cpf"])
    clientes.criar_tabela()
    novo = clientes.inserir({"nome": "Ana", "cpf": "52998224725"})

Só SQLite é suportado e testado. Para PostgreSQL ou MySQL, use SQLAlchemy ou o driver do banco no seu projeto.
Nomes de tabela e de coluna vêm do seu código; os valores sempre vão por parâmetro (?), nunca juntados ao texto do SQL.
"""
from __future__ import annotations
import re
import sqlite3
import threading
from contextlib import contextmanager

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
TIPOS = {"TEXT", "INTEGER", "REAL"}
RESERVADAS = {"id", "criado_em"}


class ErroDeDados(ValueError):
    """Dado inválido: coluna desconhecida, campo obrigatório ausente etc."""


class ConflitoDeDados(ErroDeDados):
    """Violação de unicidade ou de restrição do banco."""


class RegistroNaoEncontrado(LookupError):
    """Não existe registro com esse id."""


class ErroMigracao(RuntimeError):
    """Falha ao aplicar uma migração, ou banco mais novo que o programa."""


def _nome_ok(nome: str) -> str:
    if not isinstance(nome, str) or not _IDENT.match(nome):
        raise ValueError(f"Nome inválido: {nome!r}. Use letras, números e _, começando por letra.")
    return nome


class Banco:
    """Conexão SQLite segura para uso com várias threads (por exemplo, dentro do FastAPI)."""

    def __init__(self, caminho: str = ":memory:"):
        self.caminho = caminho
        self._con = sqlite3.connect(caminho, check_same_thread=False, isolation_level=None)   # autocommit; as transações são explícitas
        self._con.row_factory = sqlite3.Row
        self._con.execute("PRAGMA foreign_keys = ON")
        if caminho != ":memory:":
            self._con.execute("PRAGMA journal_mode = WAL")
        self._trava = threading.RLock()
        self._nivel = 0

    def fechar(self) -> None:
        """Fecha a conexão."""
        with self._trava:
            self._con.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.fechar()

    @contextmanager
    def transacao(self):
        """Tudo dentro do bloco vale ou não vale: se der erro, desfaz tudo. Blocos aninhados participam da mesma transação."""
        with self._trava:
            externa = self._nivel == 0
            if externa:
                self._con.execute("BEGIN IMMEDIATE")
            self._nivel += 1
            try:
                yield self
            except BaseException:
                self._nivel -= 1
                if externa:
                    self._con.execute("ROLLBACK")
                raise
            else:
                self._nivel -= 1
                if externa:
                    self._con.execute("COMMIT")

    def executar(self, sql: str, params: tuple | dict = ()) -> int:
        """INSERT, UPDATE, DELETE ou DDL com parâmetros. Devolve as linhas afetadas."""
        with self._trava:
            return self._con.execute(sql, params).rowcount

    def inserir_sql(self, sql: str, params: tuple | dict = ()) -> int:
        """Executa um INSERT e devolve o id criado."""
        with self._trava:
            return self._con.execute(sql, params).lastrowid

    def consultar(self, sql: str, params: tuple | dict = ()) -> list[dict]:
        """SELECT que devolve uma lista de dicionários."""
        with self._trava:
            return [dict(l) for l in self._con.execute(sql, params).fetchall()]

    def versao(self) -> int:
        """Número da última migração aplicada (0 = banco novo)."""
        with self._trava:
            return self._con.execute("PRAGMA user_version").fetchone()[0]

    def migrar(self, migracoes: list[str]) -> int:
        """Aplica, em ordem, só as migrações que faltam. Cada item é um texto SQL (pode ter vários comandos).

        Nunca mude uma migração já entregue: acrescente uma nova no fim da lista. Devolve a versão final.
        """
        with self._trava:
            atual = self.versao()
            if atual > len(migracoes):
                raise ErroMigracao(f"O banco está na versão {atual}, mas o programa conhece só {len(migracoes)}. Atualize o programa.")
            for numero, sql in enumerate(migracoes, start=1):
                if numero <= atual:
                    continue
                try:
                    self._con.executescript(f"BEGIN IMMEDIATE;\n{sql}\n;PRAGMA user_version = {int(numero)};\nCOMMIT;")
                except sqlite3.Error as erro:
                    if self._con.in_transaction:
                        self._con.execute("ROLLBACK")
                    raise ErroMigracao(f"Migração {numero} falhou e foi desfeita: {erro}") from erro
            return self.versao()


class Repositorio:
    """CRUD de uma tabela, com nomes de coluna conferidos contra uma lista fixa."""

    def __init__(self, banco: Banco, tabela: str, colunas: dict[str, str], obrigatorias: list[str] | tuple = (), unicas: list[str] | tuple = ()):
        self.banco = banco
        self.tabela = _nome_ok(tabela)
        self.colunas: dict[str, str] = {}
        for nome, tipo in colunas.items():
            _nome_ok(nome)
            if nome in RESERVADAS:
                raise ValueError(f"A coluna {nome!r} é reservada pela biblioteca.")
            if tipo.upper() not in TIPOS:
                raise ValueError(f"Tipo {tipo!r} não suportado. Use {sorted(TIPOS)}.")
            self.colunas[nome] = tipo.upper()
        desconhecidas = (set(obrigatorias) | set(unicas)) - set(self.colunas)
        if desconhecidas:
            raise ValueError(f"Colunas desconhecidas em obrigatorias/unicas: {sorted(desconhecidas)}")
        self.obrigatorias = tuple(obrigatorias)
        self.unicas = tuple(unicas)

    def criar_tabela(self) -> None:
        """Cria a tabela se ela ainda não existir. Para mudar uma tabela depois, use Banco.migrar."""
        defs = ["id INTEGER PRIMARY KEY AUTOINCREMENT"]
        for nome, tipo in self.colunas.items():
            defs.append(f"{nome} {tipo}" + (" NOT NULL" if nome in self.obrigatorias else "") + (" UNIQUE" if nome in self.unicas else ""))
        defs.append("criado_em TEXT NOT NULL DEFAULT (datetime('now'))")
        self.banco.executar(f"CREATE TABLE IF NOT EXISTS {self.tabela} ({', '.join(defs)})")

    def _conferir(self, dados: dict, completo: bool) -> dict:
        if not isinstance(dados, dict):
            raise ErroDeDados("Os dados devem ser um dicionário.")
        desconhecidas = set(dados) - set(self.colunas)
        if desconhecidas:
            raise ErroDeDados(f"Campos desconhecidos: {sorted(desconhecidas)}")
        if completo:
            faltam = [c for c in self.obrigatorias if dados.get(c) in (None, "")]
            if faltam:
                raise ErroDeDados(f"Campos obrigatórios ausentes: {faltam}")
        return dados

    def _executar(self, sql: str, params: tuple):
        try:
            return self.banco.executar(sql, params)
        except sqlite3.IntegrityError as erro:
            raise ConflitoDeDados("Valor repetido em campo único, ou campo obrigatório vazio.") from erro

    def inserir(self, dados: dict) -> dict:
        """Insere um registro e devolve o registro criado, já com id e criado_em."""
        dados = self._conferir(dados, completo=True)
        cols = list(dados)
        try:
            if cols:
                marcas = ", ".join("?" for _ in cols)
                novo_id = self.banco.inserir_sql(f"INSERT INTO {self.tabela} ({', '.join(cols)}) VALUES ({marcas})", tuple(dados.values()))
            else:
                novo_id = self.banco.inserir_sql(f"INSERT INTO {self.tabela} DEFAULT VALUES")
        except sqlite3.IntegrityError as erro:
            raise ConflitoDeDados("Valor repetido em campo único, ou campo obrigatório vazio.") from erro
        return self.obter(novo_id)

    def obter(self, id_: int) -> dict:
        """Devolve o registro ou levanta RegistroNaoEncontrado."""
        linhas = self.banco.consultar(f"SELECT * FROM {self.tabela} WHERE id = ?", (int(id_),))
        if not linhas:
            raise RegistroNaoEncontrado(f"Não existe registro {id_} em {self.tabela}.")
        return linhas[0]

    def _filtro(self, filtros: dict | None) -> tuple[str, tuple]:
        filtros = filtros or {}
        validos = set(self.colunas) | {"id"}
        desconhecidas = set(filtros) - validos
        if desconhecidas:
            raise ErroDeDados(f"Filtro em campo desconhecido: {sorted(desconhecidas)}")
        if not filtros:
            return "", ()
        return " WHERE " + " AND ".join(f"{c} = ?" for c in filtros), tuple(filtros.values())

    def listar(self, filtros: dict | None = None, limite: int = 50, deslocamento: int = 0, ordenar_por: str = "id", decrescente: bool = False) -> list[dict]:
        """Lista com filtros de igualdade, paginação (limite máximo 1000) e ordenação por coluna conhecida."""
        if ordenar_por not in set(self.colunas) | {"id", "criado_em"}:
            raise ErroDeDados(f"Ordenação por campo desconhecido: {ordenar_por!r}")
        onde, params = self._filtro(filtros)
        limite = max(1, min(int(limite), 1000))
        deslocamento = max(0, int(deslocamento))
        sql = f"SELECT * FROM {self.tabela}{onde} ORDER BY {ordenar_por} {'DESC' if decrescente else 'ASC'} LIMIT ? OFFSET ?"
        return self.banco.consultar(sql, params + (limite, deslocamento))

    def contar(self, filtros: dict | None = None) -> int:
        """Conta registros, com os mesmos filtros de igualdade do listar."""
        onde, params = self._filtro(filtros)
        return self.banco.consultar(f"SELECT COUNT(*) AS n FROM {self.tabela}{onde}", params)[0]["n"]

    def atualizar(self, id_: int, dados: dict) -> dict:
        """Atualiza só os campos enviados. Devolve o registro novo."""
        self.obter(id_)
        dados = self._conferir(dados, completo=False)
        if dados:
            for c in self.obrigatorias:
                if c in dados and dados[c] in (None, ""):
                    raise ErroDeDados(f"Campo obrigatório não pode ficar vazio: {c}")
            self._executar(f"UPDATE {self.tabela} SET {', '.join(f'{c} = ?' for c in dados)} WHERE id = ?", tuple(dados.values()) + (int(id_),))
        return self.obter(id_)

    def remover(self, id_: int) -> None:
        """Apaga o registro ou levanta RegistroNaoEncontrado."""
        if self._executar(f"DELETE FROM {self.tabela} WHERE id = ?", (int(id_),)) == 0:
            raise RegistroNaoEncontrado(f"Não existe registro {id_} em {self.tabela}.")
