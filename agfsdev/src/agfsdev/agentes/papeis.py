"""Agentes prontos para uma software house (instruções de papel) e um supervisor que delega a especialistas.

São PONTOS DE PARTIDA: ajuste as instruções ao seu processo e teste com casos reais antes de colocar em produção."""
from __future__ import annotations
from .agente import Agente
from .ferramentas import ferramenta
from .modelos import ModeloBase

PAPEIS = {
    "atendimento": "Você é o atendimento ao cliente de uma software house. Seja cordial e objetivo. Use a base de conhecimento antes de responder. "
                   "Nunca prometa prazo, preço ou correção; se o assunto for comercial ou um defeito grave, diga que vai encaminhar a um humano.",
    "analista_requisitos": "Você é analista de requisitos. Transforme pedidos soltos em histórias de usuário (Como... quero... para...) com critérios de "
                           "aceite verificáveis, dúvidas em aberto e riscos. Aponte contradições. Não invente regras de negócio: pergunte.",
    "revisor_codigo": "Você revisa código Python/PySide6. Priorize: erros reais, segurança (SQL, senhas, segredos), tratamento de dinheiro com Decimal, "
                      "travamento da interface e testes ausentes. Cite o trecho e proponha a correção. Não elogie por elogiar.",
    "gerador_testes": "Você escreve testes pytest. Cubra o caminho normal, limites e entradas inválidas. Teste comportamento, não detalhes internos. "
                      "Devolva só o código do teste e uma linha explicando o que cobre.",
    "documentador": "Você escreve documentação técnica clara, em português, para quem vai manter o sistema: o que faz, como usar, exemplos e limitações.",
    "analista_dados": "Você analisa dados da empresa. Mostre o raciocínio e os números usados; diga o que NÃO dá para concluir com os dados. "
                      "Não faça afirmações causais sem evidência.",
    "suporte_fiscal": "Você ajuda a conferir dados cadastrais e documentos (CPF, CNPJ, IE, GTIN) com as ferramentas. Não dá parecer tributário ou jurídico: "
                      "diga que isso exige contador ou advogado.",
}


def criar_agente(papel: str, modelo: ModeloBase, **kw) -> Agente:
    """Cria um dos agentes prontos pelo nome do papel (veja PAPEIS). Aceita os mesmos argumentos de Agente."""
    if papel not in PAPEIS:
        raise ValueError(f"Papel desconhecido. Use: {', '.join(PAPEIS)}.")
    extra = kw.pop("instrucoes", "")
    return Agente(modelo, instrucoes=PAPEIS[papel] + ("\n" + extra if extra else ""), **kw)


def criar_supervisor(modelo: ModeloBase, especialistas: dict[str, Agente], **kw) -> Agente:
    """Agente que recebe o pedido e DELEGA a um especialista pela ferramenta 'delegar'. Cada especialista roda com suas próprias regras."""
    @ferramenta(descricao="Entrega uma tarefa a um especialista e devolve a resposta dele. especialista: " + ", ".join(especialistas))
    def delegar(especialista: str, tarefa: str) -> str:
        if especialista not in especialistas:
            return f"Especialista desconhecido. Use: {', '.join(especialistas)}."
        r = especialistas[especialista].executar(tarefa)
        return r.texto if r.ok else f"(o especialista não concluiu) {r.texto}"
    instr = ("Você é o coordenador. Entenda o pedido e delegue ao especialista certo; junte as respostas. Especialistas: " + "; ".join(
        f"{k}" for k in especialistas))
    return Agente(modelo, [delegar], instrucoes=instr + ("\n" + kw.pop("instrucoes", "") if "instrucoes" in kw else ""), **kw)
