"""Previsão de séries mensais, com modelos simples e comparação por backtest (teste em dados passados).

Regra de ouro deste módulo: um modelo só é "melhor" se ganhar do modelo ingênuo (repetir o último valor, ou o mesmo mês do ano passado)
em dados que ele NÃO viu na hora de ajustar. Os números de erro vêm de `backtest`, nunca digitados.
Sem bibliotecas externas.
"""
from __future__ import annotations
import math
from typing import Callable

MODELOS_NOMES = ("ingenuo", "sazonal_ingenuo", "media_movel", "tendencia_linear", "holt", "tendencia_sazonal")


def _media(v):
    return sum(v) / len(v)


def ingenuo(y: list[float], h: int) -> list[float]:
    """Repete o último valor."""
    return [y[-1]] * h


def sazonal_ingenuo(y: list[float], h: int, m: int = 12) -> list[float]:
    """Repete o valor do mesmo mês do ano anterior. Precisa de pelo menos m pontos."""
    if len(y) < m:
        raise ValueError(f"sazonal_ingenuo precisa de pelo menos {m} pontos.")
    return [y[len(y) - m + (i % m)] for i in range(h)]


def media_movel(y: list[float], h: int, k: int = 3) -> list[float]:
    return [_media(y[-k:])] * h


def _reta(y: list[float]) -> tuple[float, float]:
    n = len(y)
    xm, ym = (n - 1) / 2, _media(y)
    den = sum((i - xm) ** 2 for i in range(n))
    b = sum((i - xm) * (v - ym) for i, v in enumerate(y)) / den if den else 0.0
    return ym - b * xm, b


def tendencia_linear(y: list[float], h: int) -> list[float]:
    """Reta de mínimos quadrados prolongada."""
    a, b = _reta(y)
    n = len(y)
    return [a + b * (n + i) for i in range(h)]


def holt(y: list[float], h: int) -> list[float]:
    """Suavização exponencial dupla (nível + tendência). Os parâmetros alfa e beta são escolhidos na grade que menos erra no próprio histórico (1 passo à frente)."""
    if len(y) < 4:
        return ingenuo(y, h)
    melhor = (math.inf, 0.5, 0.1, y[0], 0.0)
    for alfa in (0.1, 0.3, 0.5, 0.7, 0.9):
        for beta in (0.05, 0.1, 0.3, 0.5):
            nivel, tend, sse = y[0], y[1] - y[0], 0.0
            for v in y[1:]:
                prev = nivel + tend
                sse += (v - prev) ** 2
                novo = alfa * v + (1 - alfa) * prev
                tend = beta * (novo - nivel) + (1 - beta) * tend
                nivel = novo
            if sse < melhor[0]:
                melhor = (sse, alfa, beta, nivel, tend)
    _, _, _, nivel, tend = melhor
    return [nivel + tend * (i + 1) for i in range(h)]


def tendencia_sazonal(y: list[float], h: int, m: int = 12) -> list[float]:
    """Reta + índice sazonal aditivo por mês, ajustados juntos (por iteração: reta sem a sazonalidade, sazonalidade sem a reta, repetir).
    Precisa de pelo menos 2 anos (2*m pontos); com menos, usa só a reta."""
    n = len(y)
    if n < 2 * m:
        return tendencia_linear(y, h)
    indice = [0.0] * m
    for _ in range(30):
        a, b = _reta([v - indice[i % m] for i, v in enumerate(y)])
        resid = [v - (a + b * i) for i, v in enumerate(y)]
        novo = [_media([resid[j] for j in range(k, n, m)]) for k in range(m)]
        centro = _media(novo)
        indice = [x - centro for x in novo]
    return [a + b * (n + i) + indice[(n + i) % m] for i in range(h)]


MODELOS: dict[str, Callable[[list[float], int], list[float]]] = {
    "ingenuo": ingenuo, "sazonal_ingenuo": sazonal_ingenuo, "media_movel": media_movel,
    "tendencia_linear": tendencia_linear, "holt": holt, "tendencia_sazonal": tendencia_sazonal}


def erros(reais: list[float], previstos: list[float]) -> dict:
    """MAE (erro médio absoluto), RMSE (penaliza erros grandes) e MAPE (erro percentual; ignora pontos reais iguais a zero)."""
    n = len(reais)
    if n == 0 or n != len(previstos):
        raise ValueError("Listas vazias ou de tamanhos diferentes.")
    mae = sum(abs(r - p) for r, p in zip(reais, previstos)) / n
    rmse = math.sqrt(sum((r - p) ** 2 for r, p in zip(reais, previstos)) / n)
    pares = [(r, p) for r, p in zip(reais, previstos) if r != 0]
    mape = sum(abs(r - p) / abs(r) for r, p in pares) / len(pares) if pares else None
    return {"mae": mae, "rmse": rmse, "mape": mape, "n": n}


def backtest(y: list[float], modelo: str, janelas: int = 6, h: int = 1, minimo_treino: int = 12) -> dict:
    """Teste em origem móvel: para cada uma das últimas `janelas` posições, ajusta só com o passado e prevê `h` passos.
    Devolve MAE, RMSE e MAPE sobre as previsões feitas. Levanta ValueError se não houver pontos suficientes."""
    if modelo not in MODELOS:
        raise ValueError(f"Modelo desconhecido: {modelo}. Use um de {MODELOS_NOMES}.")
    fn = MODELOS[modelo]
    reais, prev = [], []
    inicio = len(y) - janelas - h + 1
    if inicio < minimo_treino:
        raise ValueError(f"Série curta: são necessários pelo menos {minimo_treino + janelas + h - 1} pontos para {janelas} janelas (há {len(y)}).")
    for corte in range(inicio, len(y) - h + 1):
        reais.append(y[corte + h - 1])
        prev.append(fn(y[:corte], h)[-1])
    return erros(reais, prev)


def comparar(y: list[float], modelos: list[str] | None = None, janelas: int = 6, h: int = 1) -> list[dict]:
    """Backtest de vários modelos, do menor para o maior erro (MAPE). Cada linha traz `ganho_sobre_baseline`: quanto o MAPE caiu em relação ao baseline.
    Baseline = 'sazonal_ingenuo' quando há 2+ anos de dados, senão 'ingenuo'. Modelos que não rodam por falta de dados ficam de fora."""
    nomes = modelos or list(MODELOS_NOMES)
    baseline = "sazonal_ingenuo" if len(y) >= 24 else "ingenuo"
    if baseline not in nomes:
        nomes = [baseline] + nomes
    res = []
    for nome in nomes:
        try:
            r = backtest(y, nome, janelas, h)
        except ValueError:
            continue
        res.append({"modelo": nome, **r})
    base = next((r for r in res if r["modelo"] == baseline), None)
    for r in res:
        r["baseline"] = baseline
        r["baseline_mape"] = base["mape"] if base else None
        r["ganho_sobre_baseline"] = (1 - r["mape"] / base["mape"]) if base and base["mape"] and r["mape"] is not None else None
    return sorted(res, key=lambda r: (r["mape"] is None, r["mape"]))


def prever(y: list[float], h: int, modelo: str, nivel_de_confianca_aprox: bool = True) -> list[dict]:
    """Previsão h passos à frente. Com `nivel_de_confianca_aprox`, acrescenta uma faixa APROXIMADA (± 1,28 x RMSE do backtest, cerca de 80% se os erros forem normais).
    A faixa é uma ordem de grandeza, não uma garantia estatística."""
    if modelo not in MODELOS:
        raise ValueError(f"Modelo desconhecido: {modelo}.")
    pontos = MODELOS[modelo](y, h)
    faixa = None
    if nivel_de_confianca_aprox:
        try:
            faixa = 1.2816 * backtest(y, modelo)["rmse"]
        except ValueError:
            faixa = None
    return [{"passo": i + 1, "previsto": p, "minimo": None if faixa is None else p - faixa * math.sqrt(i + 1), "maximo": None if faixa is None else p + faixa * math.sqrt(i + 1)}
            for i, p in enumerate(pontos)]
