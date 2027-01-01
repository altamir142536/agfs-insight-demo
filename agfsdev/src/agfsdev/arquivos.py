"""Formatos de arquivo mais comuns: ler, gravar e converter entre eles.

Tabelas (lista de dicionários): CSV, TSV, JSON, JSON Lines, Excel (.xlsx), XML, Markdown, HTML.
Configuração: INI.  Extrato bancário: OFX.  Pacotes: ZIP (com proteção contra arquivos maliciosos).

    linhas = ler_tabela("clientes.csv")                    # detecta o formato pela extensão
    gravar_tabela(linhas, "clientes.xlsx")
    converter_arquivo("extrato.csv", "extrato.json")

Segurança embutida:
- Textos que parecem fórmula (=, +, -, @) são neutralizados ao gravar CSV/Excel (`proteger_formulas=True`).
- XML com DOCTYPE/ENTITY é recusado (ataques de expansão de entidade).
- `descompactar` recusa caminhos fora da pasta de destino ("zip slip") e pacotes gigantes ("zip bomb").
- `escrever_atomico` grava em arquivo temporário e troca no final: nunca deixa um arquivo pela metade.
"""
from __future__ import annotations
import csv
import hashlib
import html
import io
import json
import os
import re
import tempfile
import zipfile
from configparser import ConfigParser
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable
from xml.etree import ElementTree as ET

from .conversoes import decodificar_texto, para_decimal, para_json_seguro

FORMATOS_TABELA = ("csv", "tsv", "txt", "json", "jsonl", "ndjson", "xlsx", "xml", "md", "html", "ofx")


class ArquivoErro(ValueError):
    """Arquivo ilegível, formato não suportado ou conteúdo perigoso."""


# ---------------------------------------------------------------- utilidades
def extensao(caminho: str | Path) -> str:
    return Path(caminho).suffix.lower().lstrip(".")


def hash_arquivo(caminho: str | Path, algoritmo: str = "sha256") -> str:
    """Impressão digital do arquivo (lê em blocos; serve para arquivos grandes)."""
    h = hashlib.new(algoritmo)
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def escrever_atomico(caminho: str | Path, conteudo: bytes | str, codificacao: str = "utf-8") -> str:
    """Grava em arquivo temporário na mesma pasta e troca no final (os.replace). Se falhar, o arquivo antigo continua intacto."""
    destino = Path(caminho)
    destino.parent.mkdir(parents=True, exist_ok=True)
    dados = conteudo if isinstance(conteudo, bytes) else conteudo.encode(codificacao)
    fd, tmp = tempfile.mkstemp(dir=destino.parent, prefix=destino.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(dados)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, destino)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return str(destino)


_MAGICOS = [(b"%PDF-", "pdf"), (b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpg"), (b"GIF8", "gif"), (b"SQLite format 3\x00", "sqlite"),
            (b"\x1f\x8b", "gz"), (b"Rar!", "rar"), (b"7z\xbc\xaf\x27\x1c", "7z"), (b"MZ", "exe"), (b"\x7fELF", "elf")]


def detectar_formato(origem: str | Path | bytes) -> str:
    """Descobre o formato pelo CONTEÚDO (não pela extensão): pdf, png, jpg, gif, zip, xlsx, docx, pptx, sqlite, gz, json, xml, html, csv ou texto.
    Devolve 'desconhecido' para binário não reconhecido. Útil para não confiar na extensão enviada por um usuário."""
    if isinstance(origem, (bytes, bytearray)):
        inicio = bytes(origem[:4096])
        nomes = None
        if inicio.startswith(b"PK"):
            try:
                with zipfile.ZipFile(io.BytesIO(bytes(origem))) as z:
                    nomes = z.namelist()
            except zipfile.BadZipFile:
                nomes = []
    else:
        with open(origem, "rb") as f:
            inicio = f.read(4096)
        nomes = None
        if inicio.startswith(b"PK"):
            try:
                with zipfile.ZipFile(origem) as z:
                    nomes = z.namelist()
            except zipfile.BadZipFile:
                nomes = []
    for m, nome in _MAGICOS:
        if inicio.startswith(m):
            return nome
    if inicio.startswith(b"PK"):
        if nomes:
            if any(n.startswith("xl/") for n in nomes):
                return "xlsx"
            if any(n.startswith("word/") for n in nomes):
                return "docx"
            if any(n.startswith("ppt/") for n in nomes):
                return "pptx"
        return "zip"
    if b"\x00" in inicio:
        return "desconhecido"
    t = decodificar_texto(inicio).lstrip("\ufeff \t\r\n")
    if t.startswith(("{", "[")):
        return "json"
    if t.upper().startswith(("<!DOCTYPE HTML", "<HTML")):
        return "html"
    if t.startswith("<?xml") or re.match(r"<\w+[\s>]", t):
        return "xml"
    if re.match(r"(?i)OFXHEADER|<OFX>", t):
        return "ofx"
    linhas = [l for l in t.splitlines()[:5] if l.strip()]
    if len(linhas) >= 2 and any(l.count(s) >= 1 for l in linhas[:1] for s in (";", ",", "\t", "|")):
        return "csv"
    return "texto"


# ---------------------------------------------------------------- fórmulas (CSV injection)
def _numerico(t: str) -> bool:
    if not re.fullmatch(r"[+-]?(R\$\s?)?[\d.,]+%?", t.strip()):         # '+55 11 9999' (com espaços) não é número: o Excel tentaria calcular
        return False
    try:
        para_decimal(t)
        return True
    except ValueError:
        return False


def neutralizar_formula(valor: Any) -> Any:
    """Texto que o Excel/LibreOffice executaria como fórmula (=, +, -, @, TAB, CR no início) ganha um apóstrofo na frente.
    Números e textos que são números ('-15,50') ficam como estão."""
    if isinstance(valor, str) and valor and valor[0] in "=+-@\t\r" and not _numerico(valor):
        return "'" + valor
    return valor


# ---------------------------------------------------------------- CSV / TSV
def _detectar_separador(texto: str) -> str:
    amostra = "\n".join(texto.splitlines()[:20])
    try:
        return csv.Sniffer().sniff(amostra, delimiters=";,\t|").delimiter
    except csv.Error:
        primeira = texto.splitlines()[0] if texto.strip() else ""
        return max(";,\t|", key=lambda s: primeira.count(s)) if primeira else ","


def ler_csv(origem: str | Path | bytes, separador: str | None = None) -> list[dict]:
    """CSV/TSV -> lista de dicionários. Detecta codificação (UTF-8, UTF-16 com BOM, Windows-1252, Latin-1) e separador (; , TAB |).
    Cabeçalhos são aparados; linhas totalmente vazias são ignoradas; colunas sem nome viram 'coluna_N'."""
    dados = origem if isinstance(origem, (bytes, bytearray)) else Path(origem).read_bytes()
    texto = decodificar_texto(bytes(dados))
    if not texto.strip():
        return []
    sep = separador or _detectar_separador(texto)
    leitor = csv.reader(io.StringIO(texto), delimiter=sep)
    cab = None
    saida = []
    for linha in leitor:
        if cab is None:
            cab = [(c.strip() or f"coluna_{i + 1}") for i, c in enumerate(linha)]
            continue
        if not any(c.strip() for c in linha):
            continue
        saida.append({c: (linha[i].strip() if i < len(linha) else None) for i, c in enumerate(cab)})
    return saida


def _colunas(linhas: list[dict]) -> list[str]:
    cols: list[str] = []
    for l in linhas:
        for k in l:
            if k not in cols:
                cols.append(k)
    return cols


def _texto_celula(v: Any) -> Any:
    if v is None:
        return ""
    if isinstance(v, Decimal):
        return format(v, "f")
    if isinstance(v, datetime):
        return v.isoformat(sep=" ")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, bool):
        return "sim" if v else "não"
    return v


def csv_para_texto(linhas: list[dict], separador: str = ";", proteger_formulas: bool = True, colunas: list[str] | None = None) -> str:
    buf = io.StringIO()
    cols = colunas or _colunas(linhas)
    w = csv.writer(buf, delimiter=separador, lineterminator="\r\n")
    w.writerow([neutralizar_formula(c) if proteger_formulas else c for c in cols])
    for l in linhas:
        w.writerow([(neutralizar_formula(_texto_celula(l.get(c))) if proteger_formulas else _texto_celula(l.get(c))) for c in cols])
    return buf.getvalue()


def gravar_csv(linhas: list[dict], caminho: str | Path, separador: str = ";", proteger_formulas: bool = True, colunas: list[str] | None = None) -> str:
    """Grava CSV em UTF-8 com BOM (abre com acentos certos no Excel brasileiro) e separador ';' por padrão."""
    return escrever_atomico(caminho, "\ufeff" + csv_para_texto(linhas, separador, proteger_formulas, colunas))


# ---------------------------------------------------------------- JSON / JSONL
def ler_json(origem: str | Path | bytes) -> Any:
    dados = origem if isinstance(origem, (bytes, bytearray)) else Path(origem).read_bytes()
    try:
        return json.loads(decodificar_texto(bytes(dados)))
    except json.JSONDecodeError as e:
        raise ArquivoErro(f"JSON inválido na linha {e.lineno}, coluna {e.colno}: {e.msg}") from e


def _como_tabela(dado: Any) -> list[dict]:
    if isinstance(dado, list):
        if all(isinstance(i, dict) for i in dado):
            return dado
        raise ArquivoErro("O JSON é uma lista, mas nem todos os itens são objetos {chave: valor}.")
    if isinstance(dado, dict):
        listas = [v for v in dado.values() if isinstance(v, list) and v and all(isinstance(i, dict) for i in v)]
        if len(listas) == 1:
            return listas[0]
        return [dado]
    raise ArquivoErro("O JSON não tem formato de tabela.")


def gravar_json(dado: Any, caminho: str | Path) -> str:
    return escrever_atomico(caminho, json.dumps(para_json_seguro(dado), ensure_ascii=False, indent=2))


def ler_jsonl(origem: str | Path | bytes) -> list[dict]:
    dados = origem if isinstance(origem, (bytes, bytearray)) else Path(origem).read_bytes()
    saida = []
    for n, l in enumerate(decodificar_texto(bytes(dados)).splitlines(), 1):
        if not l.strip():
            continue
        try:
            saida.append(json.loads(l))
        except json.JSONDecodeError as e:
            raise ArquivoErro(f"JSON Lines inválido na linha {n}: {e.msg}") from e
    return saida


def gravar_jsonl(linhas: list[dict], caminho: str | Path) -> str:
    return escrever_atomico(caminho, "".join(json.dumps(para_json_seguro(l), ensure_ascii=False) + "\n" for l in linhas))


# ---------------------------------------------------------------- Excel
def ler_xlsx(origem: str | Path, aba: str | int = 0) -> list[dict]:
    """Aba do Excel -> lista de dicionários (1ª linha = cabeçalho). Fórmulas vêm com o ÚLTIMO VALOR calculado. Linhas vazias são ignoradas."""
    from openpyxl import load_workbook
    wb = load_workbook(origem, data_only=True, read_only=True)
    try:
        ws = wb.worksheets[aba] if isinstance(aba, int) else wb[aba]
        it = ws.iter_rows(values_only=True)
        cab = next(it, None)
        if cab is None:
            return []
        nomes = [(str(c).strip() if c is not None and str(c).strip() else f"coluna_{i + 1}") for i, c in enumerate(cab)]
        return [dict(zip(nomes, l)) for l in it if any(c is not None and str(c).strip() != "" for c in l)]
    finally:
        wb.close()


def gravar_xlsx(linhas: list[dict], caminho: str | Path, aba: str = "Dados", proteger_formulas: bool = True, colunas: list[str] | None = None) -> str:
    """Grava Excel com cabeçalho em negrito, primeira linha congelada, filtro e largura de coluna automática."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = re.sub(r"[\\/*?:\[\]]", "-", aba)[:31] or "Dados"
    cols = colunas or _colunas(linhas)
    ws.append([str(c) for c in cols])
    for c in ws[1]:
        c.font = Font(bold=True)
    for l in linhas:
        linha = []
        for c in cols:
            v = l.get(c)
            if isinstance(v, str) and proteger_formulas and v and v[0] in "=+-@\t\r":
                v = "'" + v if not _numerico(v) else v
            linha.append(v if isinstance(v, (int, float, Decimal, date, datetime, bool)) or v is None else str(v))
        ws.append(linha)
    for i, c in enumerate(cols, 1):
        maior = max([len(str(c))] + [len(str(_texto_celula(l.get(c)))) for l in linhas[:500]])
        ws.column_dimensions[get_column_letter(i)].width = min(60, max(8, maior + 2))
    ws.freeze_panes = "A2"
    if linhas:
        ws.auto_filter.ref = ws.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    return escrever_atomico(caminho, buf.getvalue())


# ---------------------------------------------------------------- XML
def _xml_seguro(dados: bytes) -> ET.Element:
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)", dados, flags=re.I):
        raise ArquivoErro("XML com DOCTYPE/ENTITY foi recusado por segurança.")
    try:
        return ET.fromstring(dados)
    except ET.ParseError as e:
        raise ArquivoErro(f"XML inválido: {e}") from e


def _nome_tag(nome: str) -> str:
    t = re.sub(r"[^\w.-]", "_", str(nome).strip(), flags=re.UNICODE)
    return t if t and (t[0].isalpha() or t[0] == "_") else "_" + t


def ler_xml(origem: str | Path | bytes) -> list[dict]:
    """XML simples de registros (<raiz><item><campo>valor</campo></item>...</raiz>) -> lista de dicionários. Atributos entram como '@nome'.
    Para XML complexo (nota fiscal, por exemplo) use `xml_para_dict`."""
    dados = origem if isinstance(origem, (bytes, bytearray)) else Path(origem).read_bytes()
    raiz = _xml_seguro(bytes(dados))
    registros = list(raiz)
    if not registros:
        return []
    saida = []
    for r in registros:
        linha = {f"@{k}": v for k, v in r.attrib.items()}
        for c in r:
            linha[re.sub(r"^\{.*\}", "", c.tag)] = (c.text or "").strip() or None
        saida.append(linha)
    return saida


def xml_para_dict(origem: str | Path | bytes) -> dict:
    """Converte qualquer XML em dicionário aninhado (tags repetidas viram lista; texto fica em '#texto'; atributos em '@nome')."""
    dados = origem if isinstance(origem, (bytes, bytearray)) else Path(origem).read_bytes()
    raiz = _xml_seguro(bytes(dados))

    def conv(e: ET.Element):
        d: dict[str, Any] = {f"@{k}": v for k, v in e.attrib.items()}
        for c in e:
            tag = re.sub(r"^\{.*\}", "", c.tag)
            v = conv(c)
            if tag in d:
                d[tag] = d[tag] if isinstance(d[tag], list) else [d[tag]]
                d[tag].append(v)
            else:
                d[tag] = v
        txt = (e.text or "").strip()
        if not d:
            return txt or None
        if txt:
            d["#texto"] = txt
        return d
    return {re.sub(r"^\{.*\}", "", raiz.tag): conv(raiz)}


def gravar_xml(linhas: list[dict], caminho: str | Path, raiz: str = "registros", item: str = "registro") -> str:
    r = ET.Element(_nome_tag(raiz))
    for l in linhas:
        e = ET.SubElement(r, _nome_tag(item))
        for k, v in l.items():
            ET.SubElement(e, _nome_tag(k)).text = "" if v is None else str(_texto_celula(v))
    ET.indent(r)
    return escrever_atomico(caminho, b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(r, encoding="utf-8"))


# ---------------------------------------------------------------- Markdown / HTML (somente gravação, para relatórios e e-mails)
def para_markdown(linhas: list[dict], colunas: list[str] | None = None) -> str:
    cols = colunas or _colunas(linhas)
    esc = lambda v: str(_texto_celula(v)).replace("|", "\\|").replace("\n", " ")        # noqa: E731
    out = ["| " + " | ".join(esc(c) for c in cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    out += ["| " + " | ".join(esc(l.get(c)) for c in cols) + " |" for l in linhas]
    return "\n".join(out) + "\n"


def ler_markdown(origem: str | Path | bytes) -> list[dict]:
    dados = origem if isinstance(origem, (bytes, bytearray)) else Path(origem).read_bytes()
    linhas = [l.strip() for l in decodificar_texto(bytes(dados)).splitlines() if l.strip().startswith("|")]
    if len(linhas) < 2:
        return []
    celulas = lambda l: [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", l.strip().strip("|"))]      # noqa: E731
    cab = celulas(linhas[0])
    return [dict(zip(cab, celulas(l))) for l in linhas[2:]]


def para_html(linhas: list[dict], colunas: list[str] | None = None, titulo: str | None = None) -> str:
    """Tabela HTML com todo o texto escapado (sem estilo em linha: combina com políticas de segurança rígidas)."""
    cols = colunas or _colunas(linhas)
    e = lambda v: html.escape(str(_texto_celula(v)))      # noqa: E731
    cab = "".join(f"<th>{e(c)}</th>" for c in cols)
    corpo = "".join("<tr>" + "".join(f"<td>{e(l.get(c))}</td>" for c in cols) + "</tr>" for l in linhas)
    cap = f"<caption>{e(titulo)}</caption>" if titulo else ""
    return f"<table>{cap}<thead><tr>{cab}</tr></thead><tbody>{corpo}</tbody></table>\n"


# ---------------------------------------------------------------- INI
def ler_ini(caminho: str | Path) -> dict[str, dict[str, str]]:
    """Arquivo .ini -> {secao: {chave: valor}} (chaves preservam maiúsculas/minúsculas; sem interpolação de %)."""
    cp = ConfigParser(interpolation=None)
    cp.optionxform = str  # type: ignore[assignment]
    cp.read_string(decodificar_texto(Path(caminho).read_bytes()))
    return {s: dict(cp[s]) for s in cp.sections()}


def gravar_ini(dados: dict[str, dict[str, Any]], caminho: str | Path) -> str:
    cp = ConfigParser(interpolation=None)
    cp.optionxform = str  # type: ignore[assignment]
    for sec, itens in dados.items():
        cp[sec] = {k: str(_texto_celula(v)) for k, v in itens.items()}
    buf = io.StringIO()
    cp.write(buf)
    return escrever_atomico(caminho, buf.getvalue())


# ---------------------------------------------------------------- OFX (extrato bancário)
def _data_ofx(t: str) -> date:
    m = re.match(r"(\d{4})(\d{2})(\d{2})", t.strip())
    if not m:
        raise ArquivoErro(f"Data OFX inválida: {t!r}")
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))


def ler_ofx(origem: str | Path | bytes) -> dict:
    """Lê extrato OFX (versões 1.x em SGML e 2.x em XML). Devolve
    {'banco': str, 'conta': str, 'moeda': str, 'saldo': Decimal|None, 'saldo_data': date|None, 'transacoes': [{id, data, valor (Decimal), tipo, descricao}]}.
    Valor negativo = saída. A conta é devolvida mascarada (só os 4 últimos caracteres)."""
    dados = origem if isinstance(origem, (bytes, bytearray)) else Path(origem).read_bytes()
    t = decodificar_texto(bytes(dados))
    if "<OFX" not in t.upper():
        raise ArquivoErro("Não parece um arquivo OFX.")

    def campo(bloco: str, tag: str) -> str | None:
        m = re.search(rf"<{tag}>\s*([^<\r\n]*)", bloco, flags=re.I)
        return m.group(1).strip() if m else None

    def valor(s: str) -> Decimal:
        return para_decimal(s, "br" if "," in s else "en")

    transacoes = []
    for bloco in re.findall(r"<STMTTRN>(.*?)(?=</STMTTRN>|<STMTTRN>|</BANKTRANLIST>)", t, flags=re.I | re.S):
        v, d = campo(bloco, "TRNAMT"), campo(bloco, "DTPOSTED")
        if v is None or d is None:
            raise ArquivoErro("Transação OFX sem valor ou data.")
        transacoes.append({"id": campo(bloco, "FITID"), "data": _data_ofx(d), "valor": valor(v), "tipo": (campo(bloco, "TRNTYPE") or "").upper(),
                           "descricao": html.unescape(campo(bloco, "MEMO") or campo(bloco, "NAME") or "")})
    conta = campo(t, "ACCTID") or ""
    saldo, saldo_data = None, None
    if (m := re.search(r"<LEDGERBAL>(.*?)(?:</LEDGERBAL>|<AVAILBAL>|</STMTRS>)", t, flags=re.I | re.S)):
        s, d = campo(m.group(1), "BALAMT"), campo(m.group(1), "DTASOF")
        saldo, saldo_data = (valor(s) if s else None), (_data_ofx(d) if d else None)
    return {"banco": campo(t, "BANKID") or campo(t, "ORG") or "", "conta": ("*" * max(0, len(conta) - 4)) + conta[-4:], "moeda": campo(t, "CURDEF") or "BRL",
            "saldo": saldo, "saldo_data": saldo_data, "transacoes": transacoes}


# ---------------------------------------------------------------- leitura/gravação por extensão
def ler_tabela(caminho: str | Path, aba: str | int = 0) -> list[dict]:
    """Lê qualquer formato tabular pela extensão (csv, tsv, txt, json, jsonl, xlsx, xml, md, ofx). OFX devolve as transações."""
    ext = extensao(caminho)
    if ext in ("csv", "txt"):
        return ler_csv(caminho)
    if ext == "tsv":
        return ler_csv(caminho, "\t")
    if ext == "json":
        return _como_tabela(ler_json(caminho))
    if ext in ("jsonl", "ndjson"):
        return ler_jsonl(caminho)
    if ext == "xlsx":
        return ler_xlsx(caminho, aba)
    if ext == "xml":
        return ler_xml(caminho)
    if ext == "md":
        return ler_markdown(caminho)
    if ext == "ofx":
        return ler_ofx(caminho)["transacoes"]
    raise ArquivoErro(f"Formato não suportado para leitura: .{ext}. Use um destes: {', '.join(FORMATOS_TABELA)}.")


def gravar_tabela(linhas: Iterable[dict], caminho: str | Path, **kw) -> str:
    """Grava pela extensão: csv, tsv, json, jsonl, xlsx, xml, md, html. `kw` vai para a função do formato (separador, aba, raiz...)."""
    linhas = list(linhas)
    ext = extensao(caminho)
    if ext in ("csv", "txt"):
        return gravar_csv(linhas, caminho, **kw)
    if ext == "tsv":
        return gravar_csv(linhas, caminho, separador="\t", **kw)
    if ext == "json":
        return gravar_json(linhas, caminho)
    if ext in ("jsonl", "ndjson"):
        return gravar_jsonl(linhas, caminho)
    if ext == "xlsx":
        return gravar_xlsx(linhas, caminho, **kw)
    if ext == "xml":
        return gravar_xml(linhas, caminho, **kw)
    if ext == "md":
        return escrever_atomico(caminho, para_markdown(linhas))
    if ext in ("html", "htm"):
        return escrever_atomico(caminho, para_html(linhas, **kw))
    raise ArquivoErro(f"Formato não suportado para gravação: .{ext}. Use um destes: csv, tsv, json, jsonl, xlsx, xml, md, html.")


def converter_arquivo(origem: str | Path, destino: str | Path) -> int:
    """Converte entre formatos tabulares pela extensão. Devolve o número de linhas convertidas."""
    linhas = ler_tabela(origem)
    gravar_tabela(linhas, destino)
    return len(linhas)


# ---------------------------------------------------------------- ZIP seguro
def compactar(arquivos: Iterable[str | Path], destino: str | Path, base: str | Path | None = None) -> str:
    """Cria um ZIP. `base` define a pasta a partir da qual os nomes internos são calculados (padrão: só o nome do arquivo)."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for a in arquivos:
            a = Path(a)
            if a.is_dir():
                continue
            z.write(a, a.relative_to(base) if base else a.name)
    return str(destino)


def descompactar(origem: str | Path, pasta: str | Path, max_total: int = 500 * 1024 * 1024, max_arquivos: int = 10_000) -> list[str]:
    """Extrai um ZIP com proteções: recusa caminhos que saem da pasta (zip slip), links simbólicos, pacotes com mais de
    `max_arquivos` itens ou mais de `max_total` bytes descompactados (zip bomb). Devolve os caminhos extraídos."""
    destino = Path(pasta).resolve()
    destino.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(origem) as z:
        itens = z.infolist()
        if len(itens) > max_arquivos:
            raise ArquivoErro(f"ZIP com itens demais ({len(itens)} > {max_arquivos}).")
        if sum(i.file_size for i in itens) > max_total:
            raise ArquivoErro("ZIP descompactado seria grande demais.")
        saida = []
        for i in itens:
            alvo = (destino / i.filename).resolve()
            if destino != alvo and destino not in alvo.parents:
                raise ArquivoErro(f"Caminho perigoso dentro do ZIP: {i.filename!r}")
            if (i.external_attr >> 16) & 0o170000 == 0o120000:
                raise ArquivoErro(f"Link simbólico dentro do ZIP: {i.filename!r}")
            if i.is_dir():
                alvo.mkdir(parents=True, exist_ok=True)
                continue
            alvo.parent.mkdir(parents=True, exist_ok=True)
            escrito = 0
            with z.open(i) as src, open(alvo, "wb") as dst:
                for bloco in iter(lambda: src.read(1024 * 1024), b""):
                    escrito += len(bloco)
                    if escrito > max_total:
                        raise ArquivoErro("ZIP descompactado seria grande demais.")
                    dst.write(bloco)
            saida.append(str(alvo))
    return saida
