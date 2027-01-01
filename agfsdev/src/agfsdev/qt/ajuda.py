"""Janela de ajuda e assistente (PySide6): busca, lista de tópicos, leitura, botões de WhatsApp/e-mail e cópia do diagnóstico.

    from agfsdev.qt.ajuda import JanelaAjuda, AssistenteDialogo
    JanelaAjuda(ajuda, suporte=Suporte(whatsapp="(11) 91234-5678", email="ajuda@exemplo.com.br"), sistema="Cesta Boa").exec()

O botão de WhatsApp só ABRE a conversa com a mensagem pronta (a pessoa envia). Testado só com Qt offscreen."""
from __future__ import annotations

import webbrowser

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSplitter,
                               QTextBrowser, QVBoxLayout, QWidget)

from ..ajuda import Ajuda, Assistente, Faq, Suporte, Topico, relatorio_suporte


class JanelaAjuda(QDialog):
    def __init__(self, ajuda: Ajuda, suporte: Suporte | None = None, sistema: str = "Sistema", versao: str = "", abrir=webbrowser.open, parent=None):
        super().__init__(parent)
        self.ajuda, self.suporte, self.sistema, self.versao, self._abrir = ajuda, suporte, sistema, versao, abrir
        self.ultimo_link = ""
        self.setWindowTitle(f"Ajuda — {sistema}")
        self.resize(820, 520)
        self.busca = QLineEdit()
        self.busca.setPlaceholderText("Digite o que você procura…")
        self.busca.textChanged.connect(self._buscar)
        self.lista = QListWidget()
        self.lista.currentItemChanged.connect(self._mostrar)
        self.leitor = QTextBrowser()
        self.leitor.setOpenExternalLinks(False)
        esquerda = QWidget()
        le = QVBoxLayout(esquerda)
        le.setContentsMargins(0, 0, 0, 0)
        le.addWidget(self.busca)
        le.addWidget(self.lista)
        div = QSplitter(Qt.Orientation.Horizontal)
        div.addWidget(esquerda)
        div.addWidget(self.leitor)
        div.setSizes([260, 560])
        self.status = QLabel("")
        self.status.setWordWrap(True)
        raiz = QVBoxLayout(self)
        raiz.addWidget(div)
        raiz.addWidget(self.status)
        botoes = QHBoxLayout()
        self.b_whats, self.b_email, self.b_diag = QPushButton("Falar no WhatsApp"), QPushButton("Enviar e-mail"), QPushButton("Copiar diagnóstico")
        self.b_whats.clicked.connect(self.abrir_whatsapp)
        self.b_email.clicked.connect(self.abrir_email)
        self.b_diag.clicked.connect(self.copiar_diagnostico)
        self.b_whats.setVisible(bool(suporte and suporte.whatsapp))
        self.b_email.setVisible(bool(suporte and suporte.email))
        for b in (self.b_whats, self.b_email, self.b_diag):
            botoes.addWidget(b)
        botoes.addStretch()
        fechar = QPushButton("Fechar")
        fechar.clicked.connect(self.accept)
        botoes.addWidget(fechar)
        raiz.addLayout(botoes)
        if suporte and (st := suporte.status()):
            self.status.setText(st["mensagem"])
        self._buscar("")

    def _buscar(self, texto: str) -> None:
        self.lista.clear()
        if texto.strip():
            itens = [i for _, i in self.ajuda.buscar(texto)]
        else:
            itens = [t for ts in self.ajuda.categorias().values() for t in ts] + list(self.ajuda.faqs)
        for i in itens:
            li = QListWidgetItem(i.titulo if isinstance(i, Topico) else "? " + i.pergunta)
            li.setData(Qt.ItemDataRole.UserRole, i)
            self.lista.addItem(li)
        if self.lista.count():
            self.lista.setCurrentRow(0)
        else:
            self.leitor.setPlainText("Nada encontrado. Tente outras palavras ou fale com o suporte." if texto.strip() else "")

    def _mostrar(self, atual, _antes=None) -> None:
        if atual is None:
            return
        i = atual.data(Qt.ItemDataRole.UserRole)
        if isinstance(i, Faq):
            self.leitor.setPlainText(f"{i.pergunta}\n\n{i.resposta}")
        else:
            self.leitor.setPlainText(f"{i.titulo}\n\n{i.texto}")

    def diagnostico(self) -> str:
        return relatorio_suporte(self.sistema, self.versao)

    def abrir_whatsapp(self) -> None:
        if self.suporte:
            self.ultimo_link = self.suporte.link_whatsapp(f"Olá! Preciso de ajuda com o {self.sistema}.")
            self._abrir(self.ultimo_link)

    def abrir_email(self) -> None:
        if self.suporte:
            self.ultimo_link = self.suporte.link_email(f"Ajuda — {self.sistema}")
            self._abrir(self.ultimo_link)

    def copiar_diagnostico(self) -> None:
        QApplication.clipboard().setText(self.diagnostico())
        self.status.setText("Diagnóstico copiado. Cole na conversa com o suporte (confira antes de enviar).")


class AssistenteDialogo(QDialog):
    """Mostra um Assistente: uma pergunta por vez com botões de resposta, botão Voltar e, se a solução pedir, botão para chamar o suporte."""

    def __init__(self, assistente: Assistente, suporte: Suporte | None = None, sistema: str = "Sistema", abrir=webbrowser.open, parent=None):
        super().__init__(parent)
        self.a, self.suporte, self.sistema, self._abrir, self.ultimo_link = assistente, suporte, sistema, abrir, ""
        self.a.iniciar()
        self.setWindowTitle(assistente.titulo)
        self.setMinimumWidth(480)
        self.texto = QLabel("")
        self.texto.setWordWrap(True)
        self.texto.setTextFormat(Qt.TextFormat.PlainText)
        self.lay_opcoes = QVBoxLayout()
        self.voltar_btn = QPushButton("Voltar")
        self.voltar_btn.clicked.connect(lambda: (self.a.voltar(), self._desenhar()))
        self.chamar_btn = QPushButton("Falar com o suporte pelo WhatsApp")
        self.chamar_btn.clicked.connect(self.chamar)
        raiz = QVBoxLayout(self)
        raiz.addWidget(self.texto)
        raiz.addLayout(self.lay_opcoes)
        raiz.addWidget(self.chamar_btn)
        raiz.addWidget(self.voltar_btn)
        self._desenhar()

    def _desenhar(self) -> None:
        while self.lay_opcoes.count():
            w = self.lay_opcoes.takeAt(0).widget()
            if w:
                w.deleteLater()
        p, s = self.a.pergunta_atual, self.a.solucao_atual
        self.chamar_btn.setVisible(False)
        if p:
            self.texto.setText(p.texto)
            for n, o in enumerate(p.opcoes):
                b = QPushButton(o.texto)
                b.clicked.connect(lambda _=False, n=n: (self.a.responder(n), self._desenhar()))
                self.lay_opcoes.addWidget(b)
        elif s:
            self.texto.setText(f"{s.titulo}\n\n{s.texto}")
            self.chamar_btn.setVisible(bool(s.chamado and self.suporte and self.suporte.whatsapp))
        self.voltar_btn.setEnabled(bool(self.a._pilha))

    def chamar(self) -> None:
        if self.suporte:
            self.ultimo_link = self.suporte.link_whatsapp(f"Olá! Preciso de ajuda com o {self.sistema}.\n\n{self.a.resumo()}")
            self._abrir(self.ultimo_link)
