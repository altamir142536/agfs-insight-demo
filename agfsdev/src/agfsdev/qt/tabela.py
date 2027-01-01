"""Tabela de dados com busca, ordenação, exportação e totais."""
from __future__ import annotations
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, QSortFilterProxyModel
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QTableView, QPushButton, QLabel, QHeaderView, QAbstractItemView
from .. import relatorios


class ModeloDicts(QAbstractTableModel):
    """Modelo de dados do Qt para uma lista de dicionários."""
    def __init__(self, dados=None):
        super().__init__()
        self.colunas, self.linhas = [], []
        self.carregar(dados or [])

    def carregar(self, dados):
        """Troca os dados exibidos."""
        self.beginResetModel()
        dados = list(dados)
        self.colunas = list(dados[0].keys()) if dados else []
        self.linhas = dados
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        """Número de linhas."""
        return len(self.linhas)

    def columnCount(self, parent=QModelIndex()):
        """Número de colunas."""
        return len(self.colunas)

    def data(self, idx, papel=Qt.ItemDataRole.DisplayRole):
        """Valor de uma célula."""
        if not idx.isValid():
            return None
        v = self.linhas[idx.row()].get(self.colunas[idx.column()])
        if papel == Qt.ItemDataRole.DisplayRole:
            return "" if v is None else str(v)
        if papel == Qt.ItemDataRole.EditRole:
            return v
        if papel == Qt.ItemDataRole.TextAlignmentRole and isinstance(v, (int, float)):
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return None

    def headerData(self, secao, orient, papel=Qt.ItemDataRole.DisplayRole):
        """Título das colunas."""
        if papel == Qt.ItemDataRole.DisplayRole and orient == Qt.Orientation.Horizontal:
            return self.colunas[secao]
        return None


class _Filtro(QSortFilterProxyModel):
    def lessThan(self, a, b):
        """Ordena números como números e textos como textos."""
        va, vb = self.sourceModel().data(a, Qt.ItemDataRole.EditRole), self.sourceModel().data(b, Qt.ItemDataRole.EditRole)
        try:
            return va < vb
        except TypeError:
            return str(va) < str(vb)


class TabelaDados(QWidget):
    """Tabela pronta: caixa de busca, clique no cabeçalho ordena, botões de exportar para Excel, CSV e PDF.

        t = TabelaDados(); t.carregar([{'nome': 'Ana', 'valor': 10}, ...])"""

    def __init__(self, parent=None, titulo: str = "Relatório", com_exportar: bool = True):
        super().__init__(parent)
        self.titulo = titulo
        self.modelo = ModeloDicts()
        self.proxy = _Filtro()
        self.proxy.setSourceModel(self.modelo)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setFilterKeyColumn(-1)
        self.busca = QLineEdit(placeholderText="Buscar...")
        self.busca.textChanged.connect(self.proxy.setFilterFixedString)
        self.vista = QTableView()
        self.vista.setModel(self.proxy)
        self.vista.setSortingEnabled(True)
        self.vista.setAlternatingRowColors(True)
        self.vista.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.vista.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.vista.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.rotulo = QLabel("")
        topo = QHBoxLayout()
        topo.addWidget(self.busca)
        if com_exportar:
            for rot, fn in (("Excel", self.exportar_excel), ("CSV", self.exportar_csv), ("PDF", self.exportar_pdf)):
                b = QPushButton(rot)
                b.clicked.connect(lambda _=False, f=fn: f())
                topo.addWidget(b)
        lay = QVBoxLayout(self)
        lay.addLayout(topo); lay.addWidget(self.vista); lay.addWidget(self.rotulo)
        self.proxy.rowsInserted.connect(self._atualizar); self.proxy.layoutChanged.connect(self._atualizar)
        self.proxy.modelReset.connect(self._atualizar); self.busca.textChanged.connect(lambda _: self._atualizar())

    def carregar(self, dados):
        """Carrega uma lista de dicionários (ou tabela do pandas) na tela."""
        self.modelo.carregar(dados)
        self._atualizar()

    def _atualizar(self):
        self.rotulo.setText(f"{self.proxy.rowCount()} de {self.modelo.rowCount()} registros")

    def linhas_visiveis(self) -> list[dict]:
        """As linhas que passam pelo filtro, na ordem da tela."""
        return [self.modelo.linhas[self.proxy.mapToSource(self.proxy.index(i, 0)).row()] for i in range(self.proxy.rowCount())]

    def exportar_excel(self, caminho: str | None = None):
        """Exporta as linhas visíveis para Excel (pergunta onde salvar se não passar o caminho)."""
        from . import dialogos
        caminho = caminho or dialogos.salvar_arquivo("Salvar Excel", "Excel (*.xlsx)", f"{self.titulo}.xlsx", self)
        if caminho:
            relatorios.para_excel(self.linhas_visiveis(), caminho, self.titulo)
        return caminho

    def exportar_csv(self, caminho: str | None = None):
        """Exporta as linhas visíveis para CSV."""
        from . import dialogos
        caminho = caminho or dialogos.salvar_arquivo("Salvar CSV", "CSV (*.csv)", f"{self.titulo}.csv", self)
        if caminho:
            relatorios.para_csv(self.linhas_visiveis(), caminho)
        return caminho

    def exportar_pdf(self, caminho: str | None = None):
        """Exporta as linhas visíveis para PDF."""
        from . import dialogos
        caminho = caminho or dialogos.salvar_arquivo("Salvar PDF", "PDF (*.pdf)", f"{self.titulo}.pdf", self)
        if caminho:
            relatorios.tabela_para_pdf(self.linhas_visiveis(), caminho, self.titulo)
        return caminho
