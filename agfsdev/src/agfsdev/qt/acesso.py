"""Telas de abertura e de acesso (PySide6): splash dos anos 90, login, cadastro, recuperação de senha e segundo fator.

    from agfsdev.qt.acesso import TelaSplash, JanelaAcesso
    splash = TelaSplash("Cesta Boa", versao="2.0", empresa="AGFS Desenvolvimento", passos=["Abrindo banco", "Carregando menus"])
    splash.exec_ate_fim()                                   # mostra, espera terminar (clique ou Esc pula)
    janela = JanelaAcesso(contas, sistema="Cesta Boa", estilo="classico90")
    if janela.exec():
        sessao = janela.sessao                              # {"token", "login", "perfil", "nome", ...}

Quem confere as senhas é o `Contas` (agfsdev.contas); estas telas só desenham e chamam. Mensagens de erro vêm de lá,
sem revelar se o usuário existe. A conferência de senha leva uma fração de segundo (de propósito) e roda na thread da tela.
Testado apenas com Qt "offscreen" (sem tela real): confira o visual no seu computador."""
from __future__ import annotations

from PySide6.QtCore import QEventLoop, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from ..contas import Contas, ErroConta, ErroLogin, Requer2FA
from ..senhas import avaliar_senha
from ..telas_abertura import FONTE, quebrar_em_linhas, sem_acento

ESTILOS_ACESSO = {
    "classico90": {"fundo": "#000080", "texto": "#ffff55", "campo": "#ffffff", "campo_texto": "#000000", "botao": "#c0c0c0",
                   "botao_texto": "#000000", "erro": "#ff5555", "ok": "#55ff55", "fonte": "Courier New", "borda": "#ffffff"},
    "moderno": {"fundo": "#f5f7fb", "texto": "#1c2333", "campo": "#ffffff", "campo_texto": "#1c2333", "botao": "#1565c0",
                "botao_texto": "#ffffff", "erro": "#c62828", "ok": "#2e7d32", "fonte": "Segoe UI", "borda": "#9fb3d1"},
}
_COR_FORCA = ["#c62828", "#ef6c00", "#f9a825", "#7cb342", "#2e7d32"]
PALETAS_QT = {"classico": ("#1c3dff", "#00d5ff", "#ffee00"), "fogo": ("#7a0000", "#ff3b00", "#ffd000"), "oceano": ("#001a66", "#0066ff", "#00e5ff"),
              "fosforo": ("#006600", "#00ff41"), "ambar": ("#7a4a00", "#ffb000"), "arco-iris": ("#ff3b30", "#ffcc00", "#34c759", "#0a84ff", "#bf5af2")}


def _css(e: dict) -> str:
    return (f"QDialog,QWidget#pagina{{background:{e['fundo']};color:{e['texto']};font-family:'{e['fonte']}';font-size:14px}}"
            f"QLabel{{color:{e['texto']}}} QLabel#erro{{color:{e['erro']}}} QLabel#ok{{color:{e['ok']}}} QLabel#titulo{{font-size:22px;font-weight:bold}}"
            f"QLineEdit{{background:{e['campo']};color:{e['campo_texto']};border:2px solid {e['borda']};padding:5px}}"
            f"QPushButton{{background:{e['botao']};color:{e['botao_texto']};border:2px outset {e['borda']};padding:6px 14px;font-weight:bold}}"
            f"QPushButton:disabled{{color:#777}} QPushButton#link{{background:transparent;border:none;color:{e['texto']};text-decoration:underline;font-weight:normal}}"
            f"QCheckBox{{color:{e['texto']}}} QProgressBar{{border:2px solid {e['borda']};background:#000;text-align:center;color:#fff;height:16px}}"
            f"QProgressBar::chunk{{background:{e['ok']}}}")


class TelaSplash(QWidget):
    """Tela de abertura sem moldura: nome do sistema em letras grandes de pixel, barra e passos de carregamento.

    `passos` são textos mostrados em sequência (um a cada `intervalo_ms`); o sinal `terminou` sai ao fim. Clique ou Esc pulam.
    Para trabalho de verdade (abrir banco etc.), faça-o em `ao_passo(indice, texto)` ou antes de mostrar."""
    terminou = Signal()

    def __init__(self, nome: str, versao: str = "", subtitulo: str = "", empresa: str = "", passos: list[str] | None = None,
                 paleta: str = "classico", fundo: str = "#02020a", intervalo_ms: int = 450, ao_passo=None, parent=None, tamanho=(760, 420)):
        super().__init__(parent, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint)
        if paleta not in PALETAS_QT:
            raise ValueError(f"Paleta desconhecida: {paleta}. Use uma de {tuple(PALETAS_QT)}.")
        self.nome, self.versao, self.subtitulo, self.empresa = nome, versao, subtitulo, empresa
        self.passos, self.paleta, self.fundo, self.ao_passo = list(passos or []), paleta, fundo, ao_passo
        self.indice, self.concluido = 0, False
        self.setFixedSize(*tamanho)
        self._relogio = QTimer(self)
        self._relogio.setInterval(max(1, intervalo_ms))
        self._relogio.timeout.connect(self._avancar)

    @property
    def percentual(self) -> float:
        return 100.0 if self.concluido or not self.passos else 100.0 * self.indice / len(self.passos)

    @property
    def mensagem(self) -> str:
        if self.concluido:
            return "Pronto!"
        return self.passos[self.indice] if self.indice < len(self.passos) else ""

    def iniciar(self) -> None:
        """Mostra a tela e começa a andar pelos passos."""
        self.show()
        self.raise_()
        if not self.passos:
            self.concluido = True
            self.update()
        self._relogio.start()
        if self.passos and self.ao_passo:
            self.ao_passo(0, self.passos[0])

    def _avancar(self) -> None:
        if self.concluido:
            self._relogio.stop()
            self.terminou.emit()
            return
        self.indice += 1
        if self.indice >= len(self.passos):
            self.concluido = True
        elif self.ao_passo:
            self.ao_passo(self.indice, self.passos[self.indice])
        self.update()

    def pular(self) -> None:
        """Vai direto ao fim (clique ou Esc)."""
        self.concluido = True
        self._relogio.stop()
        self.update()
        self.terminou.emit()

    def mousePressEvent(self, evento) -> None:  # noqa: N802
        self.pular()

    def keyPressEvent(self, evento) -> None:  # noqa: N802
        if evento.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Space):
            self.pular()

    def exec_ate_fim(self) -> None:
        """Mostra e só volta quando a abertura terminar (ou for pulada)."""
        laco = QEventLoop()
        self.terminou.connect(laco.quit)
        self.iniciar()
        laco.exec()
        self.close()

    def paintEvent(self, evento) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        L, A = self.width(), self.height()
        p.fillRect(0, 0, L, A, QColor(self.fundo))
        linhas = quebrar_em_linhas(self.nome, 30)
        cols_max = max(len(x) for x in linhas) * 6 - 1
        px = max(2, min(14, int((L - 80) / cols_max)))
        topo = 36
        cores = [QColor(c) for c in PALETAS_QT[self.paleta]]
        grad = QLinearGradient(QPointF((L - cols_max * px) / 2, 0), QPointF((L + cols_max * px) / 2, 0))
        for i, c in enumerate(cores):
            grad.setColorAt(i / max(1, len(cores) - 1), c)
        sombra = QColor(0, 0, 0, 170)
        y = topo
        for linha in linhas:
            x0 = (L - (len(linha) * 6 - 1) * px) / 2
            for k, ch in enumerate(linha):
                for r, bits in enumerate(FONTE[ch]):
                    for c, b in enumerate(bits):
                        if b == "1":
                            rect = QRectF(x0 + (k * 6 + c) * px, y + r * px, px - 1, px - 1)
                            p.fillRect(rect.translated(px * 0.35, px * 0.35), sombra)
                            p.fillRect(rect, grad)
            y += 8 * px
        fonte = QFont("Courier New", 12)
        fonte.setStyleHint(QFont.StyleHint.Monospace)
        p.setFont(fonte)
        p.setPen(QColor("#d8e6ff"))
        y += 6
        for texto in (self.subtitulo, f"Versão {self.versao}" if self.versao else ""):
            if texto:
                p.drawText(QRectF(0, y, L, 22), Qt.AlignmentFlag.AlignCenter, texto)
                y += 22
        # barra de carregamento em blocos
        bw, bh, bx, by = int(L * 0.6), 18, int(L * 0.2), A - 92
        p.setPen(QPen(QColor("#7fa8ff"), 2))
        p.drawRect(bx, by, bw, bh)
        cheio = int((bw - 6) * self.percentual / 100)
        p.fillRect(bx + 3, by + 3, cheio, bh - 5, QColor("#00d5ff"))
        p.setPen(QColor("#9fb3d1"))
        p.drawText(QRectF(0, by + 24, L, 20), Qt.AlignmentFlag.AlignCenter, f"{self.mensagem}  {self.percentual:3.0f}%")
        if self.empresa:
            p.drawText(QRectF(0, A - 30, L, 20), Qt.AlignmentFlag.AlignCenter, self.empresa)
        p.setPen(QPen(QColor("#7fa8ff"), 2))
        p.drawRect(1, 1, L - 3, A - 3)
        p.end()


class JanelaAcesso(QDialog):
    """Janela única de acesso: Entrar, Cadastro, Esqueci a senha (com código), 2º fator e confirmação de e-mail.

    `estilo`: "classico90" (azul e amarelo) ou "moderno". `termos`: texto dos termos de uso; se dado, o cadastro exige o aceite
    (o texto dos termos e da privacidade deve ser revisado por profissional). Resultado em `.sessao` depois de `exec()` aceito."""
    PAGINAS = ("entrar", "dois_fatores", "cadastro", "esqueci", "nova_senha", "confirmar")

    def __init__(self, contas: Contas, sistema: str | None = None, estilo: str = "classico90", termos: str | None = None,
                 permitir_cadastro: bool = True, parent=None):
        super().__init__(parent)
        if estilo not in ESTILOS_ACESSO:
            raise ValueError(f"Estilo desconhecido: {estilo}. Use um de {tuple(ESTILOS_ACESSO)}.")
        self.contas, self.sistema, self.estilo = contas, sistema or contas.sistema, estilo
        self.termos, self.permitir_cadastro, self.sessao = termos, permitir_cadastro, None
        self._pendente: tuple[str, str] | None = None            # (identificador, senha) aguardando o 2º fator
        self._ident_conf = ""
        self.setWindowTitle(f"{self.sistema} — Acesso")
        self.setStyleSheet(_css(ESTILOS_ACESSO[estilo]))
        self.setMinimumWidth(460)
        self.pilha = QStackedWidget()
        raiz = QVBoxLayout(self)
        raiz.addWidget(self.pilha)
        for nome in self.PAGINAS:
            self.pilha.addWidget(getattr(self, f"_pag_{nome}")())
        self.ir("entrar")

    # ------------------------------------------------------------------ utilidades
    def ir(self, pagina: str) -> None:
        """Mostra a página pelo nome."""
        self.pilha.setCurrentIndex(self.PAGINAS.index(pagina))
        for r in self._msgs:
            r.setText("")
        foco = {"entrar": self.e_usuario, "dois_fatores": self.d_codigo, "cadastro": self.c_nome, "esqueci": self.f_ident,
                "nova_senha": self.n_codigo, "confirmar": self.k_codigo}[pagina]
        foco.setFocus()

    @property
    def pagina_atual(self) -> str:
        return self.PAGINAS[self.pilha.currentIndex()]

    def _base(self, titulo: str, subtitulo: str = ""):
        w = QWidget()
        w.setObjectName("pagina")
        lay = QVBoxLayout(w)
        t = QLabel(titulo)
        t.setObjectName("titulo")
        lay.addWidget(t)
        if subtitulo:
            s = QLabel(subtitulo)
            s.setWordWrap(True)
            lay.addWidget(s)
        return w, lay

    def _msg(self) -> QLabel:
        m = QLabel("")
        m.setWordWrap(True)
        m.setObjectName("erro")
        if not hasattr(self, "_msgs"):
            self._msgs: list[QLabel] = []
        self._msgs.append(m)
        return m

    @staticmethod
    def _senha(dica: str = "") -> QLineEdit:
        c = QLineEdit()
        c.setEchoMode(QLineEdit.EchoMode.Password)
        c.setPlaceholderText(dica)
        return c

    @staticmethod
    def _link(texto: str, destino) -> QPushButton:
        b = QPushButton(texto)
        b.setObjectName("link")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFlat(True)
        b.clicked.connect(destino)
        return b

    def _erro(self, rotulo: QLabel, texto: str) -> None:
        rotulo.setObjectName("erro")
        rotulo.setStyleSheet(_css(ESTILOS_ACESSO[self.estilo]))
        rotulo.setText(texto)

    def _ok(self, rotulo: QLabel, texto: str) -> None:
        rotulo.setObjectName("ok")
        rotulo.setStyleSheet(_css(ESTILOS_ACESSO[self.estilo]))
        rotulo.setText(texto)

    def _mostrar_senha(self, *campos: QLineEdit) -> QCheckBox:
        cx = QCheckBox("Mostrar senha")
        cx.toggled.connect(lambda v: [c.setEchoMode(QLineEdit.EchoMode.Normal if v else QLineEdit.EchoMode.Password) for c in campos])
        return cx

    # ------------------------------------------------------------------ páginas
    def _pag_entrar(self) -> QWidget:
        w, lay = self._base(self.sistema, "Entre com seu usuário (ou e-mail) e sua senha.")
        self.e_usuario, self.e_senha = QLineEdit(), self._senha()
        self.e_msg = self._msg()
        form = QFormLayout()
        form.addRow("Usuário ou e-mail", self.e_usuario)
        form.addRow("Senha", self.e_senha)
        lay.addLayout(form)
        lay.addWidget(self._mostrar_senha(self.e_senha))
        lay.addWidget(self.e_msg)
        self.e_botao = QPushButton("Entrar")
        self.e_botao.setDefault(True)
        self.e_botao.clicked.connect(self._entrar)
        self.e_senha.returnPressed.connect(self._entrar)
        self.e_usuario.returnPressed.connect(self.e_senha.setFocus)
        lay.addWidget(self.e_botao)
        linha = QHBoxLayout()
        linha.addWidget(self._link("Esqueci minha senha", lambda: self.ir("esqueci")))
        if self.permitir_cadastro:
            linha.addWidget(self._link("Criar conta", lambda: self.ir("cadastro")))
        lay.addLayout(linha)
        return w

    def _entrar(self) -> None:
        ident, senha = self.e_usuario.text().strip(), self.e_senha.text()
        if not ident or not senha:
            self._erro(self.e_msg, "Informe o usuário e a senha.")
            return
        try:
            self.sessao = self.contas.entrar(ident, senha)
        except Requer2FA:
            self._pendente = (ident, senha)
            self.ir("dois_fatores")
            return
        except ErroLogin as erro:
            self.e_senha.clear()
            self._erro(self.e_msg, str(erro))
            return
        self.e_senha.clear()
        self.accept()

    def _pag_dois_fatores(self) -> QWidget:
        w, lay = self._base("Verificação em duas etapas", "Digite o código de 6 números do seu aplicativo autenticador (ou um código de reserva).")
        self.d_codigo, self.d_msg = QLineEdit(), self._msg()
        self.d_codigo.setPlaceholderText("000000")
        lay.addWidget(self.d_codigo)
        lay.addWidget(self.d_msg)
        b = QPushButton("Confirmar")
        b.setDefault(True)
        b.clicked.connect(self._confirmar_2fa)
        self.d_codigo.returnPressed.connect(self._confirmar_2fa)
        lay.addWidget(b)
        lay.addWidget(self._link("Voltar", lambda: (setattr(self, "_pendente", None), self.ir("entrar"))))
        return w

    def _confirmar_2fa(self) -> None:
        if not self._pendente:
            self.ir("entrar")
            return
        try:
            self.sessao = self.contas.entrar(self._pendente[0], self._pendente[1], codigo_2fa=self.d_codigo.text().strip())
        except ErroLogin as erro:
            self.d_codigo.clear()
            self._erro(self.d_msg, str(erro))
            return
        self._pendente = None
        self.accept()

    def _pag_cadastro(self) -> QWidget:
        w, lay = self._base("Criar conta", "Preencha os dados. A senha precisa ser forte: uma frase longa é a melhor escolha.")
        self.c_nome, self.c_login, self.c_email = QLineEdit(), QLineEdit(), QLineEdit()
        self.c_senha, self.c_conf = self._senha(), self._senha()
        self.c_forca, self.c_forca_txt, self.c_msg = QProgressBar(), QLabel(""), self._msg()
        self.c_forca_txt.setWordWrap(True)
        self.c_forca.setRange(0, 4)
        self.c_forca.setTextVisible(False)
        self.c_senha.textChanged.connect(self._atualizar_forca)
        form = QFormLayout()
        for rotulo, campo in (("Nome", self.c_nome), ("Usuário", self.c_login), ("E-mail", self.c_email), ("Senha", self.c_senha)):
            form.addRow(rotulo, campo)
        form.addRow("", self.c_forca)
        form.addRow("", self.c_forca_txt)
        form.addRow("Repita a senha", self.c_conf)
        lay.addLayout(form)
        lay.addWidget(self._mostrar_senha(self.c_senha, self.c_conf))
        self.c_aceite = QCheckBox("Li e aceito os termos de uso")
        self.c_aceite.setVisible(bool(self.termos))
        lay.addWidget(self.c_aceite)
        lay.addWidget(self.c_msg)
        b = QPushButton("Criar conta")
        b.clicked.connect(self._cadastrar)
        lay.addWidget(b)
        lay.addWidget(self._link("Já tenho conta", lambda: self.ir("entrar")))
        return w

    def _atualizar_forca(self) -> None:
        senha = self.c_senha.text()
        if not senha:
            self.c_forca.setValue(0)
            self.c_forca_txt.setText("")
            return
        r = avaliar_senha(senha, login=self.c_login.text(), email=self.c_email.text(), nome=self.c_nome.text())
        self.c_forca.setValue(r["pontuacao"])
        self.c_forca.setStyleSheet(f"QProgressBar::chunk{{background:{_COR_FORCA[r['pontuacao']]}}}")
        dica = f" — {r['sugestoes'][0]}" if r["sugestoes"] else ""
        self.c_forca_txt.setText(f"Senha {r['rotulo']}{dica}")

    def _cadastrar(self) -> None:
        if self.c_senha.text() != self.c_conf.text():
            self._erro(self.c_msg, "As senhas não são iguais.")
            return
        if self.termos and not self.c_aceite.isChecked():
            self._erro(self.c_msg, "Para criar a conta é preciso aceitar os termos de uso.")
            return
        try:
            conta = self.contas.cadastrar(self.c_login.text(), self.c_email.text(), self.c_senha.text(), self.c_nome.text())
        except ErroConta as erro:
            self._erro(self.c_msg, " ".join([str(erro), *erro.problemas]) if erro.problemas else str(erro))
            return
        login = conta["login"]
        self.e_usuario.setText(login)
        senha_digitada = self.c_senha.text()
        for c in (self.c_senha, self.c_conf):
            c.clear()
        if self.contas.exigir_confirmacao_email:
            self._ident_conf = login
            self.ir("confirmar")
            self._ok(self.k_msg, "Enviamos um código de confirmação para o seu e-mail.")
        else:
            self.ir("entrar")
            self._ok(self.e_msg, "Conta criada! Entre com a sua senha.")
        del senha_digitada

    def _pag_confirmar(self) -> QWidget:
        w, lay = self._base("Confirme seu e-mail", "Digite o código que enviamos para o seu e-mail.")
        self.k_codigo, self.k_msg = QLineEdit(), self._msg()
        lay.addWidget(self.k_codigo)
        lay.addWidget(self.k_msg)
        b = QPushButton("Confirmar")
        b.clicked.connect(self._confirmar_email)
        self.k_codigo.returnPressed.connect(self._confirmar_email)
        lay.addWidget(b)
        lay.addWidget(self._link("Reenviar código", self._reenviar))
        lay.addWidget(self._link("Voltar", lambda: self.ir("entrar")))
        return w

    def _confirmar_email(self) -> None:
        try:
            self.contas.confirmar_email(self._ident_conf, self.k_codigo.text())
        except (ErroConta, ErroLogin) as erro:
            self._erro(self.k_msg, str(erro))
            return
        self.k_codigo.clear()
        self.ir("entrar")
        self._ok(self.e_msg, "E-mail confirmado! Entre com a sua senha.")

    def _reenviar(self) -> None:
        try:
            self.contas.reenviar_confirmacao(self._ident_conf)
            self._ok(self.k_msg, "Se for preciso, um novo código foi enviado.")
        except Exception as erro:  # noqa: BLE001
            self._erro(self.k_msg, str(erro))

    def _pag_esqueci(self) -> QWidget:
        w, lay = self._base("Esqueci minha senha", "Informe seu usuário ou e-mail. Se a conta existir, enviaremos um código por e-mail.")
        self.f_ident, self.f_msg = QLineEdit(), self._msg()
        lay.addWidget(self.f_ident)
        lay.addWidget(self.f_msg)
        b = QPushButton("Enviar código")
        b.clicked.connect(self._pedir_recuperacao)
        self.f_ident.returnPressed.connect(self._pedir_recuperacao)
        lay.addWidget(b)
        lay.addWidget(self._link("Já tenho um código", lambda: (self.n_ident.setText(self.f_ident.text()), self.ir("nova_senha"))))
        lay.addWidget(self._link("Voltar", lambda: self.ir("entrar")))
        return w

    def _pedir_recuperacao(self) -> None:
        ident = self.f_ident.text().strip()
        if not ident:
            self._erro(self.f_msg, "Informe o usuário ou o e-mail.")
            return
        try:
            self.contas.solicitar_recuperacao(ident)
        except RuntimeError as erro:
            self._erro(self.f_msg, str(erro))
            return
        self.n_ident.setText(ident)
        self.ir("nova_senha")
        self._ok(self.n_msg, "Se a conta existir, o código foi enviado ao e-mail cadastrado. Ele vale por poucos minutos.")

    def _pag_nova_senha(self) -> QWidget:
        w, lay = self._base("Criar nova senha", "Digite o código recebido e escolha a nova senha.")
        self.n_ident, self.n_codigo = QLineEdit(), QLineEdit()
        self.n_senha, self.n_conf, self.n_msg = self._senha(), self._senha(), self._msg()
        form = QFormLayout()
        form.addRow("Usuário ou e-mail", self.n_ident)
        form.addRow("Código", self.n_codigo)
        form.addRow("Nova senha", self.n_senha)
        form.addRow("Repita", self.n_conf)
        lay.addLayout(form)
        lay.addWidget(self._mostrar_senha(self.n_senha, self.n_conf))
        lay.addWidget(self.n_msg)
        b = QPushButton("Trocar senha")
        b.clicked.connect(self._redefinir)
        lay.addWidget(b)
        lay.addWidget(self._link("Voltar", lambda: self.ir("entrar")))
        return w

    def _redefinir(self) -> None:
        if self.n_senha.text() != self.n_conf.text():
            self._erro(self.n_msg, "As senhas não são iguais.")
            return
        try:
            self.contas.redefinir_senha(self.n_ident.text().strip(), self.n_codigo.text(), self.n_senha.text())
        except ErroConta as erro:
            self._erro(self.n_msg, " ".join([str(erro), *erro.problemas]) if erro.problemas else str(erro))
            return
        for c in (self.n_senha, self.n_conf, self.n_codigo):
            c.clear()
        self.e_usuario.setText(self.n_ident.text().strip())
        self.ir("entrar")
        self._ok(self.e_msg, "Senha trocada! Entre com a nova senha.")


class DialogoAlterarSenha(QDialog):
    """Troca de senha com a conta já aberta: senha atual, nova e confirmação."""

    def __init__(self, contas: Contas, login: str, estilo: str = "moderno", parent=None):
        super().__init__(parent)
        self.contas, self.login = contas, login
        self.setWindowTitle("Alterar senha")
        self.setStyleSheet(_css(ESTILOS_ACESSO[estilo]))
        self.estilo = estilo
        self.atual, self.nova, self.conf = (JanelaAcesso._senha() for _ in range(3))
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        self.msg.setObjectName("erro")
        form = QFormLayout()
        form.addRow("Senha atual", self.atual)
        form.addRow("Nova senha", self.nova)
        form.addRow("Repita a nova", self.conf)
        b = QPushButton("Alterar")
        b.setDefault(True)
        b.clicked.connect(self._alterar)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.msg)
        lay.addWidget(b)

    def _alterar(self) -> None:
        if self.nova.text() != self.conf.text():
            self.msg.setText("As senhas não são iguais.")
            return
        try:
            self.contas.alterar_senha(self.login, self.atual.text(), self.nova.text())
        except (ErroConta, ErroLogin) as erro:
            self.msg.setText(" ".join([str(erro), *getattr(erro, "problemas", [])]))
            return
        self.accept()


__all__ = ["TelaSplash", "JanelaAcesso", "DialogoAlterarSenha", "ESTILOS_ACESSO", "sem_acento"]
