"""Rotas próprias do Insight (além do CRUD e dos painéis da AGFSDev). Usam a mesma autenticação, permissões e auditoria."""
from __future__ import annotations
from datetime import date
from typing import Callable

from fastapi import Request      # no topo: o FastAPI precisa resolver esta anotação (o arquivo usa 'from __future__ import annotations')

from . import previsao, qualidade, series
from .esquema import TABELAS


def adicionar_rotas(app, hoje_fn: Callable[[], date], auditoria=None, inicio_series: str = "2024-01", regras=None) -> None:
    import tempfile
    from pathlib import Path
    from fastapi import Depends, HTTPException, Query
    from fastapi.responses import Response
    from agfsdev import arquivos
    from . import importacao

    base = app.state.agfs
    identificar, registrar, usuarios, repos = base["identificar"], base["registrar"], base["usuarios"], base["repos"]
    banco = repos["clientes"].banco

    def exigir(permissao: str):
        def dep(ident: dict = Depends(identificar)) -> dict:
            if not ident["total"] and not usuarios.pode(ident, permissao):
                registrar(ident["login"], "acesso.negado", {"permissao": permissao})
                raise HTTPException(status_code=403, detail="Seu perfil não tem permissão para esta ação.")
            return ident
        return dep

    def tabelas_para_qualidade() -> dict[str, list[dict]]:
        return {t: banco.consultar(f"SELECT * FROM {t}") for t in TABELAS if t != "execucoes_qualidade"}     # nomes vêm da lista fixa TABELAS, nunca do usuário

    @app.get("/insight/qualidade", tags=["insight"])
    def rodar_qualidade(gravar: bool = Query(False), ident: dict = Depends(exigir("qualidade.ver"))):
        """Executa as regras de qualidade. Com gravar=true (permissão qualidade.executar), guarda o resultado de cada regra."""
        res = qualidade.executar(repos["regras_qualidade"].listar(limite=1000), tabelas_para_qualidade(), hoje_fn())
        if gravar:
            if not ident["total"] and not usuarios.pode(ident, "qualidade.executar"):
                raise HTTPException(status_code=403, detail="Seu perfil não pode gravar execuções de qualidade.")
            agora = hoje_fn().isoformat()
            for r in res["resultados"]:
                repos["execucoes_qualidade"].inserir({"executado_em": agora, "regra_id": r["regra_id"], "tabela": r["tabela"], "coluna": r["coluna"], "tipo": r["tipo"],
                                                      "pct": round(r["pct"] * 100, 2), "passou": "sim" if r["passou"] else "nao", "executado_por": ident["login"]})
            registrar(ident["login"], "qualidade.executar", {"regras": len(res["resultados"]), "reprovadas": len(res["reprovadas"])})
        return res

    TIPOS_EXPORTACAO = {"csv": "text/csv; charset=utf-8", "json": "application/json", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}

    @app.get("/insight/exportar/{tabela}", tags=["insight"])
    def exportar(tabela: str, formato: str = Query("csv"), ident: dict = Depends(exigir("relatorios.exportar"))):
        """Baixa uma tabela em csv, json ou xlsx (até 50 mil linhas). Exige a permissão de ler a tabela e a de exportar. Colunas ocultas (hash do documento) nunca saem."""
        if tabela not in repos or formato not in TIPOS_EXPORTACAO:
            raise HTTPException(status_code=422, detail="Tabela ou formato inválido. Formatos: csv, json, xlsx.")
        if not ident["total"] and not usuarios.pode(ident, f"{tabela}.ler"):
            registrar(ident["login"], "acesso.negado", {"permissao": f"{tabela}.ler"})
            raise HTTPException(status_code=403, detail="Seu perfil não pode ler esta tabela.")
        with tempfile.TemporaryDirectory() as d:
            destino = Path(d) / f"{tabela}.{formato}"
            n = importacao.exportar_tabela(tabela, repos, destino)
            conteudo = destino.read_bytes()
        registrar(ident["login"], "exportacao.tabela", {"tabela": tabela, "formato": formato, "linhas": n})
        return Response(conteudo, media_type=TIPOS_EXPORTACAO[formato], headers={"Content-Disposition": f'attachment; filename="{tabela}.{formato}"', "X-Content-Type-Options": "nosniff"})

    @app.post("/insight/importar/lancamentos", tags=["insight"])
    async def importar(request: Request, nome: str = Query("arquivo.csv"), gravar: bool = Query(False), parcial: bool = Query(False),
                       categoria_receita: str = Query("Vendas"), categoria_despesa: str = Query("Outros"), ident: dict = Depends(exigir("lancamentos.criar"))):
        """Importa lançamentos de um arquivo enviado no corpo da requisição (.csv, .xlsx ou .ofx). Por padrão só SIMULA; use gravar=true para gravar.
        Passa por todas as regras (período fechado, categoria, duplicidade). Tudo ou nada, a menos que parcial=true."""
        ext = Path(nome).suffix.lower()
        if ext not in (".csv", ".xlsx", ".ofx"):
            raise HTTPException(status_code=422, detail="Envie um arquivo .csv, .xlsx ou .ofx.")
        corpo = await request.body()
        if len(corpo) > importacao.MAX_BYTES:
            raise HTTPException(status_code=413, detail="Arquivo grande demais.")
        real = arquivos.detectar_formato(corpo)
        if (ext == ".xlsx") != (real == "xlsx") or (ext == ".ofx" and real != "ofx") or (ext == ".csv" and real not in ("csv", "texto")):
            raise HTTPException(status_code=422, detail="O conteúdo do arquivo não combina com a extensão.")
        pode = (lambda _p: True) if ident["total"] else (lambda p: usuarios.pode(ident, p))
        perfil = ident.get("perfil") or "admin"
        with tempfile.TemporaryDirectory() as d:
            origem = Path(d) / f"entrada{ext}"
            origem.write_bytes(corpo)
            try:
                return importacao.importar_lancamentos(origem, repos, regras or [], registrar, ident["login"], perfil, pode, gravar=gravar, parcial=parcial,
                                                       categoria_receita=categoria_receita, categoria_despesa=categoria_despesa)
            except (ValueError, arquivos.ArquivoErro) as e:
                raise HTTPException(status_code=422, detail=str(e))

    @app.post("/insight/lgpd/anonimizar/{cliente_id}", tags=["insight"])
    def anonimizar(cliente_id: int, ident: dict = Depends(exigir("lgpd.anonimizar"))):
        """Anonimização (irreversível) de um cliente: apaga nome, documento, e-mail e cidade. Os lançamentos financeiros permanecem, sem identificar a pessoa."""
        c = repos["clientes"].obter(cliente_id)
        if c.get("anonimizado") == "sim":
            raise HTTPException(status_code=409, detail="Cliente já anonimizado.")
        banco.executar("UPDATE clientes SET nome = ?, documento = NULL, documento_hash = NULL, email = NULL, cidade = NULL, uf = NULL, anonimizado = 'sim' WHERE id = ?",
                       (f"Cliente anonimizado #{cliente_id}", cliente_id))
        registrar(ident["login"], "lgpd.anonimizar", {"cliente_id": cliente_id})
        return {"cliente_id": cliente_id, "anonimizado": True}

    @app.get("/insight/previsao/{serie}", tags=["insight"])
    def prever_serie(serie: str, h: int = Query(3, ge=1, le=12), modelo: str = Query("auto"), ident: dict = Depends(exigir("previsao.ver"))):
        """Previsão de um indicador mensal. modelo=auto escolhe o de menor erro no teste (backtest). A faixa é aproximada."""
        try:
            lancs, meds = banco.consultar("SELECT * FROM lancamentos"), banco.consultar("SELECT * FROM medicoes")
            periodos, y = series.serie_do_indicador(serie.upper(), lancs, meds, hoje_fn(), inicio_series)
            ranking = previsao.comparar(y)
            if modelo == "auto":
                modelo = ranking[0]["modelo"]
            pontos = previsao.prever(y, h, modelo)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        proximos = series.meses(periodos[-1], series.somar_meses(periodos[-1], h))[1:]
        registrar(ident["login"], "previsao.ver", {"serie": serie.upper(), "modelo": modelo})
        return {"serie": serie.upper(), "modelo": modelo, "historico": [{"periodo": p, "valor": v} for p, v in zip(periodos, y)],
                "previsao": [{"periodo": p, **pt} for p, pt in zip(proximos, pontos)], "ranking": ranking,
                "aviso": "Previsão estatística simples; a faixa é aproximada. Não é promessa de resultado."}

    @app.get("/insight/auditoria/verificar", tags=["insight"])
    def verificar_auditoria(ident: dict = Depends(exigir("auditoria.ver"))):
        """Confere a cadeia de hashes da auditoria. Lista vazia = íntegra."""
        if auditoria is None:
            raise HTTPException(status_code=404, detail="Auditoria não configurada.")
        problemas = auditoria.conferir()
        return {"integra": not problemas, "eventos_com_problema": problemas}
