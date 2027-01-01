"""Menus como DADOS: você descreve o menu uma vez e a biblioteca o mostra no console, na web (HTML sem JavaScript) e no Qt.

    menu = Menu("Sistema", [
        grupo("Financeiro", item("Lançamentos", url="/app/lancamentos", permissao="lancamentos.ler"),
                            item("Fluxo de caixa", url="/app/painel/financeiro", permissao="painel.financeiro", atalho="Ctrl+F")),
        separador(),
        item("Sair", acao=encerrar, atalho="Ctrl+Q"),
    ])
    visivel = filtrar(menu, pode=lambda perm: perm in perfil)     # só o que o usuário pode ver
    print(texto_console(visivel))                                  # console
    html = html_nav(visivel, ativo="/app/lancamentos")             # web
    achados = buscar(menu, "caixa")                                # paleta de comandos / busca

IMPORTANTE: esconder um item NÃO é segurança. A permissão tem de ser conferida de novo no servidor,
em cada rota. O menu só melhora a experiência (ninguém vê o que não pode usar).
"""
from __future__ import annotations
import html as _html
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator, Optional


@dataclass
class Item:
    """Um item de menu. `separador=True` desenha uma linha. Com `filhos`, vira um grupo (submenu)."""
    rotulo: str = ""
    acao: Optional[Callable[..., Any]] = None          # console e Qt
    url: Optional[str] = None                          # web
    permissao: Optional[str] = None                    # ex.: "lancamentos.ler"; None = todos
    atalho: Optional[str] = None                       # ex.: "Ctrl+N" (Qt) ou só informação
    id: Optional[str] = None                           # identificador estável (testes, favoritos)
    visivel: Optional[Callable[[], bool]] = None       # regra extra (ex.: só em modo demo)
    habilitado: Optional[Callable[[], bool]] = None    # aparece, mas cinza
    descricao: str = ""
    filhos: list["Item"] = field(default_factory=list)
    separador: bool = False

    @property
    def eh_grupo(self) -> bool:
        return bool(self.filhos)


@dataclass
class Menu:
    titulo: str = "Menu"
    itens: list[Item] = field(default_factory=list)


def item(rotulo: str, acao: Callable | None = None, url: str | None = None, permissao: str | None = None, atalho: str | None = None, id: str | None = None,
         visivel: Callable[[], bool] | None = None, habilitado: Callable[[], bool] | None = None, descricao: str = "") -> Item:
    return Item(rotulo, acao, url, permissao, atalho, id, visivel, habilitado, descricao)


def grupo(rotulo: str, *filhos: Item, permissao: str | None = None, id: str | None = None) -> Item:
    return Item(rotulo, permissao=permissao, id=id, filhos=list(filhos))


def separador() -> Item:
    return Item(separador=True)


# ---------------------------------------------------------------- percorrer, validar, filtrar
def percorrer(menu: Menu | list[Item], _caminho: tuple[str, ...] = ()) -> Iterator[tuple[tuple[str, ...], Item]]:
    """Gera (caminho, item) para todos os itens que não são separadores, em profundidade."""
    itens = menu.itens if isinstance(menu, Menu) else menu
    for i in itens:
        if i.separador:
            continue
        yield _caminho + (i.rotulo,), i
        if i.filhos:
            yield from percorrer(i.filhos, _caminho + (i.rotulo,))


def validar(menu: Menu) -> list[str]:
    """Devolve a lista de problemas do menu (vazia = ok): rótulo vazio, item sem ação/URL/filhos, id repetido, URL perigosa, grupo vazio."""
    problemas, ids = [], set()
    for caminho, i in percorrer(menu):
        nome = " > ".join(caminho)
        if not i.rotulo.strip():
            problemas.append(f"Item sem rótulo em {nome!r}")
        if not (i.acao or i.url or i.filhos):
            problemas.append(f"{nome}: item sem ação, URL nem filhos")
        if i.url and not url_segura(i.url):
            problemas.append(f"{nome}: URL não permitida ({i.url!r})")
        if i.id:
            if i.id in ids:
                problemas.append(f"{nome}: id repetido ({i.id!r})")
            ids.add(i.id)
    return problemas


def url_segura(url: str) -> bool:
    """Só caminhos do próprio site ('/app/x'), '#' e http(s). Bloqueia 'javascript:', 'data:' e '//host' (URL relativa a protocolo)."""
    u = url.strip()
    return (u.startswith("/") and not u.startswith("//")) or u == "#" or bool(re.match(r"https?://", u, re.I))


def _limpar_separadores(itens: list[Item]) -> list[Item]:
    saida: list[Item] = []
    for i in itens:
        if i.separador and (not saida or saida[-1].separador):
            continue
        saida.append(i)
    while saida and saida[-1].separador:
        saida.pop()
    return saida


def filtrar(menu: Menu, pode: Callable[[str], bool] | None = None) -> Menu:
    """Cópia do menu só com o que o usuário pode ver: `pode(permissao)` deve devolver True/False.
    Grupos que ficam vazios somem (a menos que tenham ação ou URL própria). Separadores soltos somem. O menu original não muda."""
    def _filtra(itens: list[Item]) -> list[Item]:
        saida = []
        for i in itens:
            if i.separador:
                saida.append(i)
                continue
            if i.permissao and pode is not None and not pode(i.permissao):
                continue
            if i.visivel is not None and not i.visivel():
                continue
            if i.filhos:
                filhos = _filtra(i.filhos)
                if not filhos and not (i.acao or i.url):
                    continue
                saida.append(Item(**{**i.__dict__, "filhos": filhos}))
            else:
                saida.append(Item(**i.__dict__))
        return _limpar_separadores(saida)
    return Menu(menu.titulo, _filtra(menu.itens))


# ---------------------------------------------------------------- busca
def _norm(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def buscar(menu: Menu, texto: str, limite: int = 10) -> list[tuple[str, Item]]:
    """Busca nos rótulos (ignora acentos e maiúsculas). Só devolve itens FOLHA (que fazem algo). Quem começa com o texto vem primeiro.
    Devolve [('Financeiro > Fluxo de caixa', item)]. Use depois de `filtrar` para não mostrar o que o usuário não pode abrir."""
    q = _norm(texto.strip())
    if not q:
        return []
    achados = []
    for caminho, i in percorrer(menu):
        if i.filhos:
            continue
        alvo = _norm(i.rotulo)
        pontos = 0 if alvo.startswith(q) else 1 if q in alvo else 2 if all(p in _norm(" ".join(caminho)) for p in q.split()) else None
        if pontos is not None:
            achados.append((pontos, " > ".join(caminho), i))
    achados.sort(key=lambda t: (t[0], t[1]))
    return [(c, i) for _, c, i in achados[:limite]]


# ---------------------------------------------------------------- saídas
def para_dict(menu: Menu) -> dict:
    """Versão JSON do menu (sem funções): para uma API `/menu` ou para um front-end próprio."""
    def conv(i: Item) -> dict:
        if i.separador:
            return {"separador": True}
        d: dict[str, Any] = {"rotulo": i.rotulo}
        for k in ("url", "permissao", "atalho", "id", "descricao"):
            if getattr(i, k):
                d[k] = getattr(i, k)
        if i.habilitado is not None:
            d["habilitado"] = bool(i.habilitado())
        if i.filhos:
            d["filhos"] = [conv(f) for f in i.filhos]
        return d
    return {"titulo": menu.titulo, "itens": [conv(i) for i in menu.itens]}


def texto_console(menu: Menu | list[Item], nivel: int = 0) -> str:
    """Árvore em texto, com números para escolher. Use `executar_console` para navegar."""
    itens = menu.itens if isinstance(menu, Menu) else menu
    linhas = []
    n = 0
    for i in itens:
        if i.separador:
            linhas.append("  " * nivel + "─" * 20)
            continue
        n += 1
        marca = " ›" if i.filhos else (" (indisponível)" if i.habilitado is not None and not i.habilitado() else "")
        atalho = f"  [{i.atalho}]" if i.atalho else ""
        linhas.append("  " * nivel + f"{n}. {i.rotulo}{atalho}{marca}")
    return "\n".join(linhas)


def executar_console(menu: Menu, entrada: Callable[[str], str] = input, saida: Callable[[str], Any] = print, pode: Callable[[str], bool] | None = None) -> None:
    """Menu interativo no terminal. Digite o número do item; `0` volta (ou sai, no primeiro nível); texto livre busca ('/caixa' ou 'caixa').
    `entrada` e `saida` podem ser trocadas para testar ou para usar em outra interface (chat, por exemplo). Erros na ação são mostrados, não derrubam o menu."""
    raiz = filtrar(menu, pode) if pode else menu
    pilha: list[tuple[str, list[Item]]] = [(raiz.titulo, raiz.itens)]
    while pilha:
        titulo, itens = pilha[-1]
        escolhiveis = [i for i in itens if not i.separador]
        saida(f"\n== {titulo} ==")
        saida(texto_console(itens))
        saida("0. " + ("Voltar" if len(pilha) > 1 else "Sair"))
        try:
            resp = entrada("Escolha: ").strip()
        except EOFError:
            return
        if resp == "0":
            pilha.pop()
            continue
        if resp.isdigit():
            n = int(resp)
            if not 1 <= n <= len(escolhiveis):
                saida("Opção inválida.")
                continue
            esc = escolhiveis[n - 1]
        else:
            achados = buscar(Menu(raiz.titulo, raiz.itens), resp.lstrip("/"))
            if not achados:
                saida("Nada encontrado.")
                continue
            if len(achados) > 1:
                saida("Encontrados:")
                for k, (caminho, _) in enumerate(achados, 1):
                    saida(f"  {k}. {caminho}")
                try:
                    sel = entrada("Número (ou Enter para cancelar): ").strip()
                except EOFError:
                    return
                if not (sel.isdigit() and 1 <= int(sel) <= len(achados)):
                    continue
                esc = achados[int(sel) - 1][1]
            else:
                esc = achados[0][1]
        if esc.filhos:
            pilha.append((esc.rotulo, esc.filhos))
        elif esc.habilitado is not None and not esc.habilitado():
            saida("Esta opção não está disponível agora.")
        elif esc.acao:
            try:
                esc.acao()
            except Exception as e:      # noqa: BLE001 - o menu não pode cair por erro de uma ação
                saida(f"Erro ao executar '{esc.rotulo}': {e}")
        elif esc.url:
            saida(f"Endereço: {esc.url}")


CSS_NAV = """
nav.menu-geral{background:#fff;border-bottom:1px solid #d0d7de}
nav.menu-geral ul{list-style:none;margin:0;padding:0}
nav.menu-geral>ul{display:flex;flex-wrap:wrap;gap:.25rem;padding:.25rem 1rem}
nav.menu-geral li{position:relative}
nav.menu-geral a,nav.menu-geral summary{display:block;padding:.5rem .75rem;color:#1b1f23;text-decoration:none;cursor:pointer;border-radius:.4rem}
nav.menu-geral a:hover,nav.menu-geral summary:hover,nav.menu-geral a:focus,nav.menu-geral summary:focus{background:#eaeef2}
nav.menu-geral a[aria-current=page]{font-weight:700;background:#dbe8f5}
nav.menu-geral details>ul{position:absolute;z-index:10;min-width:14rem;background:#fff;border:1px solid #d0d7de;border-radius:.4rem;box-shadow:0 4px 12px rgba(0,0,0,.12)}
nav.menu-geral li.sep{border-top:1px solid #d0d7de;margin:.25rem 0}
nav.menu-geral .desativado{display:block;padding:.5rem .75rem;color:#8b949e}
nav.menu-geral kbd{float:right;margin-left:1rem;color:#57606a;font-size:.8rem}
@media (max-width:40rem){nav.menu-geral details>ul{position:static;box-shadow:none;border:0;padding-left:1rem}}
"""


def html_nav(menu: Menu, ativo: str | None = None, rotulo_aria: str = "Menu principal") -> str:
    """Menu em HTML puro: grupos com <details>/<summary> (abrem sem JavaScript, funcionam com teclado e leitor de tela).
    Todo texto é escapado e só URLs seguras viram links. `ativo` marca a página atual (aria-current). Inclua CSS_NAV na sua folha de estilo."""
    def li(i: Item) -> str:
        if i.separador:
            return '<li class="sep" role="separator"></li>'
        r = _html.escape(i.rotulo)
        if i.filhos:
            return f'<li><details><summary>{r}</summary><ul>{"".join(li(f) for f in i.filhos)}</ul></details></li>'
        if i.habilitado is not None and not i.habilitado():
            return f'<li><span class="desativado" aria-disabled="true">{r}</span></li>'
        if i.url and url_segura(i.url):
            atual = ' aria-current="page"' if ativo and i.url == ativo else ""
            atalho = f"<kbd>{_html.escape(i.atalho)}</kbd>" if i.atalho else ""
            return f'<li><a href="{_html.escape(i.url, quote=True)}"{atual}>{r}{atalho}</a></li>'
        return f'<li><span class="desativado">{r}</span></li>'
    return f'<nav class="menu-geral" aria-label="{_html.escape(rotulo_aria, quote=True)}"><ul>{"".join(li(i) for i in menu.itens)}</ul></nav>'
