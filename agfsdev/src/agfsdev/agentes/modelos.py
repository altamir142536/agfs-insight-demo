"""Modelos de linguagem: uma interface única para Ollama (local), servidores compatíveis com OpenAI e API da Anthropic.

Só usa a biblioteca padrão do Python (urllib). O envio HTTP pode ser trocado (`transporte`) para testes ou para proxy da empresa.
ATENÇÃO: as classes de rede foram testadas com respostas simuladas, não contra os serviços reais."""
from __future__ import annotations
import json
import urllib.request
from dataclasses import dataclass, field


@dataclass
class Chamada:
    """Pedido do modelo para executar uma ferramenta."""
    id: str
    nome: str
    argumentos: dict


@dataclass
class Mensagem:
    """Mensagem da conversa. papel: system, user, assistant ou tool."""
    papel: str
    conteudo: str = ""
    chamadas: list[Chamada] = field(default_factory=list)   # no papel assistant
    id_chamada: str = ""                                     # no papel tool
    nome: str = ""                                           # no papel tool


@dataclass
class RespostaModelo:
    """Resposta do modelo: texto e/ou chamadas de ferramentas, mais o uso de tokens quando informado."""
    texto: str = ""
    chamadas: list[Chamada] = field(default_factory=list)
    tokens_entrada: int = 0
    tokens_saida: int = 0


class ModeloBase:
    """Interface: `responder(mensagens, ferramentas)` onde ferramentas é a lista de esquemas {nome, descricao, parametros}."""

    def responder(self, mensagens: list[Mensagem], ferramentas: list[dict]) -> RespostaModelo:  # pragma: no cover
        """Envia a conversa ao modelo e devolve a resposta."""
        raise NotImplementedError


class ModeloFalso(ModeloBase):
    """Modelo de mentira para testes e demonstrações: devolve respostas roteirizadas, em ordem. Sem rede, sem custo.

        ModeloFalso([RespostaModelo(chamadas=[Chamada('1', 'cpf_valido', {'cpf': '...'})]), RespostaModelo(texto='Válido.')])"""

    def __init__(self, roteiro: list[RespostaModelo]):
        self.roteiro, self.vistas = list(roteiro), []

    def responder(self, mensagens, ferramentas):
        """Devolve a próxima resposta do roteiro e guarda o que recebeu em `vistas`."""
        self.vistas.append(list(mensagens))
        return self.roteiro.pop(0) if self.roteiro else RespostaModelo(texto="(fim do roteiro)")


def _enviar(url: str, cabecalhos: dict, corpo: dict, timeout: int) -> dict:
    req = urllib.request.Request(url, data=json.dumps(corpo).encode(), headers={"Content-Type": "application/json", **cabecalhos}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        return json.loads(r.read().decode("utf-8"))


class ModeloOpenAI(ModeloBase):
    """Qualquer servidor com a API 'chat/completions' no formato OpenAI: OpenAI, Ollama (/v1), LM Studio, vLLM, llama.cpp."""

    def __init__(self, modelo: str, base_url: str = "https://api.openai.com/v1", chave: str = "", temperatura: float = 0.2,
                 timeout: int = 120, transporte=_enviar):
        self.modelo, self.base, self.chave, self.temp, self.timeout, self.enviar = modelo, base_url.rstrip("/"), chave, temperatura, timeout, transporte

    def _msg(self, m: Mensagem) -> dict:
        if m.papel == "tool":
            return {"role": "tool", "tool_call_id": m.id_chamada, "content": m.conteudo}
        d = {"role": m.papel, "content": m.conteudo}
        if m.chamadas:
            d["tool_calls"] = [{"id": c.id, "type": "function", "function": {"name": c.nome, "arguments": json.dumps(c.argumentos, ensure_ascii=False)}}
                               for c in m.chamadas]
        return d

    def responder(self, mensagens, ferramentas):
        """Chama /chat/completions e converte a resposta."""
        corpo = {"model": self.modelo, "temperature": self.temp, "messages": [self._msg(m) for m in mensagens]}
        if ferramentas:
            corpo["tools"] = [{"type": "function", "function": {"name": f["nome"], "description": f["descricao"], "parameters": f["parametros"]}}
                              for f in ferramentas]
        cab = {"Authorization": f"Bearer {self.chave}"} if self.chave else {}
        r = self.enviar(f"{self.base}/chat/completions", cab, corpo, self.timeout)
        m = r["choices"][0]["message"]
        chamadas = []
        for i, c in enumerate(m.get("tool_calls") or []):
            args = c["function"].get("arguments") or "{}"
            try:
                args = json.loads(args) if isinstance(args, str) else args
            except ValueError:
                args = {"_erro": "argumentos não são JSON válido"}
            chamadas.append(Chamada(c.get("id") or f"c{i}", c["function"]["name"], args))
        u = r.get("usage") or {}
        return RespostaModelo(m.get("content") or "", chamadas, u.get("prompt_tokens", 0), u.get("completion_tokens", 0))


class ModeloOllama(ModeloOpenAI):
    """Modelo aberto rodando na própria máquina com o Ollama (nada sai do computador). Padrão: http://localhost:11434/v1."""

    def __init__(self, modelo: str = "qwen2.5:7b", host: str = "http://localhost:11434", **kw):
        super().__init__(modelo, host.rstrip("/") + "/v1", **kw)


class ModeloAnthropic(ModeloBase):
    """API Messages da Anthropic (Claude). A chave vem de você (variável de ambiente, nunca no código)."""

    def __init__(self, modelo: str = "claude-sonnet-5-5", chave: str = "", max_tokens: int = 2048, base_url: str = "https://api.anthropic.com",
                 timeout: int = 120, transporte=_enviar):
        self.modelo, self.chave, self.max_tokens, self.base, self.timeout, self.enviar = modelo, chave, max_tokens, base_url.rstrip("/"), timeout, transporte

    def responder(self, mensagens, ferramentas):
        """Chama /v1/messages e converte a resposta."""
        sistema = "\n\n".join(m.conteudo for m in mensagens if m.papel == "system")
        msgs: list[dict] = []
        for m in mensagens:
            if m.papel == "system":
                continue
            if m.papel == "tool":
                bloco = {"type": "tool_result", "tool_use_id": m.id_chamada, "content": m.conteudo}
                if msgs and msgs[-1]["role"] == "user" and isinstance(msgs[-1]["content"], list):
                    msgs[-1]["content"].append(bloco)
                else:
                    msgs.append({"role": "user", "content": [bloco]})
            elif m.papel == "assistant":
                blocos = ([{"type": "text", "text": m.conteudo}] if m.conteudo else []) + \
                         [{"type": "tool_use", "id": c.id, "name": c.nome, "input": c.argumentos} for c in m.chamadas]
                msgs.append({"role": "assistant", "content": blocos or [{"type": "text", "text": "."}]})
            else:
                msgs.append({"role": "user", "content": m.conteudo})
        corpo = {"model": self.modelo, "max_tokens": self.max_tokens, "messages": msgs}
        if sistema:
            corpo["system"] = sistema
        if ferramentas:
            corpo["tools"] = [{"name": f["nome"], "description": f["descricao"], "input_schema": f["parametros"]} for f in ferramentas]
        r = self.enviar(f"{self.base}/v1/messages", {"x-api-key": self.chave, "anthropic-version": "2023-06-01"}, corpo, self.timeout)
        texto = "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text")
        chamadas = [Chamada(b["id"], b["name"], b.get("input") or {}) for b in r.get("content", []) if b.get("type") == "tool_use"]
        u = r.get("usage") or {}
        return RespostaModelo(texto, chamadas, u.get("input_tokens", 0), u.get("output_tokens", 0))
