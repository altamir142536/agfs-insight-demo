"""Interface web (HTML) e aplicativo instalável (PWA) gerados a partir dos repositórios.

Ligue com criar_app([...], chave_api=..., web=True) e abra http://127.0.0.1:8000/app/ no navegador.
No Android (Chrome), o menu oferece "Instalar app"; o ícone vai para a tela inicial e abre sem a barra do navegador.

Segurança: todo texto vai escapado no HTML (html.escape); cookie de sessão HttpOnly e SameSite=Strict, assinado (HMAC) e com validade;
token anti-CSRF em todo formulário; limite de tentativas de login; cabeçalhos CSP sem script ou estilo embutidos.
O Service Worker guarda só os arquivos do próprio aplicativo (tela offline, CSS, ícones). Nunca guarda dados dos registros.
"""
import hashlib
import hmac
import html
import io
import json
import contextvars
import secrets
import time
from typing import Optional
from urllib.parse import parse_qs

from starlette.concurrency import run_in_threadpool

from .regras import RegraViolada, executar as executar_regras
from ..banco import ConflitoDeDados, ErroDeDados, RegistroNaoEncontrado, Repositorio

_ident_atual: contextvars.ContextVar = contextvars.ContextVar("agfs_ident_atual", default=None)      # quem está na requisição (para filtrar o menu)
POR_PAGINA = 20
VALIDADE_SESSAO_S = 8 * 3600
TENTATIVAS_LOGIN = 5
JANELA_LOGIN_S = 300
esc = html.escape

CSS = """
:root{--cor:#1f4e79;--fundo:#f5f7fa;--borda:#d0d7de}
*{box-sizing:border-box}
body{margin:0;font:16px/1.5 system-ui,sans-serif;background:var(--fundo);color:#1b1f23}
header{background:var(--cor);color:#fff;padding:.75rem 1rem;display:flex;justify-content:space-between;align-items:center;gap:1rem}
header a{color:#fff;text-decoration:none;font-weight:600}
main{max-width:56rem;margin:1rem auto;padding:0 1rem}
table{width:100%;border-collapse:collapse;background:#fff}
th,td{border:1px solid var(--borda);padding:.5rem;text-align:left}
th{background:#eaeef2}
.tabela{overflow-x:auto}
label{display:block;margin:.75rem 0 .25rem;font-weight:600}
input{width:100%;padding:.6rem;border:1px solid var(--borda);border-radius:.4rem;font-size:1rem}
input[type=checkbox]{width:auto}
button,.botao{display:inline-block;background:var(--cor);color:#fff;border:0;border-radius:.4rem;padding:.6rem 1rem;font-size:1rem;text-decoration:none;cursor:pointer;margin:.5rem .5rem 0 0}
button.perigo{background:#a40e26}
.erro{background:#fdecea;border:1px solid #f5c2c0;padding:.6rem;border-radius:.4rem;margin:.75rem 0}
.aviso{color:#57606a;font-size:.9rem}
nav.paginas{margin:1rem 0}
nav.menu{display:flex;gap:.5rem;align-items:center}
"""

JS_PWA = "if ('serviceWorker' in navigator) { navigator.serviceWorker.register('/app/sw.js', { scope: '/app/' }); }\n"

JS_SW = """const CACHE = 'agfsdev-shell-v1';
const SHELL = ['/app/offline', '/app/estilo.css', '/app/pwa.js', '/app/icone-192.png', '/app/icone-512.png'];
self.addEventListener('install', (e) => { e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== self.location.origin) return;
  if (SHELL.includes(url.pathname) && url.pathname !== '/app/offline') {
    e.respondWith(caches.match(req).then((r) => r || fetch(req)));
    return;
  }
  if (req.mode === 'navigate') {
    e.respondWith(fetch(req).catch(() => caches.match('/app/offline')));
  }
});
"""

CABECALHOS_SEGUROS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}


def _icone_png(letra: str, lado: int) -> bytes:
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (lado, lado), "#1f4e79")
    d = ImageDraw.Draw(img)
    margem = lado // 8
    d.rounded_rectangle([margem, margem, lado - margem, lado - margem], radius=lado // 6, fill="#ffffff")
    try:
        fonte = ImageFont.load_default(size=lado // 2)
    except TypeError:
        fonte = ImageFont.load_default()
    caixa = d.textbbox((0, 0), letra, font=fonte)
    d.text(((lado - (caixa[2] - caixa[0])) / 2 - caixa[0], (lado - (caixa[3] - caixa[1])) / 2 - caixa[1]), letra, fill="#1f4e79", font=fonte)
    saida = io.BytesIO()
    img.save(saida, "PNG")
    return saida.getvalue()


def adicionar_web(app, repositorios: list[Repositorio], titulo: str, chave: Optional[str], ocultar: dict, validar: dict, cookie_seguro: bool = False,
                   usuarios=None, registrar=None, paineis=None, regras=None, opcoes=None, menu=None):
    """Acrescenta ao app as páginas em /app. `chave=None` significa interface aberta (só para testes locais)."""
    from fastapi import Request
    from fastapi.responses import HTMLResponse, RedirectResponse, Response

    repos = {r.tabela: r for r in repositorios}
    paineis = paineis or {}
    opcoes = opcoes or {}
    aberto = chave is None and usuarios is None
    por_usuario = usuarios is not None
    segredo = (chave or secrets.token_hex(32)).encode() if not aberto else b"aberto"
    registrar = registrar or (lambda *a, **k: None)
    falhas: dict[str, list[float]] = {}
    icones = {192: _icone_png((titulo.strip() or "A")[0].upper(), 192), 512: _icone_png((titulo.strip() or "A")[0].upper(), 512)}

    def assinar(texto: str) -> str:
        return hmac.new(segredo, texto.encode(), hashlib.sha256).hexdigest()

    def nova_sessao() -> str:
        corpo = f"{int(time.time()) + VALIDADE_SESSAO_S}.{secrets.token_hex(8)}"
        return f"{corpo}.{assinar(corpo)}"

    def sessao_valida(request: Request) -> Optional[str]:
        """Devolve o identificador da sessão (para o CSRF) ou None."""
        if aberto:
            return "aberto"
        valor = request.cookies.get("agfs_sessao", "")
        if por_usuario and valor.startswith("u."):
            try:
                ident = usuarios.verificar(valor[2:])
            except Exception:
                return None
            request.state.ident = ident
            _ident_atual.set(ident)
            return "u" + str(ident["sessao"])
        partes = valor.split(".")
        if len(partes) != 3:
            return None
        corpo = ".".join(partes[:2])
        if not hmac.compare_digest(partes[2], assinar(corpo)):
            return None
        try:
            if int(partes[0]) < time.time():
                return None
        except ValueError:
            return None
        return partes[1]

    def token_csrf(sessao: str) -> str:
        return assinar("csrf|" + sessao)[:32]

    def resposta(corpo: str, status: int = 200, privado: bool = True) -> HTMLResponse:
        r = HTMLResponse(corpo, status_code=status, headers=dict(CABECALHOS_SEGUROS))
        if privado:
            r.headers["Cache-Control"] = "no-store"
        return r

    def pagina(titulo_pag: str, corpo: str, sessao: Optional[str] = None) -> str:
        menu_topo = ""
        if sessao:
            sair = (f'<form method="post" action="/app/sair"><input type="hidden" name="_csrf" value="{token_csrf(sessao)}"><button>Sair</button></form>'
                    if not aberto else "")
            menu_topo = f'<nav class="menu"><a href="/app/">Início</a>{sair}</nav>'
        nav_geral = ""
        if menu is not None and sessao:
            from ..menus import filtrar, html_nav
            ident = _ident_atual.get()
            pode_menu = (lambda _p: True) if ident is None or ident.get("total") else (lambda p: usuarios.pode(ident, p))
            nav_geral = html_nav(filtrar(menu, pode_menu))
        return (f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>{esc(titulo_pag)} · {esc(titulo)}</title><meta name="theme-color" content="#1f4e79">'
                f'<link rel="manifest" href="/app/manifest.webmanifest"><link rel="icon" href="/app/icone-192.png"><link rel="stylesheet" href="/app/estilo.css">'
                f'<script src="/app/pwa.js" defer></script></head><body><header><a href="/app/">{esc(titulo)}</a>{menu_topo}</header>{nav_geral}<main>{corpo}</main></body></html>')

    def exigir(request: Request):
        s = sessao_valida(request)
        return s, (None if s else RedirectResponse("/app/login", status_code=303))

    def pode(request: Request, tabela: str, acao: str) -> bool:
        """Sessão por chave ou aberta: tudo. Sessão de usuário: confere o perfil."""
        ident = getattr(request.state, "ident", None)
        return ident is None or usuarios.pode(ident, f"{tabela}.{acao}")

    def quem(request: Request) -> str:
        ident = getattr(request.state, "ident", None)
        return ident["login"] if ident else "chave-web"

    def rodar_regras(request: Request, tabela: str, operacao: str, dados: dict, atual):
        """Executa as regras de negócio. Levanta RegraViolada (com a mensagem para a tela)."""
        ident = getattr(request.state, "ident", None)
        pode_perm = (lambda _p: True) if ident is None else (lambda p: usuarios.pode(ident, p))
        ctx = {"tabela": tabela, "operacao": operacao, "dados": dados, "atual": atual, "usuario": quem(request),
               "perfil": ident["perfil"] if ident else None, "pode": pode_perm, "repos": repos}
        executar_regras(regras, ctx, registrar)

    def negado(request: Request, tabela: str, acao: str, sessao: str) -> HTMLResponse:
        registrar(quem(request), "acesso.negado", {"permissao": f"{tabela}.{acao}"})
        return resposta(pagina("Sem permissão", '<div class="erro" role="alert">Seu perfil não tem permissão para esta ação.</div>', sessao), 403)

    def campos_login(erro: str = "") -> str:
        aviso = f'<div class="erro" role="alert">{esc(erro)}</div>' if erro else ""
        if por_usuario:
            return (f'<h1>Entrar</h1>{aviso}<form method="post" action="/app/login"><label for="login">Usuário</label>'
                    '<input id="login" name="login" autocomplete="username" required><label for="senha">Senha</label>'
                    '<input id="senha" name="senha" type="password" autocomplete="current-password" required><button>Entrar</button></form>')
        return (f'<h1>Entrar</h1>{aviso}<form method="post" action="/app/login"><label for="chave">Chave de acesso</label>'
                '<input id="chave" name="chave" type="password" autocomplete="current-password" required><button>Entrar</button></form>')

    async def formulario(request: Request) -> dict:
        bruto = (await request.body()).decode("utf-8", errors="replace")
        return {k: v[0] for k, v in parse_qs(bruto, keep_blank_values=True).items()}

    def colunas_visiveis(repo: Repositorio) -> list[str]:
        return [c for c in repo.colunas if c not in set(ocultar.get(repo.tabela, []))]

    def rotulo(coluna: str) -> str:
        return coluna.replace("_", " ").capitalize()

    def campo_html(repo: Repositorio, coluna: str, valor) -> str:
        tipo = repo.colunas[coluna]
        attrs = {"TEXT": 'type="text"', "INTEGER": 'type="number" step="1"', "REAL": 'type="number" step="any"'}[tipo]
        req = " required" if coluna in repo.obrigatorias else ""
        v = "" if valor is None else esc(str(valor))
        escolhas = opcoes.get(repo.tabela, {}).get(coluna)
        if escolhas:
            ops = "".join(f'<option value="{esc(str(o))}"{" selected" if str(valor) == str(o) else ""}>{esc(str(o))}</option>' for o in escolhas)
            vazio = "" if coluna in repo.obrigatorias else '<option value=""></option>'
            return f'<label for="{esc(coluna)}">{esc(rotulo(coluna))}</label><select id="{esc(coluna)}" name="{esc(coluna)}"{req}>{vazio}{ops}</select>'
        return f'<label for="{esc(coluna)}">{esc(rotulo(coluna))}</label><input id="{esc(coluna)}" name="{esc(coluna)}" {attrs} value="{v}"{req}>'

    def form_html(repo: Repositorio, sessao: str, valores: dict, acao: str, erro: str = "", extra: str = "") -> str:
        aviso = f'<div class="erro" role="alert">{esc(erro)}</div>' if erro else ""
        campos = "".join(campo_html(repo, c, valores.get(c)) for c in colunas_visiveis(repo))
        return (f'{aviso}<form method="post" action="{esc(acao)}"><input type="hidden" name="_csrf" value="{token_csrf(sessao)}">{campos}'
                f'<button>Salvar</button> <a class="botao" href="/app/{esc(repo.tabela)}">Cancelar</a></form>{extra}')

    def ler_valores(repo: Repositorio, bruto: dict) -> tuple[dict, str]:
        dados = {}
        for c in colunas_visiveis(repo):
            texto = bruto.get(c, "").strip()
            if texto == "":
                dados[c] = None if c not in repo.obrigatorias else ""
                continue
            try:
                dados[c] = {"TEXT": str, "INTEGER": int, "REAL": float}[repo.colunas[c]](texto)
            except ValueError:
                return dados, f"Valor inválido em {rotulo(c)}."
        for campo, funcao in validar.get(repo.tabela, {}).items():
            if dados.get(campo) not in (None, "") and not funcao(dados[campo]):
                return dados, f"Valor inválido em {rotulo(campo)}."
        for campo, permitidos in opcoes.get(repo.tabela, {}).items():
            if dados.get(campo) not in (None, "") and dados[campo] not in permitidos:
                return dados, f"Valor inválido em {rotulo(campo)}."
        return dados, ""

    def achar(tabela: str) -> Optional[Repositorio]:
        return repos.get(tabela)

    def nao_achado() -> HTMLResponse:
        return resposta(pagina("Não encontrado", "<h1>Não encontrado</h1><p><a href='/app/'>Voltar ao início</a></p>"), 404)

    # ----- arquivos do aplicativo (sem login) -----
    @app.get("/app/estilo.css", include_in_schema=False)
    def _css():
        from ..menus import CSS_NAV
        return Response(CSS + (CSS_NAV if menu is not None else ""), media_type="text/css", headers={"Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff"})

    @app.get("/app/pwa.js", include_in_schema=False)
    def _pwa():
        return Response(JS_PWA, media_type="text/javascript", headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"})

    @app.get("/app/sw.js", include_in_schema=False)
    def _sw():
        return Response(JS_SW, media_type="text/javascript", headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/app/", "X-Content-Type-Options": "nosniff"})

    @app.get("/app/manifest.webmanifest", include_in_schema=False)
    def _manifest():
        dados = {"name": titulo, "short_name": titulo[:12], "start_url": "/app/", "scope": "/app/", "display": "standalone", "lang": "pt-BR",
                 "background_color": "#f5f7fa", "theme_color": "#1f4e79",
                 "icons": [{"src": "/app/icone-192.png", "sizes": "192x192", "type": "image/png"}, {"src": "/app/icone-512.png", "sizes": "512x512", "type": "image/png"}]}
        return Response(json.dumps(dados, ensure_ascii=False), media_type="application/manifest+json")

    @app.get("/app/icone-{lado}.png", include_in_schema=False)
    def _icone(lado: int):
        if lado not in icones:
            return Response(status_code=404)
        return Response(icones[lado], media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/app/offline", include_in_schema=False)
    def _offline():
        return resposta(pagina("Sem conexão", "<h1>Sem conexão</h1><p>Não consegui falar com o servidor. Verifique a internet e tente de novo.</p>"), privado=False)

    # ----- painéis (dashboards) -----
    @app.get("/app/painel.css", include_in_schema=False)
    def _css_painel():
        from ..graficos import CSS_GRAFICOS
        from ..dashboard import CSS_PAINEL
        return Response(CSS_GRAFICOS + CSS_PAINEL, media_type="text/css", headers={"Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff"})

    @app.get("/app/painel/{nome}", include_in_schema=False)
    async def _painel(request: Request, nome: str):
        sessao, redir = exigir(request)
        if redir:
            return redir
        if nome not in paineis:
            return nao_achado()
        if not pode(request, "painel", nome):
            return negado(request, "painel", nome, sessao)
        corpo = await run_in_threadpool(paineis[nome].corpo_html)
        pagina_html = pagina(paineis[nome].titulo, corpo, sessao).replace('<link rel="stylesheet" href="/app/estilo.css">', '<link rel="stylesheet" href="/app/estilo.css"><link rel="stylesheet" href="/app/painel.css">')
        return resposta(pagina_html)

    # ----- login -----
    @app.get("/app/login", include_in_schema=False)
    def _login_form(request: Request):
        if aberto or sessao_valida(request):
            return RedirectResponse("/app/", status_code=303)
        return resposta(pagina("Entrar", campos_login()))

    @app.post("/app/login", include_in_schema=False)
    async def _login(request: Request):
        ip = request.client.host if request.client else "?"
        agora = time.time()
        recentes = [t for t in falhas.get(ip, []) if agora - t < JANELA_LOGIN_S]
        if len(recentes) >= TENTATIVAS_LOGIN:
            return resposta(pagina("Entrar", '<div class="erro">Muitas tentativas. Aguarde alguns minutos.</div>'), 429)
        dados = await formulario(request)
        if por_usuario and dados.get("login") is not None:
            try:
                token = await run_in_threadpool(usuarios.autenticar, dados.get("login", ""), dados.get("senha", ""))
            except Exception as e:
                falhas[ip] = recentes + [agora]
                registrar(dados.get("login", "")[:60], "login.falha")
                return resposta(pagina("Entrar", campos_login(str(e))), 401)
            falhas.pop(ip, None)
            registrar(usuarios.verificar(token)["login"], "login.ok")
            r = RedirectResponse("/app/", status_code=303)
            r.set_cookie("agfs_sessao", "u." + token, max_age=VALIDADE_SESSAO_S, httponly=True, samesite="strict", secure=cookie_seguro, path="/app")
            return r
        if chave and hmac.compare_digest(dados.get("chave", "").encode(), chave.encode()):
            falhas.pop(ip, None)
            r = RedirectResponse("/app/", status_code=303)
            r.set_cookie("agfs_sessao", nova_sessao(), max_age=VALIDADE_SESSAO_S, httponly=True, samesite="strict", secure=cookie_seguro, path="/app")
            return r
        falhas[ip] = recentes + [agora]
        return resposta(pagina("Entrar", campos_login("Chave incorreta." if not por_usuario else "Usuário ou senha incorretos.")), 401)

    @app.post("/app/sair", include_in_schema=False)
    async def _sair(request: Request):
        sessao, _ = exigir(request)
        dados = await formulario(request)
        r = RedirectResponse("/app/login", status_code=303)
        if sessao and hmac.compare_digest(dados.get("_csrf", ""), token_csrf(sessao)):
            r.delete_cookie("agfs_sessao", path="/app")
        return r

    # ----- páginas -----
    @app.get("/app/", include_in_schema=False)
    @app.get("/app", include_in_schema=False)
    async def _inicio(request: Request):
        sessao, redir = exigir(request)
        if redir:
            return redir
        itens = ""
        for r in repos.values():
            if not pode(request, r.tabela, "ler"):
                continue
            n = await run_in_threadpool(r.contar)
            itens += f'<li><a href="/app/{esc(r.tabela)}">{esc(rotulo(r.tabela))}</a> ({n})</li>'
        for nome_p, p in paineis.items():
            if pode(request, "painel", nome_p):
                itens += f'<li><a href="/app/painel/{esc(nome_p)}">Painel: {esc(p.titulo)}</a></li>'
        return resposta(pagina("Início", f"<h1>Início</h1><ul>{itens}</ul>", sessao))

    @app.get("/app/{tabela}", include_in_schema=False)
    async def _lista(request: Request, tabela: str, p: int = 1):
        sessao, redir = exigir(request)
        if redir:
            return redir
        repo = achar(tabela)
        if not repo:
            return nao_achado()
        if not pode(request, tabela, "ler"):
            return negado(request, tabela, "ler", sessao)
        p = max(1, p)
        total = await run_in_threadpool(repo.contar)
        linhas = await run_in_threadpool(lambda: repo.listar(limite=POR_PAGINA, deslocamento=(p - 1) * POR_PAGINA))
        cols = ["id"] + colunas_visiveis(repo)
        cab = "".join(f"<th>{esc(rotulo(c))}</th>" for c in cols) + "<th></th>"
        corpo = "".join("<tr>" + "".join(f"<td>{esc('' if l[c] is None else str(l[c]))}</td>" for c in cols)
                        + (f'<td><a href="/app/{esc(tabela)}/{int(l["id"])}/editar">Editar</a></td></tr>' if pode(request, tabela, "editar") else "<td></td></tr>") for l in linhas)
        nav = ""
        if p > 1:
            nav += f'<a class="botao" href="/app/{esc(tabela)}?p={p - 1}">Anterior</a>'
        if p * POR_PAGINA < total:
            nav += f'<a class="botao" href="/app/{esc(tabela)}?p={p + 1}">Próxima</a>'
        novo_link = f'<a class="botao" href="/app/{esc(tabela)}/novo">Novo</a>' if pode(request, tabela, "criar") else ""
        html_ = (f'<h1>{esc(rotulo(tabela))}</h1><p class="aviso">{total} registro(s)</p>{novo_link}'
                 f'<div class="tabela"><table><thead><tr>{cab}</tr></thead><tbody>{corpo}</tbody></table></div><nav class="paginas">{nav}</nav>')
        return resposta(pagina(rotulo(tabela), html_, sessao))

    @app.get("/app/{tabela}/novo", include_in_schema=False)
    async def _novo_form(request: Request, tabela: str):
        sessao, redir = exigir(request)
        if redir:
            return redir
        repo = achar(tabela)
        if not repo:
            return nao_achado()
        if not pode(request, tabela, "criar"):
            return negado(request, tabela, "criar", sessao)
        return resposta(pagina("Novo", f"<h1>Novo em {esc(rotulo(tabela))}</h1>" + form_html(repo, sessao, {}, f"/app/{tabela}/novo"), sessao))

    async def _salvar(request: Request, repo: Repositorio, sessao: str, id_: Optional[int]):
        permissao = "criar" if id_ is None else "editar"
        if not pode(request, repo.tabela, permissao):
            return negado(request, repo.tabela, permissao, sessao)
        bruto = await formulario(request)
        if not hmac.compare_digest(bruto.get("_csrf", ""), token_csrf(sessao)):
            return resposta(pagina("Pedido recusado", '<div class="erro">Pedido recusado (token de segurança inválido). Recarregue a página e tente de novo.</div>', sessao), 403)
        dados, erro = ler_valores(repo, bruto)
        acao = f"/app/{repo.tabela}/novo" if id_ is None else f"/app/{repo.tabela}/{id_}/editar"
        if not erro:
            try:
                atual = None if id_ is None else await run_in_threadpool(repo.obter, id_)
                if id_ is None:
                    dados = {k: v for k, v in dados.items() if v is not None}
                await run_in_threadpool(rodar_regras, request, repo.tabela, "criar" if id_ is None else "editar", dados, atual)
                if id_ is None:
                    novo = await run_in_threadpool(repo.inserir, dados)
                    registrar(quem(request), f"{repo.tabela}.criar", {"id": novo["id"]})
                else:
                    await run_in_threadpool(repo.atualizar, id_, dados)
                    registrar(quem(request), f"{repo.tabela}.editar", {"id": id_, "campos": sorted(dados)})
                return RedirectResponse(f"/app/{repo.tabela}", status_code=303)
            except RegraViolada as e:
                erro, status = e.mensagem, e.status
            except ConflitoDeDados as e:
                erro, status = str(e), 409
            except ErroDeDados as e:
                erro, status = str(e), 422
            except RegistroNaoEncontrado:
                return nao_achado()
        else:
            status = 422
        return resposta(pagina("Corrigir", f"<h1>{esc(rotulo(repo.tabela))}</h1>" + form_html(repo, sessao, dados, acao, erro), sessao), status)

    @app.post("/app/{tabela}/novo", include_in_schema=False)
    async def _novo(request: Request, tabela: str):
        sessao, redir = exigir(request)
        if redir:
            return redir
        repo = achar(tabela)
        return await _salvar(request, repo, sessao, None) if repo else nao_achado()

    @app.get("/app/{tabela}/{id_}/editar", include_in_schema=False)
    async def _editar_form(request: Request, tabela: str, id_: int):
        sessao, redir = exigir(request)
        if redir:
            return redir
        repo = achar(tabela)
        if not repo:
            return nao_achado()
        if not pode(request, tabela, "editar"):
            return negado(request, tabela, "editar", sessao)
        try:
            atual = await run_in_threadpool(repo.obter, id_)
        except RegistroNaoEncontrado:
            return nao_achado()
        apagar = "" if not pode(request, tabela, "apagar") else (f'<hr><form method="post" action="/app/{esc(tabela)}/{int(id_)}/apagar"><input type="hidden" name="_csrf" value="{token_csrf(sessao)}">'
                  f'<label><input type="checkbox" name="confirmo" value="sim" required> Confirmo que quero apagar este registro</label><button class="perigo">Apagar</button></form>')
        return resposta(pagina("Editar", f"<h1>Editar em {esc(rotulo(tabela))}</h1>" + form_html(repo, sessao, atual, f"/app/{tabela}/{id_}/editar", extra=apagar), sessao))

    @app.post("/app/{tabela}/{id_}/editar", include_in_schema=False)
    async def _editar(request: Request, tabela: str, id_: int):
        sessao, redir = exigir(request)
        if redir:
            return redir
        repo = achar(tabela)
        return await _salvar(request, repo, sessao, id_) if repo else nao_achado()

    @app.post("/app/{tabela}/{id_}/apagar", include_in_schema=False)
    async def _apagar(request: Request, tabela: str, id_: int):
        sessao, redir = exigir(request)
        if redir:
            return redir
        repo = achar(tabela)
        if not repo:
            return nao_achado()
        if not pode(request, tabela, "apagar"):
            return negado(request, tabela, "apagar", sessao)
        bruto = await formulario(request)
        if not hmac.compare_digest(bruto.get("_csrf", ""), token_csrf(sessao)) or bruto.get("confirmo") != "sim":
            return resposta(pagina("Pedido recusado", '<div class="erro">Pedido recusado.</div>', sessao), 403)
        try:
            try:
                await run_in_threadpool(rodar_regras, request, tabela, "apagar", {}, await run_in_threadpool(repo.obter, id_))
            except RegraViolada as e:
                return resposta(pagina("Pedido recusado", f'<div class="erro" role="alert">{esc(e.mensagem)}</div>', sessao), e.status)
            await run_in_threadpool(repo.remover, id_)
            registrar(quem(request), f"{repo.tabela}.apagar", {"id": id_})
        except RegistroNaoEncontrado:
            return nao_achado()
        return RedirectResponse(f"/app/{tabela}", status_code=303)
