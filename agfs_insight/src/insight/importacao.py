"""Importação de lançamentos (CSV, Excel ou extrato OFX) e exportação de tabelas.

A importação passa por TODOS os controles do sistema: opções válidas, validações de campo e as regras de negócio
(período fechado, categoria combinando com o tipo, autoria). Por padrão ela SIMULA (não grava) e, ao gravar, é
"tudo ou nada": se uma única linha for recusada, nada entra. O arquivo original nunca é alterado.
"""
from __future__ import annotations
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Callable

from agfsdev import arquivos, conversoes
from agfsdev.api.regras import RegraViolada, executar as executar_regras

from . import esquema

MAX_LINHAS = 5000
MAX_BYTES = 10 * 1024 * 1024
COLUNAS_ACEITAS = ["data", "tipo", "categoria", "valor", "vencimento", "pagamento", "descricao", "centro_custo", "cliente_id"]
_TIPOS = {"data": "data", "vencimento": "data", "pagamento": "data", "valor": "moeda", "cliente_id": "inteiro",
          "tipo": "texto", "categoria": "texto", "descricao": "texto", "centro_custo": "texto"}
_ALIAS = {"valor_r": "valor", "montante": "valor", "historico": "descricao", "memo": "descricao", "categoria_": "categoria", "venc": "vencimento", "data_pagamento": "pagamento",
          "data_vencimento": "vencimento", "cliente": "cliente_id", "id_cliente": "cliente_id", "centro_de_custo": "centro_custo"}


def _norm_coluna(nome: str) -> str:
    t = "".join(c for c in unicodedata.normalize("NFD", str(nome).strip().lower()) if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^a-z0-9]+", "_", t).strip("_")
    return _ALIAS.get(t, t)


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def _do_ofx(origem: Path, cat_receita: str, cat_despesa: str) -> list[dict]:
    saida = []
    for t in arquivos.ler_ofx(origem)["transacoes"]:
        saida.append({"data": t["data"], "tipo": "receita" if t["valor"] > 0 else "despesa", "categoria": cat_receita if t["valor"] > 0 else cat_despesa,
                      "valor": abs(t["valor"]), "vencimento": t["data"], "pagamento": t["data"], "descricao": f"{t['descricao'][:150]} [OFX:{t['id']}]".strip()})
    return saida


def importar_lancamentos(origem: str | Path, repos: dict, regras: list[Callable], registrar: Callable, usuario: str, perfil: str, pode: Callable[[str], bool],
                         gravar: bool = False, parcial: bool = False, categoria_receita: str = "Vendas", categoria_despesa: str = "Outros") -> dict:
    """Lê o arquivo, converte, valida e (se `gravar`) grava. Devolve:
    {'arquivo_hash', 'lidas', 'validas', 'rejeitadas': [{'linha', 'motivos': [...], 'original'}], 'gravadas', 'simulacao', 'avisos'}.
    `linha` conta a partir de 1 (sem o cabeçalho). `parcial=True` grava as válidas mesmo havendo recusadas."""
    origem = Path(origem)
    if not pode("lancamentos.criar"):
        raise PermissionError("Seu perfil não pode criar lançamentos.")
    if origem.stat().st_size > MAX_BYTES:
        raise ValueError(f"Arquivo grande demais (máximo {MAX_BYTES // 1024 // 1024} MB).")
    avisos: list[str] = []
    if origem.suffix.lower() == ".ofx":
        brutas = _do_ofx(origem, categoria_receita, categoria_despesa)
        avisos.append(f"Extrato OFX: sem categoria no arquivo. Receitas entram como '{categoria_receita}' e despesas como '{categoria_despesa}'. Reclassifique depois, se precisar.")
    else:
        brutas = arquivos.ler_tabela(origem)
    if len(brutas) > MAX_LINHAS:
        raise ValueError(f"Linhas demais ({len(brutas)} > {MAX_LINHAS}). Divida o arquivo.")
    if brutas:
        ignoradas = sorted({_norm_coluna(c) for c in brutas[0]} - set(COLUNAS_ACEITAS))
        if ignoradas:
            avisos.append("Colunas ignoradas: " + ", ".join(ignoradas))
    opcoes = esquema.OPCOES["lancamentos"]
    canon = {c: {_sem_acento(v): v for v in opcoes[c]} for c in opcoes}
    rejeitadas, validas = [], []
    for n, original in enumerate(brutas, 1):
        linha = {_norm_coluna(k): v for k, v in original.items() if _norm_coluna(k) in COLUNAS_ACEITAS}
        dados, erros = conversoes.converter_linha(linha, _TIPOS)
        motivos = [f"{c}: {m}" for c, m in erros.items()]
        for c in ("data", "tipo", "categoria", "valor"):
            if dados.get(c) in (None, ""):
                motivos.append(f"{c}: obrigatório")
        if not motivos:
            for c in ("tipo", "categoria"):
                achado = canon[c].get(_sem_acento(str(dados[c]).strip()))
                if achado is None:
                    motivos.append(f"{c}: '{dados[c]}' não é uma opção válida ({', '.join(opcoes[c])})")
                else:
                    dados[c] = achado
        if not motivos:
            for c in ("data", "vencimento", "pagamento"):
                if dados.get(c) is not None:
                    dados[c] = dados[c].isoformat()
            dados["valor"] = float(dados["valor"])
            for c, ok in esquema.VALIDAR["lancamentos"].items():
                if dados.get(c) is not None and not _tentar_bool(ok, dados[c]):
                    motivos.append(f"{c}: valor inválido")
        if not motivos:
            ctx = {"tabela": "lancamentos", "operacao": "criar", "dados": dados, "atual": None, "usuario": usuario, "perfil": perfil, "pode": pode, "repos": repos}
            try:
                executar_regras(regras, ctx, None)           # sem auditar linha a linha: o resumo é auditado ao final
            except RegraViolada as e:
                motivos.append(e.mensagem)
            except Exception:                                # a regra falhou por defeito: recusa por segurança, sem detalhes
                motivos.append("erro interno ao aplicar as regras")
        if motivos:
            rejeitadas.append({"linha": n, "motivos": motivos, "original": original})
        else:
            validas.append((n, dados))
    # duplicidade: dentro do arquivo e contra o que já existe no banco
    if validas:
        existentes = {(r["data"], r["tipo"], r["categoria"], round(float(r["valor"]), 2), (r["descricao"] or "")) for r in repos["lancamentos"].banco.consultar(
            "SELECT data, tipo, categoria, valor, descricao FROM lancamentos WHERE data BETWEEN ? AND ?", (min(d["data"] for _, d in validas), max(d["data"] for _, d in validas)))}
        vistos, finais = set(), []
        for n, d in validas:
            chave = (d["data"], d["tipo"], d["categoria"], round(d["valor"], 2), d.get("descricao") or "")
            if chave in existentes or chave in vistos:
                rejeitadas.append({"linha": n, "motivos": ["possível duplicidade (mesma data, tipo, categoria, valor e descrição)"], "original": brutas[n - 1]})
            else:
                vistos.add(chave)
                finais.append((n, d))
        validas = finais
    rejeitadas.sort(key=lambda r: r["linha"])
    gravadas = 0
    if gravar and validas and (parcial or not rejeitadas):
        banco = repos["lancamentos"].banco
        with banco.transacao():
            for _, d in validas:
                repos["lancamentos"].inserir(d)
                gravadas += 1
    resumo = {"arquivo_hash": arquivos.hash_arquivo(origem)[:16], "lidas": len(brutas), "validas": len(validas), "rejeitadas": rejeitadas, "gravadas": gravadas,
              "simulacao": not gravar, "avisos": avisos}
    if gravar and rejeitadas and not parcial:
        resumo["avisos"].append("Nada foi gravado porque houve linhas recusadas (modo tudo ou nada). Corrija o arquivo ou use o modo parcial.")
    registrar(usuario, "importacao.lancamentos" if gravar else "importacao.simulada",
              {"arquivo_hash": resumo["arquivo_hash"], "lidas": len(brutas), "validas": len(validas), "recusadas": len(rejeitadas), "gravadas": gravadas, "parcial": parcial})
    return resumo


def _tentar_bool(fn: Callable, valor) -> bool:
    try:
        return bool(fn(valor))
    except Exception:
        return False


def gravar_recusadas(resumo: dict, destino: str | Path) -> str:
    """CSV com as linhas recusadas e o motivo, para o usuário corrigir e importar de novo."""
    linhas = [{"linha": r["linha"], "motivos": " | ".join(r["motivos"]), **{str(k): v for k, v in r["original"].items()}} for r in resumo["rejeitadas"]]
    return arquivos.gravar_csv(linhas, destino)


def exportar_tabela(tabela: str, repos: dict, destino: str | Path, limite: int = 50_000) -> int:
    """Grava a tabela (sem as colunas ocultas, como documento_hash) em CSV, JSON, Excel, XML, Markdown ou HTML pela extensão. Devolve o número de linhas."""
    if tabela not in repos:
        raise ValueError(f"Tabela desconhecida: {tabela}. Use uma destas: {', '.join(sorted(repos))}")
    ocultas = set(esquema.OCULTAR.get(tabela, []))
    linhas: list[dict] = []
    while len(linhas) < limite:                      # o repositório entrega no máximo 1000 por página: percorre todas
        pagina = repos[tabela].listar(limite=min(1000, limite - len(linhas)), deslocamento=len(linhas))
        linhas += [{k: v for k, v in r.items() if k not in ocultas} for r in pagina]
        if len(pagina) < 1000:
            break
    arquivos.gravar_tabela(linhas, destino)
    return len(linhas)


def hoje_iso() -> str:
    return date.today().isoformat()
