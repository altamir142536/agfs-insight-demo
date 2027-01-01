"""Qt Quick (QML) no padrão do Qt for Python: modelo de lista em Python, tela em QML e dados vindos da API REST.

Estrutura recomendada (a mesma do tutorial oficial "Finance Manager" do Qt for Python, escrita aqui de forma independente):
    Frontend/main.py              abre o motor QML e carrega o módulo
    Frontend/<Modulo>/Main.qml    telas em QML, com um arquivo `qmldir` e a lista de arquivos no `.pyproject`
    Backend/main.py               servidor da API (agfsdev.api.criar_app)
O modelo (Python) guarda os dados e avisa a tela quando mudam. A tela (QML) só mostra e pede ações.

Peças:
    ModeloLista        QAbstractListModel genérico: cada linha é um dicionário e cada campo vira um "papel" (role) no QML.
    ModeloAPI          ModeloLista ligado a uma tabela da API: entrar, carregar, adicionar, apagar, paginar. Rede em segundo plano.
    criar_motor        cria o QQmlApplicationEngine e carrega o módulo QML.
    executar_qml       sobe a aplicação inteira (para o main.py do projeto).

No QML:
    import AGFSDev
    ModeloAPI { id: modelo; baseUrl: "http://127.0.0.1:8000"; tabela: "clientes"; campos: ["nome", "compras"] }

Segurança: o token fica só na memória do modelo e nunca é exposto à tela (nem em mensagens de erro). Textos vindos da API
são mostrados como texto simples (`Text.PlainText`), não como HTML.
"""
from __future__ import annotations

import threading
from typing import Any, Callable

from PySide6.QtCore import (Property, QAbstractListModel, QByteArray, QModelIndex, QObject, Qt, Signal, Slot)
from PySide6.QtQml import QmlElement

from agfsdev.rest import ClienteREST, ErroDeRede, ErroHTTP

QML_IMPORT_NAME = "AGFSDev"
QML_IMPORT_MAJOR_VERSION = 1

TAMANHO_PAGINA = 50


def _nome_papel(campo: str) -> bytes:
    return str(campo).encode("utf-8")


@QmlElement
class ModeloLista(QAbstractListModel):
    """Lista de dicionários para usar em ListView, Repeater e afins do QML. Cada campo vira um papel com o mesmo nome."""

    quantidadeMudou = Signal()
    camposMudaram = Signal()

    def __init__(self, parent: QObject | None = None, campos: list[str] | None = None):
        super().__init__(parent)
        self._campos: list[str] = list(campos or [])
        self._linhas: list[dict] = []

    # ---- contrato do QAbstractListModel
    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:      # noqa: B008 (assinatura do Qt)
        return 0 if parent.isValid() else len(self._linhas)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or not (0 <= index.row() < len(self._linhas)):
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return self._linhas[index.row()].get(self._campos[0]) if self._campos else None
        i = role - (Qt.ItemDataRole.UserRole + 1)
        if 0 <= i < len(self._campos):
            return self._linhas[index.row()].get(self._campos[i])
        return None

    def roleNames(self) -> dict:
        return {int(Qt.ItemDataRole.UserRole) + 1 + i: QByteArray(_nome_papel(c)) for i, c in enumerate(self._campos)}

    # ---- propriedades visíveis no QML
    def _ler_campos(self) -> list:
        return list(self._campos)

    def _gravar_campos(self, novos: list) -> None:
        novos = [str(c) for c in novos]
        if novos == self._campos:
            return
        self.beginResetModel()
        self._campos = novos
        self.endResetModel()
        self.camposMudaram.emit()

    campos = Property("QStringList", _ler_campos, _gravar_campos, notify=camposMudaram)

    def _ler_quantidade(self) -> int:
        return len(self._linhas)

    quantidade = Property(int, _ler_quantidade, notify=quantidadeMudou)

    # ---- operações em Python
    def carregar(self, linhas: list[dict]) -> None:
        """Troca todo o conteúdo. Se os campos ainda não foram definidos, usa as chaves da primeira linha."""
        if not self._campos and linhas:
            self._campos = [str(k) for k in linhas[0].keys()]
            self.camposMudaram.emit()
        self.beginResetModel()
        self._linhas = [dict(x) for x in linhas]
        self.endResetModel()
        self.quantidadeMudou.emit()

    def linhas(self) -> list[dict]:
        return [dict(x) for x in self._linhas]

    def linha(self, i: int) -> dict:
        return dict(self._linhas[i])

    def adicionar_linha(self, linha: dict) -> None:
        n = len(self._linhas)
        self.beginInsertRows(QModelIndex(), n, n)
        self._linhas.append(dict(linha))
        self.endInsertRows()
        self.quantidadeMudou.emit()

    # ---- ações chamadas pelo QML
    @Slot(int, result="QVariantMap")
    def obter(self, i: int) -> dict:
        """A linha i como mapa, ou {} se o índice não existir."""
        return dict(self._linhas[i]) if 0 <= i < len(self._linhas) else {}

    @Slot(int)
    def remover(self, i: int) -> None:
        if 0 <= i < len(self._linhas):
            self.beginRemoveRows(QModelIndex(), i, i)
            del self._linhas[i]
            self.endRemoveRows()
            self.quantidadeMudou.emit()

    @Slot(str, result=float)
    def soma(self, campo: str) -> float:
        """Soma de um campo numérico. Valores que não são números são ignorados."""
        total = 0.0
        for x in self._linhas:
            try:
                total += float(x.get(campo) or 0)
            except (TypeError, ValueError):
                continue
        return total

    @Slot(str, str, result="QVariantMap")
    def agrupar(self, rotulo: str, valor: str) -> dict:
        """{rótulo: soma do valor}, para gráficos de barras ou pizza no QML."""
        saida: dict[str, float] = {}
        for x in self._linhas:
            try:
                v = float(x.get(valor) or 0)
            except (TypeError, ValueError):
                continue
            k = str(x.get(rotulo) if x.get(rotulo) not in (None, "") else "(sem valor)")
            saida[k] = saida.get(k, 0.0) + v
        return saida


@QmlElement
class ModeloAPI(ModeloLista):
    """ModeloLista alimentado por uma tabela da API do AGFSDev (criar_app). A rede roda em outra thread: a tela não trava.

    Fluxo: entrar(login, senha) -> carregar(pagina) -> adicionar({...}) / apagar(i).
    Erros viram texto em `erro`, sem token e sem detalhes internos. O servidor continua sendo quem decide as permissões."""

    baseUrlMudou = Signal()
    tabelaMudou = Signal()
    carregandoMudou = Signal()
    erroMudou = Signal()
    totalMudou = Signal()
    sessaoMudou = Signal()
    paginaMudou = Signal()
    _resultado = Signal(int, object, object)      # (ticket, valor, erro) — emitido da thread de trabalho

    def __init__(self, parent: QObject | None = None, base_url: str = "", tabela: str = "", campos: list[str] | None = None,
                 fabrica_cliente: Callable[[str, str | None], ClienteREST] | None = None):
        super().__init__(parent, campos)
        self._base_url = base_url
        self._tabela = tabela
        self._token: str | None = None
        self._usuario = ""
        self._carregando = False
        self._erro = ""
        self._total = 0
        self._pagina = 0
        self._fabrica = fabrica_cliente or (lambda url, token: ClienteREST(url, token=token, tentativas=2))
        self._pendentes: dict[int, Callable] = {}
        self._ticket = 0
        self._trava = threading.Lock()
        self._resultado.connect(self._concluir)

    # ---- propriedades
    def _ler_url(self) -> str:
        return self._base_url

    def _gravar_url(self, v: str) -> None:
        if v != self._base_url:
            self._base_url = v
            self.baseUrlMudou.emit()

    baseUrl = Property(str, _ler_url, _gravar_url, notify=baseUrlMudou)

    def _ler_tabela(self) -> str:
        return self._tabela

    def _gravar_tabela(self, v: str) -> None:
        if v != self._tabela:
            self._tabela = v
            self.tabelaMudou.emit()

    tabela = Property(str, _ler_tabela, _gravar_tabela, notify=tabelaMudou)
    carregando = Property(bool, lambda self: self._carregando, notify=carregandoMudou)
    erro = Property(str, lambda self: self._erro, notify=erroMudou)
    total = Property(int, lambda self: self._total, notify=totalMudou)
    pagina = Property(int, lambda self: self._pagina, notify=paginaMudou)
    logado = Property(bool, lambda self: self._token is not None, notify=sessaoMudou)
    usuario = Property(str, lambda self: self._usuario, notify=sessaoMudou)

    # ---- token compartilhado entre modelos (Python apenas; o QML não lê o token)
    def token(self) -> str | None:
        return self._token

    @Slot(QObject)
    def usarSessao(self, outro: "ModeloAPI") -> None:
        """Reaproveita o login de outro modelo (vários modelos, um só login). O token não passa pelo QML."""
        self._token, self._usuario = outro._token, outro._usuario
        self.sessaoMudou.emit()

    # ---- infraestrutura de segundo plano
    def _definir(self, carregando: bool | None = None, erro: str | None = None) -> None:
        if carregando is not None and carregando != self._carregando:
            self._carregando = carregando
            self.carregandoMudou.emit()
        if erro is not None and erro != self._erro:
            self._erro = erro
            self.erroMudou.emit()

    def _em_segundo_plano(self, trabalho: Callable[[], Any], depois: Callable[[Any], None]) -> None:
        with self._trava:
            self._ticket += 1
            ticket = self._ticket
            self._pendentes[ticket] = depois
        self._definir(carregando=True, erro="")

        def rodar():
            try:
                self._resultado.emit(ticket, trabalho(), None)
            except Exception as e:      # noqa: BLE001 - o erro volta como texto, sem detalhes internos
                self._resultado.emit(ticket, None, e)
        threading.Thread(target=rodar, daemon=True).start()

    def _concluir(self, ticket: int, valor: Any, erro: Any) -> None:
        with self._trava:
            depois = self._pendentes.pop(ticket, None)
            ainda = bool(self._pendentes)
        if erro is not None:
            self._definir(carregando=ainda, erro=_mensagem_amigavel(erro))
            return
        self._definir(carregando=ainda)
        if depois:
            depois(valor)

    def _cliente(self) -> ClienteREST:
        if not self._base_url:
            raise ValueError("baseUrl não definido")
        return self._fabrica(self._base_url, self._token)

    # ---- ações do QML
    @Slot(str, str)
    def entrar(self, login: str, senha: str) -> None:
        """Faz o login. Em caso de sucesso, `logado` vira verdadeiro e o token fica guardado só na memória."""
        if not login or not senha:
            self._definir(erro="Informe usuário e senha.")
            return

        def trabalho():
            r = self._cliente().post("/auth/login", {"login": login, "senha": senha})
            return (r.dados or {}).get("token")

        def depois(token):
            if not token:
                self._definir(erro="O servidor não devolveu um token.")
                return
            self._token, self._usuario = str(token), login
            self.sessaoMudou.emit()
        self._em_segundo_plano(trabalho, depois)

    @Slot()
    def sair(self) -> None:
        self._token, self._usuario = None, ""
        self.carregar([])
        self._total = 0
        self.totalMudou.emit()
        self.sessaoMudou.emit()

    @Slot(int)
    def carregarPagina(self, pagina: int) -> None:
        """Carrega a página `pagina` (começa em 0). O tamanho da página é 50, o máximo aceito pela API."""
        pagina = max(0, int(pagina))
        if not self._tabela:
            self._definir(erro="Tabela não definida.")
            return

        def trabalho():
            r = self._cliente().get(f"/{self._tabela}", {"limite": TAMANHO_PAGINA, "deslocamento": pagina * TAMANHO_PAGINA})
            d = r.dados or {}
            return int(d.get("total", 0)), list(d.get("itens", []))

        def depois(res):
            total, itens = res
            self._pagina = pagina
            self.carregar(itens)
            if total != self._total:
                self._total = total
                self.totalMudou.emit()
            self.paginaMudou.emit()
        self._em_segundo_plano(trabalho, depois)

    @Slot()
    def recarregar(self) -> None:
        self.carregarPagina(self._pagina)

    @Slot("QVariantMap")
    def adicionar(self, dados: dict) -> None:
        """Cria um registro na API e recarrega a página. Só os campos do modelo são enviados."""
        enviar = {c: dados.get(c) for c in self._campos if c in dados and dados.get(c) not in (None, "")}

        def trabalho():
            return self._cliente().post(f"/{self._tabela}", enviar).dados
        self._em_segundo_plano(trabalho, lambda _: self.recarregar())

    @Slot(int)
    def apagar(self, i: int) -> None:
        """Apaga a linha i (pelo id que veio da API)."""
        linha = self.obter(i)
        if "id" not in linha:
            self._definir(erro="Registro sem id.")
            return
        ident = linha["id"]

        def trabalho():
            self._cliente().delete(f"/{self._tabela}/{int(ident)}")
        self._em_segundo_plano(trabalho, lambda _: self.recarregar())


def _mensagem_amigavel(erro: Exception) -> str:
    """Texto curto e seguro para a tela. Não inclui token, endereço interno nem a resposta bruta do servidor."""
    if isinstance(erro, ErroHTTP):
        s = erro.resposta.status
        if s == 401:
            return "Usuário ou senha incorretos, ou sessão expirada."
        if s == 403:
            return "Seu perfil não tem permissão para esta ação."
        if s == 404:
            return "Registro ou tabela não encontrado."
        if s == 409:
            return "Conflito: este dado já existe."
        if s == 422:
            detalhe = (erro.resposta.dados or {}).get("detail") if isinstance(erro.resposta.dados, dict) else None
            return f"Dado recusado: {detalhe}" if isinstance(detalhe, str) else "Dado recusado pelo servidor."
        if s == 429:
            return "Muitas tentativas. Aguarde um minuto."
        return f"O servidor respondeu com erro {s}."
    if isinstance(erro, ErroDeRede):
        return "Sem conexão com o servidor."
    if isinstance(erro, ValueError):
        return str(erro)
    return "Erro inesperado."


def criar_motor(pasta_qml: str, modulo: str, principal: str = "Main"):
    """Cria o QQmlApplicationEngine, adiciona `pasta_qml` ao caminho de importação e carrega modulo/principal.
    Devolve (motor, avisos): `avisos` é a lista de mensagens de erro do QML (vazia se tudo carregou bem)."""
    from pathlib import Path

    from PySide6.QtQml import QQmlApplicationEngine
    motor = QQmlApplicationEngine()
    avisos: list[str] = []
    motor.warnings.connect(lambda lista: avisos.extend(w.toString() for w in lista))
    motor.addImportPath(str(Path(pasta_qml)))
    motor.loadFromModule(modulo, principal)
    return motor, avisos


def executar_qml(pasta_qml: str, modulo: str, principal: str = "Main", nome_app: str = "AGFSDev", organizacao: str = "AGFS Desenvolvimento",
                 propriedades: dict | None = None, argv: list[str] | None = None) -> int:
    """Sobe a aplicação QML inteira e devolve o código de saída. `propriedades` vira propriedades de contexto (ex.: {"urlApi": "..."})."""
    import sys

    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    app = QGuiApplication(argv if argv is not None else sys.argv)
    app.setOrganizationName(organizacao)
    app.setApplicationName(nome_app)
    from pathlib import Path
    motor = QQmlApplicationEngine()
    for k, v in (propriedades or {}).items():
        motor.rootContext().setContextProperty(k, v)
    motor.addImportPath(str(Path(pasta_qml)))
    motor.loadFromModule(modulo, principal)
    if not motor.rootObjects():
        return -1
    codigo = app.exec()
    del motor
    return codigo
