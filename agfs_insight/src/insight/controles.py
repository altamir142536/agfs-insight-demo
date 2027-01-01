"""Controles do Insight: regras de negócio que valem na API e nas telas.

Resumo (detalhes em docs/06_seguranca_e_controles.md):
 1. Autoria: quem criou fica registrado e não pode ser falsificado.
 2. Quatro olhos: metas, orçamento e indicadores só são aprovados por OUTRA pessoa, com permissão de aprovar. Aprovado não se edita: cria-se nova versão.
 3. Período fechado: lançamentos de meses fechados ficam travados (só o pagamento pode ser registrado).
 4. LGPD: o documento do cliente é validado e guardado só mascarado + hash. Cliente com lançamentos não é apagado: é anonimizado.
 5. Dicionário: dado pessoal exige base legal.
 6. Modelos: as métricas são calculadas pelo sistema (não digitadas) e só vão para produção se superarem o baseline, por aprovação de outra pessoa.
 7. Regras de qualidade e medições: só referem tabelas, colunas e indicadores que existem.
"""
from __future__ import annotations
from datetime import date
from typing import Callable

from agfsdev.api.regras import RegraViolada, alterados

from . import lgpd, previsao, series
from .financeiro import somar_meses
from .esquema import CATEGORIAS_DESPESA, CATEGORIAS_RECEITA, TABELAS

APROVAVEIS = {"metas": ("rascunho", "aprovada"), "orcamento": ("rascunho", "aprovado"), "indicadores": ("rascunho", "ativo")}
CAMPOS_DE_SISTEMA = ("criado_por", "aprovado_por", "aprovado_em")
GANHO_MINIMO_SOBRE_BASELINE = 0.05


def _vazio(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def _existe(repos, tabela: str, **filtros) -> list[dict]:
    return repos[tabela].listar(filtros=filtros, limite=1000)


def criar_regras(segredo_documento: str, hoje_fn: Callable[[], date] = date.today, inicio_series: str = "2024-01") -> list[Callable[[dict], None]]:
    """Devolve a lista de regras, na ordem em que devem rodar."""

    def autoria(ctx):
        repo = ctx["repos"][ctx["tabela"]]
        if ctx["operacao"] == "criar" and "criado_por" in repo.colunas:
            ctx["dados"]["criado_por"] = ctx["usuario"]
        elif ctx["operacao"] == "editar" and "criado_por" in ctx["dados"] and ctx["dados"]["criado_por"] != ctx["atual"].get("criado_por"):
            raise RegraViolada("O autor do registro é controlado pelo sistema.", 403)

    def aprovacao(ctx):
        t = ctx["tabela"]
        if t not in APROVAVEIS:
            return
        inicial, final = APROVAVEIS[t]
        d, op, atual, repos = ctx["dados"], ctx["operacao"], ctx["atual"], ctx["repos"]
        if op == "criar":
            d["status"], d["aprovado_por"], d["aprovado_em"] = inicial, None, None
            if t == "orcamento":
                outros = _existe(repos, "orcamento", periodo=d.get("periodo"), tipo=d.get("tipo"), categoria=d.get("categoria"))
                if outros:
                    if _vazio(d.get("justificativa")):
                        raise RegraViolada("Já existe orçamento para este período e categoria. Informe a justificativa da nova versão.", 422)
                    d["versao"] = max(int(o.get("versao") or 1) for o in outros) + 1
                else:
                    d["versao"] = 1
            if t == "metas":
                ind = _existe(repos, "indicadores", codigo=d.get("indicador"))
                if not any(i["status"] == "ativo" for i in ind):
                    raise RegraViolada("A meta precisa de um indicador ativo no catálogo.", 422)
                if any(m["status"] == "aprovada" for m in _existe(repos, "metas", indicador=d.get("indicador"), periodo=d.get("periodo"))):
                    raise RegraViolada("Já existe meta aprovada para este indicador e período.", 409)
            if t == "indicadores":
                if _existe(repos, "indicadores", codigo=d.get("codigo")):
                    raise RegraViolada("Já existe indicador com este código.", 409)
                d["versao"] = 1
            return
        if op == "apagar":
            if atual.get("status") == final:
                raise RegraViolada("Registro aprovado não pode ser apagado.", 422)
            return
        # editar
        mudou = alterados(ctx)
        if any(c in mudou for c in ("aprovado_por", "aprovado_em")):
            raise RegraViolada("A aprovação é controlada pelo sistema.", 403)
        if atual.get("status") == final:
            if t == "indicadores" and set(mudou) == {"status"} and mudou["status"] == "aposentado" and ctx["pode"]("indicadores.aprovar"):
                return
            raise RegraViolada("Registro aprovado não pode ser alterado. Crie uma nova versão.", 422)
        if "status" in mudou:
            if mudou["status"] != final:
                raise RegraViolada("Mudança de situação não permitida.", 422)
            if not ctx["pode"](f"{t}.aprovar"):
                raise RegraViolada("Seu perfil não pode aprovar este tipo de registro.", 403)
            if ctx["usuario"] == atual.get("criado_por"):
                raise RegraViolada("Quem criou o registro não pode aprová-lo (regra dos quatro olhos).", 403)
            completo = {**atual, **d}
            if t == "indicadores" and any(_vazio(completo.get(c)) for c in ("definicao", "formula", "responsavel")):
                raise RegraViolada("Indicador só pode ser publicado com definição, fórmula e responsável.", 422)
            if t == "orcamento" and int(completo.get("versao") or 1) > 1 and _vazio(completo.get("justificativa")):
                raise RegraViolada("Nova versão de orçamento exige justificativa.", 422)
            d["aprovado_por"], d["aprovado_em"] = ctx["usuario"], hoje_fn().isoformat()

    def periodo_fechado(ctx):
        t = ctx["tabela"]
        repos = ctx["repos"]
        if t == "lancamentos":
            d, atual, op = ctx["dados"], ctx["atual"] or {}, ctx["operacao"]
            if op != "apagar" and d.get("data"):
                d["periodo"] = str(d["data"])[:7]
            elif op == "editar":
                d.pop("periodo", None)                      # o período deriva da data; ninguém o define sozinho
            tipo, cat = d.get("tipo", atual.get("tipo")), d.get("categoria", atual.get("categoria"))
            if op != "apagar" and tipo and cat and ((tipo == "receita" and cat not in CATEGORIAS_RECEITA) or (tipo == "despesa" and cat not in CATEGORIAS_DESPESA)):
                raise RegraViolada("A categoria não combina com o tipo do lançamento.", 422)
            periodos = {p for p in (str(d["data"])[:7] if op != "apagar" and d.get("data") else None, str(atual["data"])[:7] if atual.get("data") else None) if p}
            if op == "editar" and set(alterados(ctx)) <= {"pagamento", "periodo", "criado_por"}:
                return                                   # registrar pagamento não mexe na competência
            for p in sorted(periodos):
                if _existe(repos, "fechamentos", periodo=p):
                    raise RegraViolada(f"O período {p} está fechado. Só a Diretoria pode reabri-lo.", 422)
        elif t == "fechamentos" and ctx["operacao"] == "criar":
            d = ctx["dados"]
            p = str(d.get("periodo", ""))
            if p >= hoje_fn().strftime("%Y-%m"):
                raise RegraViolada("Só é possível fechar meses já encerrados.", 422)
            d["fechado_por"] = ctx["usuario"]
            anterior = somar_meses(p, -1)
            fechados = [f["periodo"] for f in repos["fechamentos"].listar(limite=1000)]
            if fechados and p > min(fechados) and anterior not in fechados:
                raise RegraViolada(f"Feche primeiro o mês anterior ({anterior}).", 422)

    def clientes(ctx):
        if ctx["tabela"] != "clientes":
            return
        d, op, atual, repos = ctx["dados"], ctx["operacao"], ctx["atual"] or {}, ctx["repos"]
        if op == "apagar":
            if repos["lancamentos"].contar({"cliente_id": atual["id"]}):
                raise RegraViolada("Cliente com lançamentos não pode ser apagado. Use a anonimização (LGPD).", 422)
            return
        d.pop("documento_hash", None)
        if "anonimizado" in d and d["anonimizado"] != atual.get("anonimizado") and not _vazio(d["anonimizado"]):
            raise RegraViolada("A anonimização só é feita pela rotina própria.", 403)
        if atual.get("anonimizado") == "sim" and op == "editar":
            raise RegraViolada("Cliente anonimizado não pode ser editado.", 422)
        doc = d.get("documento")
        if not _vazio(doc) and "*" not in str(doc):
            if lgpd.tipo_do_documento(doc) is None:
                raise RegraViolada("Documento inválido (CPF ou CNPJ).", 422)
            h = lgpd.hash_documento(doc, segredo_documento)
            if any(c["id"] != atual.get("id") for c in _existe(repos, "clientes", documento_hash=h)):
                raise RegraViolada("Já existe cliente com este documento.", 409)
            d["documento"], d["documento_hash"] = lgpd.mascarar(doc), h
        elif _vazio(doc) and op == "criar":
            d.pop("documento", None)

    def dicionario(ctx):
        if ctx["tabela"] != "dicionario" or ctx["operacao"] == "apagar":
            return
        c = {**(ctx["atual"] or {}), **ctx["dados"]}
        if c.get("classificacao") in ("pessoal", "sensivel") and _vazio(c.get("base_legal")):
            raise RegraViolada("Dado pessoal ou sensível exige a base legal (LGPD) preenchida.", 422)
        repos = ctx["repos"]
        if c.get("tabela") in repos and c.get("coluna") not in set(repos[c["tabela"]].colunas) | {"id", "criado_em"}:
            raise RegraViolada("A coluna não existe na tabela informada.", 422)

    def medicoes(ctx):
        if ctx["tabela"] != "medicoes" or ctx["operacao"] == "apagar":
            return
        c = {**(ctx["atual"] or {}), **ctx["dados"]}
        ind = _existe(ctx["repos"], "indicadores", codigo=c.get("indicador"))
        if not any(i["status"] == "ativo" and i["fonte"] == "medicao" for i in ind):
            raise RegraViolada("A medição precisa de um indicador ativo cuja fonte seja 'medicao'.", 422)
        if any(m["id"] != (ctx["atual"] or {}).get("id") for m in _existe(ctx["repos"], "medicoes", indicador=c.get("indicador"), periodo=c.get("periodo"))):
            raise RegraViolada("Já existe medição deste indicador neste período.", 409)

    def regras_de_qualidade(ctx):
        if ctx["tabela"] != "regras_qualidade" or ctx["operacao"] == "apagar":
            return
        import re
        c = {**(ctx["atual"] or {}), **ctx["dados"]}
        if c.get("tabela") not in TABELAS or c.get("coluna") not in set(TABELAS[c["tabela"]]["colunas"]) | {"id"}:
            raise RegraViolada("Tabela ou coluna desconhecida.", 422)
        tipo, par = c.get("tipo"), str(c.get("parametro") or "")
        ok = {"faixa": re.fullmatch(r"-?\d*\.?\d*:-?\d*\.?\d*", par) and par != ":", "ordem": re.fullmatch(r"\s*\w+\s*<=\s*\w+\s*", par), "dominio": par.strip(), "atualidade": re.fullmatch(r"\d{1,4}", par)}
        if tipo in ok and not ok[tipo]:
            raise RegraViolada(f"Parâmetro inválido para a regra '{tipo}'.", 422)
        if c.get("limite_minimo") is not None and not 0 <= float(c["limite_minimo"]) <= 100:
            raise RegraViolada("O limite mínimo é um percentual entre 0 e 100.", 422)

    def experimentos(ctx):
        if ctx["tabela"] != "experimentos":
            return
        d, op, atual, repos = ctx["dados"], ctx["operacao"], ctx["atual"] or {}, ctx["repos"]
        sistema = ("mae", "rmse", "mape", "baseline", "baseline_mape", "aprovado_por", "aprovado_em")
        if op == "apagar":
            if atual.get("status") != "rascunho":
                raise RegraViolada("Só experimentos em rascunho podem ser apagados. Os demais são aposentados.", 422)
            return
        if op == "criar":
            if any(not _vazio(d.get(c)) for c in sistema):
                raise RegraViolada("As métricas são calculadas pelo sistema e não podem ser digitadas.", 403)
            d["status"] = "rascunho"
            try:
                hoje = hoje_fn()
                ind = _existe(repos, "indicadores", codigo=d.get("serie"))
                if not any(i["status"] == "ativo" for i in ind):
                    raise ValueError("A série precisa ser um indicador ativo do catálogo (ex.: RECEITA).")
                lancs = repos["lancamentos"].banco.consultar("SELECT * FROM lancamentos")
                meds = repos["medicoes"].banco.consultar("SELECT * FROM medicoes")
                _, y = series.serie_do_indicador(d["serie"], lancs, meds, hoje, inicio_series)
                janelas, h = int(d.get("janelas") or 6), int(d.get("horizonte") or 1)
                if not (1 <= janelas <= 12 and 1 <= h <= 6):
                    raise ValueError("Use de 1 a 12 janelas de teste e horizonte de 1 a 6 meses.")
                comp = previsao.comparar(y, [d["modelo"]], janelas=janelas, h=h)
                escolhido = next((c for c in comp if c["modelo"] == d["modelo"]), None)
                if not escolhido:
                    raise ValueError("A série é curta demais para testar este modelo.")
            except ValueError as e:
                raise RegraViolada(str(e), 422) from e
            d.update(mae=escolhido["mae"], rmse=escolhido["rmse"], mape=escolhido["mape"], baseline=escolhido["baseline"], baseline_mape=escolhido["baseline_mape"], horizonte=h, janelas=janelas)
            return
        mudou = alterados(ctx)
        if set(mudou) - {"objetivo", "observacoes", "status"}:
            raise RegraViolada("Só objetivo, observações e situação podem ser alterados. Para mudar o modelo ou a série, crie outro experimento.", 422)
        if "status" in mudou:
            de, para = atual.get("status"), mudou["status"]
            if (de, para) == ("rascunho", "validado"):
                if atual.get("mape") is None:
                    raise RegraViolada("O experimento não tem métricas calculadas.", 422)
            elif (de, para) in (("validado", "producao"), ("producao", "aposentado"), ("validado", "aposentado")):
                if not ctx["pode"]("experimentos.aprovar"):
                    raise RegraViolada("Seu perfil não pode colocar modelos em produção nem aposentá-los.", 403)
                if para == "producao":
                    if ctx["usuario"] == atual.get("criado_por"):
                        raise RegraViolada("Quem criou o modelo não pode colocá-lo em produção (regra dos quatro olhos).", 403)
                    base = atual.get("baseline_mape")
                    if base is None or atual.get("mape") is None or atual["mape"] > base * (1 - GANHO_MINIMO_SOBRE_BASELINE):
                        raise RegraViolada("O modelo precisa errar pelo menos 5% menos que o baseline no teste para ir a produção.", 422)
                    d["aprovado_por"], d["aprovado_em"] = ctx["usuario"], hoje_fn().isoformat()
            else:
                raise RegraViolada("Mudança de situação não permitida.", 422)

    return [autoria, aprovacao, periodo_fechado, clientes, dicionario, medicoes, regras_de_qualidade, experimentos]
