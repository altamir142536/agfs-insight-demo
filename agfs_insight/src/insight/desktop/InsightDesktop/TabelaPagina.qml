import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: raiz
    required property var modelo
    property var titulos: []
    property var larguras: []
    property string campoNumerico: ""
    property bool permiteNovo: false

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 6

        RowLayout {
            Layout.fillWidth: true
            Label {
                text: raiz.modelo.total + (raiz.modelo.total === 1 ? " registro" : " registros")
                Layout.fillWidth: true
                textFormat: Text.PlainText
            }
            Button { text: "Atualizar"; onClicked: raiz.modelo.recarregar() }
            Button { text: "Novo lançamento"; visible: raiz.permiteNovo; onClicked: dialogo.open() }
        }

        Label {
            Layout.fillWidth: true
            visible: text !== ""
            text: raiz.modelo.erro
            color: "#b3261e"
            wrapMode: Text.WordWrap
            textFormat: Text.PlainText
        }

        // Cabeçalho
        Row {
            spacing: 8
            Repeater {
                model: raiz.titulos
                Label { required property int index; required property string modelData; text: modelData; width: raiz.larguras[index]; font.bold: true; textFormat: Text.PlainText
                       horizontalAlignment: raiz.modelo.campos[index] === raiz.campoNumerico ? Text.AlignRight : Text.AlignLeft }
            }
        }

        ListView {
            id: lista
            objectName: "lista"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: raiz.modelo
            delegate: Rectangle {
                id: linha
                required property int index
                width: ListView.view.width
                height: 30
                color: index % 2 === 0 ? "#00000008" : "transparent"
                Row {
                    spacing: 8
                    anchors.verticalCenter: parent.verticalCenter
                    Repeater {
                        model: raiz.modelo.campos
                        Label {
                            required property int index
                            required property string modelData
                            property var bruto: raiz.modelo.obter(linha.index)[modelData]
                            width: raiz.larguras[index]
                            elide: Text.ElideRight
                            textFormat: Text.PlainText
                            horizontalAlignment: modelData === raiz.campoNumerico ? Text.AlignRight : Text.AlignLeft
                            text: bruto === undefined || bruto === null ? ""
                                  : modelData === raiz.campoNumerico ? Number(bruto).toLocaleString(Qt.locale("pt_BR"), "f", 2) : String(bruto)
                        }
                    }
                }
            }
            BusyIndicator { anchors.centerIn: parent; running: raiz.modelo.carregando }
        }

        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            Button { text: "Anterior"; enabled: raiz.modelo.pagina > 0; onClicked: raiz.modelo.carregarPagina(raiz.modelo.pagina - 1) }
            Label { text: "Página " + (raiz.modelo.pagina + 1) }
            Button {
                text: "Próxima"
                enabled: (raiz.modelo.pagina + 1) * 50 < raiz.modelo.total
                onClicked: raiz.modelo.carregarPagina(raiz.modelo.pagina + 1)
            }
        }
    }

    LancamentoDialog { id: dialogo; modelo: raiz.modelo }
}
