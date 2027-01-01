"""Dados e arquivos: CSV, JSON, Excel, SQLite, backup e log."""
from __future__ import annotations
import csv
import json
import logging
import shutil
import sqlite3
import zipfile
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path


def ler_csv(caminho: str, separador: str | None = None) -> list[dict]:
    """Lê CSV como lista de dicionários, detectando ; ou , e a codificação (UTF-8 ou Latin-1)."""
    for enc in ("utf-8-sig", "latin-1"):
        try:
            texto = Path(caminho).read_text(encoding=enc)
            break
        except UnicodeDecodeError:
            continue
    if separador is None:
        separador = ";" if texto.splitlines()[0].count(";") >= texto.splitlines()[0].count(",") else ","
    return list(csv.DictReader(texto.splitlines(), delimiter=separador))


def gravar_json(dados, caminho: str) -> str:
    """Grava JSON legível, com acentos preservados."""
    Path(caminho).write_text(json.dumps(dados, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return caminho


def ler_json(caminho: str):
    """Lê um arquivo JSON."""
    return json.loads(Path(caminho).read_text(encoding="utf-8"))


def ler_excel(caminho: str, aba: str | int = 0) -> list[dict]:
    """Lê uma aba do Excel como lista de dicionários (a primeira linha é o cabeçalho)."""
    from openpyxl import load_workbook
    ws = load_workbook(caminho, data_only=True).worksheets[aba] if isinstance(aba, int) else load_workbook(caminho, data_only=True)[aba]
    linhas = list(ws.iter_rows(values_only=True))
    if not linhas:
        return []
    cab = [str(c) for c in linhas[0]]
    return [dict(zip(cab, l)) for l in linhas[1:]]


def conectar_sqlite(caminho: str = ":memory:") -> sqlite3.Connection:
    """Abre um banco SQLite com resultados acessíveis por nome de coluna e chaves estrangeiras ligadas."""
    con = sqlite3.connect(caminho)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def executar_sql(con: sqlite3.Connection, sql: str, params: tuple | dict = ()) -> int:
    """Executa INSERT/UPDATE/DELETE/DDL com parâmetros (nunca monte SQL juntando texto). Devolve linhas afetadas."""
    cur = con.execute(sql, params)
    con.commit()
    return cur.rowcount


def consultar_sql(con: sqlite3.Connection, sql: str, params: tuple | dict = ()) -> list[dict]:
    """Executa SELECT e devolve lista de dicionários."""
    return [dict(l) for l in con.execute(sql, params).fetchall()]


def inserir_dict(con: sqlite3.Connection, tabela: str, dados: dict) -> int:
    """Insere um dicionário como linha. Devolve o id criado. O nome da tabela e das colunas deve vir do seu código, não do usuário."""
    if not tabela.replace("_", "").isalnum() or not all(c.replace("_", "").isalnum() for c in dados):
        raise ValueError("Nome de tabela ou coluna inválido.")
    cols = ", ".join(dados)
    marcas = ", ".join("?" for _ in dados)
    cur = con.execute(f"INSERT INTO {tabela} ({cols}) VALUES ({marcas})", tuple(dados.values()))
    con.commit()
    return cur.lastrowid


def backup_pasta(origem: str, destino_pasta: str, prefixo: str = "backup") -> str:
    """Compacta a pasta em um .zip com data e hora no nome. Devolve o caminho do zip."""
    Path(destino_pasta).mkdir(parents=True, exist_ok=True)
    nome = Path(destino_pasta) / f"{prefixo}_{datetime.now():%Y%m%d_%H%M%S}.zip"
    base, dest = Path(origem).resolve(), Path(destino_pasta).resolve()
    with zipfile.ZipFile(nome, "w", zipfile.ZIP_DEFLATED) as z:
        for f in base.rglob("*"):
            if f.is_file() and dest not in f.resolve().parents:      # não copia a própria pasta de backups para dentro do zip
                z.write(f, f.relative_to(base))
    return str(nome)


def limpar_backups_antigos(pasta: str, manter: int = 7, padrao: str = "backup_*.zip") -> list[str]:
    """Apaga os backups mais antigos, mantendo os `manter` mais recentes. Devolve os apagados."""
    arqs = sorted(Path(pasta).glob(padrao), key=lambda p: p.stat().st_mtime, reverse=True)
    apagar = arqs[manter:]
    for a in apagar:
        a.unlink()
    return [str(a) for a in apagar]


def tamanho_legivel(bytes_: int) -> str:
    """2048 -> '2,0 KB'."""
    v = float(bytes_)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if v < 1024 or u == "TB":
            return (f"{v:.0f} {u}" if u == "B" else f"{v:.1f} {u}".replace(".", ","))
        v /= 1024


def copiar_seguro(origem: str, destino: str) -> str:
    """Copia arquivo sem sobrescrever: se o destino existir, acrescenta (1), (2)... ao nome."""
    d = Path(destino)
    n = 1
    while d.exists():
        d = Path(destino).with_name(f"{Path(destino).stem} ({n}){Path(destino).suffix}")
        n += 1
    shutil.copy2(origem, d)
    return str(d)


def configurar_log(nome: str = "app", pasta: str = "logs", nivel: int = logging.INFO) -> logging.Logger:
    """Cria um log com arquivo rotativo (1 MB x 5) e saída no console, com data e hora em cada linha."""
    Path(pasta).mkdir(parents=True, exist_ok=True)
    log = logging.getLogger(nome)
    if log.handlers:
        return log
    log.setLevel(nivel)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%d/%m/%Y %H:%M:%S")
    for h in (RotatingFileHandler(Path(pasta) / f"{nome}.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8"), logging.StreamHandler()):
        h.setFormatter(fmt)
        log.addHandler(h)
    return log
