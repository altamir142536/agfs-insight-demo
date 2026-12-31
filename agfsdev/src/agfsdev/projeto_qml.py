"""Gerador de projeto Qt Quick (QML) com Frontend e Backend, no padrão do Qt for Python.

Uso:  agfs-novo MeuApp --qml --tabela clientes --campos nome,compras
Ou em Python:  criar_projeto_qml("Meu App", destino=".", tabela="clientes", campos=["nome", "compras"])
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path


def nome_pasta(nome: str) -> str:
    """Nome de pasta/pacote seguro (minúsculas, sem acento)."""
    return re.sub(r"[^a-z0-9_]+", "_", nome.lower()).strip("_")


def nome_modulo(nome: str) -> str:
    """Nome do módulo QML: começa com maiúscula e só tem letras e números (regra do QML para tipos)."""
    partes = re.findall(r"[A-Za-z0-9]+", nome)
    m = "".join(p[:1].upper() + p[1:] for p in partes)
    if not m or not m[0].isalpha():
        m = "App" + m
    return m


def _qml_main(titulo: str, tabela: str, campos: list[str]) -> str:
    rotulos = ", ".join(f'"{c}"' for c in campos)
    return f"""import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import AGFSDev

ApplicationWindow {{
    id: janela
    width: 520
    height: 720
    visible: true
    title: "{titulo}"

    // O endereço da API vem do main.py (propriedade de contexto "urlApi"). Sem HTTPS, use só em rede de confiança.
    ModeloAPI {{
        id: modelo
        baseUrl: urlApi
        tabela: "{tabela}"
        campos: [{rotulos}]
    }}

    StackLayout {{
        anchors.fill: parent
        currentIndex: modelo.logado ? 1 : 0

        LoginPainel {{
            modelo: modelo
        }}
        ListaView {{
            modelo: modelo
        }}
    }}
}}
"""


QML_LOGIN = """import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: raiz
    required property var modelo

    ColumnLayout {
        anchors.centerIn: parent
        width: Math.min(parent.width - 48, 360)
        spacing: 12

        Label { text: "Entrar"; font.pixelSize: 24; font.bold: true }
        TextField { id: campoLogin; objectName: "campoLogin"; Layout.fillWidth: true; placeholderText: "Usuário"; inputMethodHints: Qt.ImhNoAutoUppercase }
        TextField {
            id: campoSenha
            objectName: "campoSenha"
            Layout.fillWidth: true
            placeholderText: "Senha"
            echoMode: TextInput.Password
            onAccepted: entrar.clicked()
        }
        Button {
            id: entrar
            objectName: "botaoEntrar"
            Layout.fillWidth: true
            text: raiz.modelo.carregando ? "Entrando..." : "Entrar"
            enabled: !raiz.modelo.carregando
            onClicked: {
                raiz.modelo.entrar(campoLogin.text, campoSenha.text)
                campoSenha.text = ""
            }
        }
        Label {
            Layout.fillWidth: true
            visible: text !== ""
            text: raiz.modelo.erro
            color: "#b3261e"
            wrapMode: Text.WordWrap
            textFormat: Text.PlainText
        }
    }

    // Depois de entrar, carrega a primeira página.
    Connections {
        target: raiz.modelo
        function onSessaoMudou() {
            if (raiz.modelo.logado)
                raiz.modelo.carregarPagina(0)
        }
    }
}
"""


def _qml_lista(campos: list[str]) -> str:
    c0 = campos[0]
    extras = "\n".join(
        f'                    Label {{ text: model.{c} === undefined || model.{c} === null ? "" : String(model.{c}); color: "#555"; '
        f"textFormat: Text.PlainText; elide: Text.ElideRight; Layout.fillWidth: true }}"
        for c in campos[1:])
    return f"""import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {{
    id: raiz
    required property var modelo

    ColumnLayout {{
        anchors.fill: parent
        anchors.margins: 12
        spacing: 8

        RowLayout {{
            Layout.fillWidth: true
            Label {{
                text: raiz.modelo.usuario + " · " + raiz.modelo.total + (raiz.modelo.total === 1 ? " registro" : " registros")
                Layout.fillWidth: true
                textFormat: Text.PlainText
            }}
            Button {{ text: "Novo"; objectName: "botaoNovo"; onClicked: dialogo.open() }}
            Button {{ text: "Sair"; onClicked: raiz.modelo.sair() }}
        }}

        Label {{
            Layout.fillWidth: true
            visible: text !== ""
            text: raiz.modelo.erro
            color: "#b3261e"
            wrapMode: Text.WordWrap
            textFormat: Text.PlainText
        }}

        ListView {{
            id: lista
            objectName: "lista"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: raiz.modelo
            spacing: 4
            delegate: ItemDelegate {{
                width: ListView.view.width
                contentItem: ColumnLayout {{
                    Label {{ text: String(model.{c0}); font.bold: true; textFormat: Text.PlainText; elide: Text.ElideRight; Layout.fillWidth: true }}
{extras}
                }}
                onPressAndHold: raiz.modelo.apagar(index)
            }}
            BusyIndicator {{ anchors.centerIn: parent; running: raiz.modelo.carregando }}
        }}

        RowLayout {{
            Layout.alignment: Qt.AlignHCenter
            Button {{ text: "Anterior"; enabled: raiz.modelo.pagina > 0; onClicked: raiz.modelo.carregarPagina(raiz.modelo.pagina - 1) }}
            Label {{ text: "Página " + (raiz.modelo.pagina + 1) }}
            Button {{
                text: "Próxima"
                enabled: (raiz.modelo.pagina + 1) * 50 < raiz.modelo.total
                onClicked: raiz.modelo.carregarPagina(raiz.modelo.pagina + 1)
            }}
        }}
    }}

    FormularioDialog {{
        id: dialogo
        modelo: raiz.modelo
    }}
}}
"""


def _qml_formulario(campos: list[str]) -> str:
    linhas = "\n".join(f'        TextField {{ id: f_{c}; objectName: "campo_{c}"; Layout.fillWidth: true; placeholderText: "{c}" }}' for c in campos)
    mapa = ", ".join(f'"{c}": f_{c}.text' for c in campos)
    limpar = "\n".join(f'        f_{c}.text = ""' for c in campos)
    return f"""import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {{
    id: dialogo
    objectName: "dialogo"
    required property var modelo
    title: "Novo registro"
    modal: true
    anchors.centerIn: parent
    width: Math.min(parent.width - 32, 400)
    standardButtons: Dialog.Save | Dialog.Cancel

    ColumnLayout {{
        anchors.fill: parent
        spacing: 8
{linhas}
    }}

    onAccepted: {{
        modelo.adicionar({{{mapa}}})
{limpar}
    }}
    onRejected: {{
{limpar}
    }}
}}
"""


def _backend(nome: str, empresa: str, ano: int, tabela: str, campos: list[str]) -> str:
    colunas = ", ".join(f'"{c}": "TEXT"' for c in campos)
    return f'''"""Servidor da API de {nome}. Rode:  python Backend/main.py

Variáveis de ambiente (use um gerenciador de segredos em produção):
    APP_SEGREDO        assina os tokens (32+ caracteres). Sem ela, um segredo novo é criado a cada partida e os logins caem ao reiniciar.
    APP_SENHA_ADMIN    senha do usuário "admin" (10+ caracteres). Sem ela, uma senha aleatória é criada e mostrada UMA vez.
    APP_BANCO          caminho do arquivo SQLite (padrão: dados.db ao lado deste arquivo).
O servidor escuta só em 127.0.0.1. Para outras máquinas, coloque HTTPS na frente (proxy) e revise a segurança antes.
Copyright (c) {ano} {empresa}
"""
import os
import secrets
from pathlib import Path

import uvicorn
from agfsdev.acesso import Auditoria, Perfis
from agfsdev.api import GestorUsuarios, criar_app
from agfsdev.banco import Banco, ErroDeDados, Repositorio

PASTA = Path(__file__).parent
banco = Banco(os.environ.get("APP_BANCO", str(PASTA / "dados.db")))
repo = Repositorio(banco, "{tabela}", {{{colunas}}}, obrigatorias=["{campos[0]}"])
repo.criar_tabela()
perfis = Perfis({{"admin": ["*"], "consulta": ["{tabela}.ler"]}})
usuarios = GestorUsuarios(banco, segredo=os.environ.get("APP_SEGREDO") or secrets.token_urlsafe(32), perfis=perfis)
try:
    senha = os.environ.get("APP_SENHA_ADMIN")
    gerada = senha is None
    senha = senha or secrets.token_urlsafe(14)
    usuarios.criar("admin", senha, "admin")
    if gerada:
        print("Usuário admin criado. Senha (aparece só agora):", senha)
except ErroDeDados as erro:
    if "já existe" not in str(erro).lower():
        raise
app = criar_app([repo], titulo="{nome}", usuarios=usuarios, auditoria=Auditoria(str(PASTA / "auditoria.db")))

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
'''


def _frontend(nome: str, empresa: str, ano: int, modulo: str) -> str:
    return f'''"""Abre a janela QML de {nome}. Rode:  python Frontend/main.py [http://127.0.0.1:8000]
Copyright (c) {ano} {empresa}"""
import sys
from pathlib import Path

from agfsdev.qt import qml
from agfsdev.qt.qml import ModeloAPI, ModeloLista  # noqa: F401  (registra os tipos no QML)

if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    sys.exit(qml.executar_qml(str(Path(__file__).parent), "{modulo}", "Main", nome_app="{nome}", organizacao="{empresa}",
                              propriedades={{"urlApi": url}}))
'''


def _android(nome: str) -> str:
    return f"""# Android ({nome})

NÃO testado em aparelho nem em emulador. Roteiro do Qt for Python (confira a documentação oficial da sua versão do PySide6):

1. Baixe os pacotes do PySide6 para Android com o qtpip:  `qtpip download PySide6 --android --arch aarch64`
2. Dentro da pasta Frontend, rode:
   `pyside6-android-deploy --name "{nome}" --wheel-pyside=<caminho do wheel do PySide6> --wheel-shiboken=<caminho do wheel do shiboken>`
3. O APK sai na pasta do projeto. Instale no aparelho e teste.

Atenção:
- O Android recente bloqueia endereços http sem criptografia: coloque a API atrás de HTTPS.
- O app Android precisa levar a AGFSDev junto (a pasta agfsdev). Ela ainda não está no PyPI.
- O servidor (Backend) roda em outra máquina, não dentro do celular.
"""


def _readme(nome: str, empresa: str, ano: int, modulo: str, pacote: str) -> str:
    return f"""# {nome}

Projeto Qt Quick (QML) criado com o agfs-novo --qml (AGFSDev, licença MIT). Copyright (c) {ano} {empresa}.

## Estrutura (padrão do Qt for Python)
- `Backend/`: API REST (AGFSDev) com SQLite, login por usuário e auditoria.
- `Frontend/`: janela em QML. O módulo `{modulo}` tem `qmldir` e as telas. Os dados vêm do `ModeloAPI` (AGFSDev).
- `{pacote}.pyproject`: lista de arquivos do projeto. Ao criar um arquivo novo, acrescente-o aqui.

## Como rodar
1. `pip install -e "./agfsdev[api]"` e `pip install -r requirements.txt`
2. Terminal 1: `python Backend/main.py` (anote a senha do admin mostrada na primeira vez).
3. Terminal 2: `python Frontend/main.py`

## O que NÃO foi testado
- Aparelho Android, emulador e instalador (veja `scripts/implantar_android.md`).
- HTTPS, proxy e muitos acessos ao mesmo tempo. Só o SQLite é suportado.
- Esta estrutura foi verificada carregando o QML sem janela (modo offscreen) e com a API em memória.
"""


def criar_projeto_qml(nome: str, destino: str = ".", empresa: str = "Minha Software House", tabela: str = "clientes",
                      campos: tuple | list = ("nome",)) -> str:
    """Cria um projeto Qt Quick (QML) com Frontend e Backend, no padrão do Qt for Python.

    Pasta criada:
        <nome>.pyproject          lista de arquivos do projeto (usada pelo pyside6-project e pelo pyside6-deploy)
        requirements.txt          dependências
        Backend/main.py           servidor da API (SQLite local, login por usuário, auditoria)
        Frontend/main.py          abre a janela QML
        Frontend/<Modulo>/        Main.qml, LoginPainel.qml, ListaView.qml, FormularioDialog.qml e qmldir
        scripts/                  implantação para desktop e Android (comandos do Qt)
    Não foi testado em aparelho Android nem gerado instalador: veja o README criado.
    """
    if not re.fullmatch(r"[\w .&-]{1,60}", nome):
        raise ValueError("Nome do app: use letras, números, espaço, ponto, & e hífen (até 60 caracteres).")
    ident = re.compile(r"[a-z_][a-z0-9_]{0,62}")
    campos = list(campos)
    if not ident.fullmatch(tabela) or not campos or not all(ident.fullmatch(c) for c in campos):
        raise ValueError("Tabela e campos devem ser nomes em minúsculas, números e _ (começando por letra).")
    if len(set(campos)) != len(campos) or "id" in campos:
        raise ValueError("Campos repetidos ou o campo reservado 'id'.")
    if re.search(r'["\\\n\r]', empresa) or "{" in empresa:
        raise ValueError("O nome da empresa não pode ter aspas, barra invertida, chaves nem quebra de linha.")
    pasta = Path(destino) / nome_pasta(nome)
    if pasta.exists():
        raise FileExistsError(f"A pasta {pasta} já existe.")
    modulo = nome_modulo(nome)
    pacote = nome_pasta(nome)
    ano = date.today().year
    arquivos = {
        "Backend/main.py": _backend(nome, empresa, ano, tabela, campos),
        "Frontend/main.py": _frontend(nome, empresa, ano, modulo),
        f"Frontend/{modulo}/qmldir": f"module {modulo}\nMain 1.0 Main.qml\nLoginPainel 1.0 LoginPainel.qml\nListaView 1.0 ListaView.qml\n"
                                      "FormularioDialog 1.0 FormularioDialog.qml\n",
        f"Frontend/{modulo}/Main.qml": _qml_main(nome, tabela, campos),
        f"Frontend/{modulo}/LoginPainel.qml": QML_LOGIN,
        f"Frontend/{modulo}/ListaView.qml": _qml_lista(campos),
        f"Frontend/{modulo}/FormularioDialog.qml": _qml_formulario(campos),
        "requirements.txt": "# AGFSDev ainda não está no PyPI: instale a pasta agfsdev do zip com  pip install -e \"./agfsdev[api]\"\n"
                            "PySide6\nuvicorn\nfastapi\n",
        "scripts/implantar_desktop.sh": "#!/usr/bin/env sh\n# Gera o executável de desktop com o pyside6-deploy (precisa de PySide6 e Nuitka instalados).\n"
                                        f'set -e\ncd "$(dirname "$0")/../Frontend"\npyside6-deploy --name "{nome}" main.py\n',
        "scripts/implantar_android.md": _android(nome),
        "README.md": _readme(nome, empresa, ano, modulo, pacote),
    }
    pasta.mkdir(parents=True)
    for rel, texto in arquivos.items():
        alvo = pasta / rel
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text(texto, encoding="utf-8")
    (pasta / "scripts" / "implantar_desktop.sh").chmod(0o755)
    lista = sorted(r for r in arquivos if r.endswith((".py", ".qml", "qmldir", "requirements.txt")))
    (pasta / f"{pacote}.pyproject").write_text(json.dumps({"files": lista}, indent=4) + "\n", encoding="utf-8")
    return str(pasta)
