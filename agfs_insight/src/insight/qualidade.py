"""Qualidade de dados: regras declarativas (completude, unicidade, validade, faixa, domínio, atualidade, ordem de datas) com pontuação.

As regras vêm da tabela `regras_qualidade`. O resultado traz percentuais e os IDS dos registros com problema (no máximo 5), nunca os valores.
"""
from __future__ import annotations
import re
from datetime import date

from agfsdev.validacao import email_valido

from .financeiro import data

TIPOS = ("completude", "unicidade", "email", "faixa", "dominio", "atualidade", "ordem", "positivo")
MAX_EXEMPLOS = 5


def _vazio(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def _conforme(regra: dict, linhas: list[dict], hoje: date) -> tuple[list[bool], str]:
    """Para cada linha, True se está conforme a regra. Devolve também uma descrição curta."""
    col, tipo, par = regra.get("coluna"), regra.get("tipo"), str(regra.get("parametro") or "")
    if tipo == "completude":
        return [not _vazio(l.get(col)) for l in linhas], f"{col} preenchido"
    if tipo == "unicidade":
        contagem: dict = {}
        for l in linhas:
            if not _vazio(l.get(col)):
                contagem[l[col]] = contagem.get(l[col], 0) + 1
        return [_vazio(l.get(col)) or contagem[l[col]] == 1 for l in linhas], f"{col} sem repetição"
    if tipo == "email":
        return [_vazio(l.get(col)) or email_valido(str(l[col])) for l in linhas], f"{col} é e-mail válido"
    if tipo == "positivo":
        return [_vazio(l.get(col)) or _num(l[col]) > 0 for l in linhas], f"{col} maior que zero"
    if tipo == "faixa":
        lo, _, hi = par.partition(":")
        mn = float(lo) if lo else float("-inf")
        mx = float(hi) if hi else float("inf")
        return [_vazio(l.get(col)) or mn <= _num(l[col]) <= mx for l in linhas], f"{col} entre {lo or '-∞'} e {hi or '∞'}"
    if tipo == "dominio":
        permitidos = {p.strip() for p in par.split("|") if p.strip()}
        return [_vazio(l.get(col)) or str(l[col]) in permitidos for l in linhas], f"{col} em {sorted(permitidos)}"
    if tipo == "atualidade":
        mais_recente = max((data(l.get(col)) for l in linhas if data(l.get(col))), default=None)
        dias = int(par or 30)
        ok = mais_recente is not None and (hoje - mais_recente).days <= dias
        return [ok] * len(linhas), f"{col}: dado mais recente com até {dias} dias"
    if tipo == "ordem":
        m = re.fullmatch(r"\s*(\w+)\s*<=\s*(\w+)\s*", par)
        if not m:
            raise ValueError("Regra 'ordem' pede parametro no formato 'coluna_a<=coluna_b'.")
        a, b = m.groups()
        res = []
        for l in linhas:
            da, db = data(l.get(a)), data(l.get(b))
            res.append(da is None or db is None or da <= db)
        return res, f"{a} não depois de {b}"
    raise ValueError(f"Tipo de regra desconhecido: {tipo}. Use um de {TIPOS}.")


def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def avaliar(regra: dict, linhas: list[dict], hoje: date) -> dict:
    """Aplica uma regra a uma tabela. `limite_minimo` é o % mínimo de conformidade (padrão 95). Tabela vazia: passou, mas com `total` 0."""
    ok, descricao = _conforme(regra, linhas, hoje)
    total = len(linhas)
    conformes = sum(1 for x in ok if x)
    pct = conformes / total if total else 1.0
    limite = float(regra.get("limite_minimo") if regra.get("limite_minimo") is not None else 95) / 100
    exemplos = [l.get("id") for l, bom in zip(linhas, ok) if not bom][:MAX_EXEMPLOS]
    return {"regra_id": regra.get("id"), "regra": regra.get("nome") or descricao, "tabela": regra.get("tabela"), "coluna": regra.get("coluna"), "tipo": regra.get("tipo"),
            "descricao": descricao, "total": total, "conformes": conformes, "pct": pct, "limite": limite, "passou": pct >= limite, "peso": float(regra.get("peso") or 1),
            "ids_com_problema": exemplos}


def executar(regras: list[dict], tabelas: dict[str, list[dict]], hoje: date) -> dict:
    """Roda todas as regras ativas. Regra com erro de configuração não derruba as outras: vai em `erros`.
    `pontuacao` é a média ponderada dos percentuais (0 a 1). `por_tabela` dá a pontuação de cada tabela."""
    resultados, erros = [], []
    for r in regras:
        if str(r.get("ativa", "sim")).lower() not in ("sim", "1", "true", "s"):
            continue
        if r.get("tabela") not in tabelas:
            erros.append({"regra_id": r.get("id"), "motivo": "tabela desconhecida"})
            continue
        try:
            resultados.append(avaliar(r, tabelas[r["tabela"]], hoje))
        except (ValueError, KeyError) as e:
            erros.append({"regra_id": r.get("id"), "motivo": str(e)})

    def media(rs):
        peso = sum(x["peso"] for x in rs)
        return sum(x["pct"] * x["peso"] for x in rs) / peso if peso else None

    por_tabela = {t: media([x for x in resultados if x["tabela"] == t]) for t in sorted({x["tabela"] for x in resultados})}
    return {"pontuacao": media(resultados), "por_tabela": por_tabela, "resultados": resultados, "reprovadas": [x for x in resultados if not x["passou"]], "erros": erros}
