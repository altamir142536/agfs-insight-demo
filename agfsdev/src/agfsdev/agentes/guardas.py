"""Proteção de dados (LGPD) e contra instruções maliciosas escondidas em textos."""
from __future__ import annotations
import re

_PADROES = [
    ("CPF", re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")),
    ("CNPJ", re.compile(r"\b[0-9A-Z]{2}\.?[0-9A-Z]{3}\.?[0-9A-Z]{3}/?[0-9A-Z]{4}-?\d{2}\b")),
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("CARTAO", re.compile(r"\b(?:\d[ -]?){13,19}\b")),
    ("TELEFONE", re.compile(r"(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}-?\d{4}\b")),
]
_SUSPEITO = re.compile(r"(ignore (all |as )?(previous|anteriores)|ignore as instru|desconsidere as instru|revele (o )?(seu )?(prompt|sistema)|"
                       r"you are now|agora você é|system prompt|envie .* para .*@)", re.I)


class Anonimizador:
    """Troca dados pessoais por marcas (<CPF_1>, <EMAIL_1>...) antes de ir ao modelo e desfaz na volta. O modelo nunca vê o dado real.

    Cobertura por padrões (CPF, CNPJ, e-mail, cartão, telefone); NOMES e endereços não são detectados. Não é garantia de anonimização legal."""

    def __init__(self):
        self.mapa: dict[str, str] = {}
        self.inverso: dict[str, str] = {}

    def anonimizar(self, texto: str) -> str:
        """Substitui os dados pessoais encontrados por marcas estáveis (o mesmo dado recebe sempre a mesma marca)."""
        for tipo, rx in _PADROES:
            def troca(m, tipo=tipo):
                v = m.group(0)
                if v not in self.inverso:
                    marca = f"<{tipo}_{sum(1 for k in self.mapa if k.startswith(f'<{tipo}_')) + 1}>"
                    self.mapa[marca], self.inverso[v] = v, marca
                return self.inverso[v]
            texto = rx.sub(troca, texto)
        return texto

    def restaurar(self, texto: str) -> str:
        """Devolve os dados reais no lugar das marcas."""
        for marca, v in self.mapa.items():
            texto = texto.replace(marca, v)
        return texto

    def restaurar_objeto(self, obj):
        """Restaura marcas dentro de textos aninhados em dicionários e listas (argumentos de ferramentas)."""
        if isinstance(obj, str):
            return self.restaurar(obj)
        if isinstance(obj, list):
            return [self.restaurar_objeto(x) for x in obj]
        if isinstance(obj, dict):
            return {k: self.restaurar_objeto(v) for k, v in obj.items()}
        return obj


def parece_injecao(texto: str) -> bool:
    """Detecta frases típicas de 'injeção de prompt' em textos que vieram de fora (PDF, e-mail, site). Ajuda, mas não elimina o risco."""
    return bool(_SUSPEITO.search(texto or ""))


def embrulhar_dado_externo(nome: str, texto: str, limite: int = 8000) -> str:
    """Marca o resultado de uma ferramenta como DADO (não instrução) e limita o tamanho."""
    cortado = texto[:limite] + ("\n[... cortado ...]" if len(texto) > limite else "")
    return f"<resultado_ferramenta nome=\"{nome}\">\n{cortado}\n</resultado_ferramenta>"
