"""Ferramentas que o agente pode usar: funções Python comuns, descritas ao modelo por um esquema gerado do próprio código."""
from __future__ import annotations
import inspect
import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Callable

_TIPOS = {int: "integer", float: "number", str: "string", bool: "boolean", list: "array", dict: "object"}


@dataclass
class Ferramenta:
    """Uma função exposta ao agente. `exige_aprovacao`: uma pessoa precisa autorizar cada uso. `permissao`: nome da permissão (módulo Perfis)."""
    nome: str
    descricao: str
    funcao: Callable
    parametros: dict
    exige_aprovacao: bool = False
    permissao: str = ""

    def esquema(self) -> dict:
        """Esquema entregue ao modelo."""
        return {"nome": self.nome, "descricao": self.descricao, "parametros": self.parametros}

    def executar(self, argumentos: dict) -> str:
        """Roda a função e devolve sempre texto (JSON para dados estruturados)."""
        r = self.funcao(**argumentos)
        if isinstance(r, str):
            return r
        return json.dumps(r, ensure_ascii=False, default=lambda o: str(o) if isinstance(o, (Decimal, bytes)) or hasattr(o, "isoformat") else repr(o))


def ferramenta(funcao: Callable | None = None, *, nome: str = "", descricao: str = "", exige_aprovacao: bool = False, permissao: str = ""):
    """Transforma uma função em Ferramenta. A descrição vem do texto de ajuda (docstring) e os parâmetros vêm das anotações de tipo.

        @ferramenta
        def somar(a: int, b: int) -> int:
            '''Soma dois números inteiros.'''
            return a + b
    """
    def montar(fn: Callable) -> Ferramenta:
        props, obrigatorios = {}, []
        for n, p in inspect.signature(fn).parameters.items():
            props[n] = {"type": _TIPOS.get(p.annotation, "string")}
            if p.default is inspect.Parameter.empty:
                obrigatorios.append(n)
        return Ferramenta(nome or fn.__name__, descricao or (inspect.getdoc(fn) or fn.__name__).split("\n")[0], fn,
                          {"type": "object", "properties": props, "required": obrigatorios}, exige_aprovacao, permissao)
    return montar(funcao) if funcao else montar


def ferramentas_padrao() -> list[Ferramenta]:
    """Ferramentas prontas, todas locais e somente-leitura: validação de documentos, extenso, dias úteis, parcelas, Pix, PDF (pasta autorizada)."""
    from datetime import date
    from .. import datas, documentos, financeiro, formatacao, pix, validacao
    from .. import inscricao_estadual as ie

    @ferramenta
    def validar_documento(tipo: str, valor: str) -> str:
        """Valida um documento brasileiro. tipo: cpf, cnpj, pis, cnh, renavam, gtin, cep, placa, email, telefone."""
        mapa = {"cpf": validacao.cpf_valido, "cnpj": validacao.cnpj_valido, "pis": documentos.pis_valido, "cnh": documentos.cnh_valida,
                "renavam": documentos.renavam_valido, "gtin": documentos.gtin_valido, "cep": validacao.cep_valido, "placa": validacao.placa_valida,
                "email": validacao.email_valido, "telefone": validacao.telefone_valido}
        if tipo.lower() not in mapa:
            return f"Tipo desconhecido. Use: {', '.join(mapa)}."
        return "válido" if mapa[tipo.lower()](valor) else "inválido"

    @ferramenta
    def validar_inscricao_estadual(inscricao: str, uf: str) -> str:
        """Confere os dígitos da Inscrição Estadual de uma UF (não prova que está ativa)."""
        try:
            return "válida" if ie.ie_valida(inscricao, uf) else "inválida"
        except ValueError as e:
            return str(e)

    @ferramenta
    def valor_por_extenso(valor: str) -> str:
        """Escreve um valor em reais por extenso, por exemplo 1234.56."""
        return formatacao.valor_por_extenso(valor)

    @ferramenta
    def proximo_dia_util(data_iso: str) -> str:
        """Dá o próximo dia útil (considera feriados nacionais) a partir de uma data AAAA-MM-DD."""
        return datas.proximo_dia_util(date.fromisoformat(data_iso)).isoformat()

    @ferramenta
    def parcela_price(valor: float, taxa_mensal: float, meses: int) -> str:
        """Calcula a parcela fixa (tabela Price). taxa_mensal em decimal: 0.019 = 1,9% ao mês."""
        return f"{financeiro.parcela_price(Decimal(str(valor)), Decimal(str(taxa_mensal)), int(meses))}"

    @ferramenta
    def gerar_pix_copia_cola(chave: str, nome: str, cidade: str, valor: str = "", txid: str = "") -> str:
        """Gera o código Pix copia e cola estático (não acompanha pagamento)."""
        return pix.gerar_pix_copia_cola(chave, nome, cidade, valor=valor or None, txid=txid or "***")

    return [validar_documento, validar_inscricao_estadual, valor_por_extenso, proximo_dia_util, parcela_price, gerar_pix_copia_cola]


def ferramenta_ler_pdf(pasta: str) -> Ferramenta:
    """Cria a ferramenta 'ler_pdf', que só abre PDFs dentro da pasta informada (evita que o modelo leia qualquer arquivo do computador)."""
    from pathlib import Path

    from .. import pdf
    base = Path(pasta).resolve()

    @ferramenta(nome="ler_pdf", descricao="Extrai o texto de um PDF da pasta autorizada. Informe só o nome do arquivo.")
    def ler_pdf(arquivo: str) -> str:
        alvo = (base / arquivo).resolve()
        if base not in alvo.parents or alvo.suffix.lower() != ".pdf" or not alvo.exists():
            return "Arquivo não permitido ou inexistente."
        return pdf.pdf_para_texto(str(alvo))[:20000]
    return ler_pdf
