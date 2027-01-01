"""Planejamento: atingimento de metas, semáforo e planos de ação."""
from __future__ import annotations
from datetime import date

from .financeiro import data


def atingimento(realizado, meta, sentido: str = "maior") -> float | None:
    """Quanto da meta foi atingido, como fração (1,0 = 100%).
    sentido 'maior' (receita, NPS): realizado / meta.  sentido 'menor' (inadimplência, custo): meta / realizado; zero realizado conta como 1,0 (melhor possível)
    quando a meta também é zero ou positiva. Sem realizado ou meta zero/ausente, devolve None."""
    if realizado is None or meta is None or float(meta) == 0:
        return None
    r, m = float(realizado), float(meta)
    if sentido == "menor":
        return 1.0 if r <= 0 else m / r
    return r / m


def semaforo(ating: float | None, verde: float = 1.0, amarelo: float = 0.9) -> str:
    """'verde' (>= verde), 'amarelo' (>= amarelo), 'vermelho' ou 'cinza' (sem dados)."""
    if ating is None:
        return "cinza"
    return "verde" if ating >= verde else "amarelo" if ating >= amarelo else "vermelho"


SIMBOLO = {"verde": "● Verde", "amarelo": "▲ Amarelo", "vermelho": "■ Vermelho", "cinza": "– Sem dados"}   # forma + cor: não depende só da cor


def situacao_das_metas(metas: list[dict], indicadores: dict[str, dict], valor_fn, apenas_aprovadas: bool = True) -> list[dict]:
    """Cruza metas com o valor realizado. `valor_fn(codigo, periodo)` devolve o realizado. Metas em rascunho ficam de fora por padrão."""
    saida = []
    for m in metas:
        if apenas_aprovadas and m.get("status") != "aprovada":
            continue
        ind = indicadores.get(m.get("indicador"), {})
        real = valor_fn(m.get("indicador"), m.get("periodo"))
        ating = atingimento(real, m.get("valor"), ind.get("sentido", "maior"))
        s = semaforo(ating)
        saida.append({"indicador": m.get("indicador"), "nome": ind.get("nome", m.get("indicador")), "periodo": m.get("periodo"), "unidade": ind.get("unidade", ""),
                      "meta": m.get("valor"), "realizado": real, "atingimento": ating, "semaforo": s, "situacao": SIMBOLO[s], "responsavel": m.get("responsavel")})
    return saida


def planos_atrasados(planos: list[dict], hoje: date) -> list[dict]:
    """Ações com prazo vencido e status diferente de 'concluida' ou 'cancelada'. Devolve também os dias de atraso."""
    saida = []
    for p in planos:
        prazo = data(p.get("prazo"))
        if prazo and prazo < hoje and p.get("status") not in ("concluida", "cancelada"):
            saida.append({**p, "dias_de_atraso": (hoje - prazo).days})
    return sorted(saida, key=lambda p: -p["dias_de_atraso"])
