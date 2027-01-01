"""Ajuda do sistema: tópicos com busca, perguntas frequentes, assistente passo a passo, contato por WhatsApp e relatório de suporte.

    from agfsdev.ajuda import Ajuda, Topico, Assistente, Pergunta, Opcao, contato_whatsapp, relatorio_suporte
    ajuda = Ajuda([Topico("senha", "Como trocar a senha", "Menu Conta > Alterar senha...", ["trocar senha", "esqueci"])])
    ajuda.buscar("trocar a senha")                      # acha mesmo sem acento e com erro de maiúscula
    link = contato_whatsapp("(11) 91234-5678", "Olá! Preciso de ajuda com o sistema.")   # https://wa.me/5511912345678?text=...

HONESTIDADE SOBRE O WHATSAPP: o que se faz aqui é montar um LINK "clique para conversar" (wa.me). A pessoa toca no link, o WhatsApp
abre com a mensagem pronta e ELA envia. Este módulo NÃO envia mensagens sozinho, não é robô e não usa a API oficial (WhatsApp Business
Platform), que exige conta empresarial própria, aprovação e contrato à parte. Não prometa atendimento automático por aqui.
O relatório de suporte tira senhas, tokens e chaves, mas confira o texto antes de mandar a alguém."""
from __future__ import annotations

import html as _html
import platform
import re
import sys
import unicodedata
import webbrowser
from dataclasses import dataclass, field
from datetime import date, datetime, time as hora
from typing import Callable
from urllib.parse import quote


def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFD", str(texto).lower())
    return re.sub(r"[^a-z0-9 ]+", " ", "".join(c for c in t if unicodedata.category(c) != "Mn"))


def _radical(palavra: str) -> str:
    """Tira plural simples para a busca achar 'senhas' ao procurar 'senha'."""
    return palavra[:-1] if len(palavra) > 3 and palavra.endswith("s") else palavra


# ------------------------------------------------------------------------------------------------ tópicos e busca
@dataclass
class Topico:
    """Um artigo de ajuda. `texto` pode ter linhas em branco para separar parágrafos. `categoria` agrupa na lista."""
    id: str
    titulo: str
    texto: str
    palavras_chave: list[str] = field(default_factory=list)
    categoria: str = "Geral"


@dataclass
class Faq:
    pergunta: str
    resposta: str
    categoria: str = "Perguntas frequentes"


class Ajuda:
    """Central de ajuda em memória: tópicos + perguntas frequentes, com busca que ignora acento, maiúscula e plural."""

    def __init__(self, topicos: list[Topico] | None = None, faqs: list[Faq] | None = None):
        self.topicos: dict[str, Topico] = {}
        self.faqs: list[Faq] = list(faqs or [])
        for t in topicos or []:
            self.adicionar(t)

    def adicionar(self, topico: Topico) -> None:
        if topico.id in self.topicos:
            raise ValueError(f"Já existe um tópico com o id '{topico.id}'.")
        self.topicos[topico.id] = topico

    def adicionar_faq(self, pergunta: str, resposta: str, categoria: str = "Perguntas frequentes") -> None:
        self.faqs.append(Faq(pergunta, resposta, categoria))

    def obter(self, id_: str) -> Topico:
        try:
            return self.topicos[id_]
        except KeyError:
            raise KeyError(f"Tópico não encontrado: {id_}") from None

    def categorias(self) -> dict[str, list[Topico]]:
        saida: dict[str, list[Topico]] = {}
        for t in self.topicos.values():
            saida.setdefault(t.categoria, []).append(t)
        return saida

    def buscar(self, consulta: str, limite: int = 10) -> list[tuple[float, Topico | Faq]]:
        """Devolve [(pontos, item)] do melhor para o pior. Título pesa mais que palavras-chave, que pesam mais que o texto."""
        termos = [_radical(p) for p in _norm(consulta).split() if len(p) > 1]
        if not termos:
            return []
        resultados = []
        itens: list[tuple[Topico | Faq, str, str, str]] = [(t, t.titulo, " ".join(t.palavras_chave), t.texto) for t in self.topicos.values()]
        itens += [(f, f.pergunta, "", f.resposta) for f in self.faqs]
        for item, titulo, chaves, corpo in itens:
            t, k, c = _norm(titulo), _norm(chaves), _norm(corpo)
            pontos = 0.0
            for termo in termos:
                if termo in t:
                    pontos += 5
                if termo in k:
                    pontos += 3
                if termo in c:
                    pontos += 1
            if pontos and all(termo in t or termo in k or termo in c for termo in termos):
                pontos += 2
            if pontos:
                resultados.append((pontos, item))
        resultados.sort(key=lambda x: -x[0])
        return resultados[:limite]

    def html(self, titulo: str = "Ajuda") -> str:
        """Página HTML simples com todos os tópicos e perguntas frequentes (texto escapado)."""
        e = _html.escape
        partes = [f"<!doctype html><html lang='pt-BR'><meta charset='utf-8'><title>{e(titulo)}</title><body><h1>{e(titulo)}</h1>"]
        for cat, ts in self.categorias().items():
            partes.append(f"<h2>{e(cat)}</h2>")
            for t in ts:
                partes.append(f"<h3 id='{e(t.id)}'>{e(t.titulo)}</h3>" + "".join(f"<p>{e(p)}</p>" for p in t.texto.split("\n\n")))
        if self.faqs:
            partes.append("<h2>Perguntas frequentes</h2>")
            for f in self.faqs:
                partes.append(f"<h3>{e(f.pergunta)}</h3><p>{e(f.resposta)}</p>")
        return "".join(partes) + "</body></html>"


# ------------------------------------------------------------------------------------------------ assistente passo a passo
@dataclass
class Opcao:
    """Uma resposta possível. `vai_para` é o id da próxima pergunta OU de uma solução (ver `Assistente`)."""
    texto: str
    vai_para: str


@dataclass
class Pergunta:
    id: str
    texto: str
    opcoes: list[Opcao]


@dataclass
class Solucao:
    id: str
    titulo: str
    texto: str
    chamado: bool = False          # True: sugere abrir um pedido de suporte (WhatsApp/e-mail) com o histórico das respostas


class Assistente:
    """Assistente de ajuda em árvore: faz perguntas de múltipla escolha até chegar a uma solução.

        a = Assistente("Não consigo entrar", inicio="p1")
        a.pergunta("p1", "O que acontece?", [("Esqueci a senha", "s_senha"), ("Aparece 'conta bloqueada'", "s_bloq"), ("Outra coisa", "s_chamado")])
        a.solucao("s_senha", "Recupere a senha", "Na tela de entrada, toque em 'Esqueci minha senha'.")
        a.solucao("s_chamado", "Fale com o suporte", "Vamos abrir um chamado.", chamado=True)
        a.iniciar(); a.responder(0); a.solucao_atual.titulo     # 'Recupere a senha'

    `validar()` confere se todos os caminhos levam a algum lugar e se não há ciclos sem saída."""

    def __init__(self, titulo: str, inicio: str):
        self.titulo, self.inicio = titulo, inicio
        self.perguntas: dict[str, Pergunta] = {}
        self.solucoes: dict[str, Solucao] = {}
        self.historico: list[tuple[str, str]] = []        # (pergunta, resposta escolhida)
        self._pilha: list[str] = []
        self._atual = inicio

    def pergunta(self, id_: str, texto: str, opcoes: list[tuple[str, str]]) -> "Assistente":
        if id_ in self.perguntas or id_ in self.solucoes:
            raise ValueError(f"Id repetido: {id_}")
        if not opcoes:
            raise ValueError("Uma pergunta precisa de pelo menos uma opção.")
        self.perguntas[id_] = Pergunta(id_, texto, [Opcao(t, d) for t, d in opcoes])
        return self

    def solucao(self, id_: str, titulo: str, texto: str, chamado: bool = False) -> "Assistente":
        if id_ in self.perguntas or id_ in self.solucoes:
            raise ValueError(f"Id repetido: {id_}")
        self.solucoes[id_] = Solucao(id_, titulo, texto, chamado)
        return self

    def validar(self) -> list[str]:
        """Lista de problemas (vazia = tudo certo): destinos inexistentes, início inexistente e perguntas sem caminho até uma solução."""
        erros = []
        if self.inicio not in self.perguntas and self.inicio not in self.solucoes:
            erros.append(f"O início '{self.inicio}' não existe.")
        for p in self.perguntas.values():
            for o in p.opcoes:
                if o.vai_para not in self.perguntas and o.vai_para not in self.solucoes:
                    erros.append(f"A opção '{o.texto}' da pergunta '{p.id}' leva a '{o.vai_para}', que não existe.")
        if not erros:
            chega = set(self.solucoes)
            mudou = True
            while mudou:
                mudou = False
                for p in self.perguntas.values():
                    if p.id not in chega and any(o.vai_para in chega for o in p.opcoes):
                        chega.add(p.id)
                        mudou = True
            erros += [f"A pergunta '{p.id}' nunca chega a uma solução." for p in self.perguntas.values() if p.id not in chega]
        return erros

    def iniciar(self) -> None:
        erros = self.validar()
        if erros:
            raise ValueError("; ".join(erros))
        self.historico, self._pilha, self._atual = [], [], self.inicio

    @property
    def pergunta_atual(self) -> Pergunta | None:
        return self.perguntas.get(self._atual)

    @property
    def solucao_atual(self) -> Solucao | None:
        return self.solucoes.get(self._atual)

    @property
    def terminou(self) -> bool:
        return self._atual in self.solucoes

    def responder(self, indice: int) -> None:
        p = self.pergunta_atual
        if p is None:
            raise RuntimeError("O assistente já chegou a uma solução. Use iniciar() para recomeçar.")
        if not 0 <= indice < len(p.opcoes):
            raise IndexError("Opção inexistente.")
        self.historico.append((p.texto, p.opcoes[indice].texto))
        self._pilha.append(self._atual)
        self._atual = p.opcoes[indice].vai_para

    def voltar(self) -> bool:
        if not self._pilha:
            return False
        self._atual = self._pilha.pop()
        self.historico.pop()
        return True

    def resumo(self) -> str:
        """Texto com o caminho percorrido: ótimo para colar no chamado de suporte."""
        linhas = [f"Assistente: {self.titulo}"] + [f"- {p} → {r}" for p, r in self.historico]
        if self.solucao_atual:
            linhas.append(f"Resultado: {self.solucao_atual.titulo}")
        return "\n".join(linhas)


# ------------------------------------------------------------------------------------------------ contato
def normalizar_telefone_br(numero: str, pais: str = "55") -> str:
    """'(11) 91234-5678' -> '5511912345678'. Aceita fixo (10 dígitos) e celular (11), com ou sem +55. Levanta ValueError se não parecer um telefone."""
    d = re.sub(r"\D", "", str(numero or ""))
    if d.startswith("00"):
        d = d[2:]
    if d.startswith(pais) and len(d) in (12, 13):
        d = d[len(pais):]
    if len(d) not in (10, 11):
        raise ValueError("Telefone inválido: informe DDD e número, como (11) 91234-5678.")
    ddd = int(d[:2])
    if ddd < 11 or ddd > 99 or d[:2].endswith("0"):
        raise ValueError("DDD inválido.")
    if len(d) == 11 and d[2] != "9":
        raise ValueError("Celular com 11 dígitos deve começar com 9 depois do DDD.")
    return pais + d


def contato_whatsapp(numero: str, mensagem: str = "") -> str:
    """Link 'clique para conversar' do WhatsApp (https://wa.me/55DDDNUMERO?text=...). Não envia nada: abre a conversa com a mensagem pronta."""
    link = f"https://wa.me/{normalizar_telefone_br(numero)}"
    return link + (f"?text={quote(mensagem, safe='')}" if mensagem else "")


def abrir_whatsapp(numero: str, mensagem: str = "", abrir: Callable[[str], bool] = webbrowser.open) -> str:
    """Abre o link no navegador/aplicativo padrão e devolve o link. `abrir` é trocável nos testes."""
    link = contato_whatsapp(numero, mensagem)
    abrir(link)
    return link


def qr_whatsapp(caminho: str, numero: str, mensagem: str = "", tamanho_caixa: int = 8) -> str:
    """Salva um QR Code (PNG) do link do WhatsApp, para imprimir ou mostrar na tela e a pessoa ler com o celular."""
    import qrcode
    qr = qrcode.QRCode(box_size=tamanho_caixa, border=4)
    qr.add_data(contato_whatsapp(numero, mensagem))
    qr.make(fit=True)
    qr.make_image(fill_color="black", back_color="white").save(caminho)
    return caminho


def link_email(para: str, assunto: str = "", corpo: str = "") -> str:
    """Link mailto: com assunto e corpo já escritos."""
    if not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", para or ""):
        raise ValueError("E-mail de contato inválido.")
    partes = [f"subject={quote(assunto, safe='')}"] if assunto else []
    if corpo:
        partes.append(f"body={quote(corpo, safe='')}")
    return f"mailto:{para}" + ("?" + "&".join(partes) if partes else "")


_DIAS = ("seg", "ter", "qua", "qui", "sex", "sab", "dom")


def horario_atendimento(agora: datetime, horarios: dict[str, tuple[str, str]], feriados: set[date] | None = None) -> dict:
    """Diz se o atendimento está aberto. `horarios` = {"seg": ("09:00", "18:00"), ...} (dias ausentes = fechado).

    Devolve {"aberto": bool, "mensagem": str}. Passe `feriados` (use agfsdev.datas.feriados_nacionais) para fechar nesses dias."""
    for dia in horarios:
        if dia not in _DIAS:
            raise ValueError(f"Dia inválido: {dia}. Use {_DIAS}.")
    if feriados and agora.date() in feriados:
        return {"aberto": False, "mensagem": "Hoje é feriado: o atendimento está fechado."}
    faixa = horarios.get(_DIAS[agora.weekday()])
    if not faixa:
        return {"aberto": False, "mensagem": "Hoje não há atendimento. Deixe sua mensagem e responderemos no próximo dia útil."}
    ini, fim = (hora.fromisoformat(x) for x in faixa)
    if ini <= agora.time() < fim:
        return {"aberto": True, "mensagem": f"Atendimento aberto até as {faixa[1]}."}
    if agora.time() < ini:
        return {"aberto": False, "mensagem": f"Atendimento abre hoje às {faixa[0]}."}
    return {"aberto": False, "mensagem": "Atendimento encerrado por hoje. Deixe sua mensagem e responderemos no próximo dia útil."}


_SEGREDO = re.compile(r"(?i)\b(senha|password|passwd|token|secret|segredo|api[_-]?key|chave|authorization|bearer)\b(\s*[:=]\s*|\s+)(\S+)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")


def ocultar_segredos(texto: str) -> str:
    """Troca valores de senha/token/chave por *** e mascara e-mails (a***@dominio). Reduz o risco, não o elimina: leia antes de enviar."""
    texto = _SEGREDO.sub(lambda m: f"{m.group(1)}{m.group(2)}***", texto)
    return _EMAIL.sub(lambda m: m.group(0)[0] + "***" + m.group(0)[m.group(0).index("@"):], texto)


def relatorio_suporte(sistema: str, versao: str = "", extra: dict[str, str] | None = None, ultimo_erro: str = "", bibliotecas: tuple[str, ...] = ("agfsdev", "PySide6", "fastapi")) -> str:
    """Texto de diagnóstico para o suporte: sistema, versão, Python, sistema operacional, bibliotecas e último erro (com segredos ocultados)."""
    from importlib import metadata
    linhas = [f"Sistema: {sistema} {versao}".strip(), f"Data: {datetime.now():%d/%m/%Y %H:%M}", f"Python: {sys.version.split()[0]}",
              f"Sistema operacional: {platform.system()} {platform.release()} ({platform.machine()})"]
    for lib in bibliotecas:
        try:
            linhas.append(f"{lib}: {metadata.version(lib)}")
        except metadata.PackageNotFoundError:
            linhas.append(f"{lib}: não instalada")
    for k, v in (extra or {}).items():
        linhas.append(f"{k}: {v}")
    if ultimo_erro:
        linhas += ["", "Último erro:", ultimo_erro[-2000:]]
    return ocultar_segredos("\n".join(linhas))


@dataclass
class Suporte:
    """Dados de contato do suporte, para a janela de ajuda: WhatsApp, e-mail e horário."""
    whatsapp: str = ""
    email: str = ""
    horarios: dict[str, tuple[str, str]] = field(default_factory=dict)
    mensagem_padrao: str = "Olá! Preciso de ajuda com o sistema."

    def link_whatsapp(self, mensagem: str = "") -> str:
        return contato_whatsapp(self.whatsapp, mensagem or self.mensagem_padrao)

    def link_email(self, assunto: str = "Pedido de ajuda", corpo: str = "") -> str:
        return link_email(self.email, assunto, corpo)

    def status(self, agora: datetime | None = None, feriados: set[date] | None = None) -> dict | None:
        return horario_atendimento(agora or datetime.now(), self.horarios, feriados) if self.horarios else None


@dataclass
class PassoTour:
    """Um passo da visita guiada ('tour') de um sistema: aponta para um elemento (`alvo`, nome livre) e explica."""
    alvo: str
    titulo: str
    texto: str


def tour_para_texto(passos: list[PassoTour]) -> str:
    return "\n\n".join(f"{i}. {p.titulo}\n{p.texto}" for i, p in enumerate(passos, 1))
