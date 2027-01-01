import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: raiz
    required property var modelo

    ColumnLayout {
        anchors.centerIn: parent
        width: Math.min(parent.width - 48, 360)
        spacing: 12

        Label { text: "AGFS Insight"; font.pixelSize: 26; font.bold: true }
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
