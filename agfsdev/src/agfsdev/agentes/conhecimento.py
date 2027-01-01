"""Memória: conversa guardada em SQLite e base de conhecimento (busca por palavras, estilo BM25) para responder com base nos SEUS documentos."""
from __future__ import annotations
import json
import math
import re
import sqlite3
from collections import Counter
from pathlib import Path

from ..formatacao import remover_acentos

_PARADAS = set("a o as os um uma de do da dos das em no na nos nas e ou que por para com se ao à é são foi ser the of and to in".split())


def _tokens(t: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", remover_acentos(t).lower()) if w not in _PARADAS and len(w) > 1]


class BaseConhecimento:
    """Pedaços de texto dos seus documentos, buscáveis. 100% local, sem modelo de embeddings (busca lexical BM25).

        bc = BaseConhecimento(); bc.adicionar_arquivo('manual.pdf'); bc.buscar('prazo de garantia', k=3)"""

    def __init__(self, tamanho: int = 800, sobreposicao: int = 150):
        self.tam, self.sob, self.pedacos = tamanho, sobreposicao, []   # cada pedaço: {'fonte', 'texto'}
        self._tf, self._df = [], Counter()

    def adicionar_texto(self, fonte: str, texto: str) -> int:
        """Quebra o texto em pedaços com sobreposição e indexa. Devolve quantos pedaços entraram."""
        texto, i, n = re.sub(r"[ \t]+", " ", texto).strip(), 0, 0
        while i < len(texto):
            p = texto[i:i + self.tam]
            self.pedacos.append({"fonte": fonte, "texto": p})
            tf = Counter(_tokens(p))
            self._tf.append(tf)
            self._df.update(tf.keys())
            i, n = i + self.tam - self.sob, n + 1
        return n

    def adicionar_arquivo(self, caminho: str) -> int:
        """Indexa um .txt, .md ou .pdf (PDF escaneado precisa de OCR antes)."""
        p = Path(caminho)
        if p.suffix.lower() == ".pdf":
            from .. import pdf
            texto = pdf.pdf_para_texto(str(p))
        else:
            texto = p.read_text(encoding="utf-8", errors="replace")
        return self.adicionar_texto(p.name, texto)

    def buscar(self, pergunta: str, k: int = 4) -> list[dict]:
        """Devolve os k pedaços mais relevantes, com a pontuação."""
        q, N = _tokens(pergunta), max(len(self.pedacos), 1)
        media = sum(sum(t.values()) for t in self._tf) / N or 1
        pont = []
        for i, tf in enumerate(self._tf):
            dl, s = sum(tf.values()), 0.0
            for w in q:
                if w in tf:
                    idf = math.log(1 + (N - self._df[w] + 0.5) / (self._df[w] + 0.5))
                    s += idf * tf[w] * 2.2 / (tf[w] + 1.2 * (0.25 + 0.75 * dl / media))
            if s > 0:
                pont.append((s, i))
        return [{**self.pedacos[i], "pontuacao": round(s, 3)} for s, i in sorted(pont, reverse=True)[:k]]

    def como_ferramenta(self):
        """Ferramenta 'buscar_conhecimento' para o agente consultar esta base."""
        from .ferramentas import ferramenta

        @ferramenta(nome="buscar_conhecimento", descricao="Busca trechos nos documentos da empresa. Cite a fonte; se nada for achado, diga que não sabe.")
        def buscar_conhecimento(pergunta: str) -> str:
            r = self.buscar(pergunta)
            return "\n---\n".join(f"[{x['fonte']}] {x['texto']}" for x in r) or "Nenhum trecho encontrado."
        return buscar_conhecimento

    def salvar(self, caminho: str) -> None:
        """Grava os pedaços em JSON."""
        Path(caminho).write_text(json.dumps(self.pedacos, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def carregar(cls, caminho: str) -> BaseConhecimento:
        """Recria a base a partir do JSON salvo."""
        bc = cls()
        for p in json.loads(Path(caminho).read_text(encoding="utf-8")):
            bc.adicionar_texto(p["fonte"], p["texto"])
        return bc


class MemoriaConversa:
    """Histórico de conversas por sessão, em SQLite. Guarda só texto de usuário e do assistente (não dados brutos de ferramentas)."""

    def __init__(self, caminho: str = "conversas.db"):
        self.con = sqlite3.connect(caminho)
        self.con.execute("CREATE TABLE IF NOT EXISTS conversa (id INTEGER PRIMARY KEY AUTOINCREMENT, sessao TEXT, papel TEXT, texto TEXT)")
        self.con.commit()

    def guardar(self, sessao: str, papel: str, texto: str) -> None:
        """Acrescenta uma fala à sessão."""
        self.con.execute("INSERT INTO conversa (sessao, papel, texto) VALUES (?,?,?)", (sessao, papel, texto))
        self.con.commit()

    def carregar(self, sessao: str, limite: int = 20) -> list[tuple[str, str]]:
        """Devolve as últimas falas da sessão como pares (papel, texto), da mais antiga para a mais nova."""
        r = self.con.execute("SELECT papel, texto FROM conversa WHERE sessao=? ORDER BY id DESC LIMIT ?", (sessao, limite)).fetchall()
        return r[::-1]

    def esquecer(self, sessao: str) -> None:
        """Apaga a sessão (direito de eliminação da LGPD)."""
        self.con.execute("DELETE FROM conversa WHERE sessao=?", (sessao,))
        self.con.commit()
