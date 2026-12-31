"""{{NOME}} - {{DESCRICAO}}. {{EMPRESA}}, {{ANO}}."""
import sys
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QPushButton, QTabWidget
from agfsdev.qt.janela_base import JanelaPadrao
from agfsdev.qt.formulario import Formulario, DefCampo
from agfsdev.qt.tabela import TabelaDados
from agfsdev.qt.dialogos import informar, erro
from agfsdev.qt.notificacao import notificar
from agfsdev.qt.tema import estilo_botao_primario
from agfsdev.dados import configurar_log
from agfsdev.formatacao import formatar_moeda

VERSAO = "1.0.0"
log = configurar_log("{{PACOTE}}")


class Principal(JanelaPadrao):
    def __init__(self):
        super().__init__("{{NOME}}", VERSAO, "{{EMPRESA}}", "{{DESCRICAO}}")
        self.registros = []
        self.form = Formulario([DefCampo("nome", "Nome", obrigatorio=True), DefCampo("cpf", "CPF", "cpf"),
                                DefCampo("email", "E-mail", "email"), DefCampo("valor", "Valor", "moeda")])
        salvar = QPushButton("Salvar"); salvar.setStyleSheet(estilo_botao_primario()); salvar.clicked.connect(self.salvar)
        aba1 = QWidget(); lay = QVBoxLayout(aba1); lay.addWidget(self.form); lay.addWidget(salvar); lay.addStretch()
        self.tabela = TabelaDados(titulo="Cadastros")
        abas = QTabWidget(); abas.addTab(aba1, "Cadastro"); abas.addTab(self.tabela, "Lista")
        self.setCentralWidget(abas)

    def salvar(self):
        if not self.form.validar():
            erro("Corrija os campos em vermelho.", parent=self)
            return
        v = self.form.valores()
        v["valor"] = formatar_moeda(v["valor"]) if v["valor"] is not None else ""
        self.registros.append(v)
        self.tabela.carregar(self.registros)
        self.form.limpar()
        log.info("Cadastro salvo: %s", v["nome"])
        notificar(self, "Salvo com sucesso!")


def main():
    app = QApplication(sys.argv)
    janela = Principal()
    janela.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
