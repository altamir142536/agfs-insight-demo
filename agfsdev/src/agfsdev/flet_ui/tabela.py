"""Tabela Flet simples a partir de uma lista de dicionários."""
from __future__ import annotations
import flet as ft


def tabela_flet(linhas: list[dict], colunas: list[str] | None = None) -> ft.DataTable:
    """Cria uma DataTable com os dados. `colunas` define a ordem; padrão: as chaves do primeiro registro."""
    cols = colunas or (list(linhas[0]) if linhas else [])
    return ft.DataTable(columns=[ft.DataColumn(ft.Text(str(c))) for c in cols],
                        rows=[ft.DataRow(cells=[ft.DataCell(ft.Text("" if r.get(c) is None else str(r.get(c)))) for c in cols]) for r in linhas])
