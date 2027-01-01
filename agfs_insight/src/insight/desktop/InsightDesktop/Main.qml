import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import AGFSDev

ApplicationWindow {
    id: janela
    width: 980
    height: 640
    visible: true
    title: "AGFS Insight"

    // O endereço da API vem do Python (propriedade de contexto "urlApi").
    ModeloAPI { id: lancamentos; baseUrl: urlApi; tabela: "lancamentos"; campos: ["data", "tipo", "categoria", "valor", "descricao"] }
    ModeloAPI { id: indicadores; baseUrl: urlApi; tabela: "indicadores"; campos: ["codigo", "nome", "area", "unidade", "status"] }
    ModeloAPI { id: metas; baseUrl: urlApi; tabela: "metas"; campos: ["indicador", "periodo", "valor", "status"] }

    // Um só login para os três modelos.
    Connections {
        target: lancamentos
        function onSessaoMudou() {
            if (lancamentos.logado) {
                indicadores.usarSessao(lancamentos)
                metas.usarSessao(lancamentos)
                lancamentos.carregarPagina(0)
                indicadores.carregarPagina(0)
                metas.carregarPagina(0)
            } else {
                indicadores.sair()
                metas.sair()
            }
        }
    }

    StackLayout {
        anchors.fill: parent
        currentIndex: lancamentos.logado ? 1 : 0

        LoginPainel { modelo: lancamentos }

        ColumnLayout {
            spacing: 0
            ToolBar {
                Layout.fillWidth: true
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 12
                    anchors.rightMargin: 12
                    Label { text: "AGFS Insight · " + lancamentos.usuario; font.bold: true; Layout.fillWidth: true; textFormat: Text.PlainText }
                    ToolButton { text: "Sair"; onClicked: lancamentos.sair() }
                }
            }
            TabBar {
                id: abas
                Layout.fillWidth: true
                TabButton { text: "Lançamentos" }
                TabButton { text: "Indicadores" }
                TabButton { text: "Metas" }
            }
            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: abas.currentIndex
                TabelaPagina {
                    modelo: lancamentos
                    titulos: ["Data", "Tipo", "Categoria", "Valor", "Descrição"]
                    larguras: [110, 90, 170, 120, 400]
                    campoNumerico: "valor"
                    permiteNovo: true
                }
                TabelaPagina {
                    modelo: indicadores
                    titulos: ["Código", "Nome", "Área", "Unidade", "Status"]
                    larguras: [130, 330, 150, 100, 120]
                }
                TabelaPagina {
                    modelo: metas
                    titulos: ["Indicador", "Período", "Valor", "Status"]
                    larguras: [200, 120, 150, 150]
                    campoNumerico: "valor"
                }
            }
        }
    }
}
