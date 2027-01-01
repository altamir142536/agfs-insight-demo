"""Caixas de diálogo padrão, com textos em português e uma única forma de chamar."""
from __future__ import annotations
from PySide6.QtWidgets import QMessageBox, QFileDialog, QInputDialog, QWidget


def informar(texto: str, titulo: str = "Informação", parent: QWidget | None = None):
    """Mostra uma mensagem de informação."""
    QMessageBox.information(parent, titulo, texto)


def avisar(texto: str, titulo: str = "Atenção", parent: QWidget | None = None):
    """Mostra um aviso."""
    QMessageBox.warning(parent, titulo, texto)


def erro(texto: str, titulo: str = "Erro", parent: QWidget | None = None):
    """Mostra uma mensagem de erro."""
    QMessageBox.critical(parent, titulo, texto)


def confirmar(texto: str, titulo: str = "Confirmar", parent: QWidget | None = None) -> bool:
    """Pergunta Sim/Não. Devolve True para Sim. O padrão é Não, para evitar apagar sem querer."""
    caixa = QMessageBox(QMessageBox.Icon.Question, titulo, texto, parent=parent)
    sim = caixa.addButton("Sim", QMessageBox.ButtonRole.YesRole)
    nao = caixa.addButton("Não", QMessageBox.ButtonRole.NoRole)
    caixa.setDefaultButton(nao)
    caixa.exec()
    return caixa.clickedButton() is sim


def perguntar_texto(pergunta: str, titulo: str = "Digite", padrao: str = "", parent: QWidget | None = None) -> str | None:
    """Pede um texto. Devolve None se o usuário cancelar."""
    t, ok = QInputDialog.getText(parent, titulo, pergunta, text=padrao)
    return t if ok else None


def escolher_arquivo(titulo: str = "Abrir arquivo", filtro: str = "Todos os arquivos (*)", parent: QWidget | None = None) -> str | None:
    """Escolher um arquivo para abrir. Devolve o caminho ou None."""
    c, _ = QFileDialog.getOpenFileName(parent, titulo, "", filtro)
    return c or None


def escolher_arquivos(titulo: str = "Abrir arquivos", filtro: str = "Todos os arquivos (*)", parent: QWidget | None = None) -> list[str]:
    """Escolher vários arquivos. Devolve a lista de caminhos."""
    c, _ = QFileDialog.getOpenFileNames(parent, titulo, "", filtro)
    return c


def salvar_arquivo(titulo: str = "Salvar como", filtro: str = "Todos os arquivos (*)", sugestao: str = "", parent: QWidget | None = None) -> str | None:
    """Escolher onde salvar. Devolve o caminho ou None."""
    c, _ = QFileDialog.getSaveFileName(parent, titulo, sugestao, filtro)
    return c or None


def escolher_pasta(titulo: str = "Escolher pasta", parent: QWidget | None = None) -> str | None:
    """Escolher uma pasta. Devolve o caminho ou None."""
    return QFileDialog.getExistingDirectory(parent, titulo) or None


def dialogo_sobre(nome: str, versao: str, descricao: str = "", empresa: str = "", parent: QWidget | None = None):
    """Janela 'Sobre' padrão."""
    QMessageBox.about(parent, f"Sobre {nome}", f"<h3>{nome} {versao}</h3><p>{descricao}</p><p><small>{empresa}</small></p>")
