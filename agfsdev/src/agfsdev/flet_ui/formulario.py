"""Formulário Flet gerado a partir da mesma lista de DefCampo usada nas telas PySide6.

    from agfsdev.definicoes import DefCampo
    from agfsdev.flet_ui.formulario import FormularioFlet
    f = FormularioFlet([DefCampo('nome', 'Nome', obrigatorio=True), DefCampo('cpf', 'CPF', 'cpf')])
    page.add(f.controle)
    if f.validar(): dados = f.valores()
"""
from __future__ import annotations
import re
from decimal import Decimal

import flet as ft

from .. import formatacao as fm
from .. import validacao as v
from ..definicoes import DefCampo

# tipo -> (validador, formatador, mensagem de erro)
_REGRAS = {
    "cpf": (v.cpf_valido, fm.formatar_cpf, "CPF inválido"),
    "cnpj": (v.cnpj_valido, fm.formatar_cnpj, "CNPJ inválido"),
    "cep": (v.cep_valido, fm.formatar_cep, "CEP inválido"),
    "telefone": (v.telefone_valido, fm.formatar_telefone, "Telefone inválido"),
    "email": (v.email_valido, None, "E-mail inválido"),
    "data": (v.data_valida, None, "Data inválida (dd/mm/aaaa)"),
    "moeda": (v.numero_valido, None, "Valor inválido"),
}


class FormularioFlet:
    """Controles Flet + validação com as mesmas funções do núcleo. `controle` é o que se adiciona à página."""

    def __init__(self, definicoes: list[DefCampo]):
        self.defs, self.w = definicoes, {}
        for d in definicoes:
            self.w[d.nome] = self._criar(d)
        self.controle = ft.Column([self.w[d.nome] for d in definicoes], tight=True, spacing=12)

    def _criar(self, d: DefCampo):
        rotulo = d.rotulo + (" *" if d.obrigatorio else "")
        if d.tipo == "escolha":
            return ft.Dropdown(label=rotulo, options=[ft.dropdown.Option(o) for o in d.opcoes], value=d.padrao or (d.opcoes[0] if d.opcoes else None))
        if d.tipo == "sim_nao":
            return ft.Checkbox(label=rotulo, value=bool(d.padrao))
        t = ft.TextField(label=rotulo, value="" if d.padrao is None else str(d.padrao), password=d.tipo == "senha", can_reveal_password=d.tipo == "senha",
                         multiline=d.tipo == "memo", min_lines=3 if d.tipo == "memo" else None)
        if d.tipo in _REGRAS:
            t.on_blur = lambda e, dd=d, tt=t: self._ao_sair(dd, tt)
        return t

    def _ao_sair(self, d: DefCampo, t) -> None:
        if t.value and _REGRAS[d.tipo][1] and _REGRAS[d.tipo][0](t.value):
            t.value = _REGRAS[d.tipo][1](t.value)
        self._checar(d, t)
        try:
            t.update()
        except Exception:  # noqa: BLE001  (controle ainda não está numa página)
            pass

    def _checar(self, d: DefCampo, t) -> bool:
        txt = (t.value or "").strip()
        if not txt:
            t.error_text = "Campo obrigatório" if d.obrigatorio else None
            return not d.obrigatorio
        if d.tipo in _REGRAS and not _REGRAS[d.tipo][0](txt):
            t.error_text = _REGRAS[d.tipo][2]
            return False
        t.error_text = None
        return True

    def validar(self) -> bool:
        """Valida todos os campos de texto e mostra a mensagem de erro em cada um. Devolve True se tudo está certo."""
        resultados = [self._checar(d, self.w[d.nome]) for d in self.defs if isinstance(self.w[d.nome], ft.TextField)]
        try:
            self.controle.update()
        except Exception:  # noqa: BLE001
            pass
        return all(resultados)

    def valores(self) -> dict:
        """Dicionário com os valores convertidos (Decimal, date, int, bool); documentos saem sem máscara."""
        saida = {}
        for d in self.defs:
            txt = getattr(self.w[d.nome], "value", None)
            if d.tipo in ("cpf", "cnpj", "cep", "telefone"):
                saida[d.nome] = re.sub(r"[^0-9A-Za-z]", "", txt or "").upper() if d.tipo == "cnpj" else v.apenas_digitos(txt or "")
            elif d.tipo in ("moeda", "decimal"):
                saida[d.nome] = fm.parse_moeda(txt) if txt else Decimal("0")
            elif d.tipo == "inteiro":
                saida[d.nome] = int(txt) if str(txt or "").lstrip("-").isdigit() else 0
            elif d.tipo == "data":
                saida[d.nome] = fm.parse_data(txt) if txt else None
            else:
                saida[d.nome] = txt
        return saida

    def limpar(self) -> None:
        """Limpa os campos e os erros."""
        for w in self.w.values():
            if isinstance(w, ft.TextField):
                w.value, w.error_text = "", None
            elif isinstance(w, ft.Checkbox):
                w.value = False
        try:
            self.controle.update()
        except Exception:  # noqa: BLE001
            pass


__all__ = ["FormularioFlet", "DefCampo"]
