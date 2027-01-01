"""Aviso rápido que aparece e some sozinho (toast), sem interromper o usuário."""
from __future__ import annotations
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QLabel, QWidget


def notificar(parent: QWidget, texto: str, ms: int = 3000, cor: str = "#2e7d32") -> QLabel:
    """Mostra uma faixa no canto inferior direito da janela por `ms` milissegundos."""
    l = QLabel(texto, parent)
    l.setStyleSheet(f"background:{cor};color:white;padding:10px 16px;border-radius:6px;")
    l.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    l.adjustSize()
    l.move(max(parent.width() - l.width() - 20, 0), max(parent.height() - l.height() - 30, 0))
    l.show(); l.raise_()
    QTimer.singleShot(ms, l.deleteLater)
    return l


def copiar_para_area_de_transferencia(texto: str):
    """Copia o texto para a área de transferência."""
    from PySide6.QtWidgets import QApplication
    QApplication.clipboard().setText(texto)
