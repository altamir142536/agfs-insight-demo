"""Linha de comando do AGFS Insight.

  insight demo                       sobe a demonstração (dados SIMULADOS) em 127.0.0.1:8000
  insight iniciar --banco insight.db sobe com um banco real (exige INSIGHT_SEGREDO e INSIGHT_PEPPER)
  insight criar-usuario LOGIN PERFIL cria um usuário (a senha é pedida no terminal)
  insight perfis                     lista os perfis e o que cada um faz
  insight qualidade --banco ...      roda as regras de qualidade e mostra o resultado
  insight verificar-auditoria ARQ    confere a cadeia de hashes do arquivo de auditoria
  insight backup --banco ... DESTINO copia o banco com segurança (mesmo em uso)
  insight importar ARQUIVO --como USUARIO   simula a importação de lançamentos (.csv, .xlsx, .ofx); com --gravar, grava
  insight exportar TABELA DESTINO    grava uma tabela em .csv, .xlsx, .json, .xml, .md ou .html
  insight menu --como USUARIO        menu no terminal, com o que esse perfil pode fazer
  insight desktop --url URL          abre a janela Qt Quick (QML) que consome a API (precisa de PySide6)
"""
from __future__ import annotations
import argparse
import getpass
import sqlite3
import sys
from datetime import date


def _app(args, demo: bool = False):
    from .app import criar_aplicacao
    return criar_aplicacao(args.banco if not demo else ":memory:", getattr(args, "auditoria", None), demo=demo, cookie_seguro=getattr(args, "https", False))


def _servir(ctx, host: str, porta: int) -> None:
    try:
        import uvicorn
    except ImportError:
        sys.exit("Instale o servidor: pip install uvicorn")
    if host not in ("127.0.0.1", "localhost", "::1"):
        print("ATENÇÃO: o serviço ficará visível na rede. Use HTTPS (proxy reverso) e nunca a demonstração.", file=sys.stderr)
    uvicorn.run(ctx.app, host=host, port=porta)


def principal(argv=None) -> int:
    from .esquema import DESCRICAO_PERFIS
    p = argparse.ArgumentParser(prog="insight", description="AGFS Insight - indicadores, planejamento, dados, finanças e ciência de dados")
    sub = p.add_subparsers(dest="cmd", required=True)

    def _comum(s, banco=True):
        if banco:
            s.add_argument("--banco", default="insight.db", help="arquivo SQLite")
        s.add_argument("--auditoria", default="insight_auditoria.db", help="arquivo da trilha de auditoria")

    d = sub.add_parser("demo", help="demonstração com dados simulados")
    d.add_argument("--host", default="127.0.0.1"); d.add_argument("--porta", type=int, default=8000)
    d.add_argument("--https", action="store_true", help="marca o cookie como seguro (use quando a demonstração estiver atrás de HTTPS)")
    i = sub.add_parser("iniciar", help="sobe com banco real")
    _comum(i); i.add_argument("--host", default="127.0.0.1"); i.add_argument("--porta", type=int, default=8000)
    i.add_argument("--https", action="store_true", help="marca o cookie como seguro (use atrás de HTTPS)")
    c = sub.add_parser("criar-usuario"); _comum(c); c.add_argument("login"); c.add_argument("perfil")
    sub.add_parser("perfis")
    q = sub.add_parser("qualidade"); _comum(q)
    v = sub.add_parser("verificar-auditoria"); v.add_argument("arquivo")
    im = sub.add_parser("importar", help="importa lançamentos de CSV/Excel/OFX (simula por padrão)"); _comum(im)
    im.add_argument("arquivo"); im.add_argument("--como", required=True, help="login do usuário que responde pela importação")
    im.add_argument("--gravar", action="store_true"); im.add_argument("--parcial", action="store_true", help="grava as linhas boas mesmo havendo recusadas")
    im.add_argument("--categoria-receita", default="Vendas"); im.add_argument("--categoria-despesa", default="Outros")
    ex = sub.add_parser("exportar", help="exporta uma tabela"); _comum(ex); ex.add_argument("tabela"); ex.add_argument("destino")
    mn = sub.add_parser("menu", help="menu no terminal"); _comum(mn); mn.add_argument("--como", required=True)
    dk = sub.add_parser("desktop", help="janela desktop (Qt Quick) ligada à API"); dk.add_argument("--url", default="http://127.0.0.1:8000")
    ab = sub.add_parser("abertura", help="mostra a tela de abertura (letras grandes, estilo anos 90)"); ab.add_argument("--paleta", default="classico"); ab.add_argument("--estilo", default="sombra")
    aj = sub.add_parser("ajuda", help="busca na ajuda do sistema"); aj.add_argument("termo", nargs="*")
    b = sub.add_parser("backup"); b.add_argument("--banco", default="insight.db"); b.add_argument("destino")
    a = p.parse_args(argv)

    if a.cmd == "perfis":
        for nome, texto in DESCRICAO_PERFIS.items():
            print(f"{nome:22} {texto}")
        return 0
    if a.cmd == "demo":
        ctx = _app(a, demo=True)
        print("Demonstração com DADOS SIMULADOS. Abra http://%s:%d/app/  (usuários: marta, beto, paula, dani, fabio, carla, admin; senha pública de demonstração)" % (a.host, a.porta))
        _servir(ctx, a.host, a.porta); return 0
    if a.cmd == "iniciar":
        _servir(_app(a), a.host, a.porta); return 0
    if a.cmd == "criar-usuario":
        ctx = _app(a)
        senha = getpass.getpass("Senha (mínimo 10 caracteres): ")
        if senha != getpass.getpass("Repita a senha: "):
            print("As senhas não conferem.", file=sys.stderr); return 1
        try:
            ctx.usuarios.criar(a.login, senha, a.perfil)
        except Exception as e:      # mensagem já vem em português da AGFSDev
            print(f"Não foi possível criar: {e}", file=sys.stderr); return 1
        print(f"Usuário {a.login} criado com o perfil {a.perfil}."); return 0
    if a.cmd == "qualidade":
        from . import qualidade
        from .esquema import TABELAS
        ctx = _app(a)
        tabelas = {t: ctx.banco.consultar(f"SELECT * FROM {t}") for t in TABELAS if t != "execucoes_qualidade"}
        res = qualidade.executar(ctx.repos["regras_qualidade"].listar(limite=1000), tabelas, date.today())
        print(f"Nota de qualidade: {(res['pontuacao'] or 0) * 100:.1f}  |  regras reprovadas: {len(res['reprovadas'])}")
        for r in res["reprovadas"]:
            print(f" - {r['tabela']}.{r['coluna']} ({r['tipo']}): {r['pct'] * 100:.1f}% ok")
        return 0 if not res["reprovadas"] else 2
    if a.cmd == "verificar-auditoria":
        from agfsdev.acesso import Auditoria
        problemas = Auditoria(a.arquivo).conferir()
        print("Auditoria íntegra." if not problemas else f"PROBLEMAS nos eventos: {problemas}")
        return 0 if not problemas else 2
    if a.cmd == "importar":
        from . import importacao
        ctx = _app(a)
        try:
            u = ctx.usuarios.obter(a.como)
        except LookupError:
            print(f"Usuário '{a.como}' não existe.", file=sys.stderr); return 1
        pode = lambda perm: ctx.usuarios.pode(u, perm)       # noqa: E731
        try:
            r = importacao.importar_lancamentos(a.arquivo, ctx.repos, ctx.regras, ctx.usuarios_registrar, u["login"], u["perfil"], pode, gravar=a.gravar, parcial=a.parcial,
                                                categoria_receita=a.categoria_receita, categoria_despesa=a.categoria_despesa)
        except (PermissionError, ValueError, OSError) as e:
            print(f"Não foi possível importar: {e}", file=sys.stderr); return 1
        print(("SIMULAÇÃO (nada foi gravado). " if r["simulacao"] else "") + f"Lidas: {r['lidas']} | válidas: {r['validas']} | recusadas: {len(r['rejeitadas'])} | gravadas: {r['gravadas']}")
        for av in r["avisos"]:
            print("Aviso:", av)
        for rj in r["rejeitadas"][:20]:
            print(f"  linha {rj['linha']}: {'; '.join(rj['motivos'])}")
        if r["rejeitadas"]:
            destino = importacao.gravar_recusadas(r, str(a.arquivo) + ".recusadas.csv")
            print("Linhas recusadas gravadas em", destino)
        return 0 if not r["rejeitadas"] else 2
    if a.cmd == "exportar":
        from . import importacao
        ctx = _app(a)
        try:
            n = importacao.exportar_tabela(a.tabela, ctx.repos, a.destino)
        except (ValueError, OSError) as e:
            print(f"Não foi possível exportar: {e}", file=sys.stderr); return 1
        ctx.usuarios_registrar("cli", "exportacao.tabela", {"tabela": a.tabela, "linhas": n})
        print(f"{n} linhas gravadas em {a.destino}"); return 0
    if a.cmd == "menu":
        from agfsdev.menus import executar_console
        from .menu import criar_menu
        ctx = _app(a)
        try:
            u = ctx.usuarios.obter(a.como)
        except LookupError:
            print(f"Usuário '{a.como}' não existe.", file=sys.stderr); return 1
        executar_console(criar_menu(), pode=lambda perm: ctx.usuarios.pode(u, perm), saida=print)
        return 0
    if a.cmd == "abertura":
        from agfsdev.telas_abertura import splash_console
        from . import __version__
        try:
            splash_console("Insight", __version__, "Indicadores, planejamento e dados", "AGFS Desenvolvimento", passos=["Abrindo o banco", "Carregando painéis", "Conferindo permissões"], paleta=a.paleta, estilo=a.estilo)
        except ValueError as e:
            print(e, file=sys.stderr); return 1
        return 0
    if a.cmd == "ajuda":
        from .ajuda import criar_ajuda
        ajuda = criar_ajuda()
        if not a.termo:
            for cat, ts in ajuda.categorias().items():
                print(cat + ":", "; ".join(t.titulo for t in ts))
            return 0
        achados = ajuda.buscar(" ".join(a.termo), 3)
        if not achados:
            print("Nada encontrado. Tente outras palavras."); return 1
        for _, item in achados:
            print(getattr(item, "titulo", None) or item.pergunta); print(getattr(item, "texto", None) or item.resposta); print()
        return 0
    if a.cmd == "desktop":
        from .desktop.app import executar
        return executar(a.url)
    if a.cmd == "backup":
        origem = sqlite3.connect(a.banco); destino = sqlite3.connect(a.destino)
        with destino:
            origem.backup(destino)
        origem.close(); destino.close()
        print(f"Cópia gravada em {a.destino}. Guarde-a em outro local e teste a restauração."); return 0
    return 1


if __name__ == "__main__":
    sys.exit(principal())
