"""Campos de formulário com máscara e validação embutidas. Borda vermelha e dica quando o conteúdo é inválido."""
from __future__ import annotations
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLineEdit
from .. import validacao as v, formatacao as f


class CampoTexto(QLineEdit):
    """Campo de texto com 'obrigatório' e validador opcional.

    validador: função texto -> bool. mensagem: texto da dica quando inválido."""
    validade_mudou = Signal(bool)

    def __init__(self, parent=None, obrigatorio: bool = False, validador=None, mensagem: str = "Valor inválido", formatador=None,
                 placeholder: str = ""):
        super().__init__(parent)
        self.obrigatorio, self._validador, self._mensagem, self._formatador = obrigatorio, validador, mensagem, formatador
        if placeholder:
            self.setPlaceholderText(placeholder)
        self.editingFinished.connect(self._ao_terminar)
        self.textChanged.connect(lambda _: self._pintar(self.valido(silencioso=True), tentou=False))

    def valido(self, silencioso: bool = False) -> bool:
        """True se o conteúdo estiver válido (e pinta de vermelho se não estiver, a menos que silencioso=True)."""
        t = self.text().strip()
        if not t:
            ok = not self.obrigatorio
        else:
            ok = True if self._validador is None else bool(self._validador(t))
        if not silencioso:
            self._pintar(ok)
        return ok

    def valor(self) -> str:
        """Texto limpo (sem espaços nas pontas)."""
        return self.text().strip()

    def _ao_terminar(self):
        if self._formatador and self.text().strip() and self.valido(silencioso=True):
            self.setText(self._formatador(self.text()))
        self.valido()

    def _pintar(self, ok: bool, tentou: bool = True):
        if tentou or ok:            # enquanto digita, só limpa o vermelho; o vermelho aparece ao terminar a edição
            self.setStyleSheet("" if ok else "border: 1px solid #c62828; background: #fff5f5; color: #000;")
        self.setToolTip("" if ok else ("Campo obrigatório" if (self.obrigatorio and not self.text().strip()) else self._mensagem))
        self.validade_mudou.emit(ok)


class CampoCPF(CampoTexto):
    """Campo de CPF: máscara automática e validação dos dígitos."""
    def __init__(self, parent=None, obrigatorio: bool = False):
        super().__init__(parent, obrigatorio, v.cpf_valido, "CPF inválido", f.formatar_cpf, "000.000.000-00")

    def valor(self) -> str:
        """Só os 11 dígitos."""
        return v.apenas_digitos(self.text())


class CampoCNPJ(CampoTexto):
    """Campo de CNPJ (numérico ou alfanumérico) com máscara e validação."""
    def __init__(self, parent=None, obrigatorio: bool = False):
        super().__init__(parent, obrigatorio, v.cnpj_valido, "CNPJ inválido", f.formatar_cnpj, "00.000.000/0000-00")

    def valor(self) -> str:
        """Os 14 caracteres, sem máscara."""
        import re
        return re.sub(r"[^0-9A-Za-z]", "", self.text()).upper()


class CampoCEP(CampoTexto):
    """Campo de CEP com máscara e validação."""
    def __init__(self, parent=None, obrigatorio: bool = False):
        super().__init__(parent, obrigatorio, v.cep_valido, "CEP inválido", f.formatar_cep, "00000-000")

    def valor(self) -> str:
        """Só os dígitos, sem máscara."""
        return v.apenas_digitos(self.text())


class CampoTelefone(CampoTexto):
    """Campo de telefone brasileiro com máscara e validação."""
    def __init__(self, parent=None, obrigatorio: bool = False):
        super().__init__(parent, obrigatorio, v.telefone_valido, "Telefone inválido (use DDD)", f.formatar_telefone, "(00) 00000-0000")

    def valor(self) -> str:
        """Só os dígitos, sem máscara."""
        return v.apenas_digitos(self.text())


class CampoEmail(CampoTexto):
    """Campo de e-mail com validação do formato."""
    def __init__(self, parent=None, obrigatorio: bool = False):
        super().__init__(parent, obrigatorio, v.email_valido, "E-mail inválido", None, "nome@empresa.com.br")


class CampoMoeda(CampoTexto):
    """Valor em reais. valor_decimal() devolve Decimal."""
    def __init__(self, parent=None, obrigatorio: bool = False):
        super().__init__(parent, obrigatorio, self._ok, "Valor inválido", lambda t: f.formatar_moeda(f.parse_moeda(t)), "R$ 0,00")

    @staticmethod
    def _ok(t) -> bool:
        try:
            f.parse_moeda(t)
            return True
        except ValueError:
            return False

    def valor_decimal(self):
        """Valor digitado como Decimal (ou None se vazio)."""
        return f.parse_moeda(self.text()) if self.text().strip() else None


class CampoData(CampoTexto):
    """Campo de data dd/mm/aaaa com validação."""
    def __init__(self, parent=None, obrigatorio: bool = False):
        super().__init__(parent, obrigatorio, v.data_valida, "Data inválida (dd/mm/aaaa)", None, "dd/mm/aaaa")

    def valor_data(self):
        """Data digitada como date (ou None se vazio)."""
        return f.parse_data(self.text()) if self.text().strip() else None


class CampoSenha(CampoTexto):
    """Senha com validação de força e opção de mostrar."""
    def __init__(self, parent=None, obrigatorio: bool = True, exigir_forte: bool = True):
        super().__init__(parent, obrigatorio, v.senha_forte if exigir_forte else None, "Use 10+ caracteres com maiúscula, minúscula, número e símbolo")
        self.setEchoMode(QLineEdit.EchoMode.Password)

    def mostrar(self, sim: bool = True):
        """Mostra (True) ou esconde (False) os caracteres da senha."""
        self.setEchoMode(QLineEdit.EchoMode.Normal if sim else QLineEdit.EchoMode.Password)


def validar_todos(*campos: CampoTexto) -> bool:
    """Valida todos (pintando os inválidos) e devolve True só se todos estiverem certos. Foca o primeiro inválido."""
    ok_geral, primeiro = True, None
    for c in campos:
        ok = c.valido()
        if not ok and primeiro is None:
            primeiro = c
        ok_geral &= ok
    if primeiro is not None:
        primeiro.setFocus()
    return ok_geral
