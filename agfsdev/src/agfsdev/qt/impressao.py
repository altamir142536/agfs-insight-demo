"""Impressão e PDF a partir de widgets e HTML."""
from __future__ import annotations
from PySide6.QtCore import QMarginsF, QPoint
from PySide6.QtGui import QPageLayout, QPageSize, QTextDocument, QPainter
from PySide6.QtPrintSupport import QPrinter


def html_para_pdf(html: str, caminho: str) -> str:
    """Converte HTML simples em PDF A4 usando o motor do Qt."""
    imp = QPrinter(QPrinter.PrinterMode.HighResolution)
    imp.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    imp.setOutputFileName(caminho)
    imp.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait, QMarginsF(15, 15, 15, 15)))
    doc = QTextDocument()
    doc.setHtml(html)
    doc.print_(imp)
    return caminho


def widget_para_pdf(widget, caminho: str) -> str:
    """Tira uma 'foto' do widget e grava em PDF (útil para imprimir uma tela de resultado)."""
    imp = QPrinter(QPrinter.PrinterMode.HighResolution)
    imp.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    imp.setOutputFileName(caminho)
    p = QPainter(imp)
    area = imp.pageRect(QPrinter.Unit.DevicePixel)
    escala = min(area.width() / widget.width(), area.height() / widget.height())
    p.scale(escala, escala)
    widget.render(p, QPoint(0, 0))
    p.end()
    return caminho


def widget_para_png(widget, caminho: str) -> str:
    """Grava uma captura do widget em PNG."""
    widget.grab().save(caminho)
    return caminho
