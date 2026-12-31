"""Dashboards: painéis com indicadores, gráficos e tabelas, a partir de consultas ao banco ou de funções.

    painel = Painel("Vendas", banco=banco, descricao="Cesta Boa (dados simulados)")
    painel.indicador("Receita", "SELECT SUM(valor) FROM vendas", formato="moeda", anterior="SELECT SUM(valor) FROM vendas_anterior")
    painel.barras("Receita por produto", "SELECT produto, SUM(valor) AS receita FROM vendas GROUP BY produto", "produto", "receita", formato="moeda")
    painel.html("painel.html")                      # página única, sem JavaScript
    criar_app([...], paineis={"vendas": painel})    # /paineis/vendas (JSON) e /app/painel/vendas (tela, com login)

Segurança: consultas SQL são escritas por você no código (nunca monte SQL com texto digitado pelo usuário; use parâmetros).
O painel só aceita SELECT ou WITH, uma instrução por vez. Todo texto sai escapado. Um widget que falha mostra um aviso genérico e não derruba o painel.
"""
from __future__ import annotations
import html
import logging
import re
import threading
import time
from pathlib import Path
from typing import Optional

from .graficos import CSS_GRAFICOS, formatador, numero, svg_barras, svg_linha, svg_rosca
from .relatorios import Relatorio, _linhas, variacao

esc = html.escape
log = logging.getLogger("agfsdev.dashboard")
_SQL_LEITURA = re.compile(r"^\s*(select|with)\b", re.I)
_SQL_ESCRITA = re.compile(r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex)\b", re.I)

CSS_PAINEL = """
.painel-topo{margin:0 0 1rem}.painel-topo h1{margin:0}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(12rem,1fr));gap:.75rem;margin:1rem 0}
.kpi{background:#fff;border:1px solid #d0d7de;border-radius:.5rem;padding:.7rem .9rem}
.kpi-rotulo{font-size:.85rem;color:#57606a}.kpi-valor{font-size:1.45rem;font-weight:700;line-height:1.25;white-space:nowrap}
.kpi-var{font-size:.85rem;margin-top:.15rem}.kpi-var.bom{color:#1a7f4b}.kpi-var.ruim{color:#b42318}.kpi-var.neutro{color:#57606a}
.kpi-nota{font-size:.8rem;color:#57606a}
.cartoes{display:grid;grid-template-columns:repeat(auto-fit,minmax(20rem,1fr));gap:1rem}
.cartao{background:#fff;border:1px solid #d0d7de;border-radius:.5rem;padding:.8rem 1rem;min-width:0}
.cartao.larga{grid-column:1/-1}.cartao h2{font-size:1rem;margin:0 0 .5rem}.cartao .rolagem{overflow-x:auto}
.cartao table{width:100%;border-collapse:collapse}.cartao th,.cartao td{border-bottom:1px solid #d0d7de;padding:.3rem .4rem;text-align:left}
.cartao td.num,.cartao th.num{text-align:right;white-space:nowrap}
@media (prefers-color-scheme:dark){:root.auto-escuro .kpi,:root.auto-escuro .cartao{background:#1b2027;border-color:#3b434c}
:root.auto-escuro .kpi-var.bom{color:#5ccf9d}:root.auto-escuro .kpi-var.ruim{color:#ff8a80}}
"""
CSS_PAGINA = ("body{margin:0;font:16px/1.5 system-ui,sans-serif;background:#f5f7fa;color:#1b1f23}main{max-width:70rem;margin:1rem auto;padding:0 1rem}.aviso{color:#57606a;font-size:.9rem}"
              "@media (prefers-color-scheme:dark){:root.auto-escuro body{background:#14181d;color:#e6e8eb}}")


class Painel:
    """Conjunto de indicadores, gráficos e tabelas. `fonte` pode ser:
    - texto SQL (precisa de `banco`) ou `(sql, parametros)`;
    - uma função sem argumentos que devolve linhas (lista de dicionários ou tabela do pandas) ou, nos indicadores, um número;
    - uma lista de dicionários.
    `cache_s`: por quantos segundos reaproveitar o resultado (protege o banco de muitos acessos). 0 desliga."""

    def __init__(self, titulo: str, descricao: str = "", banco=None, cache_s: float = 30.0, limite_linhas: int = 1000):
        self.titulo, self.descricao, self.banco = titulo, descricao, banco
        self.cache_s, self.limite_linhas = cache_s, limite_linhas
        self._widgets: list[dict] = []
        self._cache: Optional[tuple[float, dict]] = None
        self._trava = threading.RLock()

    # ----- montagem -----
    def indicador(self, titulo: str, fonte, formato="numero", anterior=None, nota: str = "", melhor: str = "maior") -> "Painel":
        """Número em destaque. `anterior` (mesmo tipo de fonte) mostra a variação. `melhor`: 'maior' (verde se subir) ou 'menor' (verde se cair, ex.: custos)."""
        if melhor not in ("maior", "menor"):
            raise ValueError("melhor deve ser 'maior' ou 'menor'.")
        formatador(formato)
        return self._add(dict(tipo="indicador", titulo=titulo, fonte=fonte, formato=formato, anterior=anterior, nota=nota, melhor=melhor))

    def barras(self, titulo: str, fonte, rotulo: str, valor: str, formato="numero", limite: int = 12) -> "Painel":
        formatador(formato)
        return self._add(dict(tipo="barras", titulo=titulo, fonte=fonte, rotulo=rotulo, valores=[valor], formato=formato, limite=limite))

    def linha(self, titulo: str, fonte, rotulo: str, valores: str | list[str], formato="numero", limite: int = 60) -> "Painel":
        formatador(formato)
        return self._add(dict(tipo="linha", titulo=titulo, fonte=fonte, rotulo=rotulo, valores=[valores] if isinstance(valores, str) else list(valores), formato=formato, limite=limite))

    def rosca(self, titulo: str, fonte, rotulo: str, valor: str, formato="numero") -> "Painel":
        formatador(formato)
        return self._add(dict(tipo="rosca", titulo=titulo, fonte=fonte, rotulo=rotulo, valores=[valor], formato=formato, limite=50))

    def tabela(self, titulo: str, fonte, colunas: list[str] | None = None, formatos: dict | None = None, limite: int = 20) -> "Painel":
        for f in (formatos or {}).values():
            formatador(f)
        return self._add(dict(tipo="tabela", titulo=titulo, fonte=fonte, colunas=colunas, formatos=dict(formatos or {}), limite=limite))

    def _add(self, w: dict) -> "Painel":
        with self._trava:
            self._widgets.append(w)
            self._cache = None
        return self

    # ----- cálculo -----
    def _obter(self, fonte):
        if isinstance(fonte, str) or (isinstance(fonte, tuple) and len(fonte) == 2 and isinstance(fonte[0], str)):
            sql, params = (fonte, ()) if isinstance(fonte, str) else fonte
            if self.banco is None:
                raise ValueError("Para fonte SQL, informe banco= ao criar o Painel.")
            if not _SQL_LEITURA.match(sql) or ";" in sql.strip().rstrip(";") or _SQL_ESCRITA.search(sql):
                raise ValueError("O painel só aceita uma instrução de leitura (SELECT ou WITH), sem comandos de escrita.")
            return [dict(r) for r in self.banco.consultar(sql, tuple(params))]
        if callable(fonte):
            fonte = fonte()
        return fonte

    def _linhas(self, fonte) -> list[dict]:
        bruto = self._obter(fonte)
        if bruto is None:
            return []
        cols, linhas = _linhas(bruto)
        return [dict(zip(cols, l)) for l in linhas[: self.limite_linhas]]

    def _escalar(self, fonte):
        bruto = self._obter(fonte)
        if isinstance(bruto, (list, tuple)) and bruto and isinstance(bruto[0], dict):
            bruto = next(iter(bruto[0].values()), 0)
        elif hasattr(bruto, "to_dict"):
            bruto = bruto.iloc[0, 0] if len(bruto) else 0
        return numero(bruto)

    def _calcular(self, w: dict) -> dict:
        t = w["tipo"]
        base = {"tipo": t, "titulo": w["titulo"]}
        try:
            if t == "indicador":
                v = self._escalar(w["fonte"])
                ant = self._escalar(w["anterior"]) if w["anterior"] is not None else None
                return {**base, "valor": v, "texto": formatador(w["formato"])(v), "anterior": ant, "variacao": variacao(v, ant) if ant is not None else None,
                        "melhor": w["melhor"], "nota": w["nota"]}
            linhas = self._linhas(w["fonte"])
            if t == "tabela":
                cols = w["colunas"] or (list(linhas[0]) if linhas else [])
                fm = {c: formatador(f) for c, f in w["formatos"].items()}
                return {**base, "colunas": cols, "linhas": [[(fm[c](l.get(c)) if c in fm else ("" if l.get(c) is None else str(l.get(c)))) for c in cols] for l in linhas[: w["limite"]]],
                        "numericas": [c in fm for c in cols], "total_linhas": len(linhas)}
            for c in [w["rotulo"]] + w["valores"]:
                if linhas and c not in linhas[0]:
                    raise KeyError(f"coluna inexistente: {c}")
            linhas = linhas[: w["limite"]]
            return {**base, "formato": w["formato"] if isinstance(w["formato"], str) else "numero", "rotulos": [str(l.get(w["rotulo"], "")) for l in linhas],
                    "series": {v: [None if (l.get(v) is None and w["tipo"] == "linha") else numero(l.get(v)) for l in linhas] for v in w["valores"]}}
        except Exception as erro:   # um widget com problema não derruba o painel; o detalhe vai para o log, não para a tela
            log.warning("Painel %r, widget %r falhou: %s: %s", self.titulo, w["titulo"], type(erro).__name__, erro)
            return {**base, "erro": "Não foi possível calcular este item."}

    def dados(self, forcar: bool = False) -> dict:
        """Resultado calculado (JSON-serializável). Usa o cache enquanto ele valer."""
        with self._trava:
            agora = time.monotonic()
            if not forcar and self.cache_s and self._cache and agora - self._cache[0] < self.cache_s:
                return self._cache[1]
            res = {"titulo": self.titulo, "descricao": self.descricao, "itens": [self._calcular(w) for w in self._widgets]}
            self._cache = (agora, res)
            return res

    # ----- saídas -----
    def corpo_html(self) -> str:
        """Só o miolo (para encaixar numa página que já tem CSS). Veja CSS_GRAFICOS + CSS_PAINEL."""
        d = self.dados()
        kpis, cartoes = [], []
        for it in d["itens"]:
            if it["tipo"] == "indicador":
                if "erro" in it:
                    kpis.append(f'<div class="kpi"><div class="kpi-rotulo">{esc(it["titulo"])}</div><div class="kpi-nota" role="status">{esc(it["erro"])}</div></div>')
                    continue
                var = ""
                if it["variacao"] is not None:
                    v = it["variacao"]
                    sobe = v > 0
                    bom = (sobe and it["melhor"] == "maior") or (not sobe and it["melhor"] == "menor")
                    classe = "neutro" if v == 0 else ("bom" if bom else "ruim")
                    seta = "▬" if v == 0 else ("▲" if sobe else "▼")
                    var = f'<div class="kpi-var {classe}">{seta} {abs(v) * 100:.1f}% vs. período anterior</div>'.replace(".", ",", 1)
                nota = f'<div class="kpi-nota">{esc(it["nota"])}</div>' if it["nota"] else ""
                kpis.append(f'<div class="kpi"><div class="kpi-rotulo">{esc(it["titulo"])}</div><div class="kpi-valor">{esc(it["texto"])}</div>{var}{nota}</div>')
                continue
            if "erro" in it:
                cartoes.append(f'<section class="cartao"><h2>{esc(it["titulo"])}</h2><p class="aviso" role="status">{esc(it["erro"])}</p></section>')
                continue
            if it["tipo"] == "tabela":
                if not it["colunas"]:
                    miolo = '<p class="aviso" role="status">Sem dados.</p>'
                else:
                    cab = "".join(f'<th class="{"num" if n else ""}">{esc(c)}</th>' for c, n in zip(it["colunas"], it["numericas"]))
                    corpo = "".join("<tr>" + "".join(f'<td class="{"num" if n else ""}">{esc(v)}</td>' for v, n in zip(l, it["numericas"])) + "</tr>" for l in it["linhas"])
                    mais = f'<p class="aviso">Mostrando {len(it["linhas"])} de {it["total_linhas"]}.</p>' if it["total_linhas"] > len(it["linhas"]) else ""
                    miolo = f'<div class="rolagem"><table><thead><tr>{cab}</tr></thead><tbody>{corpo}</tbody></table></div>{mais}'
            else:
                nomes = list(it["series"])
                fn = {"barras": lambda: svg_barras(it["rotulos"], it["series"][nomes[0]], it["titulo"], it["formato"]),
                      "rosca": lambda: svg_rosca(it["rotulos"], it["series"][nomes[0]], it["titulo"], it["formato"]),
                      "linha": lambda: svg_linha(it["rotulos"], it["series"], it["titulo"], it["formato"])}[it["tipo"]]
                miolo = fn()
            largura = " larga" if it["tipo"] == "tabela" else ""
            cartoes.append(f'<section class="cartao{largura}"><h2>{esc(it["titulo"])}</h2>{miolo}</section>')
        topo = f'<div class="painel-topo"><h1>{esc(d["titulo"])}</h1>' + (f'<p class="aviso">{esc(d["descricao"])}</p>' if d["descricao"] else "") + "</div>"
        return topo + (f'<div class="kpis">{"".join(kpis)}</div>' if kpis else "") + (f'<div class="cartoes">{"".join(cartoes)}</div>' if cartoes else "")

    def html(self, caminho: str | None = None) -> str:
        """Página completa e autônoma (sem JavaScript, sem arquivos externos)."""
        doc = ("<!doctype html><html lang='pt-BR' class='auto-escuro'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
               f"<title>{esc(self.titulo)}</title><style>{CSS_GRAFICOS}{CSS_PAGINA}{CSS_PAINEL}</style></head><body><main>{self.corpo_html()}"
               f'<p class="aviso">Atualizado em {time.strftime("%d/%m/%Y %H:%M")}</p></main></body></html>')
        if caminho:
            Path(caminho).write_text(doc, encoding="utf-8")
        return doc

    def para_relatorio(self) -> Relatorio:
        """Converte o painel em Relatorio, para sair em PDF ou Excel."""
        d = self.dados()
        r = Relatorio(d["titulo"], d["descricao"])
        kp = [(it["titulo"], it["texto"] + (f"  ({'+' if it['variacao'] > 0 else ''}{it['variacao'] * 100:.1f}%)".replace(".", ",") if it.get("variacao") is not None else ""))
              for it in d["itens"] if it["tipo"] == "indicador" and "erro" not in it]
        if kp:
            r.indicadores(kp)
        for it in d["itens"]:
            if "erro" in it:
                r.texto(f"{it['titulo']}: {it['erro']}")
            elif it["tipo"] == "tabela":
                r.tabela([dict(zip(it["colunas"], l)) for l in it["linhas"]], it["titulo"])
            elif it["tipo"] != "indicador":
                nomes = list(it["series"])
                r.grafico({"barras": "barras", "rosca": "pizza", "linha": "linha"}[it["tipo"]], it["rotulos"],
                          it["series"] if it["tipo"] == "linha" else it["series"][nomes[0]], it["titulo"], it["formato"])
        return r

    def para_pdf(self, caminho: str) -> str:
        return self.para_relatorio().para_pdf(caminho)

    def para_excel(self, caminho: str) -> str:
        return self.para_relatorio().para_excel(caminho)
