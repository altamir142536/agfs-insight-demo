"""Cliente REST simples e seguro: JSON, token, tempo limite e novas tentativas com espera crescente.

    from agfsdev.rest import ClienteREST
    api = ClienteREST("https://api.exemplo.com.br", token="...")
    resposta = api.get("/clientes", params={"pagina": 1})
    print(resposta.dados)

Só aceita http e https. O token só vai para o endereço-base: caminhos com endereço completo são recusados.
GET, PUT e DELETE são repetidos em falhas temporárias; POST e PATCH não, para não duplicar uma ação (ex.: cobrança duas vezes).
"""
from __future__ import annotations
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import urlencode, urlparse

STATUS_TEMPORARIOS = {429, 502, 503, 504}
METODOS_SEGUROS_PARA_REPETIR = {"GET", "HEAD", "PUT", "DELETE", "OPTIONS"}
LIMITE_RESPOSTA = 10 * 1024 * 1024


class ErroDeRede(ConnectionError):
    """Não foi possível falar com o servidor (sem rede, tempo esgotado, DNS...)."""


class ErroHTTP(Exception):
    """O servidor respondeu com status 400 ou maior."""

    def __init__(self, resposta: "RespostaREST"):
        self.resposta = resposta
        super().__init__(f"HTTP {resposta.status}: {resposta.texto[:200]}")


@dataclass
class RespostaREST:
    status: int
    cabecalhos: dict = field(default_factory=dict)
    texto: str = ""
    dados: Any = None

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


def _transporte_urllib(metodo: str, url: str, cabecalhos: dict, corpo: bytes | None, timeout: float):
    req = urllib.request.Request(url, data=corpo, headers=cabecalhos, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:      # noqa: S310 (esquema já conferido)
            return r.status, dict(r.headers.items()), r.read(LIMITE_RESPOSTA + 1)
    except urllib.error.HTTPError as erro:
        return erro.code, dict(erro.headers.items()), erro.read(LIMITE_RESPOSTA + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as erro:
        raise ErroDeRede(f"Falha de rede: {erro}") from erro


class ClienteREST:
    def __init__(self, base_url: str, token: str | None = None, cabecalhos: dict | None = None, timeout: float = 15.0, tentativas: int = 3,
                 espera_s: float = 0.5, levantar_erro: bool = True, transporte: Callable | None = None, dormir: Callable[[float], None] = time.sleep):
        partes = urlparse(base_url)
        if partes.scheme not in ("http", "https") or not partes.netloc:
            raise ValueError("A base_url deve começar com http:// ou https://")
        self.base_url = base_url.rstrip("/")
        self._cabecalhos = {"Accept": "application/json", "User-Agent": "AGFSDev/1.3"}
        if token:
            self._cabecalhos["Authorization"] = f"Bearer {token}"
        self._cabecalhos.update(cabecalhos or {})
        self.timeout = timeout
        self.tentativas = max(1, int(tentativas))
        self.espera_s = espera_s
        self.levantar_erro = levantar_erro
        self._transporte = transporte or _transporte_urllib
        self._dormir = dormir

    def _url(self, caminho: str, params: dict | None) -> str:
        if urlparse(caminho).scheme or caminho.startswith("//"):
            raise ValueError("Informe só o caminho (ex.: /clientes). Endereço completo é recusado para não enviar o token a outro servidor.")
        url = f"{self.base_url}/{caminho.lstrip('/')}"
        return f"{url}?{urlencode(params, doseq=True)}" if params else url

    def requisitar(self, metodo: str, caminho: str, params: dict | None = None, json_: Any = None, repetir: bool | None = None) -> RespostaREST:
        metodo = metodo.upper()
        url = self._url(caminho, params)
        cabecalhos = dict(self._cabecalhos)
        corpo = None
        if json_ is not None:
            corpo = json.dumps(json_, ensure_ascii=False).encode("utf-8")
            cabecalhos["Content-Type"] = "application/json; charset=utf-8"
        pode_repetir = (metodo in METODOS_SEGUROS_PARA_REPETIR) if repetir is None else repetir
        total = self.tentativas if pode_repetir else 1
        for n in range(total):
            ultima = n == total - 1
            try:
                status, cab, bruto = self._transporte(metodo, url, cabecalhos, corpo, self.timeout)
            except ErroDeRede:
                if ultima:
                    raise
                self._dormir(self.espera_s * 2 ** n)
                continue
            if status in STATUS_TEMPORARIOS and not ultima:
                espera = self.espera_s * 2 ** n
                try:
                    espera = min(30.0, max(espera, float({k.lower(): v for k, v in cab.items()}.get("retry-after", 0))))
                except ValueError:
                    pass
                self._dormir(espera)
                continue
            return self._resposta(status, cab, bruto)
        raise ErroDeRede("Sem resposta após as tentativas.")        # inalcançável; deixa o analisador feliz

    def _resposta(self, status: int, cab: dict, bruto: bytes) -> RespostaREST:
        if len(bruto) > LIMITE_RESPOSTA:
            raise ErroDeRede("Resposta maior que o limite de 10 MB.")
        texto = bruto.decode("utf-8", errors="replace")
        dados = None
        if texto.strip()[:1] in ("{", "["):
            try:
                dados = json.loads(texto)
            except ValueError:
                dados = None
        resposta = RespostaREST(status, cab, texto, dados)
        if self.levantar_erro and status >= 400:
            raise ErroHTTP(resposta)
        return resposta

    def get(self, caminho: str, params: dict | None = None) -> RespostaREST:
        return self.requisitar("GET", caminho, params)

    def post(self, caminho: str, json_: Any = None, repetir: bool = False) -> RespostaREST:
        return self.requisitar("POST", caminho, json_=json_, repetir=repetir)

    def put(self, caminho: str, json_: Any = None) -> RespostaREST:
        return self.requisitar("PUT", caminho, json_=json_)

    def patch(self, caminho: str, json_: Any = None, repetir: bool = False) -> RespostaREST:
        return self.requisitar("PATCH", caminho, json_=json_, repetir=repetir)

    def delete(self, caminho: str) -> RespostaREST:
        return self.requisitar("DELETE", caminho)
