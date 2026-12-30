"""Lexer DFA diagram drawn with QGraphicsView (no Graphviz, no web views).

Everything drawn here comes from nexa.lexer (TRANSITIONS / ACCEPTING /
STATE_DESCRIPTIONS) through nexa.workbench.dfa_edges(); only the positions
of the states are hand-tuned, so the picture stays readable.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QGraphicsEllipseItem, QGraphicsItem, QGraphicsPathItem,
                               QGraphicsPolygonItem, QGraphicsRectItem, QGraphicsScene,
                               QGraphicsSimpleTextItem, QGraphicsView)

from .. import workbench as wb
from ..lexer import ACCEPTING, STATE_DESCRIPTIONS, TRANSITIONS
from . import theme

R = 31  # state circle radius

# Hand-tuned layout: S0 in the centre; families with longer chains branch to the
# right (identifiers, numbers, strings, chars), the short ones to the left
# (assignment, slash/comment, delimiters, minus, error). Wide rather than tall,
# so it fits the Lexical Analysis column.
LAYOUT: dict[str, tuple[float, float]] = {
    "S0": (0, 0),
    # identifiers / keywords
    "SID": (210, -300),
    # numbers
    "SINT": (210, -160), "SDOT": (400, -160), "SDEC": (590, -160), "SBADNUM": (495, -60),
    # strings
    "SSTR": (210, 60), "SSTR_ESC": (420, 20), "SSTR_END": (420, 120),
    # characters
    "SCHAR": (210, 230), "SCHAR_ESC": (400, 300), "SCHAR_BODY": (590, 230), "SCHAR_END": (780, 230),
    # assignment
    "SASSIGN": (-210, -210), "SASSIGN_END": (-400, -210),
    # slash: terminator, or // comment
    "SSLASH": (-210, -80), "SCOMMENT": (-400, -80),
    # single characters
    "SDELIM": (-210, 40), "SOP": (-210, 140),
    # error
    "SERR": (-210, 240),
}

# white background, navy nodes/edges, the selected token's path in the accent colour, errors red
C_IDLE_FILL, C_IDLE_LINE, C_IDLE_TEXT = QColor(theme.PANEL), QColor("#CBD5E1"), QColor("#94A3B8")
C_USED_FILL, C_USED_LINE, C_USED_TEXT = QColor(theme.SELECTION), QColor(theme.PRIMARY), QColor(theme.PRIMARY)
C_ERR_FILL, C_ERR_LINE, C_ERR_TEXT = QColor(theme.ERROR_BG), QColor(theme.ERROR), QColor("#7F1D1D")
C_PATH_FILL, C_PATH_LINE, C_PATH_TEXT = QColor(theme.ACCENT_BG), QColor(theme.ACCENT), QColor("#9A3412")
# step-by-step simulation: current state = accent, states visited earlier = a lighter accent
C_SEEN_FILL, C_SEEN_LINE, C_SEEN_TEXT = QColor("#FFF7ED"), QColor("#FDBA74"), QColor("#9A3412")


class SimHighlight:
    """What the step-by-step simulation shows on the diagram."""

    def __init__(self, current: str, edge: tuple[str, str] | None = None, visited=(), stuck: bool = False):
        self.current = current
        self.edge = edge
        self.visited = set(visited)
        self.stuck = stuck


class StateNode(QGraphicsEllipseItem):
    def __init__(self, name: str):
        super().__init__(-R, -R, 2 * R, 2 * R)
        self.name = name
        self.accepting = name in ACCEPTING
        self.setZValue(2)
        self.setAcceptHoverEvents(True)
        self.inner = QGraphicsEllipseItem(-R + 5, -R + 5, 2 * R - 10, 2 * R - 10, self) \
            if self.accepting else None
        self.label = QGraphicsSimpleTextItem(name, self)
        f = QFont()
        f.setPointSizeF(7.5 if len(name) > 7 else 9.5)
        f.setBold(True)
        self.label.setFont(f)
        br = self.label.boundingRect()
        self.label.setPos(-br.width() / 2, -br.height() / 2)
        self.base_tooltip = name + ": " + STATE_DESCRIPTIONS.get(name, "")
        if self.accepting:
            produces = ACCEPTING[name]
            self.base_tooltip += f"\nAccepting state → {produces or 'comment (discarded)'}"
        self.setToolTip(self.base_tooltip)

    def paint_as(self, fill: QColor, line: QColor, text: QColor, width: float) -> None:
        self.setBrush(QBrush(fill))
        self.setPen(QPen(line, width))
        if self.inner is not None:
            self.inner.setPen(QPen(line, max(1.0, width - 0.5)))
        self.label.setBrush(QBrush(text))


class EdgeItem(QGraphicsPathItem):
    def __init__(self, edge: wb.DfaEdge, path: QPainterPath, tip: QPointF, angle: float,
                 label_pos: QPointF):
        super().__init__(path)
        self.edge = edge
        self.setZValue(1)
        self.head = QGraphicsPolygonItem(self._arrow(tip, angle), self)
        tooltip = f"{edge.src} → {edge.dst}\non: {edge.full_label}"
        self.setToolTip(tooltip)
        self.label = QGraphicsSimpleTextItem(edge.label)
        f = QFont()
        f.setPointSizeF(8.5)
        self.label.setFont(f)
        br = self.label.boundingRect()
        self.label_bg = QGraphicsRectItem(br.adjusted(-2, -1, 2, 1))
        self.label_bg.setPen(QPen(Qt.NoPen))
        self.label_bg.setBrush(QBrush(QColor(255, 255, 255, 225)))
        self.label_bg.setZValue(3)
        self.label_bg.setToolTip(tooltip)
        self.label.setParentItem(self.label_bg)
        self.label_bg.setPos(label_pos.x() - br.width() / 2, label_pos.y() - br.height() / 2)
        # how often the program took this edge (shown only for used edges)
        self.count_item = QGraphicsSimpleTextItem("", self.label_bg)
        cf = QFont()
        cf.setPointSizeF(7)
        cf.setBold(True)
        self.count_item.setFont(cf)
        self.count_item.setBrush(QBrush(QColor(theme.PRIMARY)))
        self.count_item.setPos(br.width() + 3, br.height() - 9)
        self.count_item.setVisible(False)

    def set_count(self, n: int) -> None:
        self.count_item.setText(f"×{n}")
        self.count_item.setVisible(n > 0)

    @staticmethod
    def _arrow(tip: QPointF, angle: float, size: float = 9) -> QPolygonF:
        a1, a2 = angle + math.radians(155), angle - math.radians(155)
        return QPolygonF([tip, tip + QPointF(math.cos(a1) * size, math.sin(a1) * size),
                          tip + QPointF(math.cos(a2) * size, math.sin(a2) * size)])

    def paint_as(self, color: QColor, width: float, text: QColor) -> None:
        self.setPen(QPen(color, width))
        self.head.setPen(QPen(color, 1))
        self.head.setBrush(QBrush(color))
        self.label.setBrush(QBrush(text))

    def set_shown(self, shown: bool) -> None:
        self.setVisible(shown)
        self.label_bg.setVisible(shown)


class DfaView(QGraphicsView):
    """The diagram. Call set_usage() after every lex and set_path() when a token is picked."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.scene().setBackgroundBrush(QBrush(QColor("white")))
        self.nodes: dict[str, StateNode] = {}
        self.edges: dict[tuple[str, str], EdgeItem] = {}
        self.usage = wb.DfaUsage()
        self.path: list[str] = []
        self.sim: SimHighlight | None = None
        self.only_used = False
        self._build()
        self.refresh_colors()

    # ----------------------------------------------------------- building
    def _build(self) -> None:
        sc = self.scene()
        for name in TRANSITIONS:
            x, y = LAYOUT.get(name, (900, 60 * len(self.nodes)))  # new states still appear
            node = StateNode(name)
            node.setPos(x, y)
            sc.addItem(node)
            self.nodes[name] = node
        pairs = {(e.src, e.dst) for e in wb.dfa_edges()}
        for e in wb.dfa_edges():
            item = self._make_edge(e, bend=(e.dst, e.src) in pairs and e.src != e.dst)
            sc.addItem(item)
            sc.addItem(item.label_bg)
            self.edges[(e.src, e.dst)] = item
        # start arrow into S0
        s0 = self.nodes["S0"].pos()
        start = QPainterPath(QPointF(s0.x(), s0.y() - R - 60))
        start.lineTo(s0.x(), s0.y() - R)
        # Items are constructed here and passed to addItem(): with PySide6 6.12 the
        # item returned by scene.addPath() was freed twice at exit (segfault on close).
        self.start_arrow = QGraphicsPathItem(start)
        self.start_arrow.setPen(QPen(C_USED_LINE, 2))
        self.start_arrow.setToolTip("Start state")
        sc.addItem(self.start_arrow)
        self.start_head = QGraphicsPolygonItem(EdgeItem._arrow(QPointF(s0.x(), s0.y() - R), math.pi / 2))
        self.start_head.setBrush(QBrush(C_USED_LINE))
        sc.addItem(self.start_head)
        self.start_text = QGraphicsSimpleTextItem("start")
        self.start_text.setPos(s0.x() + 6, s0.y() - R - 60)
        sc.addItem(self.start_text)
        sc.setSceneRect(sc.itemsBoundingRect().adjusted(-30, -30, 30, 30))

    def _make_edge(self, e: wb.DfaEdge, bend: bool) -> EdgeItem:
        a, b = self.nodes[e.src].pos(), self.nodes[e.dst].pos()
        if e.src == e.dst:  # self-loop above the node
            p = QPainterPath(QPointF(a.x() - 12, a.y() - R + 3))
            p.cubicTo(QPointF(a.x() - 30, a.y() - R - 42), QPointF(a.x() + 30, a.y() - R - 42),
                      QPointF(a.x() + 12, a.y() - R + 3))
            tip = QPointF(a.x() + 12, a.y() - R + 3)
            return EdgeItem(e, p, tip, math.radians(105), QPointF(a.x(), a.y() - R - 40))
        dx, dy = b.x() - a.x(), b.y() - a.y()
        dist = math.hypot(dx, dy)
        ux, uy = dx / dist, dy / dist
        nx, ny = -uy, ux                      # normal, used to bend two-way edges apart
        off = 16 if bend else 0
        start = QPointF(a.x() + ux * R + nx * off * 0.6, a.y() + uy * R + ny * off * 0.6)
        end = QPointF(b.x() - ux * R + nx * off * 0.6, b.y() - uy * R + ny * off * 0.6)
        ctrl = QPointF((a.x() + b.x()) / 2 + nx * off * 1.6, (a.y() + b.y()) / 2 + ny * off * 1.6)
        p = QPainterPath(start)
        if bend:
            p.quadTo(ctrl, end)
            angle = math.atan2(end.y() - ctrl.y(), end.x() - ctrl.x())
            label = p.pointAtPercent(0.5)
        else:
            p.lineTo(end)
            angle = math.atan2(dy, dx)
            # labels of the S0 fan sit near the target so they do not pile up at S0
            label = p.pointAtPercent(0.68 if e.src == "S0" else 0.5)
        return EdgeItem(e, p, end, angle, label)

    # ----------------------------------------------------------- state
    def set_usage(self, usage: wb.DfaUsage) -> None:
        self.usage = usage
        self.refresh_colors()

    def set_path(self, states: list[str]) -> None:
        """Show one token's path (clears the step-by-step highlight)."""
        self.path = list(states)
        if self.path:
            self.sim = None
        self.refresh_colors()

    def set_sim(self, sim: SimHighlight | None) -> None:
        """Show the simulation's current state, last edge and visited states (clears the token path)."""
        self.sim = sim
        if sim is not None:
            self.path = []
        self.refresh_colors()

    def set_only_used(self, on: bool) -> None:
        self.only_used = on
        self.refresh_colors()

    def node_color(self, name: str) -> str:
        """'stuck' | 'current' | 'visited' | 'path' | 'error' | 'used' | 'idle' (exposed for tests)."""
        if self.sim is not None:
            if name == self.sim.current:
                return "stuck" if self.sim.stuck else "current"
            if name in self.sim.visited:
                return "visited"
        if name in self.path:
            return "path"
        if name in self.usage.error_states:
            return "error"
        return "used" if name in self.usage.states else "idle"

    def refresh_colors(self) -> None:
        path_edges = set(zip(self.path, self.path[1:]))
        for name, node in self.nodes.items():
            kind = self.node_color(name)
            if kind == "stuck":
                node.paint_as(C_ERR_FILL, C_ERR_LINE, C_ERR_TEXT, 4)
            elif kind == "current":
                node.paint_as(C_PATH_FILL, C_PATH_LINE, C_PATH_TEXT, 4)
            elif kind == "visited":
                node.paint_as(C_SEEN_FILL, C_SEEN_LINE, C_SEEN_TEXT, 2)
            elif kind == "path":
                err = name in self.usage.error_states and name == self.path[-1]
                node.paint_as(C_ERR_FILL if err else C_PATH_FILL,
                              C_ERR_LINE if err else C_PATH_LINE, C_ERR_TEXT if err else C_PATH_TEXT, 3)
            elif kind == "error":
                node.paint_as(C_ERR_FILL, C_ERR_LINE, C_ERR_TEXT, 2.5)
            elif kind == "used":
                node.paint_as(C_USED_FILL, C_USED_LINE, C_USED_TEXT, 2)
            else:
                node.paint_as(C_IDLE_FILL, C_IDLE_LINE, C_IDLE_TEXT, 1.2)
            visits = self.usage.states.get(name, 0)
            node.setToolTip(node.base_tooltip + f"\nVisited {visits} time(s) by this program"
                            + ("\nA LEXICAL error stopped here" if name in self.usage.error_states else ""))
            node.setVisible(not self.only_used or name == "S0" or name in self.usage.states
                            or name in self.path or (self.sim is not None and name == self.sim.current))
        sim_edge = self.sim.edge if self.sim is not None else None
        for key, item in self.edges.items():
            item.set_count(self.usage.edges.get(key, 0))
            if key == sim_edge:
                item.paint_as(C_PATH_LINE, 4, C_PATH_TEXT)
                item.setZValue(1.6)
            elif key in path_edges:
                item.paint_as(C_PATH_LINE, 3.2, C_PATH_TEXT)
                item.setZValue(1.5)
            elif key in self.usage.edges:
                item.paint_as(C_USED_LINE, 1.8, C_USED_TEXT)
                item.setZValue(1.2)
            else:
                item.paint_as(C_IDLE_LINE, 1.0, C_IDLE_TEXT)
                item.setZValue(1)
            used = key in self.usage.edges or key in path_edges or key == sim_edge
            item.set_shown(not self.only_used or used)

    # ----------------------------------------------------------- view
    def zoom_to(self, factor: float) -> None:
        """A fixed zoom (1.0 = scene size); stops the automatic fit-on-resize."""
        self.resetTransform()
        self.scale(factor, factor)
        self.user_zoomed = True

    def center_on_state(self, name: str) -> None:
        if name in self.nodes:
            self.centerOn(self.nodes[name])

    def fit(self) -> None:
        rect = QRectF()
        for item in self.scene().items():
            if item.isVisible() and item.parentItem() is None:
                rect = rect.united(item.sceneBoundingRect())
        self.fitInView(rect.adjusted(-20, -20, 20, 20), Qt.KeepAspectRatio)

    def wheelEvent(self, event) -> None:
        if event.modifiers() & Qt.ControlModifier:
            factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
            self.scale(factor, factor)
            self.user_zoomed = True          # stop auto-fitting once the user has zoomed
            event.accept()
        else:
            super().wheelEvent(event)

    def resizeEvent(self, event) -> None:
        # Keep the whole DFA in view while the window is laid out (it is built hidden behind
        # the splash screen, so the first resize is not the final size), until the user zooms.
        super().resizeEvent(event)
        if not getattr(self, "user_zoomed", False) and self.width() > 50:
            self.fit()
