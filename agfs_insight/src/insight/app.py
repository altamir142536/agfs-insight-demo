"""Montagem da aplicação AGFS Insight: banco, usuários, perfis, regras, painéis, rotas e telas."""
from __future__ import annotations
import os
import secrets
from dataclasses import dataclass
from datetime import date
from typing import Callable, Optional

from agfsdev.acesso import Auditoria
from agfsdev.api import GestorUsuarios, criar_app
from agfsdev.banco import Banco

from . import catalogo, controles, dados_demo, esquema, menu as mod_menu, paineis as mod_paineis, rotas

SENHA_DEMO = "Demo-Insight-2026"
PEPPER_DEMO = "pepper-de-demonstracao-nao-usar-em-producao"


def semear_catalogo(repos: dict) -> None:
    """Instalação limpa: carrega o catálogo inicial de indicadores, o dicionário e as regras de qualidade (sem nenhum dado de negócio). Só roda se o catálogo estiver vazio."""
    if repos["indicadores"].contar() > 0:
        return
    marca = {"criado_por": "implantacao"}
    for cod, nome, area, defin, formula, un, sent, fonte, resp in catalogo.INDICADORES:
        repos["indicadores"].inserir({"codigo": cod, "nome": nome, "area": area, "definicao": defin, "formula": formula, "unidade": un, "sentido": sent, "fonte": fonte, "responsavel": resp,
                                      "frequencia": "mensal", "status": "ativo", "versao": 1, **marca, "aprovado_por": "implantacao"})
    for t, c, d, cl, bl, resp in catalogo.DICIONARIO:
        repos["dicionario"].inserir({"tabela": t, "coluna": c, "descricao": d, "classificacao": cl, "base_legal": bl, "responsavel_dado": resp, **marca})
    for nome, t, c, tipo, par, lim, peso in catalogo.REGRAS_QUALIDADE:
        repos["regras_qualidade"].inserir({"nome": nome, "tabela": t, "coluna": c, "tipo": tipo, "parametro": par, "limite_minimo": lim, "peso": peso, "ativa": "sim", **marca})


@dataclass
class Contexto:
    app: object
    banco: Banco
    repos: dict
    usuarios: GestorUsuarios
    auditoria: Auditoria
    hoje_fn: Callable[[], date]
    demo: bool
    regras: list
    usuarios_registrar: Callable


def criar_aplicacao(caminho_banco: str = ":memory:", caminho_auditoria: Optional[str] = None, segredo_tokens: Optional[str] = None, segredo_documento: Optional[str] = None,
                    demo: bool = False, hoje: Optional[date] = None, chave_api: Optional[str] = None, cookie_seguro: bool = False, iteracoes_senha: Optional[int] = None) -> Contexto:
    """Cria o Insight.
    Produção: informe `segredo_tokens` (>= 32 caracteres) e `segredo_documento` (ou as variáveis INSIGHT_SEGREDO e INSIGHT_PEPPER). Eles precisam ser os mesmos entre reinícios.
    Demonstração (`demo=True`): carrega dados SIMULADOS se o banco estiver vazio e cria uma conta por perfil com uma senha pública. NUNCA exponha uma demonstração na internet."""
    if not demo:
        segredo_tokens = segredo_tokens or os.environ.get("INSIGHT_SEGREDO")
        segredo_documento = segredo_documento or os.environ.get("INSIGHT_PEPPER")
        if not segredo_tokens or len(segredo_tokens) < 32 or not segredo_documento or len(segredo_documento) < 16:
            raise ValueError("Defina INSIGHT_SEGREDO (32+ caracteres) e INSIGHT_PEPPER (16+ caracteres). Gere com: python -c \"import secrets; print(secrets.token_urlsafe(48))\"")
    else:
        segredo_tokens = segredo_tokens or secrets.token_urlsafe(48)
        segredo_documento = segredo_documento or PEPPER_DEMO
    hoje_fn: Callable[[], date] = (lambda: hoje) if hoje else date.today
    if demo and hoje is None:
        hoje_fn = lambda: dados_demo.HOJE_PADRAO      # noqa: E731  (a demonstração usa uma data fixa para os números serem os mesmos sempre)

    banco = Banco(caminho_banco)
    repos = esquema.criar_repositorios(banco)
    kw = {} if iteracoes_senha is None else {"iteracoes": iteracoes_senha}
    usuarios = GestorUsuarios(banco, segredo_tokens, perfis=esquema.criar_perfis(), **kw)
    auditoria = Auditoria(caminho_auditoria or ":memory:")
    if demo and repos["clientes"].contar() == 0:
        dados_demo.gerar(repos, segredo_documento, hoje=hoje_fn())
        senha_demo = os.environ.get("INSIGHT_SENHA_DEMO") or SENHA_DEMO       # permite trocar a senha pública ao publicar a demonstração
        if len(senha_demo) < 10:
            raise ValueError("INSIGHT_SENHA_DEMO precisa ter 10 caracteres ou mais.")
        dados_demo.criar_usuarios(usuarios, senha_demo)
    elif not demo:
        semear_catalogo(repos)

    paineis = mod_paineis.criar_paineis(banco, hoje_fn, aviso="DADOS SIMULADOS PARA DEMONSTRAÇÃO." if demo else "")
    regras = controles.criar_regras(segredo_documento, hoje_fn)
    app = criar_app(list(repos.values()), titulo="AGFS Insight", chave_api=chave_api, usuarios=usuarios, auditoria=auditoria, web=True, cookie_seguro=cookie_seguro,
                    ocultar=esquema.OCULTAR, validar=esquema.VALIDAR, opcoes=esquema.OPCOES, regras=regras, paineis=paineis, docs=demo, menu=mod_menu.criar_menu(demo))
    rotas.adicionar_rotas(app, hoje_fn, auditoria, regras=regras)
    return Contexto(app, banco, repos, usuarios, auditoria, hoje_fn, demo, regras, app.state.agfs["registrar"])
