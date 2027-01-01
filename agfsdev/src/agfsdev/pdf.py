"""Operações com PDF: ler, criar, juntar, dividir, proteger. Usa bibliotecas de licença permissiva (pypdf, pdfplumber, reportlab)."""
from __future__ import annotations
from pathlib import Path


def contar_paginas(caminho: str) -> int:
    """Número de páginas do PDF."""
    from pypdf import PdfReader
    return len(PdfReader(caminho).pages)


def pdf_para_texto(caminho: str, paginas: list[int] | None = None, ocr: bool = False, idioma_ocr: str = "por") -> str:
    """Extrai o texto do PDF. Com ocr=True, lê páginas escaneadas (precisa do programa Tesseract instalado)."""
    import pdfplumber
    partes = []
    with pdfplumber.open(caminho) as pdf:
        for i, p in enumerate(pdf.pages, 1):
            if paginas and i not in paginas:
                continue
            t = p.extract_text() or ""
            if ocr and not t.strip():
                import pytesseract
                t = pytesseract.image_to_string(p.to_image(resolution=200).original, lang=idioma_ocr)
            partes.append(t)
    return "\n\n".join(partes).strip()


def pdf_para_tabelas(caminho: str) -> list[list[list[str]]]:
    """Extrai as tabelas de cada página: lista de tabelas, cada uma uma lista de linhas."""
    import pdfplumber
    tabelas = []
    with pdfplumber.open(caminho) as pdf:
        for p in pdf.pages:
            tabelas.extend(p.extract_tables())
    return tabelas


def texto_para_pdf(texto: str, caminho: str, titulo: str = "", fonte: str = "Helvetica", tamanho: int = 11) -> str:
    """Cria um PDF A4 com o texto, quebrando linhas e páginas automaticamente."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from xml.sax.saxutils import escape
    est = getSampleStyleSheet()
    corpo = ParagraphStyle("corpo", parent=est["BodyText"], fontName=fonte, fontSize=tamanho, leading=tamanho * 1.4)
    doc = SimpleDocTemplate(caminho, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm, bottomMargin=20 * mm, title=titulo)
    historia = []
    if titulo:
        historia += [Paragraph(escape(titulo), est["Title"]), Spacer(1, 6 * mm)]
    for par in str(texto).split("\n\n"):
        historia.append(Paragraph(escape(par).replace("\n", "<br/>"), corpo))
        historia.append(Spacer(1, 3 * mm))
    doc.build(historia)
    return caminho


def juntar_pdfs(arquivos: list[str], saida: str) -> str:
    """Junta vários PDFs, na ordem dada, em um só."""
    from pypdf import PdfWriter
    w = PdfWriter()
    for a in arquivos:
        w.append(a)
    with open(saida, "wb") as f:
        w.write(f)
    return saida


def extrair_paginas(caminho: str, paginas: list[int], saida: str) -> str:
    """Cria um PDF só com as páginas pedidas (numeração a partir de 1)."""
    from pypdf import PdfReader, PdfWriter
    r, w = PdfReader(caminho), PdfWriter()
    for n in paginas:
        w.add_page(r.pages[n - 1])
    with open(saida, "wb") as f:
        w.write(f)
    return saida


def dividir_pdf(caminho: str, pasta_saida: str) -> list[str]:
    """Separa o PDF em um arquivo por página. Devolve a lista de arquivos criados."""
    Path(pasta_saida).mkdir(parents=True, exist_ok=True)
    base = Path(caminho).stem
    saidas = []
    for n in range(1, contar_paginas(caminho) + 1):
        saidas.append(extrair_paginas(caminho, [n], str(Path(pasta_saida) / f"{base}_p{n:03d}.pdf")))
    return saidas


def rotacionar_pdf(caminho: str, graus: int, saida: str) -> str:
    """Gira todas as páginas (90, 180 ou 270 graus)."""
    from pypdf import PdfReader, PdfWriter
    r, w = PdfReader(caminho), PdfWriter()
    for p in r.pages:
        w.add_page(p.rotate(graus))
    with open(saida, "wb") as f:
        w.write(f)
    return saida


def marca_dagua_pdf(caminho: str, texto: str, saida: str, angulo: int = 45) -> str:
    """Carimba um texto em diagonal, em cinza claro, em todas as páginas."""
    import io
    from pypdf import PdfReader, PdfWriter
    from reportlab.pdfgen import canvas
    r, w = PdfReader(caminho), PdfWriter()
    for p in r.pages:
        larg, alt = float(p.mediabox.width), float(p.mediabox.height)
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(larg, alt))
        c.setFillGray(0.85); c.setFont("Helvetica-Bold", 48)
        c.translate(larg / 2, alt / 2); c.rotate(angulo); c.drawCentredString(0, 0, texto); c.save()
        buf.seek(0)
        pg = w.add_page(p)
        pg.merge_page(PdfReader(buf).pages[0])
    with open(saida, "wb") as f:
        w.write(f)
    return saida


def proteger_pdf(caminho: str, senha: str, saida: str) -> str:
    """Cria uma cópia do PDF protegida por senha."""
    from pypdf import PdfReader, PdfWriter
    r, w = PdfReader(caminho), PdfWriter()
    w.append(r)
    w.encrypt(senha)
    with open(saida, "wb") as f:
        w.write(f)
    return saida


def remover_senha_pdf(caminho: str, senha: str, saida: str) -> str:
    """Cria uma cópia sem senha de um PDF que você tem direito de abrir."""
    from pypdf import PdfReader, PdfWriter
    r = PdfReader(caminho)
    if r.is_encrypted and not r.decrypt(senha):
        raise ValueError("Senha incorreta.")
    w = PdfWriter()
    w.append(r)
    with open(saida, "wb") as f:
        w.write(f)
    return saida


def metadados_pdf(caminho: str, senha: str | None = None) -> dict:
    """Título, autor, páginas e se está protegido. Em PDF protegido, informe a senha para ler o restante."""
    from pypdf import PdfReader
    r = PdfReader(caminho)
    protegido = r.is_encrypted
    if protegido and not (senha and r.decrypt(senha)):
        return {"titulo": None, "autor": None, "paginas": None, "protegido": True}
    m = r.metadata or {}
    return {"titulo": m.get("/Title"), "autor": m.get("/Author"), "paginas": len(r.pages), "protegido": protegido}


def imagens_para_pdf(imagens: list[str], saida: str) -> str:
    """Junta imagens (JPG/PNG), uma por página, em um PDF."""
    from PIL import Image
    ims = [Image.open(i).convert("RGB") for i in imagens]
    ims[0].save(saida, save_all=True, append_images=ims[1:])
    return saida


def pdf_para_imagens(caminho: str, pasta_saida: str, resolucao: int = 150) -> list[str]:
    """Converte cada página em PNG."""
    import pdfplumber
    Path(pasta_saida).mkdir(parents=True, exist_ok=True)
    saidas = []
    with pdfplumber.open(caminho) as pdf:
        for i, p in enumerate(pdf.pages, 1):
            dest = str(Path(pasta_saida) / f"{Path(caminho).stem}_p{i:03d}.png")
            p.to_image(resolution=resolucao).save(dest)
            saidas.append(dest)
    return saidas
