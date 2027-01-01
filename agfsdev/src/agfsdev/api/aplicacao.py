"""criar_app: uma API REST (FastAPI) a partir de repositórios do agfsdev.banco, segura por padrão."""
import hmac
import logging
import os
import re
import time
from typing import Callable, Optional

from ..acesso import Auditoria
from ..banco import ConflitoDeDados, ErroDeDados, Repositorio, RegistroNaoEncontrado
from .regras import RegraViolada, executar as executar_regras
from .usuarios import ErroDeLogin, ErroDeToken, GestorUsuarios

TIPOS_PY = {"TEXT": str, "INTEGER": int, "REAL": float}
log = logging.getLogger("agfsdev.api")


def criar_app(repositorios: list[Repositorio], titulo: str = "API AGFSDev", chave_api: Optional[str] = None, sem_autenticacao: bool = False,
              ocultar: Optional[dict[str, list[str]]] = None, validar: Optional[dict[str, dict[str, Callable]]] = None, docs: bool = True,
              web: bool = False, cookie_seguro: bool = False,
              usuarios: Optional[GestorUsuarios] = None, auditoria: Optional[Auditoria] = None, paineis: Optional[dict] = None,
              regras: Optional[list[Callable]] = None, opcoes: Optional[dict[str, dict[str, list]]] = None, menu=None):
    """Cria o app FastAPI.

    - Cada repositório vira /<tabela> com GET (lista), POST, GET /{id}, PUT /{id} (parcial) e DELETE /{id}.
    - Autenticação por cabeçalho X-API-Key. A chave vem de `chave_api` ou da variável AGFSDEV_API_KEY (mínimo de 16 caracteres).
      Sem chave, a criação FALHA, a menos que você diga `sem_autenticacao=True` (só para testes locais).
    - `ocultar={"clientes": ["senha_hash"]}`: colunas que nunca saem na resposta.
    - `validar={"clientes": {"cpf": cpf_valido}}`: função que devolve True/False; False vira erro 422.
    - /saude não exige chave. `docs=False` desliga /docs e /openapi.json.
    - `usuarios=GestorUsuarios(...)`: login por usuário e senha em POST /auth/login (devolve um token Bearer), com perfis. Cada rota exige a permissão
      `<tabela>.ler|criar|editar|apagar` do perfil. A chave de API, se também for informada, continua valendo como acesso de sistema (todas as permissões).
    - `auditoria=Auditoria(...)`: registra logins, falhas, criações, alterações, apagamentos e acessos negados (sem gravar os valores dos campos).
    - `paineis={"vendas": Painel(...)}`: dashboards. GET /paineis (lista), GET /paineis/vendas (JSON), /paineis/vendas/pdf e /paineis/vendas/excel.
      Com usuários, a permissão é `painel.<nome>` (ou `painel.*`). Com web=True, a tela fica em /app/painel/vendas.
    - `regras=[funcao, ...]`: regras de negócio que rodam antes de criar, editar e apagar (veja agfsdev.api.regras). Podem recusar com RegraViolada e alterar `ctx["dados"]`.
    - `opcoes={"metas": {"status": ["rascunho", "aprovada"]}}`: valores permitidos de uma coluna. A tela vira uma lista de escolha e a API recusa o resto (422).
    - `web=True` acrescenta telas HTML e o aplicativo instalável (PWA) em /app/. Use `cookie_seguro=True` quando servir por HTTPS.
    """
    from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
    from fastapi.responses import JSONResponse
    from pydantic import create_model

    chave = chave_api or os.environ.get("AGFSDEV_API_KEY")
    if not sem_autenticacao:
        if not chave and not usuarios:
            raise ValueError("Defina chave_api (ou a variável AGFSDEV_API_KEY) ou informe usuarios=GestorUsuarios(...). "
                             "Para testes locais sem controle de acesso, use sem_autenticacao=True.")
        if chave and len(chave) < 16:
            raise ValueError("A chave de API deve ter pelo menos 16 caracteres. Gere uma com agfsdev.seguranca.gerar_token().")
    ocultar = ocultar or {}
    validar = validar or {}

    app = FastAPI(title=titulo, docs_url="/docs" if docs else None, redoc_url=None, openapi_url="/openapi.json" if docs else None)

    def registrar(usuario: str, acao: str, detalhe=None):
        if auditoria:
            auditoria.registrar(usuario, acao, detalhe or "")

    def identificar(x_api_key: Optional[str] = Header(default=None), authorization: Optional[str] = Header(default=None)) -> dict:
        """Quem está chamando? Chave de API (acesso de sistema) ou token de usuário."""
        if sem_autenticacao:
            return {"login": "anonimo", "perfil": None, "via": "aberto", "total": True}
        if chave and x_api_key and hmac.compare_digest(x_api_key.encode(), chave.encode()):
            return {"login": "chave-api", "perfil": None, "via": "chave", "total": True}
        if usuarios and authorization and authorization.lower().startswith("bearer "):
            try:
                ident = usuarios.verificar(authorization[7:].strip())
            except ErroDeToken as erro:
                raise HTTPException(status_code=401, detail=str(erro)) from erro
            return {**ident, "via": "token", "total": False}
        raise HTTPException(status_code=401, detail="Credencial ausente ou inválida.")

    def exigir(tabela: str, acao: str):
        """Dependência: identifica o chamador e confere a permissão `<tabela>.<acao>` do perfil."""
        def dep(ident: dict = Depends(identificar)) -> dict:
            if ident["total"] or not usuarios:
                return ident
            if not usuarios.pode(ident, f"{tabela}.{acao}"):
                registrar(ident["login"], "acesso.negado", {"permissao": f"{tabela}.{acao}"})
                raise HTTPException(status_code=403, detail="Seu perfil não tem permissão para esta ação.")
            return ident
        return dep

    @app.exception_handler(RegistroNaoEncontrado)
    async def _nao_achado(_, erro):
        return JSONResponse(status_code=404, content={"detail": str(erro)})

    @app.exception_handler(ConflitoDeDados)
    async def _conflito(_, erro):
        return JSONResponse(status_code=409, content={"detail": str(erro)})

    @app.exception_handler(ErroDeDados)
    async def _dados(_, erro):
        return JSONResponse(status_code=422, content={"detail": str(erro)})

    @app.get("/saude", tags=["sistema"])
    def saude():
        return {"status": "ok"}

    nomes_paineis = dict(paineis or {})
    for nome in nomes_paineis:
        if not re.fullmatch(r"[a-z0-9_-]{1,40}", nome):
            raise ValueError(f"Nome de painel inválido: {nome!r}. Use letras minúsculas, números, _ e -.")
    if nomes_paineis:
        _rotas_paineis(app, nomes_paineis, usuarios, identificar, registrar, Depends, HTTPException)

    if usuarios:
        _rotas_auth(app, usuarios, registrar, identificar, create_model, Request, Depends, HTTPException)

    por_tabela = {r.tabela: r for r in repositorios}
    opcoes = opcoes or {}

    def rodar_regras(ident: dict, tabela: str, operacao: str, dados: dict, atual):
        pode = (lambda _p: True) if ident["total"] or not usuarios else (lambda p: usuarios.pode(ident, p))
        ctx = {"tabela": tabela, "operacao": operacao, "dados": dados, "atual": atual, "usuario": ident["login"], "perfil": ident.get("perfil"), "pode": pode, "repos": por_tabela}
        try:
            executar_regras(regras, ctx, registrar)
        except RegraViolada as erro:
            raise HTTPException(status_code=erro.status, detail=erro.mensagem) from erro
        except Exception as erro:
            raise HTTPException(status_code=500, detail="Erro interno ao aplicar as regras do negócio.") from erro

    for repo in repositorios:
        _rotas(app, repo, exigir, set(ocultar.get(repo.tabela, [])), validar.get(repo.tabela, {}), registrar, create_model, Query, Depends, rodar_regras, opcoes.get(repo.tabela, {}))
    # Para quem quiser acrescentar rotas próprias com a mesma autenticação, permissões e auditoria:
    #   @app.get("/minha-rota")
    #   def rota(ident: dict = Depends(app.state.agfs["identificar"])): ...
    app.state.agfs = {"identificar": identificar, "registrar": registrar, "usuarios": usuarios, "repos": por_tabela}
    if menu is not None:
        from ..menus import filtrar, para_dict, validar as validar_menu
        problemas = validar_menu(menu)
        if problemas:
            raise ValueError("Menu inválido: " + "; ".join(problemas))

        @app.get("/menu", tags=["menu"], summary="Menu do usuário (já filtrado pelas permissões do perfil)")
        def rota_menu(ident: dict = Depends(identificar)):
            pode = (lambda _p: True) if ident["total"] or not usuarios else (lambda p: usuarios.pode(ident, p))
            return para_dict(filtrar(menu, pode))
    if web:
        from .web import adicionar_web
        adicionar_web(app, repositorios, titulo, None if sem_autenticacao else chave, ocultar, validar, cookie_seguro,
                      usuarios=usuarios, registrar=registrar, paineis=nomes_paineis, regras=regras, opcoes=opcoes, menu=menu)
    return app


def _rotas_paineis(app, paineis: dict, usuarios, identificar, registrar, Depends, HTTPException):
    import os
    import tempfile
    from fastapi.responses import Response

    def conferir(nome: str, ident: dict) -> None:
        if nome not in paineis:
            raise HTTPException(status_code=404, detail="Painel não encontrado.")
        if not ident["total"] and usuarios and not usuarios.pode(ident, f"painel.{nome}"):
            registrar(ident["login"], "acesso.negado", {"permissao": f"painel.{nome}"})
            raise HTTPException(status_code=403, detail="Seu perfil não tem permissão para este painel.")

    @app.get("/paineis", tags=["paineis"])
    def listar_paineis(ident: dict = Depends(identificar)):
        return {"itens": [{"nome": n, "titulo": p.titulo} for n, p in paineis.items()
                          if ident["total"] or not usuarios or usuarios.pode(ident, f"painel.{n}")]}

    @app.get("/paineis/{nome}", tags=["paineis"])
    def ver_painel(nome: str, ident: dict = Depends(identificar)):
        conferir(nome, ident)
        return paineis[nome].dados()

    def exportar(nome: str, ident: dict, extensao: str, tipo: str):
        conferir(nome, ident)
        pasta = tempfile.mkdtemp()
        caminho = os.path.join(pasta, f"{nome}.{extensao}")
        (paineis[nome].para_pdf if extensao == "pdf" else paineis[nome].para_excel)(caminho)
        with open(caminho, "rb") as f:
            corpo = f.read()
        os.remove(caminho)
        os.rmdir(pasta)
        registrar(ident["login"], "painel.exportar", {"painel": nome, "formato": extensao})
        return Response(corpo, media_type=tipo, headers={"Content-Disposition": f'attachment; filename="{nome}.{extensao}"', "Cache-Control": "no-store"})

    @app.get("/paineis/{nome}/pdf", tags=["paineis"])
    def painel_pdf(nome: str, ident: dict = Depends(identificar)):
        return exportar(nome, ident, "pdf", "application/pdf")

    @app.get("/paineis/{nome}/excel", tags=["paineis"])
    def painel_excel(nome: str, ident: dict = Depends(identificar)):
        return exportar(nome, ident, "xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _rotas_auth(app, usuarios: GestorUsuarios, registrar, identificar, create_model, Request, Depends, HTTPException):
    import threading
    LoginEntrada = create_model("LoginEntrada", login=(str, ...), senha=(str, ...))
    tentativas: dict[str, list[float]] = {}
    trava = threading.Lock()

    @app.post("/auth/login", tags=["auth"])
    def login(entrada: LoginEntrada, request: Request):
        ip = request.client.host if request.client else "?"
        agora = time.time()
        with trava:
            recentes = [t for t in tentativas.get(ip, []) if agora - t < 60]
            if len(recentes) >= 20:
                raise HTTPException(status_code=429, detail="Muitas tentativas. Aguarde um minuto.")
            tentativas[ip] = recentes + [agora]
        try:
            token = usuarios.autenticar(entrada.login, entrada.senha)
        except ErroDeLogin as erro:
            registrar(entrada.login[:60] if len(entrada.login) <= 60 else "(longo)", "login.falha")
            raise HTTPException(status_code=401, detail=str(erro)) from erro
        ident = usuarios.verificar(token)
        registrar(ident["login"], "login.ok")
        return {"token": token, "tipo": "Bearer", "expira_em": ident["expira_em"]}

    @app.get("/auth/eu", tags=["auth"])
    def eu(ident: dict = Depends(identificar)):
        return {"login": ident["login"], "perfil": ident["perfil"], "via": ident["via"]}

    @app.post("/auth/sair", status_code=204, tags=["auth"])
    def sair(ident: dict = Depends(identificar)):
        """Revoga todos os tokens do usuário (sair de todos os aparelhos)."""
        if ident["via"] == "token":
            usuarios.revogar_tokens(ident["login"])
            registrar(ident["login"], "logout")


def _rotas(app, repo: Repositorio, exigir, ocultas: set, validadores: dict, registrar, create_model, Query, Depends, rodar_regras, opcoes: dict):
    from fastapi import HTTPException
    campos = {c: (Optional[TIPOS_PY[t]], None) for c, t in repo.colunas.items()}
    Entrada = create_model(f"{repo.tabela.title()}Entrada", **campos)
    caminho = f"/{repo.tabela}"

    def limpar(registro: dict) -> dict:
        return {k: v for k, v in registro.items() if k not in ocultas}

    def conferir(dados: dict):
        for campo, funcao in validadores.items():
            if campo in dados and dados[campo] is not None and not funcao(dados[campo]):
                raise HTTPException(status_code=422, detail=f"Valor inválido em {campo}.")
        for campo, permitidos in opcoes.items():
            if campo in dados and dados[campo] not in (None, "") and dados[campo] not in permitidos:
                raise HTTPException(status_code=422, detail=f"Valor inválido em {campo}. Use: {', '.join(map(str, permitidos))}.")

    @app.get(caminho, tags=[repo.tabela])
    def listar(limite: int = Query(50, ge=1, le=100), deslocamento: int = Query(0, ge=0), ident: dict = Depends(exigir(repo.tabela, "ler"))):
        return {"total": repo.contar(), "itens": [limpar(r) for r in repo.listar(limite=limite, deslocamento=deslocamento)]}

    @app.post(caminho, status_code=201, tags=[repo.tabela])
    def criar(entrada: Entrada, ident: dict = Depends(exigir(repo.tabela, "criar"))):
        dados = entrada.model_dump(exclude_unset=True)
        conferir(dados)
        rodar_regras(ident, repo.tabela, "criar", dados, None)
        novo = repo.inserir(dados)
        registrar(ident["login"], f"{repo.tabela}.criar", {"id": novo["id"]})
        return limpar(novo)

    @app.get(caminho + "/{id_}", tags=[repo.tabela])
    def ler(id_: int, ident: dict = Depends(exigir(repo.tabela, "ler"))):
        return limpar(repo.obter(id_))

    @app.put(caminho + "/{id_}", tags=[repo.tabela])
    def atualizar(id_: int, entrada: Entrada, ident: dict = Depends(exigir(repo.tabela, "editar"))):
        dados = entrada.model_dump(exclude_unset=True)
        conferir(dados)
        rodar_regras(ident, repo.tabela, "editar", dados, repo.obter(id_))
        novo = repo.atualizar(id_, dados)
        registrar(ident["login"], f"{repo.tabela}.editar", {"id": id_, "campos": sorted(dados)})
        return limpar(novo)

    @app.delete(caminho + "/{id_}", status_code=204, tags=[repo.tabela])
    def apagar(id_: int, ident: dict = Depends(exigir(repo.tabela, "apagar"))):
        rodar_regras(ident, repo.tabela, "apagar", {}, repo.obter(id_))
        repo.remover(id_)
        registrar(ident["login"], f"{repo.tabela}.apagar", {"id": id_})


def rodar(app, host: str = "127.0.0.1", porta: int = 8000) -> None:
    """Sobe o servidor com uvicorn. O padrão é 127.0.0.1 (só esta máquina). Para expor na rede, use um proxy com HTTPS."""
    import uvicorn
    if host not in ("127.0.0.1", "localhost", "::1"):
        log.warning("Servidor exposto em %s. Use HTTPS (proxy reverso) e chave de API forte.", host)
    uvicorn.run(app, host=host, port=porta)
