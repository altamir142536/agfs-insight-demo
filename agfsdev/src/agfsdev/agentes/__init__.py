"""Agentes de IA do AGFSDev: modelo (local ou API) + ferramentas + memória + proteção de dados + aprovação humana + auditoria.

    from agfsdev.agentes import Agente, ModeloOllama, ferramentas_padrao
    ag = Agente(ModeloOllama("qwen2.5:7b"), ferramentas=ferramentas_padrao(), instrucoes="Você ajuda o setor financeiro.")
    print(ag.executar("O CPF 529.982.247-25 é válido?").texto)
"""
from .agente import Agente, Resultado
from .conhecimento import BaseConhecimento, MemoriaConversa
from .ferramentas import Ferramenta, ferramenta, ferramenta_ler_pdf, ferramentas_padrao
from .guardas import Anonimizador
from .modelos import Chamada, Mensagem, ModeloAnthropic, ModeloBase, ModeloFalso, ModeloOllama, ModeloOpenAI, RespostaModelo
from .papeis import PAPEIS, criar_agente, criar_supervisor

__all__ = ["Agente", "Resultado", "BaseConhecimento", "MemoriaConversa", "Ferramenta", "ferramenta", "ferramenta_ler_pdf", "ferramentas_padrao", "Anonimizador",
           "Chamada", "Mensagem", "ModeloAnthropic", "ModeloBase", "ModeloFalso", "ModeloOllama", "ModeloOpenAI", "RespostaModelo",
           "PAPEIS", "criar_agente", "criar_supervisor"]
