"""Definição de campo de formulário, comum às telas PySide6 e Flet."""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class DefCampo:
    """Definição de um campo do formulário (nome, rótulo, tipo, obrigatório, opções, valor padrão)."""
    nome: str                 # chave no dicionário de dados
    rotulo: str               # texto mostrado ao usuário
    tipo: str = "texto"       # texto, cpf, cnpj, cep, telefone, email, moeda, data, senha, escolha, inteiro, decimal, sim_nao, memo
    obrigatorio: bool = False
    opcoes: tuple = ()        # para tipo 'escolha'
    padrao: object = None
