"""Configurações do usuário guardadas pelo sistema (Registro no Windows, arquivo no Linux e macOS)."""
from __future__ import annotations
from PySide6.QtCore import QSettings


class Configuracoes:
    """Leitura e gravação simples.

        cfg = Configuracoes('MinhaEmpresa', 'MeuApp'); cfg.gravar('tema', 'escuro'); cfg.ler('tema', 'claro')"""

    def __init__(self, organizacao: str, aplicativo: str, caminho_ini: str | None = None):
        self._s = QSettings(caminho_ini, QSettings.Format.IniFormat) if caminho_ini else QSettings(organizacao, aplicativo)

    def ler(self, chave: str, padrao=None, tipo=None):
        """Lê uma configuração (com valor padrão e conversão de tipo opcional)."""
        v = self._s.value(chave, padrao)
        if tipo is bool and isinstance(v, str):
            return v.lower() in ("true", "1", "sim")
        return tipo(v) if tipo and v is not None else v

    def gravar(self, chave: str, valor):
        """Grava uma configuração."""
        self._s.setValue(chave, valor)
        self._s.sync()

    def remover(self, chave: str):
        """Apaga uma configuração."""
        self._s.remove(chave)

    def salvar_janela(self, janela, nome: str = "janela"):
        """Guarda tamanho e posição da janela."""
        self.gravar(f"{nome}/geometria", janela.saveGeometry())

    def restaurar_janela(self, janela, nome: str = "janela") -> bool:
        """Restaura tamanho e posição guardados da janela."""
        g = self._s.value(f"{nome}/geometria")
        return bool(g) and janela.restoreGeometry(g)
