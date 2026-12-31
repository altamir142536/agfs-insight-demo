"""Gráficos simples e seguros: SVG para páginas web (sem JavaScript) e PNG para PDF.

O SVG usa só atributos e classes CSS (veja CSS_GRAFICOS), então funciona mesmo em páginas com política de segurança rígida (CSP).
Todo texto é escapado. Cada gráfico traz <title> e <desc> para leitores de tela.
"""
from __future__ import annotations
import html
import math
from decimal import Decimal
from typing import Callable, Optional, Sequence

from .formatacao import formatar_moeda, formatar_numero, formatar_percentual

esc = html.escape
CORES_PNG = ["#2A6FBB", "#E08A1E", "#2F9E6F", "#C2477F", "#7A5CC7", "#8A8F98"]
MAX_PONTOS = 200

CSS_GRAFICOS = """
:root{--c1:#2a6fbb;--c2:#e08a1e;--c3:#2f9e6f;--c4:#c2477f;--c5:#7a5cc7;--c6:#8a8f98;--g-texto:#1b1f23;--g-suave:#57606a;--g-grade:#d0d7de}
@media (prefers-color-scheme:dark){:root.auto-escuro{--c1:#6aa8f0;--c2:#f0a94a;--c3:#5ccf9d;--c4:#e07aa8;--c5:#a58cf0;--c6:#a8adb5;--g-texto:#e6e8eb;--g-suave:#a8adb5;--g-grade:#3b434c}}
svg.grafico{width:100%;height:auto;max-width:100%;display:block}
svg.grafico text{fill:var(--g-texto);font:13px system-ui,sans-serif}
svg.grafico .suave{fill:var(--g-suave)}
svg.grafico .grade{stroke:var(--g-grade);stroke-width:1;fill:none}
svg.grafico .eixo{stroke:var(--g-suave);stroke-width:1}
.f1{fill:var(--c1)}.f2{fill:var(--c2)}.f3{fill:var(--c3)}.f4{fill:var(--c4)}.f5{fill:var(--c5)}.f6{fill:var(--c6)}
.s1{stroke:var(--c1)}.s2{stroke:var(--c2)}.s3{stroke:var(--c3)}.s4{stroke:var(--c4)}.s5{stroke:var(--c5)}.s6{stroke:var(--c6)}
svg.grafico polyline{fill:none;stroke-width:2.5;stroke-linejoin:round;stroke-linecap:round}
svg.grafico circle.anel{fill:none;stroke-width:26}
ul.legenda{list-style:none;margin:.5rem 0 0;padding:0;display:flex;flex-wrap:wrap;gap:.25rem 1rem;font-size:.9rem}
ul.legenda i{display:inline-block;width:.8rem;height:.8rem;border-radius:2px;margin-right:.35rem;vertical-align:-1px}
ul.legenda i.f1{background:var(--c1)}ul.legenda i.f2{background:var(--c2)}ul.legenda i.f3{background:var(--c3)}
ul.legenda i.f4{background:var(--c4)}ul.legenda i.f5{background:var(--c5)}ul.legenda i.f6{background:var(--c6)}
"""


def numero(v) -> float:
    """Converte para float com segurança. Texto inválido, None, NaN e infinito viram 0."""
    try:
        if isinstance(v, str):
            v = v.strip().replace(".", "").replace(",", ".") if "," in v else v.strip()
        f = float(v) if not isinstance(v, Decimal) else float(v)
    except (TypeError, ValueError):
        return 0.0
    return f if math.isfinite(f) else 0.0


def formatador(formato) -> Callable:
    """'numero', 'inteiro', 'moeda', 'percentual' (valor em fração, 0,12 = 12%) ou uma função."""
    if callable(formato):
        return formato
    tabela = {
        "moeda": lambda v: formatar_moeda(numero(v)),
        "inteiro": lambda v: formatar_numero(round(numero(v)), 0),
        "percentual": lambda v: formatar_percentual(numero(v), 1),
        "numero": lambda v: formatar_numero(numero(v), 0 if float(numero(v)).is_integer() else 2),
        "texto": lambda v: "" if v is None else str(v),
    }
    if formato not in tabela:
        raise ValueError(f"Formato desconhecido: {formato!r}. Use {sorted(tabela)} ou uma função.")
    return tabela[formato]


def _curto(texto, n: int = 22) -> str:
    t = "" if texto is None else str(texto)
    return t if len(t) <= n else t[: n - 1] + "…"


def _alvo(valor: float, minimo: float, maximo: float) -> float:
    return 0.0 if maximo == minimo else (valor - minimo) / (maximo - minimo)


def _escala(valores: Sequence[float]) -> tuple[float, float]:
    mn, mx = min(0.0, *valores), max(0.0, *valores)
    return (mn, mx) if mx != mn else (0.0, 1.0)


def _escala_linha(valores: Sequence[float]) -> tuple[float, float]:
    """Escala do eixo vertical de linhas. Se todos os valores são positivos e variam pouco (menos de 35% do maior),
    o eixo NÃO parte do zero: assim a variação aparece. Nos demais casos, parte do zero."""
    mn, mx = min(valores), max(valores)
    if mn > 0 and (mx - mn) / mx < 0.35:
        folga = (mx - mn) * 0.15 or mx * 0.05
        return mn - folga, mx + folga
    return _escala(valores)


def svg_barras(rotulos: Sequence, valores: Sequence, titulo: str = "", formato="numero") -> str:
    """Barras horizontais. Aceita valores negativos (barra para a esquerda do zero)."""
    fmt = formatador(formato)
    rot, val = [_curto(r) for r in list(rotulos)[:MAX_PONTOS]], [numero(v) for v in list(valores)[:MAX_PONTOS]]
    if not val:
        return _vazio(titulo)
    mn, mx = _escala(val)
    textos = [fmt(v) for v in val]
    larg_rot = int(7.4 * max(len(r) for r in rot)) + 16                                            # espaço para os nomes
    larg_neg = max((int(7.4 * len(t)) + 12 for t, v in zip(textos, val) if v < 0), default=0)      # valor escrito à esquerda de barras negativas
    dir_ = max((int(7.4 * len(t)) + 12 for t, v in zip(textos, val) if v >= 0), default=40)
    esq, linha = larg_rot + larg_neg, 30
    larg = max(130, 440 - esq - dir_)                                                              # largura total ~440: o texto não encolhe demais em cartões estreitos
    alt = linha * len(val) + 8
    x0 = esq + _alvo(0, mn, mx) * larg
    corpo = []
    for i, (r, v) in enumerate(zip(rot, val)):
        y = 4 + i * linha
        xv = esq + _alvo(v, mn, mx) * larg
        x, w = min(x0, xv), max(abs(xv - x0), 1)
        ancora = "start" if v >= 0 else "end"
        tx = xv + 6 if v >= 0 else xv - 6
        corpo.append(f'<text x="{larg_rot - 8}" y="{y + 17}" text-anchor="end">{esc(r)}</text>'
                     f'<rect class="f1" x="{x:.1f}" y="{y + 3}" width="{w:.1f}" height="{linha - 8}" rx="2"><title>{esc(r)}: {esc(fmt(v))}</title></rect>'
                     f'<text class="suave" x="{tx:.1f}" y="{y + 17}" text-anchor="{ancora}">{esc(fmt(v))}</text>')
    desc = "; ".join(f"{r}: {fmt(v)}" for r, v in zip(rot, val))
    return _svg(f"0 0 {esq + larg + dir_} {alt}", titulo, desc, f'<line class="eixo" x1="{x0:.1f}" y1="0" x2="{x0:.1f}" y2="{alt}"/>' + "".join(corpo))


def svg_linha(rotulos: Sequence, series: dict[str, Sequence], titulo: str = "", formato="numero") -> str:
    """Linhas (até 6 séries) com grade e rótulos do eixo. `series` = {"nome": [valores]}."""
    fmt = formatador(formato)
    rot = [_curto(r, 10) for r in list(rotulos)[:MAX_PONTOS]]
    # None = "sem valor neste ponto": a linha é interrompida (útil para histórico + previsão)
    S = {str(k): [None if v is None else numero(v) for v in list(vs)[: len(rot)]] for k, vs in list(series.items())[:6]}
    todos = [v for vs in S.values() for v in vs if v is not None]
    if not rot or not todos:
        return _vazio(titulo)
    mn, mx = _escala_linha(todos)
    rotulos_y = [fmt(mn + (mx - mn) * k / 4) for k in range(5)]
    L, T, R, B = max(40, 8 * max(len(t) for t in rotulos_y) + 12), 12, 16, 34
    W, H = 480, 250
    pw, ph = W - L - R, H - T - B
    n = len(rot)
    px = lambda i: L + (pw / 2 if n == 1 else pw * i / (n - 1))   # noqa: E731
    py = lambda v: T + ph * (1 - _alvo(v, mn, mx))                  # noqa: E731
    g = []
    for k in range(5):
        v = mn + (mx - mn) * k / 4
        y = py(v)
        g.append(f'<line class="grade" x1="{L}" y1="{y:.1f}" x2="{W - R}" y2="{y:.1f}"/><text class="suave" x="{L - 6}" y="{y + 4:.1f}" text-anchor="end">{esc(fmt(v))}</text>')
    cabem = max(2, int(pw // (7 * max(len(r) for r in rot) + 18)))        # quantos rótulos cabem sem encostar um no outro
    passo = max(1, math.ceil(n / min(8, cabem)))
    for i in range(0, n, passo):
        g.append(f'<text class="suave" x="{px(i):.1f}" y="{H - 12}" text-anchor="middle">{esc(rot[i])}</text>')
    for j, (nome, vs) in enumerate(S.items(), 1):
        trecho: list[str] = []
        for i, v in enumerate(list(vs) + [None]):
            if v is None:
                if len(trecho) > 1:
                    g.append(f'<polyline class="s{j}" points="{" ".join(trecho)}"/>')
                trecho = []
            else:
                trecho.append(f"{px(i):.1f},{py(v):.1f}")
        g += [f'<circle class="f{j}" cx="{px(i):.1f}" cy="{py(v):.1f}" r="3.5"><title>{esc(nome)} · {esc(rot[i])}: {esc(fmt(v))}</title></circle>' for i, v in enumerate(vs) if v is not None]
    desc = "; ".join(f"{nome}: " + ", ".join(f"{r} {fmt(v)}" for r, v in zip(rot, vs) if v is not None) for nome, vs in S.items())
    svg = _svg(f"0 0 {W} {H}", titulo, desc, "".join(g))
    if len(S) > 1:
        svg += legenda(list(S))
    return svg


def svg_rosca(rotulos: Sequence, valores: Sequence, titulo: str = "", formato="numero") -> str:
    """Rosca com legenda (valor e percentual). Valores negativos viram 0. Mais de 6 fatias: as menores viram 'Outros'."""
    fmt = formatador(formato)
    pares = [(str(r), max(numero(v), 0.0)) for r, v in zip(rotulos, valores)]
    pares = [p for p in pares if p[1] > 0]
    if not pares:
        return _vazio(titulo)
    pares.sort(key=lambda p: -p[1])
    if len(pares) > 6:
        pares = pares[:5] + [("Outros", sum(v for _, v in pares[5:]))]
    total = sum(v for _, v in pares)
    r = 70
    circ = 2 * math.pi * r
    acum, g = 0.0, []
    for j, (nome, v) in enumerate(pares, 1):
        parte = circ * v / total
        g.append(f'<circle class="anel s{j}" cx="110" cy="110" r="{r}" stroke-dasharray="{parte:.2f} {circ - parte:.2f}" stroke-dashoffset="{-acum:.2f}" '
                 f'transform="rotate(-90 110 110)"><title>{esc(_curto(nome, 30))}: {esc(fmt(v))} ({v / total:.1%})</title></circle>')
        acum += parte
    g.append(f'<text x="110" y="106" text-anchor="middle">Total</text><text x="110" y="124" text-anchor="middle">{esc(fmt(total))}</text>')
    desc = "; ".join(f"{n}: {fmt(v)} ({v / total:.1%})" for n, v in pares)
    leg = legenda([f"{_curto(n, 24)}: {fmt(v)} ({v / total * 100:.1f}%)".replace(".", ",") for n, v in pares])
    return _svg("0 0 220 220", titulo, desc, "".join(g), largura_max="260px") + leg


def legenda(itens: Sequence[str]) -> str:
    return '<ul class="legenda">' + "".join(f'<li><i class="f{j}"></i>{esc(str(t))}</li>' for j, t in enumerate(itens, 1)) + "</ul>"


def _svg(viewbox: str, titulo: str, desc: str, corpo: str, largura_max: Optional[str] = None) -> str:
    # largura_max vai como atributo width (sem style=, que a CSP bloquearia)
    larg = f' width="{largura_max.replace("px", "")}"' if largura_max else ""
    return (f'<svg class="grafico" role="img" viewBox="{viewbox}"{larg} xmlns="http://www.w3.org/2000/svg" aria-labelledby="t d">'
            f'<title id="t">{esc(titulo or "Gráfico")}</title><desc id="d">{esc(desc)}</desc>{corpo}</svg>')


def _vazio(titulo: str) -> str:
    return f'<p class="aviso" role="status">Sem dados para {esc(titulo or "o gráfico")}.</p>'


# ----- PNG (para PDF) -----
def grafico_png(tipo: str, rotulos: Sequence, valores, caminho: str, titulo: str = "", formato="numero") -> str:
    """Gráfico em PNG. tipo: 'barras', 'linha' (valores = {"série": [..]}) ou 'pizza'."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    fmt = formatador(formato)
    rot = [str(r) for r in rotulos]
    fig, ax = plt.subplots(figsize=(7, 3.4), dpi=150)
    if tipo == "barras":
        vs = [numero(v) for v in valores]
        ax.bar(rot, vs, color=CORES_PNG[0])
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: fmt(v)))
        plt.xticks(rotation=30, ha="right")
    elif tipo == "linha":
        series = valores if isinstance(valores, dict) else {"": valores}
        for j, (nome, vs) in enumerate(series.items()):
            ax.plot(rot, [float("nan") if v is None else numero(v) for v in vs], marker="o", color=CORES_PNG[j % 6], label=str(nome) or None)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: fmt(v)))
        if len(series) > 1:
            ax.legend(frameon=False)
        plt.xticks(rotation=30, ha="right")
    elif tipo == "pizza":
        vs = [max(numero(v), 0) for v in valores]
        if sum(vs) > 0:
            ax.pie(vs, labels=rot, colors=CORES_PNG, autopct="%1.1f%%", wedgeprops={"width": 0.45})
    else:
        plt.close(fig)
        raise ValueError("tipo deve ser 'barras', 'linha' ou 'pizza'.")
    ax.set_title(titulo)
    if tipo != "pizza":
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(caminho)
    plt.close(fig)
    return caminho
