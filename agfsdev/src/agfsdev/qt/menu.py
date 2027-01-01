"""Barra de menus do Qt a partir de um `agfsdev.menus.Menu`."""
from __future__ import annotations
from typing import Callable

from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMainWindow, QMenu

from ..menus import Menu, filtrar


def montar_menu_qt(janela: QMainWindow, menu: Menu, pode: Callable[[str], bool] | None = None,
                   ao_abrir_url: Callable[[str], None] | None = None) -> dict[str, QAction]:
    """Cria a barra de menus da janela (limpando a anterior). Itens com `acao` chamam a função; itens só com `url` chamam `ao_abrir_url(url)`.
    Itens com `habilitado` ficam cinza quando a função devolve False (reavaliado cada vez que o menu abre).
    Devolve {id: QAction} dos itens que têm `id`, para você ligar/desligar depois."""
    barra = janela.menuBar()
    barra.clear()
    por_id: dict[str, QAction] = {}
    visivel = filtrar(menu, pode)

    def preencher(pai, itens):
        for i in itens:
            if i.separador:
                pai.addSeparator()
                continue
            if i.filhos:
                preencher(pai.addMenu(i.rotulo), i.filhos)
                continue
            a = QAction(i.rotulo, janela)
            if i.atalho:
                a.setShortcut(QKeySequence(i.atalho))
            if i.descricao:
                a.setStatusTip(i.descricao)
            if i.acao:
                a.triggered.connect(lambda _=False, f=i.acao: f())
            elif i.url and ao_abrir_url:
                a.triggered.connect(lambda _=False, u=i.url: ao_abrir_url(u))
            if i.habilitado is not None:
                a.setEnabled(bool(i.habilitado()))
                if isinstance(pai, QMenu):
                    pai.aboutToShow.connect(lambda a=a, h=i.habilitado: a.setEnabled(bool(h())))
            pai.addAction(a)
            if i.id:
                por_id[i.id] = a

    preencher(barra, visivel.itens)
    return por_id
