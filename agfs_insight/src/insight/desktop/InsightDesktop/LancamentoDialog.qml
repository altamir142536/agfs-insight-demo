import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: dialogo
    objectName: "dialogo"
    required property var modelo
    title: "Novo lançamento"
    modal: true
    anchors.centerIn: parent
    width: 420
    standardButtons: Dialog.Save | Dialog.Cancel

    ColumnLayout {
        anchors.fill: parent
        spacing: 8
        TextField { id: f_data; objectName: "campo_data"; Layout.fillWidth: true; placeholderText: "Data (AAAA-MM-DD)" }
        ComboBox { id: f_tipo; objectName: "campo_tipo"; Layout.fillWidth: true; model: ["despesa", "receita"] }
        TextField { id: f_categoria; objectName: "campo_categoria"; Layout.fillWidth: true; placeholderText: "Categoria (ex.: Outros)" }
        TextField { id: f_valor; objectName: "campo_valor"; Layout.fillWidth: true; placeholderText: "Valor (use ponto: 1234.56)"; inputMethodHints: Qt.ImhFormattedNumbersOnly }
        TextField { id: f_descricao; objectName: "campo_descricao"; Layout.fillWidth: true; placeholderText: "Descrição" }
        Label { text: "O servidor confere categoria, período fechado e permissão."; color: "#555"; wrapMode: Text.WordWrap; Layout.fillWidth: true }
    }

    onAccepted: {
        modelo.adicionar({"data": f_data.text, "tipo": f_tipo.currentText, "categoria": f_categoria.text, "valor": f_valor.text, "descricao": f_descricao.text})
        f_data.text = ""; f_categoria.text = ""; f_valor.text = ""; f_descricao.text = ""
    }
    onRejected: { f_data.text = ""; f_categoria.text = ""; f_valor.text = ""; f_descricao.text = "" }
}
