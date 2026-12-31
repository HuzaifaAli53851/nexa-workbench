"""Phase 3 views of the intermediate representation: SDD Rules, Annotated Parse Tree, Three-Address Code.

Display only. The SDD is nexa/ir/sdd.py, the attribute values and evaluation order come from
nexa/ir/annotate.py, and the instructions from nexa/ir/tac.py, all through nexa/workbench.py.
"""
from __future__ import annotations

import html

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QFileDialog, QGraphicsItem, QGraphicsRectItem,
                               QHeaderView,
                               QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsView, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QSplitter, QStackedWidget, QTabWidget, QTextBrowser,
                               QTreeWidget, QTreeWidgetItem, QTreeWidgetItemIterator, QVBoxLayout, QWidget)

from .. import workbench as wb
from ..ir import sdd as S
from . import theme
from .widgets import SimpleTableModel, fit_columns, make_table_view, tooltip_clear_button

KIND_NAME = {"S": "synthesized", "I": "inherited", "local": "rule-local", "lexer": "from the lexer",
             "table": "symbol table"}


def _row(*widgets, stretch_at: int | None = None) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(8)
    for i, x in enumerate(widgets):
        lay.addWidget(x)
        if stretch_at is not None and i == stretch_at:
            lay.addStretch(1)
    return w


def placeholder(text: str = "") -> QLabel:
    w = QLabel(text)
    w.setObjectName("placeholder")
    w.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
    w.setWordWrap(True)
    w.setFont(theme.ui_font(12))
    return w


# ====================================================================== SDD Rules
class SddRulesView(QWidget):
    """Production | Semantic rules | Attribute kinds, with a search box. highlight() marks the
    production used by the node selected in the Annotated Parse Tree tab."""

    HEADERS = ["#", "Production", "Semantic rules", "Attribute kinds (S / I)"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search productions and rules, e.g. ArithTail, jump(, .next")
        self.search.setClearButtonEnabled(True)
        tooltip_clear_button(self.search)
        self.search.textChanged.connect(self._fill)
        self.count = QLabel()
        self.count.setObjectName("muted")
        self.table = make_table_view(stretch_last=False)
        self.table.setWordWrap(True)
        self.table.setFont(theme.ui_font(theme.TABLE_FONT_SIZE))
        self.table.horizontalHeader().sectionResized.connect(lambda *_: self.table.resizeRowsToContents())
        self.entries: list[S.Entry] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(_row(self.search, self.count))
        lay.addWidget(self.table, 1)
        self.highlighted: S.Entry | None = None
        self._fill()

    def _fill(self) -> None:
        text = self.search.text().strip()
        self.entries = S.find(text) if text else S.entries()
        rows = [[str(e.index), e.head, e.rules_text, e.kinds_text.replace("; ", "\n")] for e in self.entries]
        hl = {i: QColor(theme.ACCENT_BG) for i, e in enumerate(self.entries) if e is self.highlighted}
        self.table.setModel(SimpleTableModel(self.HEADERS, rows, row_colors=hl))
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(2, QHeaderView.Stretch)        # the rules take the free width
        self.table.setColumnWidth(0, 40)
        self.table.setColumnWidth(1, 220)
        self.table.setColumnWidth(3, 190)
        self.table.resizeRowsToContents()
        total = len(S.entries())
        self.count.setText(f"{len(self.entries)} of {total} productions" if text else f"{total} productions")

    def highlight(self, entry: S.Entry | None) -> None:
        """Mark (and scroll to) the production of the selected annotated node."""
        self.highlighted = entry
        if entry is not None and entry not in self.entries:
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
        self._fill()
        if entry is not None and entry in self.entries:
            row = self.entries.index(entry)
            self.table.selectRow(row)
            self.table.scrollTo(self.table.model().index(row, 0), QAbstractItemView.PositionAtCenter)


# ====================================================================== the annotated parse tree diagram
BOX_W, GAP_X, LEVEL_H = 168, 14, 96
C_NODE_FILL, C_NODE_LINE = QColor("#EEF2FF"), QColor("#94A3B8")
C_TERM_FILL = QColor("#F1F5F9")
C_SEL_FILL, C_SEL_LINE = QColor(theme.ACCENT_BG), QColor(theme.ACCENT)


class _NodeBox(QGraphicsRectItem):
    def __init__(self, node, attr_lines: list[str], height: float):
        super().__init__(0, 0, BOX_W, height)
        self.node = node
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setCursor(Qt.PointingHandCursor)
        title = QGraphicsSimpleTextItem(node.label if not node.is_terminal else f"{node.symbol} {node.token.lexeme}",
                                        self)
        f = theme.ui_font(10, bold=True)
        title.setFont(f)
        title.setBrush(QBrush(QColor(theme.PRIMARY)))
        title.setPos(6, 4)
        self._title = title
        body = QGraphicsSimpleTextItem("\n".join(attr_lines), self)
        body.setFont(theme.code_font(9))
        body.setBrush(QBrush(QColor(theme.SUCCESS)))
        body.setPos(6, 24)
        tip = [node.label] + [f"{a} = {v}   [{KIND_NAME.get(k, k)}]  {r}" for a, v, k, r in node.details()]
        self.setToolTip("\n".join(tip))
        self.paint_selected(False)

    def paint_selected(self, on: bool) -> None:
        self.setBrush(QBrush(C_SEL_FILL if on else (C_TERM_FILL if self.node.is_terminal else C_NODE_FILL)))
        self.setPen(QPen(C_SEL_LINE if on else C_NODE_LINE, 2.4 if on else 1.2))

    def itemChange(self, change, value):            # noqa: N802 (Qt name)
        if change == QGraphicsItem.ItemSelectedHasChanged:
            self.paint_selected(bool(value))
        return super().itemChange(change, value)


def _short_attrs(node, width: int = 22, lines: int = 3) -> list[str]:
    out = []
    for k, v in node.shown_attrs():
        if node.is_terminal and k == "lexeme":
            continue
        s = f"{k}={v}"
        out.append(s if len(s) <= width else s[:width - 1] + "…")
    if len(out) > lines:
        out = out[:lines - 1] + [f"+{len(out) - lines + 1} more"]
    return out


class AnnotatedDiagram(QGraphicsView):
    """The annotated parse tree drawn top-down: each box shows a node and its attribute values."""
    node_clicked = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setMinimumHeight(400)
        self.boxes: dict[int, _NodeBox] = {}
        self.scene().selectionChanged.connect(self._selection)
        self._quiet = False

    def set_tree(self, root, hide_epsilon: bool, only_with_attrs: bool) -> None:
        scene = self.scene()
        self._quiet = True
        scene.clear()
        self.boxes = {}
        self._quiet = False
        if root is None:
            return
        next_x = [0.0]
        pen = QPen(QColor("#CBD5E1"), 1.2)

        def place(n, depth: int):
            kids = n.shown_children(hide_epsilon, only_with_attrs)
            centers = [place(c, depth + 1) for c in kids]
            if centers:
                x = (centers[0][0] + centers[-1][0]) / 2
            else:
                x = next_x[0] + BOX_W / 2
                next_x[0] += BOX_W + GAP_X
            lines = _short_attrs(n)
            box = _NodeBox(n, lines, 26 + 15 * len(lines))
            box.setPos(x - BOX_W / 2, depth * LEVEL_H)
            box.setZValue(2)
            scene.addItem(box)
            self.boxes[n.uid] = box
            bottom = depth * LEVEL_H + box.rect().height()
            for cx, top in centers:
                scene.addLine(x, bottom, cx, top, pen).setZValue(1)
            return x, depth * LEVEL_H

        place(root, 0)
        scene.setSceneRect(scene.itemsBoundingRect().adjusted(-20, -20, 20, 20))
        self.fit()

    def _selection(self) -> None:
        if self._quiet:
            return
        sel = [i for i in self.scene().selectedItems() if isinstance(i, _NodeBox)]
        if sel:
            self.node_clicked.emit(sel[0].node)

    def select_node(self, node) -> None:
        box = self.boxes.get(node.uid) if node is not None else None
        self._quiet = True
        self.scene().clearSelection()
        if box is not None:
            box.setSelected(True)
            self.centerOn(box)
        self._quiet = False

    def zoom(self, factor: float) -> None:
        self.scale(factor, factor)

    def fit(self) -> None:
        rect = self.scene().itemsBoundingRect()
        if rect.isEmpty():
            return
        self.fitInView(rect.adjusted(-20, -20, 20, 20), Qt.KeepAspectRatio)
        if self.transform().m11() < 0.12:                  # a big tree: keep the boxes readable, scroll instead
            self.resetTransform()
            self.scale(0.12, 0.12)
            self.centerOn(rect.center().x(), rect.top())

    def export_png(self, path: str, max_side: int = 16000) -> bool:
        rect = self.scene().itemsBoundingRect().adjusted(-20, -20, 20, 20)
        scale = min(2.0, max_side / max(rect.width(), rect.height(), 1))
        img = QImage(int(rect.width() * scale), int(rect.height() * scale), QImage.Format_ARGB32)
        img.fill(QColor("white"))
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        self.scene().render(p, QRectF(img.rect()), rect)
        p.end()
        return img.save(path)

    def wheelEvent(self, event) -> None:                    # noqa: N802
        if event.modifiers() & Qt.ControlModifier:
            self.zoom(1.15 if event.angleDelta().y() > 0 else 1 / 1.15)
            event.accept()
        else:
            super().wheelEvent(event)


# ====================================================================== Annotated Parse Tree tab
class AnnotatedTreeView(QWidget):
    """Sub-views Tree | Diagram | Evaluation order over one annotation, with shared filters."""
    node_selected = Signal(object)              # an ANode (its production is highlighted in SDD Rules)

    TREE, DIAGRAM, ORDER = 0, 1, 2

    def __init__(self, parent=None):
        super().__init__(parent)
        self.annotation = None
        self.hide_eps = QCheckBox("Hide ε nodes")
        self.hide_eps.setChecked(True)
        self.hide_eps.setToolTip("Hide the ε leaves of empty productions (Tail -> ε, ...)")
        self.only_attrs = QCheckBox("Hide nodes without attributes")
        self.only_attrs.setToolTip("Hides ε, keywords and punctuation; their children move up")
        for c in (self.hide_eps, self.only_attrs):
            c.toggled.connect(self._refill)
        self.zoom_out, self.zoom_in = QPushButton("−"), QPushButton("+")
        self.fit_button, self.export_button = QPushButton("Fit"), QPushButton("Export PNG…")
        for b, tip in ((self.zoom_out, "Zoom out (Ctrl+wheel)"), (self.zoom_in, "Zoom in (Ctrl+wheel)"),
                       (self.fit_button, "Show the whole tree"), (self.export_button, "Save the diagram as a PNG")):
            b.setToolTip(tip)
        self.zoom_out.setFixedWidth(34)
        self.zoom_in.setFixedWidth(34)
        self.info = QLabel()
        self.info.setObjectName("muted")
        self.diagram_buttons = [self.zoom_out, self.zoom_in, self.fit_button, self.export_button]

        # Tree: the tree | the selected node's attributes and rules
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Node", "Attributes", "Line"])
        self.tree.setIndentation(12)                  # Expr -> OrExpr -> ... -> Primary chains are deep
        self.tree.setColumnWidth(0, 430)
        self.tree.setColumnWidth(1, 380)
        self.tree.setFont(theme.ui_font(theme.TABLE_FONT_SIZE))
        self.tree.currentItemChanged.connect(self._tree_picked)
        self.details = QTextBrowser()
        self.details.setFont(theme.ui_font(theme.EXPLAIN_FONT_SIZE))
        self.details.setPlaceholderText("Click a node to see its attributes and the rules that set them.")
        tree_page = QSplitter(Qt.Horizontal)
        tree_page.addWidget(self.tree)
        tree_page.addWidget(self.details)
        tree_page.setStretchFactor(0, 5)
        tree_page.setStretchFactor(1, 2)
        tree_page.setChildrenCollapsible(False)

        self.diagram = AnnotatedDiagram()
        self.diagram.node_clicked.connect(self.select_node)
        self.zoom_out.clicked.connect(lambda: self.diagram.zoom(1 / 1.25))
        self.zoom_in.clicked.connect(lambda: self.diagram.zoom(1.25))
        self.fit_button.clicked.connect(self.diagram.fit)
        self.export_button.clicked.connect(self._export)

        self.order = make_table_view()
        self.order.setFont(theme.ui_font(theme.TABLE_FONT_SIZE))
        self.order.clicked.connect(self._order_picked)

        self.views = QTabWidget()
        self.views.setDocumentMode(True)
        self.views.addTab(tree_page, "Tree")
        self.views.addTab(self.diagram, "Diagram")
        self.views.addTab(self.order, "Evaluation order")
        self.views.currentChanged.connect(self._view_changed)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(_row(self.hide_eps, self.only_attrs, self.info, *self.diagram_buttons, stretch_at=2))
        lay.addWidget(self.views, 1)
        self.items: dict[int, QTreeWidgetItem] = {}
        self._diagram_stale = True
        self._view_changed(0)

    # ---------------------------------------------------------------- filling
    def set_annotation(self, annotation) -> None:
        self.annotation = annotation
        self._refill()
        steps = annotation.steps if annotation is not None else []
        rows = [[str(s.n), s.node.symbol, s.attr, s.value_text, KIND_NAME.get(s.rule.kind if s.rule else "", "lexer")
                 if s.rule else ("symbol table" if s.attr == "entry" else "from the lexer"), s.rule_text]
                for s in steps]
        self.order.setModel(SimpleTableModel(["#", "Node", "Attribute", "Value", "Kind", "Rule"], rows))
        fit_columns(self.order)
        self.views.setTabText(self.ORDER, f"Evaluation order ({len(steps)})")
        self.info.setText(f"{sum(1 for _ in annotation.root.walk())} nodes, {len(steps)} attribute evaluations"
                          if annotation is not None else "")

    def _refill(self) -> None:
        self.tree.clear()
        self.items = {}
        self.details.clear()
        ann = self.annotation
        if ann is None:
            self.diagram.set_tree(None, True, False)
            return
        hide, only = self.hide_eps.isChecked(), self.only_attrs.isChecked()
        navy, green, muted = QColor(theme.PRIMARY), QColor(theme.SUCCESS), QColor(theme.MUTED)

        def add(parent, n):
            item = QTreeWidgetItem([n.label, n.attr_text(), str(n.line) if n.line else ""])
            item.setData(0, Qt.UserRole, n.uid)
            item.setForeground(0, muted if n.is_terminal or n.is_epsilon else navy)
            item.setForeground(1, green)
            item.setForeground(2, muted)
            item.setToolTip(1, n.attr_text())
            self.items[n.uid] = item
            (parent.addChild if isinstance(parent, QTreeWidgetItem) else parent.addTopLevelItem)(item)
            for c in n.shown_children(hide, only):
                add(item, c)

        add(self.tree, ann.root)
        self.tree.expandAll()
        self.nodes = {n.uid: n for n in ann.root.walk()}
        self._diagram_stale = True
        if self.views.currentIndex() == self.DIAGRAM:
            self._build_diagram()

    def _build_diagram(self) -> None:
        root = self.annotation.root if self.annotation is not None else None
        self.diagram.set_tree(root, self.hide_eps.isChecked(), self.only_attrs.isChecked())
        self._diagram_stale = False

    def _view_changed(self, index: int) -> None:
        for b in self.diagram_buttons:
            b.setVisible(index == self.DIAGRAM)
        for c in (self.hide_eps, self.only_attrs):
            c.setVisible(index != self.ORDER)
        self.info.setVisible(index != self.DIAGRAM)          # room for the zoom buttons
        if index == self.DIAGRAM and self._diagram_stale:
            self._build_diagram()

    # ---------------------------------------------------------------- selection
    def select_node(self, node) -> None:
        """Select `node` in every view, show its details and tell the panel (SDD highlight, source line)."""
        if node is None:
            return
        item = self.items.get(node.uid)
        if item is not None:
            if self.tree.currentItem() is not item:
                self.tree.blockSignals(True)
                self.tree.setCurrentItem(item)
                self.tree.blockSignals(False)
            self.tree.scrollToItem(item)
            bar = self.tree.horizontalScrollBar()             # bring the indented node name into view
            bar.setValue(bar.value() + self.tree.visualItemRect(item).left() - 40)
        if not self._diagram_stale:
            self.diagram.select_node(node)
        self.details.setHtml(self.details_html(node))
        self.node_selected.emit(node)

    @staticmethod
    def details_html(node) -> str:
        e = node.entry
        head = f"<b>{html.escape(node.label)}</b>"
        if e is not None:
            head += f"<br><span style='color:{theme.MUTED}'>production {e.index}: {html.escape(e.head)}</span>"
        rows = "".join(
            f"<p style='margin-top:10px'><b>.{html.escape(a)}</b> = <span style='color:{theme.SUCCESS}'>"
            f"{html.escape(v)}</span> &nbsp;<span style='color:{theme.MUTED}'>({KIND_NAME.get(k, k)})</span><br>"
            f"<span style='color:{theme.TEXT}'>{html.escape(r)}</span></p>"
            for a, v, k, r in node.details())
        return f"{head}{rows}"

    def _tree_picked(self, item, _prev=None) -> None:
        if item is not None and self.annotation is not None:
            self.select_node(self.nodes.get(item.data(0, Qt.UserRole)))

    def _order_picked(self, index) -> None:
        if index.isValid() and self.annotation is not None:
            self.select_node(self.annotation.steps[index.row()].node)

    def _export(self) -> None:
        name, _ = QFileDialog.getSaveFileName(self, "Export the annotated parse tree", "annotated_parse_tree.png",
                                              "PNG image (*.png)")
        if name:
            self.diagram.export_png(name)


# ====================================================================== Three-Address Code tab
class TacView(QWidget):
    """Numbered instructions grouped by source line. Clicking one highlights its line in the editor;
    moving the editor's cursor selects that line's instructions."""
    line_picked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.info = QLabel()
        self.info.setObjectName("muted")
        self.copy_button = QPushButton("Copy")
        self.copy_button.setToolTip("Copy the code to the clipboard")
        self.export_button = QPushButton("Export .txt…")
        self.export_button.setToolTip("Save the code as a text file")
        self.copy_button.clicked.connect(self.copy)
        self.export_button.clicked.connect(self._export)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["#", "Label", "Instruction", "Line"])
        self.tree.setRootIsDecorated(False)
        self.tree.setFont(theme.code_font(theme.CODE_FONT_SIZE))
        self.tree.setColumnWidth(0, 60)
        self.tree.setColumnWidth(1, 80)
        self.tree.setColumnWidth(2, 360)
        self.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.tree.itemClicked.connect(self._clicked)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(_row(self.info, self.copy_button, self.export_button, stretch_at=0))
        lay.addWidget(self.tree, 1)
        self.text = ""
        self._emitting = False

    def set_program(self, program, source: str, title: str = "") -> None:
        self.tree.clear()
        if program is None:
            self.text = ""
            self.info.setText("")
            return
        self.text = wb.tac_export_text(program, source, title)
        muted, navy = QColor(theme.MUTED), QColor(theme.PRIMARY)
        bold = QFont(theme.code_font(theme.CODE_FONT_SIZE))
        bold.setItalic(True)
        for g in wb.tac_groups(program, source):
            head = QTreeWidgetItem([f"line {g.line}:  {g.source}"])
            head.setForeground(0, muted)
            head.setFont(0, bold)
            head.setData(0, Qt.UserRole, g.line)
            self.tree.addTopLevelItem(head)
            head.setFirstColumnSpanned(True)          # only works once the item is in the tree
            for k, labels, instr, line in g.rows:
                it = QTreeWidgetItem([str(k) if k else "", labels, instr, str(line)])
                it.setData(0, Qt.UserRole, line)
                it.setForeground(0, muted)
                it.setForeground(1, QColor(theme.ACCENT))
                it.setForeground(2, navy)
                it.setForeground(3, muted)
                self.tree.addTopLevelItem(it)
        self.info.setText(f"{program.summary}; click an instruction to see its source line")

    def instruction_items(self):
        it = QTreeWidgetItemIterator(self.tree)
        while it.value():
            item = it.value()
            if item.text(2):                           # an instruction (not a line heading or the last label)
                yield item
            it += 1

    def show_line(self, line: int) -> None:
        """The editor's cursor is on `line`: select the instructions that come from it."""
        if self._emitting:
            return
        self.tree.clearSelection()
        first = None
        for item in self.instruction_items():
            if item.data(0, Qt.UserRole) == line:
                item.setSelected(True)
                first = first or item
        if first is not None:
            self.tree.scrollToItem(first)

    def selected_lines(self) -> list[int]:
        return sorted({i.data(0, Qt.UserRole) for i in self.tree.selectedItems() if i.text(2)})

    def _clicked(self, item, _col=0) -> None:
        line = item.data(0, Qt.UserRole)
        if line:
            self._emitting = True
            try:
                self.line_picked.emit(line)
            finally:
                self._emitting = False

    def copy(self) -> None:
        QApplication.clipboard().setText(self.text)

    def export(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.text + "\n")

    def _export(self) -> None:
        name, _ = QFileDialog.getSaveFileName(self, "Export the three-address code", "program.tac.txt",
                                              "Text (*.txt)")
        if name:
            self.export(name)


class Blockable(QStackedWidget):
    """A tab that shows a view, or a sentence saying why it is empty."""

    def __init__(self, view: QWidget, parent=None):
        super().__init__(parent)
        self.reason = placeholder()
        self.view = view
        self.addWidget(self.reason)
        self.addWidget(view)

    def block(self, why: str | None) -> None:
        self.reason.setText(why or "")
        self.setCurrentIndex(0 if why else 1)

    @property
    def blocked(self) -> bool:
        return self.currentIndex() == 0
