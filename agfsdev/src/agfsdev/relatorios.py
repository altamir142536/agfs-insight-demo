"""Relatórios: lista de dicionários (ou tabela do pandas) para PDF, Excel, CSV, HTML e Markdown."""
from __future__ import annotations
import csv
import html
from datetime import datetime
from pathlib import Path


def _linhas(dados) -> tuple[list[str], list[list]]:
    if hasattr(dados, "to_dict"):
        dados = dados.to_dict("records")
    dados = list(dados)
    cols = list(dados[0].keys()) if dados else []
    return cols, [[l.get(c, "") for c in cols] for l in dados]


def para_csv(dados, caminho: str, separador: str = ";") -> str:
    """Grava CSV com separador ponto e vírgula e acentos corretos para o Excel brasileiro."""
    cols, linhas = _linhas(dados)
    with open(caminho, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=separador)
        w.writerow(cols); w.writerows(linhas)
    return caminho


def para_excel(dados, caminho: str, titulo: str = "Relatório", largura_max: int = 50) -> str:
    """Grava .xlsx com cabeçalho em destaque, colunas ajustadas e filtro."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    cols, linhas = _linhas(dados)
    wb = Workbook(); ws = wb.active; ws.title = titulo[:31]
    _gravar_linha(ws, cols)
    for l in linhas:
        _gravar_linha(ws, l)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E79"); c.alignment = Alignment(horizontal="center")
    for i, c in enumerate(cols, 1):
        tam = max([len(str(c))] + [len(str(l[i - 1])) for l in linhas]) + 2
        ws.column_dimensions[get_column_letter(i)].width = min(tam, largura_max)
    ws.freeze_panes = "A2"
    if cols:
        ws.auto_filter.ref = ws.dimensions
    wb.save(caminho)
    return caminho


def para_html(dados, titulo: str = "Relatório", caminho: str | None = None) -> str:
    """Gera HTML simples e limpo. Se caminho for dado, grava o arquivo. Devolve o HTML."""
    cols, linhas = _linhas(dados)
    cab = "".join(f"<th>{html.escape(str(c))}</th>" for c in cols)
    corpo = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in l) + "</tr>" for l in linhas)
    doc = (f"<!doctype html><html lang='pt-BR'><meta charset='utf-8'><title>{html.escape(titulo)}</title>"
           "<style>body{font-family:sans-serif;margin:2rem}table{border-collapse:collapse}th,td{border:1px solid #bbb;padding:6px 10px}"
           "th{background:#1f4e79;color:#fff}tr:nth-child(even){background:#f3f6fa}</style>"
           f"<h1>{html.escape(titulo)}</h1><table><tr>{cab}</tr>{corpo}</table>"
           f"<p><small>Gerado em {datetime.now():%d/%m/%Y %H:%M}</small></p></html>")
    if caminho:
        Path(caminho).write_text(doc, encoding="utf-8")
    return doc


def para_markdown(dados) -> str:
    """Tabela em Markdown."""
    cols, linhas = _linhas(dados)
    if not cols:
        return ""
    out = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(str(v).replace("|", "\\|") for v in l) + " |" for l in linhas]
    return "\n".join(out)


def totais(dados, colunas: list[str]) -> dict:
    """Soma as colunas numéricas indicadas."""
    cols, linhas = _linhas(dados)
    return {c: sum(float(l[cols.index(c)] or 0) for l in linhas) for c in colunas}


def tabela_para_pdf(dados, caminho: str, titulo: str = "Relatório", subtitulo: str = "", rodape: str = "",
                    totais_cols: list[str] | None = None, paisagem: bool = False) -> str:
    """Relatório em PDF com título, tabela paginada (cabeçalho repetido), linha de totais, data e numeração de páginas."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    cols, linhas = _linhas(dados)
    est = getSampleStyleSheet()
    dados_t = [cols] + [[str(v) for v in l] for l in linhas]
    if totais_cols:
        t = totais(dados, totais_cols)
        dados_t.append([("TOTAL" if i == 0 else f"{t[c]:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")) if c in t or i == 0 else ""
                        for i, c in enumerate(cols)])
    pagina = landscape(A4) if paisagem else A4

    def numerar(canv, doc):
        canv.setFont("Helvetica", 8)
        canv.drawString(15 * mm, 10 * mm, f"{rodape}  Gerado em {datetime.now():%d/%m/%Y %H:%M}")
        canv.drawRightString(pagina[0] - 15 * mm, 10 * mm, f"Página {doc.page}")

    doc = SimpleDocTemplate(caminho, pagesize=pagina, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=18 * mm, bottomMargin=18 * mm, title=titulo)
    tab = Table(dados_t, repeatRows=1)
    estilo = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
              ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9),
              ("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F6FA")])]
    if totais_cols:
        estilo += [("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#DCE6F1"))]
    tab.setStyle(TableStyle(estilo))
    hist = [Paragraph(titulo, est["Title"])]
    if subtitulo:
        hist.append(Paragraph(subtitulo, est["Normal"]))
    hist += [Spacer(1, 5 * mm), tab]
    doc.build(hist, onFirstPage=numerar, onLaterPages=numerar)
    return caminho


def grafico_barras_png(rotulos: list[str], valores: list[float], caminho: str, titulo: str = "") -> str:
    """Gráfico de barras em PNG (para colocar em relatórios)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 3.6), dpi=150)
    ax.bar(rotulos, valores, color="#1F4E79")
    ax.set_title(titulo); ax.spines[["top", "right"]].set_visible(False)
    plt.xticks(rotation=30, ha="right"); fig.tight_layout(); fig.savefig(caminho); plt.close(fig)
    return caminho


def relatorio_com_grafico_pdf(dados, coluna_rotulo: str, coluna_valor: str, caminho: str, titulo: str = "Relatório") -> str:
    """PDF com um gráfico de barras e a tabela abaixo."""
    import tempfile
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle
    cols, linhas = _linhas(dados)
    i, j = cols.index(coluna_rotulo), cols.index(coluna_valor)
    png = grafico_barras_png([str(l[i]) for l in linhas], [float(l[j]) for l in linhas], tempfile.mktemp(suffix=".png"), titulo)
    est = getSampleStyleSheet()
    tab = Table([cols] + [[str(v) for v in l] for l in linhas], repeatRows=1)
    tab.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, "grey"), ("FONTSIZE", (0, 0), (-1, -1), 9)]))
    SimpleDocTemplate(caminho, title=titulo).build([Paragraph(titulo, est["Title"]), Image(png, 170 * mm, 88 * mm), Spacer(1, 5 * mm), tab])
    return caminho


# ----- 1.6: agrupar, variação e construtor de relatórios -----
def agrupar(dados, por: str | list[str], valores: str | list[str], funcao: str = "soma", ordenar_por_valor: bool = True) -> list[dict]:
    """Agrupa linhas e resume colunas numéricas, sem precisar do pandas.

        agrupar(vendas, por="produto", valores="receita")                      # soma da receita por produto
        agrupar(vendas, por=["mes", "loja"], valores=["receita", "qtd"], funcao="media")

    funcao: soma, media, contagem, minimo ou maximo. Valores vazios ou inválidos contam como 0 (exceto na contagem).
    Com `ordenar_por_valor`, o maior primeiro (pela primeira coluna de valores); senão, na ordem em que os grupos apareceram."""
    from .graficos import numero
    por = [por] if isinstance(por, str) else list(por)
    valores = [valores] if isinstance(valores, str) else list(valores)
    funcoes = {"soma": sum, "media": lambda v: sum(v) / len(v) if v else 0.0, "contagem": len, "minimo": min, "maximo": max}
    if funcao not in funcoes:
        raise ValueError(f"funcao deve ser uma de {sorted(funcoes)}.")
    cols, linhas = _linhas(dados)
    for c in por + valores:
        if c not in cols and linhas:
            raise KeyError(f"Coluna inexistente: {c}")
    grupos: dict[tuple, dict[str, list[float]]] = {}
    for l in linhas:
        reg = dict(zip(cols, l))
        chave = tuple(reg[c] for c in por)
        g = grupos.setdefault(chave, {v: [] for v in valores})
        for v in valores:
            g[v].append(numero(reg[v]))
    saida = []
    for chave, g in grupos.items():
        linha = dict(zip(por, chave))
        for v in valores:
            linha[v] = funcoes[funcao](g[v]) if g[v] else 0.0
        saida.append(linha)
    if ordenar_por_valor and valores:
        saida.sort(key=lambda r: -r[valores[0]])
    return saida


def variacao(atual, anterior) -> float | None:
    """Variação em fração: variacao(110, 100) -> 0.1 (10%). Sem base de comparação (anterior = 0 ou vazio), devolve None."""
    from .graficos import numero
    if anterior is None or numero(anterior) == 0:
        return None
    return (numero(atual) - numero(anterior)) / abs(numero(anterior))


class Relatorio:
    """Monta um relatório com várias partes e o grava em PDF, HTML ou Excel.

        r = Relatorio("Vendas de dezembro", subtitulo="Cesta Boa (dados simulados)")
        r.indicadores({"Receita": "R$ 24.315,00", "Pedidos": "243"})
        r.secao("Por produto")
        r.grafico("barras", rotulos, valores, "Receita por produto", formato="moeda")
        r.tabela(vendas, "Detalhe", totais_cols=["receita"], formatos={"receita": "moeda"})
        r.para_pdf("vendas.pdf"); r.para_html("vendas.html"); r.para_excel("vendas.xlsx")
    """

    def __init__(self, titulo: str, subtitulo: str = "", rodape: str = "", paisagem: bool = False):
        self.titulo, self.subtitulo, self.rodape, self.paisagem = titulo, subtitulo, rodape, paisagem
        self.partes: list[tuple] = []

    def secao(self, texto: str) -> "Relatorio":
        self.partes.append(("secao", texto)); return self

    def texto(self, texto: str) -> "Relatorio":
        self.partes.append(("texto", texto)); return self

    def indicadores(self, itens: dict | list[tuple]) -> "Relatorio":
        """Faixa de números em destaque. `itens` = {"Receita": "R$ 1.000,00"} (texto já formatado)."""
        self.partes.append(("kpis", list(itens.items()) if isinstance(itens, dict) else list(itens))); return self

    def tabela(self, dados, titulo: str = "", totais_cols: list[str] | None = None, formatos: dict | None = None, limite: int | None = None) -> "Relatorio":
        """`formatos` = {"coluna": "moeda"|"inteiro"|"numero"|"percentual"|função}. `limite` corta as linhas (o total considera todas)."""
        cols, linhas = _linhas(dados)
        self.partes.append(("tabela", titulo, cols, linhas, list(totais_cols or []), dict(formatos or {}), limite)); return self

    def grafico(self, tipo: str, rotulos, valores, titulo: str = "", formato="numero") -> "Relatorio":
        """tipo: 'barras', 'linha' (valores = {"série": [...]}) ou 'pizza'."""
        if tipo not in ("barras", "linha", "pizza"):
            raise ValueError("tipo deve ser 'barras', 'linha' ou 'pizza'.")
        self.partes.append(("grafico", tipo, list(rotulos), valores, titulo, formato)); return self

    def quebra_de_pagina(self) -> "Relatorio":
        self.partes.append(("quebra",)); return self

    # --- internos ---
    def _tabela_formatada(self, parte):
        from .graficos import formatador
        _, titulo, cols, linhas, tot_cols, formatos, limite = parte
        fmts = {c: formatador(f) for c, f in formatos.items()}
        cel = lambda c, v: fmts[c](v) if c in fmts else ("" if v is None else str(v))   # noqa: E731
        corpo = [[cel(c, v) for c, v in zip(cols, l)] for l in (linhas if limite is None else linhas[:limite])]
        rodape = None
        if tot_cols:
            from .graficos import numero
            rodape = ["TOTAL" if i == 0 else (cel(c, sum(numero(l[i]) for l in linhas)) if c in tot_cols else "") for i, c in enumerate(cols)]
        return titulo, cols, corpo, rodape, (len(linhas) - len(corpo) if limite is not None else 0)

    def para_html(self, caminho: str | None = None) -> str:
        """HTML único, com gráficos em SVG. Não usa JavaScript nem arquivos externos."""
        from .graficos import CSS_GRAFICOS, esc, formatador, svg_barras, svg_linha, svg_rosca
        h = []
        for p in self.partes:
            if p[0] == "secao":
                h.append(f"<h2>{esc(p[1])}</h2>")
            elif p[0] == "texto":
                h.append(f"<p>{esc(p[1])}</p>")
            elif p[0] == "kpis":
                h.append('<div class="kpis">' + "".join(f'<div class="kpi"><div class="kpi-rotulo">{esc(str(r))}</div><div class="kpi-valor">{esc(str(v))}</div></div>' for r, v in p[1]) + "</div>")
            elif p[0] == "tabela":
                titulo, cols, corpo, rod, omitidas = self._tabela_formatada(p)
                t = (f"<h3>{esc(titulo)}</h3>" if titulo else "") + '<div class="rolagem"><table><thead><tr>' + "".join(f"<th>{esc(c)}</th>" for c in cols) + "</tr></thead><tbody>"
                t += "".join("<tr>" + "".join(f"<td>{esc(v)}</td>" for v in l) + "</tr>" for l in corpo) + "</tbody>"
                if rod:
                    t += "<tfoot><tr>" + "".join(f"<th>{esc(v)}</th>" for v in rod) + "</tr></tfoot>"
                t += "</table></div>" + (f'<p class="aviso">Mais {omitidas} linha(s) não mostradas.</p>' if omitidas else "")
                h.append(t)
            elif p[0] == "grafico":
                _, tipo, rot, val, tit, fmt = p
                svg = svg_barras(rot, val, tit, fmt) if tipo == "barras" else svg_rosca(rot, val, tit, fmt) if tipo == "pizza" \
                    else svg_linha(rot, val if isinstance(val, dict) else {tit or "Série": val}, tit, fmt)
                h.append(f'<figure><figcaption>{esc(tit)}</figcaption>{svg}</figure>')
            elif p[0] == "quebra":
                h.append('<hr class="quebra">')
        formatador("numero")   # garante a importação cedo
        doc = ("<!doctype html><html lang='pt-BR' class='auto-escuro'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
               f"<title>{esc(self.titulo)}</title><style>{CSS_GRAFICOS}{CSS_RELATORIO}</style></head><body><main>"
               f"<h1>{esc(self.titulo)}</h1>" + (f'<p class="aviso">{esc(self.subtitulo)}</p>' if self.subtitulo else "") + "".join(h)
               + f'<p class="aviso">{esc(self.rodape)} Gerado em {datetime.now():%d/%m/%Y %H:%M}</p></main></body></html>')
        if caminho:
            Path(caminho).write_text(doc, encoding="utf-8")
        return doc

    def para_excel(self, caminho: str) -> str:
        """Uma aba por tabela (a primeira também leva os indicadores). Números continuam números no Excel."""
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
        wb = Workbook(); wb.remove(wb.active)
        tabelas = [p for p in self.partes if p[0] == "tabela"]
        usados: set[str] = set()
        for k, p in enumerate(tabelas, 1):
            _, titulo, cols, linhas, tot_cols, formatos, limite = p
            nome = "".join(c for c in (titulo or f"Tabela {k}") if c not in '[]:*?/\\')[:31] or f"Tabela {k}"
            while nome in usados:
                nome = (nome[:28] + f" {k}")[:31]
            usados.add(nome)
            ws = wb.create_sheet(nome)
            ws.append(cols)
            for l in linhas:
                _gravar_linha(ws, l)
            if tot_cols and linhas:
                ws.append(["TOTAL" if i == 0 else (f"=SUM({get_column_letter(i + 1)}2:{get_column_letter(i + 1)}{len(linhas) + 1})" if c in tot_cols else None) for i, c in enumerate(cols)])
                for c in ws[ws.max_row]:
                    c.font = Font(bold=True)
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E79"); c.alignment = Alignment(horizontal="center")
            for i, c in enumerate(cols, 1):
                ws.column_dimensions[get_column_letter(i)].width = min(max([len(str(c))] + [len(str(l[i - 1])) for l in linhas]) + 2, 50)
            ws.freeze_panes = "A2"
            if k == 1:
                kp = [it for p2 in self.partes if p2[0] == "kpis" for it in p2[1]]
                for r, (rot, val) in enumerate(kp):
                    ws.cell(row=1 + r, column=len(cols) + 2, value=str(rot)).font = Font(bold=True)
                    ws.cell(row=1 + r, column=len(cols) + 3, value=str(val))
        if not tabelas:
            ws = wb.create_sheet("Relatório"); ws.append([self.titulo])
        wb.save(caminho)
        return caminho

    def para_pdf(self, caminho: str) -> str:
        """PDF com título, indicadores, textos, tabelas (cabeçalho repetido), gráficos e página numerada."""
        import os
        import tempfile
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
        from .graficos import grafico_png, esc
        est = getSampleStyleSheet()
        pagina = landscape(A4) if self.paisagem else A4
        util = pagina[0] - 30 * mm

        def numerar(canv, doc):
            canv.setFont("Helvetica", 8)
            canv.drawString(15 * mm, 10 * mm, f"{self.rodape}  Gerado em {datetime.now():%d/%m/%Y %H:%M}")
            canv.drawRightString(pagina[0] - 15 * mm, 10 * mm, f"Página {doc.page}")

        hist = [Paragraph(esc(self.titulo), est["Title"])]
        if self.subtitulo:
            hist.append(Paragraph(esc(self.subtitulo), est["Normal"]))
        hist.append(Spacer(1, 4 * mm))
        tmp = tempfile.mkdtemp()
        for i, p in enumerate(self.partes):
            if p[0] == "secao":
                hist.append(Paragraph(esc(p[1]), est["Heading2"]))
            elif p[0] == "texto":
                hist += [Paragraph(esc(p[1]), est["BodyText"]), Spacer(1, 2 * mm)]
            elif p[0] == "kpis":
                itens = p[1]
                for ini in range(0, len(itens), 4):
                    bloco = itens[ini:ini + 4]
                    t = Table([[Paragraph(f"<font size=8 color='#57606a'>{esc(str(r))}</font>", est["Normal"]) for r, _ in bloco],
                               [Paragraph(f"<b><font size=14>{esc(str(v))}</font></b>", est["Normal"]) for _, v in bloco]], colWidths=[util / len(bloco)] * len(bloco))
                    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D0D7DE")), ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D0D7DE")),
                                           ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F5F7FA")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
                    hist += [t, Spacer(1, 3 * mm)]
            elif p[0] == "tabela":
                titulo, cols, corpo, rod, omitidas = self._tabela_formatada(p)
                if titulo:
                    hist.append(Paragraph(esc(titulo), est["Heading3"]))
                celulas = [[Paragraph(f"<b>{esc(c)}</b>", est["Normal"]) for c in cols]] + [[Paragraph(esc(v), est["Normal"]) for v in l] for l in corpo]
                if rod:
                    celulas.append([Paragraph(f"<b>{esc(v)}</b>", est["Normal"]) for v in rod])
                t = Table(celulas, repeatRows=1)
                estilo = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DCE6F1")), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 9),
                          ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F6FA")])]
                if rod:
                    estilo.append(("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#DCE6F1")))
                t.setStyle(TableStyle(estilo))
                hist.append(t)
                if omitidas:
                    hist.append(Paragraph(f"Mais {omitidas} linha(s) não mostradas.", est["Italic"]))
                hist.append(Spacer(1, 4 * mm))
            elif p[0] == "grafico":
                _, tipo, rot, val, tit, fmt = p
                png = grafico_png(tipo, rot, val, os.path.join(tmp, f"g{i}.png"), tit, fmt)
                hist += [Image(png, min(util, 170 * mm), min(util, 170 * mm) * 3.4 / 7), Spacer(1, 4 * mm)]
            elif p[0] == "quebra":
                hist.append(PageBreak())
        SimpleDocTemplate(caminho, pagesize=pagina, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=18 * mm, bottomMargin=18 * mm, title=self.titulo).build(
            hist, onFirstPage=numerar, onLaterPages=numerar)
        return caminho


def _perigosa(v) -> bool:
    """Texto que o Excel leria como fórmula (começa com = + - @) e que não é um número."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        try:
            float(v.replace(",", "."))
            return False
        except ValueError:
            return True
    return False


def _gravar_linha(ws, valores) -> None:
    """Acrescenta uma linha. Texto perigoso é gravado como texto puro (nunca como fórmula)."""
    ws.append(list(valores))
    for c in ws[ws.max_row]:
        if _perigosa(c.value):
            c.data_type = "s"


CSS_RELATORIO = """
body{margin:0;font:16px/1.5 system-ui,sans-serif;background:#fff;color:#1b1f23}
@media (prefers-color-scheme:dark){:root.auto-escuro body{background:#14181d;color:#e6e8eb}}
main{max-width:60rem;margin:1.5rem auto;padding:0 1rem}
h1{color:#1f4e79;margin:0 0 .25rem}h2{margin:1.5rem 0 .5rem}.aviso{color:#57606a;font-size:.9rem}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(11rem,1fr));gap:.75rem;margin:1rem 0}
.kpi{border:1px solid #d0d7de;border-radius:.5rem;padding:.6rem .8rem}.kpi-rotulo{font-size:.85rem;color:#57606a}.kpi-valor{font-size:1.6rem;font-weight:700}
.rolagem{overflow-x:auto}table{border-collapse:collapse;width:100%}th,td{border:1px solid #d0d7de;padding:.4rem .6rem;text-align:left}thead th{background:#1f4e79;color:#fff}
tfoot th{background:#dce6f1;color:#1b1f23}tbody tr:nth-child(even){background:rgba(127,127,127,.08)}
figure{margin:1rem 0}figcaption{font-weight:600;margin-bottom:.25rem}
@media print{hr.quebra{page-break-after:always;border:0}}
"""
