"""Camada FastAPI da AGFSDev: transforma repositórios SQLite em uma API REST com chave de API.

Instale com: pip install -e "./agfsdev[api]"
"""
from .aplicacao import criar_app, rodar
from .usuarios import GestorUsuarios

__all__ = ["criar_app", "rodar", "GestorUsuarios"]
