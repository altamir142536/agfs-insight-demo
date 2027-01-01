"""Tela de login padrão."""
from __future__ import annotations
from PySide6.QtWidgets import QDialog, QVBoxLayout, QFormLayout, QLineEdit, QPushButton, QLabel
from .tema import estilo_botao_primario


class DialogoLogin(QDialog):
    """Pede usuário e senha e chama `verificador(usuario, senha) -> bool`. Bloqueia após `max_tentativas` erros.

        dlg = DialogoLogin(lambda u, s: u == 'admin' and verificar_senha(s, hash_guardado))
        if dlg.exec(): usuario = dlg.usuario"""

    def __init__(self, verificador, parent=None, titulo: str = "Entrar", max_tentativas: int = 3):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.verificador, self.max, self.erros, self.usuario = verificador, max_tentativas, 0, ""
        self.u, self.s = QLineEdit(), QLineEdit()
        self.s.setEchoMode(QLineEdit.EchoMode.Password)
        self.msg = QLabel(""); self.msg.setStyleSheet("color:#c62828")
        self.ok = QPushButton("Entrar"); self.ok.setStyleSheet(estilo_botao_primario()); self.ok.setDefault(True)
        self.ok.clicked.connect(self._tentar)
        form = QFormLayout(); form.addRow("Usuário", self.u); form.addRow("Senha", self.s)
        lay = QVBoxLayout(self); lay.addLayout(form); lay.addWidget(self.msg); lay.addWidget(self.ok)

    def _tentar(self):
        if self.verificador(self.u.text().strip(), self.s.text()):
            self.usuario = self.u.text().strip()
            self.accept()
            return
        self.erros += 1
        self.s.clear()
        if self.erros >= self.max:
            self.msg.setText("Número de tentativas excedido.")
            self.ok.setEnabled(False)
            self.reject()
        else:
            self.msg.setText(f"Usuário ou senha incorretos. Tentativas restantes: {self.max - self.erros}.")
