"""Formulário gerado a partir de uma lista de definições de campos."""
from __future__ import annotations
from PySide6.QtWidgets import QWidget, QFormLayout, QComboBox, QCheckBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit
from . import campos as c
from ..definicoes import DefCampo  # noqa: F401  (reexportado)

TIPOS = {"texto": c.CampoTexto, "cpf": c.CampoCPF, "cnpj": c.CampoCNPJ, "cep": c.CampoCEP, "telefone": c.CampoTelefone,
         "email": c.CampoEmail, "moeda": c.CampoMoeda, "data": c.CampoData, "senha": c.CampoSenha}


class Formulario(QWidget):
    """Monta o formulário, valida e entrega os dados.

        f = Formulario([DefCampo('nome', 'Nome', obrigatorio=True), DefCampo('cpf', 'CPF', 'cpf')])
        if f.validar(): dados = f.valores()"""

    def __init__(self, definicoes: list[DefCampo], parent=None):
        super().__init__(parent)
        self.defs, self.w = definicoes, {}
        lay = QFormLayout(self)
        for d in definicoes:
            w = self._criar(d)
            self.w[d.nome] = w
            lay.addRow(d.rotulo + (" *" if d.obrigatorio else ""), w)

    def _criar(self, d: DefCampo):
        if d.tipo in TIPOS:
            w = TIPOS[d.tipo](obrigatorio=d.obrigatorio) if d.tipo != "texto" else c.CampoTexto(obrigatorio=d.obrigatorio)
            if d.padrao:
                w.setText(str(d.padrao))
            return w
        if d.tipo == "escolha":
            w = QComboBox(); w.addItems(list(d.opcoes))
            if d.padrao in d.opcoes:
                w.setCurrentText(d.padrao)
            return w
        if d.tipo == "inteiro":
            w = QSpinBox(); w.setRange(-10**9, 10**9); w.setValue(int(d.padrao or 0)); return w
        if d.tipo == "decimal":
            w = QDoubleSpinBox(); w.setRange(-1e9, 1e9); w.setDecimals(2); w.setValue(float(d.padrao or 0)); return w
        if d.tipo == "sim_nao":
            w = QCheckBox(); w.setChecked(bool(d.padrao)); return w
        if d.tipo == "memo":
            w = QPlainTextEdit(); w.setFixedHeight(80); w.setPlainText(str(d.padrao or "")); return w
        raise ValueError(f"Tipo de campo desconhecido: {d.tipo}")

    def validar(self) -> bool:
        """Valida os campos de texto e pinta os inválidos."""
        return c.validar_todos(*[w for w in self.w.values() if isinstance(w, c.CampoTexto)])

    def valores(self) -> dict:
        """Devolve os valores como dicionário, já convertidos (Decimal, date, bool, int)."""
        saida = {}
        for d in self.defs:
            w = self.w[d.nome]
            if isinstance(w, c.CampoMoeda):
                saida[d.nome] = w.valor_decimal()
            elif isinstance(w, c.CampoData):
                saida[d.nome] = w.valor_data()
            elif isinstance(w, c.CampoTexto):
                saida[d.nome] = w.valor()
            elif isinstance(w, QComboBox):
                saida[d.nome] = w.currentText()
            elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
                saida[d.nome] = w.value()
            elif isinstance(w, QCheckBox):
                saida[d.nome] = w.isChecked()
            else:
                saida[d.nome] = w.toPlainText()
        return saida

    def preencher(self, dados: dict):
        """Preenche o formulário a partir de um dicionário (para edição de registros)."""
        for d in self.defs:
            if d.nome not in dados or dados[d.nome] is None:
                continue
            w, v = self.w[d.nome], dados[d.nome]
            if isinstance(w, c.CampoTexto):
                w.setText(str(v)); w._ao_terminar()
            elif isinstance(w, QComboBox):
                w.setCurrentText(str(v))
            elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
                w.setValue(v)
            elif isinstance(w, QCheckBox):
                w.setChecked(bool(v))
            else:
                w.setPlainText(str(v))

    def limpar(self):
        """Limpa todos os campos."""
        for d in self.defs:
            w = self.w[d.nome]
            if isinstance(w, c.CampoTexto):
                w.clear()
            elif isinstance(w, QComboBox):
                w.setCurrentIndex(0)
            elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
                w.setValue(0)
            elif isinstance(w, QCheckBox):
                w.setChecked(False)
            else:
                w.clear()
