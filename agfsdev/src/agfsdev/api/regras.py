"""Regras de negócio: ganchos que rodam ANTES de cada criação, edição ou exclusão, na API e na tela web.

    def quatro_olhos(ctx):
        if ctx["tabela"] == "metas" and ctx["dados"].get("status") == "aprovada" and ctx["usuario"] == ctx["atual"]["criado_por"]:
            raise RegraViolada("Quem criou a meta não pode aprová-la.", 403)

    criar_app([...], regras=[quatro_olhos])

O contexto (`ctx`) é um dicionário:
- tabela, operacao ("criar", "editar" ou "apagar"), usuario (login) e perfil;
- dados: o que vai ser gravado. A regra pode ALTERAR este dicionário (por exemplo, preencher `criado_por` ou mascarar um CPF);
- atual: o registro como está no banco (None ao criar);
- pode(permissao): diz se o chamador tem a permissão (True para a chave de API de sistema);
- repos: os repositórios, por nome de tabela, para a regra consultar outros dados.
A mensagem da `RegraViolada` é mostrada ao usuário: escreva textos claros e sem dados pessoais.
Qualquer outro erro dentro da regra vira resposta 500 genérica e vai para o log (a regra falha fechada: a gravação não acontece).
"""
from __future__ import annotations
import logging
from typing import Callable, Iterable

log = logging.getLogger("agfsdev.regras")


class RegraViolada(Exception):
    """A regra de negócio recusou a operação. status: 422 (dado inválido para o negócio) ou 403 (sem autorização)."""

    def __init__(self, mensagem: str, status: int = 422):
        super().__init__(mensagem)
        self.mensagem, self.status = mensagem, status


def _vazio(v) -> bool:
    return v is None or v == ""


def alterados(ctx: dict) -> dict:
    """Só os campos que realmente mudam (None e texto vazio contam como iguais). Ao criar, são todos os campos preenchidos."""
    atual = ctx.get("atual") or {}
    return {k: v for k, v in ctx["dados"].items() if not (_vazio(v) and _vazio(atual.get(k))) and atual.get(k) != v}


def executar(regras: Iterable[Callable[[dict], None]] | None, ctx: dict, registrar: Callable | None = None) -> None:
    """Roda as regras em ordem. A primeira que levantar RegraViolada interrompe e registra o bloqueio na auditoria."""
    for regra in regras or ():
        try:
            regra(ctx)
        except RegraViolada as erro:
            if registrar:
                registrar(ctx["usuario"], "regra.bloqueou", {"tabela": ctx["tabela"], "operacao": ctx["operacao"], "regra": getattr(regra, "__name__", "regra"), "motivo": erro.mensagem})
            raise
        except Exception:
            log.exception("A regra %s falhou", getattr(regra, "__name__", "regra"))
            raise
