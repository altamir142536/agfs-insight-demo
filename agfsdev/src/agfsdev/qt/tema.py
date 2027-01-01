"""Tema claro e escuro e padrões visuais (cores, espaçamentos)."""
from __future__ import annotations
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

AZUL = "#1F4E79"


def aplicar_tema(app: QApplication, modo: str = "claro"):
    """modo: 'claro' ou 'escuro'. Usa o estilo Fusion, igual em todos os sistemas."""
    app.setStyle("Fusion")
    p = QPalette()
    if modo == "escuro":
        fundo, base, texto, destaque = QColor(37, 37, 38), QColor(30, 30, 30), QColor(235, 235, 235), QColor(86, 156, 214)
        p.setColor(QPalette.ColorRole.Window, fundo); p.setColor(QPalette.ColorRole.WindowText, texto)
        p.setColor(QPalette.ColorRole.Base, base); p.setColor(QPalette.ColorRole.AlternateBase, fundo)
        p.setColor(QPalette.ColorRole.Text, texto); p.setColor(QPalette.ColorRole.Button, fundo)
        p.setColor(QPalette.ColorRole.ButtonText, texto); p.setColor(QPalette.ColorRole.ToolTipBase, base)
        p.setColor(QPalette.ColorRole.ToolTipText, texto); p.setColor(QPalette.ColorRole.Highlight, destaque)
        p.setColor(QPalette.ColorRole.HighlightedText, QColor(0, 0, 0))
    else:
        p = app.style().standardPalette()
        p.setColor(QPalette.ColorRole.Highlight, QColor(AZUL))
        p.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
    app.setPalette(p)
    app.setProperty("agfsdev_tema", modo)


def alternar_tema(app: QApplication) -> str:
    """Troca claro <-> escuro e devolve o novo modo."""
    novo = "claro" if app.property("agfsdev_tema") == "escuro" else "escuro"
    aplicar_tema(app, novo)
    return novo


def estilo_botao_primario() -> str:
    """Folha de estilo para o botão principal da tela."""
    return f"QPushButton{{background:{AZUL};color:white;border:none;padding:8px 18px;border-radius:4px;font-weight:600}}" \
           "QPushButton:hover{background:#2a6aa5}QPushButton:disabled{background:#9aa5b1}"
