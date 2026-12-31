"""Conversa com um agente de IA em Flet (web/celular)."""
from __future__ import annotations
import flet as ft


def chat_flet(page: ft.Page, agente, titulo: str = "Assistente") -> None:
    """Monta a tela de conversa na página. A chamada ao agente roda em outra thread (page.run_thread)."""
    page.title = titulo
    lista = ft.ListView(expand=True, spacing=8, auto_scroll=True)
    entrada = ft.TextField(hint_text="Digite sua pergunta", expand=True)
    historico: list = []

    def responder(pedido: str):
        r = agente.executar(pedido, list(historico))
        for p in r.passos:
            lista.controls.append(ft.Text(f"ferramenta: {p['ferramenta']} → {p['resultado'][:120]}", size=11, italic=True))
        lista.controls.append(ft.Text(r.texto, selectable=True, color=None if r.ok else ft.Colors.RED))
        historico.extend([("user", pedido), ("assistant", r.texto)])
        entrada.disabled = False
        page.update()

    def enviar(_=None):
        pedido = (entrada.value or "").strip()
        if not pedido or entrada.disabled:
            return
        lista.controls.append(ft.Text(f"Você: {pedido}", weight=ft.FontWeight.BOLD))
        entrada.value, entrada.disabled = "", True
        page.update()
        page.run_thread(responder, pedido)

    entrada.on_submit = enviar
    page.add(lista, ft.Row([entrada, ft.FilledButton("Enviar", on_click=enviar)]),
             ft.Text("Respostas de IA podem conter erros. Confira antes de usar.", size=11))
