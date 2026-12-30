"""Symbol Table tab: scope tree (left) + symbol table (right). Display only: the table comes from
nexa/semantic (workbench.run -> RunResult.semantic)."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QSplitter, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from ..semantic.analyzer import SemanticResult
from ..semantic.symbols import TABLE_HEADERS, Scope, Symbol, symbol_row
from .widgets import SimpleTableModel, fit_columns, make_table_view


class SymbolTableView(QWidget):
    # (line, col, length) of the declaration and of every use of the clicked symbol
    symbol_picked = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result: SemanticResult | None = None
        self.shown: list[Symbol] = []
        self._scope_of_item: dict[int, Scope] = {}

        self.scope_tree = QTreeWidget()
        self.scope_tree.setHeaderLabels(["Scope", "Level"])
        self.scope_tree.setColumnWidth(0, 175)
        self.scope_tree.setToolTip("Click a scope to show only the symbols declared in it and in its inner scopes")
        self.scope_tree.currentItemChanged.connect(self._scope_clicked)

        self.caption = QLabel()
        self.caption.setObjectName("sectionNote")
        self.table = make_table_view()
        self.table.setWordWrap(True)
        self.table.setToolTip("Click a row to highlight its declaration and every use in the editor")
        legend = QLabel("Used at: r = read, w = write, call = called.  Init: given a value where it is declared.")
        legend.setObjectName("sectionNote")
        legend.setWordWrap(True)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.caption)
        rl.addWidget(self.table, 1)
        rl.addWidget(legend)
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.scope_tree)
        split.addWidget(right)
        split.setSizes([215, 1000])
        split.setStretchFactor(1, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(split)

    # ------------------------------------------------------------------ update
    def set_result(self, result: SemanticResult | None) -> None:
        self.result = result
        self.scope_tree.blockSignals(True)
        self.scope_tree.clear()
        self._scope_of_item = {}
        if result is not None:
            self._add_scope(self.scope_tree, result.table.global_scope)
            self.scope_tree.expandAll()
            self.scope_tree.setCurrentItem(self.scope_tree.topLevelItem(0))
        self.scope_tree.blockSignals(False)
        self.show_scope(result.table.global_scope if result else None)

    def _add_scope(self, parent, scope: Scope) -> None:
        n = len(scope.symbols)
        item = QTreeWidgetItem([f"{scope.name}  ({n})", str(scope.level)])
        item.setToolTip(0, scope.path)
        self._scope_of_item[id(item)] = scope
        item.setData(0, Qt.UserRole, id(item))
        if isinstance(parent, QTreeWidgetItem):
            parent.addChild(item)
        else:
            parent.addTopLevelItem(item)
        for c in scope.children:
            self._add_scope(item, c)

    def show_scope(self, scope: Scope | None) -> None:
        """Fill the table with the symbols of a scope and of its inner scopes (all of them for global)."""
        self.shown = self.result.table.symbols(scope) if (self.result and scope) else []
        self.table.setModel(SimpleTableModel(TABLE_HEADERS, [symbol_row(s) for s in self.shown]))
        fit_columns(self.table)
        self.table.selectionModel().currentRowChanged.connect(self._row_clicked)
        if scope is None:
            self.caption.setText("")
        elif scope.parent is None:
            self.caption.setText(f"All {len(self.shown)} symbols")
        else:
            self.caption.setText(f"{len(self.shown)} symbol(s) in {scope.path}")

    @property
    def scope_names(self) -> list[str]:
        """Scope tree labels in order (for tests)."""
        out = []

        def walk(item: QTreeWidgetItem) -> None:
            out.append(item.text(0))
            for i in range(item.childCount()):
                walk(item.child(i))

        for i in range(self.scope_tree.topLevelItemCount()):
            walk(self.scope_tree.topLevelItem(i))
        return out

    def select_scope(self, name: str) -> None:
        for item in self.scope_tree.findItems("*", Qt.MatchWildcard | Qt.MatchRecursive):
            if self._scope_of_item[item.data(0, Qt.UserRole)].name == name:
                self.scope_tree.setCurrentItem(item)
                return
        raise KeyError(name)

    # ------------------------------------------------------------------ slots
    def _scope_clicked(self, current, _previous=None) -> None:
        if current is not None:
            self.show_scope(self._scope_of_item[current.data(0, Qt.UserRole)])

    def _row_clicked(self, current, _previous=None) -> None:
        if current.isValid():
            self.symbol_picked.emit(self.shown[current.row()].positions())
