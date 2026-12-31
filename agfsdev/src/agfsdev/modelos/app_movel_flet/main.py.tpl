"""{{NOME}}: aplicativo Flet (Android, iPhone, web e computador) que conversa com a API do servidor.

Para ver no computador:   python main.py
Para gerar o Android:     veja o README.md (flet build apk)

ATENÇÃO: o código de tela deste modelo foi escrito para a versão do Flet indicada em requirements.txt, mas NÃO foi testado
em celular, nem no navegador, pela equipe da AGFSDev. Teste no seu aparelho antes de entregar a um cliente.
"""
import flet as ft

from cliente_api import CAMPOS, TABELA, ApiErro, ApiTabela

Botao = getattr(ft, "Button", None) or ft.ElevatedButton        # Flet 1.x chama de Button; o 0.x, de ElevatedButton


def montar_login(ao_entrar):
    """Controles da tela de login. Devolve (lista_de_controles, campo_url, campo_chave, campo_usuario)."""
    url = ft.TextField(label="Endereço do servidor", value="https://", keyboard_type=ft.KeyboardType.URL)
    usuario = ft.TextField(label="Usuário (deixe vazio para usar a chave)")
    chave = ft.TextField(label="Senha ou chave de acesso", password=True, can_reveal_password=True)
    botao = Botao("Entrar", on_click=ao_entrar)
    return [ft.Text("{{NOME}}", size=24, weight=ft.FontWeight.BOLD), url, usuario, chave, botao], url, chave, usuario


def main(page: ft.Page):
    page.title = "{{NOME}}"
    page.scroll = ft.ScrollMode.AUTO
    estado = {"api": None}
    mensagem = ft.Text("", color=ft.Colors.RED_700)

    def mostrar_erro(texto: str):
        mensagem.value = texto
        page.update()

    def tela_login(_=None):
        page.controls.clear()

        def entrar(_):
            try:
                if usuario.value.strip():
                    api = ApiTabela(url.value.strip(), usuario=usuario.value, senha=chave.value)
                else:
                    api = ApiTabela(url.value.strip(), chave.value)
                api.testar()
            except (ApiErro, ValueError) as erro:
                return mostrar_erro(str(erro) if isinstance(erro, ApiErro) else "Endereço inválido. Comece com https://")
            estado["api"] = api            # a chave fica só na memória; não é gravada no aparelho
            mensagem.value = ""
            tela_lista()

        controles, url, chave, usuario = montar_login(entrar)
        page.add(*controles, mensagem)
        page.update()

    def sair(_=None):
        if estado["api"]:
            estado["api"].sair()
        estado["api"] = None
        tela_login()

    def tela_lista(_=None):
        page.controls.clear()
        try:
            itens = estado["api"].listar()["itens"]
        except ApiErro as erro:
            mostrar_erro(str(erro))
            return tela_login()
        linhas = [ft.ListTile(title=ft.Text(str(i.get(CAMPOS[0], ""))), subtitle=ft.Text(f"id {i['id']}"), on_click=lambda _, r=i: tela_form(r)) for i in itens]
        page.add(ft.Row([ft.Text(TABELA.capitalize(), size=22, weight=ft.FontWeight.BOLD), Botao("Novo", on_click=lambda _: tela_form(None)),
                         ft.TextButton("Sair", on_click=sair)]), *linhas, mensagem)
        page.update()

    def tela_form(registro):
        page.controls.clear()
        campos = {c: ft.TextField(label=c.replace("_", " ").capitalize(), value="" if not registro else str(registro.get(c) or "")) for c in CAMPOS}

        def salvar(_):
            dados = {c: (f.value.strip() or None) for c, f in campos.items()}
            try:
                if registro:
                    estado["api"].atualizar(registro["id"], dados)
                else:
                    estado["api"].criar(dados)
            except ApiErro as erro:
                return mostrar_erro(str(erro))
            mensagem.value = ""
            tela_lista()

        def apagar(_):
            try:
                estado["api"].apagar(registro["id"])
            except ApiErro as erro:
                return mostrar_erro(str(erro))
            tela_lista()

        botoes = [Botao("Salvar", on_click=salvar), ft.TextButton("Cancelar", on_click=tela_lista)]
        if registro:
            botoes.append(ft.TextButton("Apagar", on_click=apagar))
        page.add(*campos.values(), ft.Row(botoes), mensagem)
        page.update()

    tela_login()


if __name__ == "__main__":
    ft.run(main) if hasattr(ft, "run") else ft.app(target=main)
