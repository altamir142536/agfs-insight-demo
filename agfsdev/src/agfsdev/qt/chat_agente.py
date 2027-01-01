"""Janela de conversa com um agente de IA (PySide6). A chamada ao modelo roda em segundo plano: a tela não trava."""
from __future__ import annotations
from html import escape

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextBrowser, QVBoxLayout, QWidget


class _Trabalhador(QObject):
    pronto = Signal(object)
    falhou = Signal(str)

    def __init__(self, agente, pedido, historico):
        super().__init__()
        self.agente, self.pedido, self.historico = agente, pedido, historico

    def rodar(self):
        try:
            self.pronto.emit(self.agente.executar(self.pedido, self.historico))
        except Exception as e:  # noqa: BLE001
            self.falhou.emit(f"{type(e).__name__}: {e}")


class ChatAgente(QWidget):
    """Conversa com um Agente. Mantém o histórico da sessão e mostra as ferramentas usadas (transparência para o usuário).

        janela = ChatAgente(agente, titulo='Assistente'); janela.show()"""

    def __init__(self, agente, titulo: str = "Assistente", parent=None, mostrar_ferramentas: bool = True):
        super().__init__(parent)
        self.agente, self.historico, self.mostrar_ferramentas, self._fio, self._trab = agente, [], mostrar_ferramentas, None, None
        self.setWindowTitle(titulo)
        self.tela = QTextBrowser()
        self.entrada = QLineEdit()
        self.entrada.setPlaceholderText("Digite sua pergunta e tecle Enter")
        self.botao = QPushButton("Enviar")
        self.aviso = QLabel("Respostas de IA podem conter erros. Confira antes de usar.")
        self.aviso.setStyleSheet("color: gray; font-size: 11px;")
        linha = QHBoxLayout()
        linha.addWidget(self.entrada, 1)
        linha.addWidget(self.botao)
        lay = QVBoxLayout(self)
        lay.addWidget(self.tela, 1)
        lay.addLayout(linha)
        lay.addWidget(self.aviso)
        self.botao.clicked.connect(self.enviar)
        self.entrada.returnPressed.connect(self.enviar)
        self.resize(640, 520)

    def _linha(self, quem: str, texto: str, cor: str) -> None:
        self.tela.append(f'<p><b style="color:{cor}">{escape(quem)}:</b> {escape(texto).replace(chr(10), "<br>")}</p>')

    def ocupado(self) -> bool:
        """True enquanto o agente está respondendo."""
        return self._fio is not None

    def enviar(self) -> None:
        """Envia o texto digitado ao agente (ignora se vazio ou se já está respondendo)."""
        pedido = self.entrada.text().strip()
        if not pedido or self.ocupado():
            return
        self.entrada.clear()
        self._linha("Você", pedido, "#1565c0")
        self.botao.setEnabled(False)
        self.entrada.setEnabled(False)
        self._pedido = pedido
        self._fio, self._trab = QThread(self), _Trabalhador(self.agente, pedido, list(self.historico))
        self._trab.moveToThread(self._fio)
        self._fio.started.connect(self._trab.rodar)
        self._trab.pronto.connect(self._ao_pronto, Qt.ConnectionType.QueuedConnection)
        self._trab.falhou.connect(self._ao_falhar, Qt.ConnectionType.QueuedConnection)
        self._fio.start()

    def _liberar(self) -> None:
        self._fio.quit()
        self._fio.wait(2000)
        self._fio, self._trab = None, None
        self.botao.setEnabled(True)
        self.entrada.setEnabled(True)
        self.entrada.setFocus()

    def _ao_pronto(self, r) -> None:
        if self.mostrar_ferramentas:
            for p in r.passos:
                self._linha("ferramenta", f"{p['ferramenta']} → {p['resultado'][:120]}", "gray")
        self._linha("Assistente", r.texto, "#2e7d32" if r.ok else "#c62828")
        self.historico += [("user", self._pedido), ("assistant", r.texto)]
        self._liberar()

    def _ao_falhar(self, msg: str) -> None:
        self._linha("Erro", msg, "#c62828")
        self._liberar()
