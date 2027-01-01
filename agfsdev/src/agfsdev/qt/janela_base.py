"""Janela principal padrão: menu Arquivo/Exibir/Ajuda, barra de status, tema e tamanho lembrado."""
from __future__ import annotations
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMainWindow, QApplication
from . import dialogos, tema
from .configuracao import Configuracoes


class JanelaPadrao(QMainWindow):
    """Base para as janelas dos sistemas da empresa.

        class Minha(JanelaPadrao):
            def __init__(self): super().__init__('Meu App', '1.0', 'Minha Empresa'); self.setCentralWidget(...)"""

    def __init__(self, nome: str, versao: str = "1.0", empresa: str = "", descricao: str = ""):
        super().__init__()
        self.nome, self.versao, self.empresa, self.descricao = nome, versao, empresa, descricao
        self.setWindowTitle(f"{nome} {versao}")
        self.cfg = Configuracoes(empresa or "SH", nome.replace(" ", ""))
        self.resize(1000, 650)
        self.cfg.restaurar_janela(self)
        m_arq = self.menuBar().addMenu("&Arquivo")
        self.acao_sair = QAction("&Sair", self, shortcut=QKeySequence.StandardKey.Quit, triggered=self.close)
        m_arq.addAction(self.acao_sair)
        m_ver = self.menuBar().addMenu("&Exibir")
        m_ver.addAction(QAction("Alternar tema claro/escuro", self, shortcut="Ctrl+T", triggered=self._alternar))
        m_aj = self.menuBar().addMenu("A&juda")
        m_aj.addAction(QAction("&Sobre", self, triggered=lambda: dialogos.dialogo_sobre(nome, versao, descricao, empresa, self)))
        self.statusBar().showMessage("Pronto")
        modo = self.cfg.ler("tema", "claro")
        if QApplication.instance():
            tema.aplicar_tema(QApplication.instance(), modo)

    def _alternar(self):
        self.cfg.gravar("tema", tema.alternar_tema(QApplication.instance()))

    def status(self, texto: str, ms: int = 5000):
        """Mensagem temporária na barra de status."""
        self.statusBar().showMessage(texto, ms)

    def closeEvent(self, e):
        """Guarda o tamanho e a posição da janela ao fechar."""
        self.cfg.salvar_janela(self)
        super().closeEvent(e)
