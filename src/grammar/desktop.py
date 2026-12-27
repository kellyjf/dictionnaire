"""Book, hierarchy and sentence widgets for the dictionary."""
from interface_language import english_checkbox, ui
from desktop_style import caption, decorate, icon
from pdf_zoom import PdfMenu, PdfZoom
import sys, os, html, subprocess, unicodedata
from . import server as Q, prefs as P
C = Q.C

from PyQt5.QtCore import Qt, QRectF, QPointF, QUrl, QTimer, QSettings, QStringListModel
from PyQt5.QtGui import (QIcon, QBrush, QColor, QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen, QPixmap, QDesktopServices,
                         QKeySequence)
from PyQt5.QtWidgets import (QApplication, QPlainTextEdit, QAction, QToolBar, QCompleter, QMenu, QMainWindow, QWidget, QTabWidget, QSplitter, QVBoxLayout, QHBoxLayout,
                             QGraphicsView, QGraphicsScene, QGraphicsRectItem, QGraphicsSimpleTextItem,
                             QGraphicsPathItem, QTextBrowser, QTreeWidget, QTreeWidgetItem, QLineEdit, QComboBox,
                             QCheckBox, QPushButton, QLabel, QScrollArea, QSpinBox, QListWidget, QListWidgetItem,
                             QToolButton, QShortcut, QStatusBar, QSizePolicy, QHeaderView)

TREE_COLORS = {"pos": ("#2f6db5", "#eef4fc"), "verbcat": ("#8a4fb0", "#f5eefa"),
               "unit": ("#2c8a6a", "#ecf7f2"), "function": ("#c0632b", "#fcf1ea")}
REL = {"same": "traite", "defines": "définit", "narrower": "aspect", "overlaps": "recoupe", "broader": "plus large", "mentions": "index"}
CSS = """
body { font-family: -apple-system, 'Helvetica Neue', Arial; font-size: 13px; color: #1f2328; }
h2 { font-size: 17pt; margin: 2px 0 6px 0; } h3 { font-size: 10pt; color: #667085; text-transform: uppercase; margin: 14px 0 4px 0; }
.en { color: #667085; font-style: italic; font-weight: normal; }
.crumbs { color: #667085; font-size: 12px; }
.def { margin: 4px 0; } .bookdef { background: #f7f6f2; padding: 6px; margin: 6px 0; }
.src { background: #e8eefb; color: #2f5aa8; font-size: 11px; } .loc { color: #667085; font-size: 11px; }
.muted { color: #667085; } mark { background: #fff2b8; }
a { color: #2f5aa8; text-decoration: none; }
.kind { color: #667085; font-size: 10px; text-transform: uppercase; }
.pagebreak { color: #667085; font-size: 11px; border-top: 1px dashed #ccc; margin-top: 10px; }
.p-definition { background: #eef4fc; } .p-remark { background: #fbf7ea; } .p-test { background: #ecf7f2; }
.p-example_block { color: #444; font-style: italic; } .p-heading { font-weight: bold; }
"""


def fold(s):
    return "".join(ch for ch in unicodedata.normalize("NFD", s or "") if unicodedata.category(ch) != "Mn").lower()


def esc(s):
    return html.escape(str(s if s is not None else ""))


def loc(r):
    return f"p. {esc(r['printed_page'])}" if r.get("printed_page") else f"PDF p. {r.get('pdf_page')}"


# ------------------------------------------------------------------ PDF page rendering
_docs = {}


def render_page(code, pdf_page, half, hl=None, zoom=1.0, fit=None, mode="page"):
    """QPixmap of one book page (half of a spread when half is L/R), with the band hl=(y0, y1) highlighted.
    fit=(width, height) of the space available, in screen points: the page is scaled to fit it whole (mode 'page')
    or to its width (mode 'width'), then by zoom."""
    import pymupdf
    if code not in _docs:
        path = C.reference_pdf(code)
        _docs[code] = pymupdf.open(path)
    return page_pixmap(_docs[code][pdf_page - 1], half, hl, zoom, fit, mode)


def page_pixmap(page, half, hl, zoom, fit, mode):
    """Render the same indexed rectangle in both the full reader and the comparison pane."""
    import pymupdf
    W, H = page.rect.width, page.rect.height
    clip = pymupdf.Rect(0, 0, W, H)
    if half == "L":
        clip = pymupdf.Rect(0, 0, W / 2, H)
    elif half == "R":
        clip = pymupdf.Rect(W / 2, 0, W, H)
    dpr = QApplication.instance().devicePixelRatio() if QApplication.instance() else 1
    base = 1.6
    if fit and fit[0] > 50 and fit[1] > 50:
        base = fit[0] / clip.width if mode == "width" else min(fit[0] / clip.width, fit[1] / clip.height)
    scale = base * zoom * dpr
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=clip)   # clip in displayed (rotated) space
    img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
    if hl:
        y0, y1 = hl
        sc = pix.height / clip.height
        p = QPainter(img)
        top, bot = max(0, (y0 - clip.y0) * sc), min(img.height(), (y1 - clip.y0) * sc)
        p.fillRect(QRectF(0, top, 8 * dpr, bot - top), QColor(230, 120, 0, 220))
        p.fillRect(QRectF(8 * dpr, top, img.width(), bot - top), QColor(255, 200, 0, 45))
        p.end()
    pm = QPixmap.fromImage(img)
    pm.setDevicePixelRatio(dpr)
    return pm


def open_pdf_at(code, pdf_page):
    """Open the searchable PDF at a page: Skim / Acrobat on macOS take a page; otherwise the default viewer."""
    path = C.reference_pdf(code)
    if sys.platform == "darwin":
        # Preview cannot be told a page; Skim can (AppleScript). Fall back to the default viewer.
        if os.path.exists("/Applications/Skim.app"):
            script = (f'tell application "Skim"\nactivate\nset d to open POSIX file "{path}"\n'
                      f'go d to page {pdf_page} of d\nend tell')
            subprocess.Popen(["osascript", "-e", script])
            return
    elif sys.platform.startswith("linux"):
        for viewer in (["evince", "-p", str(pdf_page - 1)], ["okular", "-p", str(pdf_page)]):
            try:
                subprocess.Popen(viewer + [path]); return
            except FileNotFoundError:
                pass
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))


# ------------------------------------------------------------------ concept diagram
class Node(QGraphicsRectItem):
    W, H = 210, 22

    def __init__(self, view, c, has_kids, is_open, selected):
        super().__init__(0, 0, self.W, self.H)
        self.view, self.c, self.has_kids = view, c, has_kids
        stroke, fill = TREE_COLORS.get(c["tree"], ("#667085", "#fff"))
        self.setBrush(QBrush(QColor(fill)))
        self.setPen(QPen(QColor(stroke), 3 if selected else 1.2))
        self.setCursor(Qt.PointingHandCursor)
        en = view.show_en and c.get("name_en")
        name = c["name_en"] if en else c["name"]
        f = QFont(); f.setPointSize(12)
        if c["depth"] == 0:
            f.setBold(True)
        reserve = (16 if has_kids else 0) + (16 if c.get("nbooks") else 0) + 10
        name = QFontMetrics(f).elidedText(name, Qt.ElideRight, int(self.W - reserve))
        t = QGraphicsSimpleTextItem(name, self)
        t.setFont(f); t.setPos(7, (self.H - t.boundingRect().height()) / 2)
        right = self.W - 7
        if has_kids:
            tog = QGraphicsSimpleTextItem("−" if is_open else "+", self)
            tf = QFont(); tf.setPointSize(13); tf.setBold(True); tog.setFont(tf)
            tog.setBrush(QBrush(QColor("#667085")))
            tog.setPos(right - tog.boundingRect().width(), (self.H - tog.boundingRect().height()) / 2)
            right -= 16
        if c.get("nbooks"):
            n = QGraphicsSimpleTextItem(str(c["nbooks"]), self)
            nf = QFont(); nf.setPointSize(9); n.setFont(nf); n.setBrush(QBrush(QColor("#667085")))
            n.setPos(right - n.boundingRect().width(), (self.H - n.boundingRect().height()) / 2)
        self.setToolTip(f"{c['name']}" + (f" — {c['name_en']}" if c.get("name_en") else "")
                        + (ui('\ntraité dans {} livre(s)').format(c['nbooks']) if c.get("nbooks") else ""))

    def mousePressEvent(self, ev):
        if self.has_kids and ev.pos().x() > self.W - 20:
            self.view.toggle(self.c["id"])
        else:
            self.view.app.select_concept(self.c["id"])


class Diagram(QGraphicsView):
    DX, DY = 236, 28

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.Antialiasing)
        self.setRenderHint(QPainter.TextAntialiasing)
        self.setBackgroundBrush(QBrush(QColor("#f7f6f2")))
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.trees = {"pos", "function"}
        self.open = set()
        self.show_en = False
        self.sel = None
        self.node_items = {}

    def toggle(self, cid):
        self.open.symmetric_difference_update({cid})
        QTimer.singleShot(0, self.draw)

    def wheelEvent(self, ev):
        if ev.modifiers() & (Qt.ControlModifier | Qt.MetaModifier):
            f = 1.15 if ev.angleDelta().y() > 0 else 1 / 1.15
            self.scale(f, f)
        else:
            super().wheelEvent(ev)

    def draw(self):
        a = self.app
        sc = self.scene()
        sc.clear()
        self.node_items = {}
        roots = [a.concept_by_slug[t["slug"]] for t in a.meta["trees"] if t["slug"] in self.trees]
        nodes, links, row = [], [], [0.0]

        def layout(c, depth):
            kids = a.children.get(c["id"], []) if c["id"] in self.open else []
            n = dict(c=c, depth=depth, kids=[])
            if not kids:
                n["y"] = row[0] * self.DY; row[0] += 1
            else:
                n["kids"] = [layout(k, depth + 1) for k in kids]
                n["y"] = (n["kids"][0]["y"] + n["kids"][-1]["y"]) / 2
            nodes.append(n)
            links.extend((n, k) for k in n["kids"])
            return n

        for r in roots:
            layout(r, 0); row[0] += 0.7
        pen = QPen(QColor("#c9c6bc"), 1.2)
        for p, k in links:
            x1, y1 = p["depth"] * self.DX + Node.W, p["y"] + Node.H / 2
            x2, y2 = k["depth"] * self.DX, k["y"] + Node.H / 2
            mx = (x1 + x2) / 2
            path = QPainterPath(QPointF(x1, y1)); path.cubicTo(mx, y1, mx, y2, x2, y2)
            it = QGraphicsPathItem(path); it.setPen(pen); sc.addItem(it)
        for n in nodes:
            c = n["c"]
            item = Node(self, c, bool(a.children.get(c["id"])), c["id"] in self.open, c["id"] == self.sel)
            item.setPos(n["depth"] * self.DX, n["y"])
            sc.addItem(item)
            self.node_items[c["id"]] = item
        sc.setSceneRect(sc.itemsBoundingRect().adjusted(-12, -12, 30, 30))

    def reveal(self, cid):
        it = self.node_items.get(cid)
        if it:
            self.ensureVisible(it, 60, 60)


def tool_icon(kind):
    """Small drawn icons for the toolbar (no image files to ship)."""
    dpr = QApplication.instance().devicePixelRatio()
    pm = QPixmap(int(32 * dpr), int(32 * dpr)); pm.setDevicePixelRatio(dpr); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    ink = QColor("#3b4a5a")
    p.setPen(QPen(ink, 2.2, cap=Qt.RoundCap, join=Qt.RoundJoin))
    if kind == "Hiérarchies":                        # a small tree of boxes
        p.setBrush(QColor("#dbe8f7"))
        p.drawRoundedRect(QRectF(11, 3, 10, 7), 2, 2)
        p.drawLine(QPointF(16, 10), QPointF(16, 15)); p.drawLine(QPointF(7, 15), QPointF(25, 15))
        p.drawLine(QPointF(7, 15), QPointF(7, 20)); p.drawLine(QPointF(25, 15), QPointF(25, 20))
        p.setBrush(QColor("#fbe3cf"))
        p.drawRoundedRect(QRectF(2, 20, 10, 7), 2, 2); p.drawRoundedRect(QRectF(20, 20, 10, 7), 2, 2)
    elif kind == "Recherche":                        # a magnifying glass
        p.setBrush(QColor("#eef3f8"))
        p.drawEllipse(QRectF(4, 4, 16, 16))
        p.setPen(QPen(ink, 3.2, cap=Qt.RoundCap)); p.drawLine(QPointF(18, 18), QPointF(28, 28))
    elif kind == "Phrase":                           # dependency arcs over words
        p.setBrush(Qt.NoBrush)
        path = QPainterPath(QPointF(5, 20)); path.cubicTo(5, 6, 20, 6, 20, 20); p.drawPath(path)
        path = QPainterPath(QPointF(13, 20)); path.cubicTo(13, 10, 27, 10, 27, 20); p.setPen(QPen(QColor("#c4620a"), 2.2)); p.drawPath(path)
        p.setPen(QPen(ink, 3, cap=Qt.RoundCap))
        for x0, x1 in ((3, 9), (12, 21), (24, 29)):
            p.drawLine(QPointF(x0, 26), QPointF(x1, 26))
    else:                                            # back / forward arrows
        d = -1 if kind == "back" else 1
        p.drawLine(QPointF(16 - 9 * d, 16), QPointF(16 + 9 * d, 16))
        p.drawLine(QPointF(16 + 9 * d, 16), QPointF(16 + 2 * d, 9)); p.drawLine(QPointF(16 + 9 * d, 16), QPointF(16 + 2 * d, 23))
    p.end()
    return QIcon(pm)


class ToolWindow(QWidget):
    """A separate window for one tool (Hiérarchies, Recherche, Phrase); app shortcuts work in it too."""

    def __init__(self, app, name):
        super().__init__(app, Qt.Window)
        self.name, self.placed = name, False
        for key, fn in (("Ctrl+1", lambda: app.launch(app.d_hier)), ("Ctrl+2", lambda: app.launch(app.d_search)),
                        ("Ctrl+3", lambda: app.launch(app.d_phrase)), ("Ctrl+[", app.go_back), ("Ctrl+]", app.go_forward),
                        ("Ctrl+0", lambda: (app.raise_(), app.activateWindow())), ("Ctrl+W", self.close)):
            QShortcut(QKeySequence(key), self, fn)


class FitScroll(QScrollArea):
    """The PDF page area: re-renders the page to the new size after a resize (debounced)."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self._t = QTimer(singleShot=True, interval=120, timeout=app.rerender)
        self.setStyleSheet("QScrollArea { background: #e9e7e1; }")

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._t.start()


class ClickText(QGraphicsSimpleTextItem):
    """A text of the sentence diagram that follows an application link (pconcept:N, ptoken:N) when clicked."""

    def __init__(self, text, link, app):
        super().__init__(text)
        self.link, self.app = link, app
        if link:
            self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, ev):
        if self.link:          # the scene is redrawn by the click: leave the event first
            QTimer.singleShot(0, lambda: self.app.follow(QUrl(self.link)))
        ev.accept()


# ------------------------------------------------------------------ main window
class Browser(QTextBrowser):
    """A QTextBrowser whose links (concept:N, topic:N, page:P:H) are handled by the application."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setOpenLinks(False)
        self.document().setDefaultStyleSheet(CSS)
        self.anchorClicked.connect(self.app.follow)


class App(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(ui("Base grammaticale du français"))
        g = QApplication.primaryScreen().availableGeometry()
        self.resize(int(g.width() * 0.9), int(g.height() * 0.9))
        self.move(g.x() + int(g.width() * 0.05), g.y() + int(g.height() * 0.05))
        self.meta = Q.api_meta({})
        self.concepts = Q.api_concepts({})
        self.concept_by_id = {c["id"]: c for c in self.concepts}
        self.concept_by_slug = {c["slug"]: c for c in self.concepts}
        self.children = {}
        for c in sorted(self.concepts, key=lambda c: c["ord"]):
            self.children.setdefault(c["parent_id"], []).append(c)
        self.sources = {s["id"]: s for s in self.meta["sources"]}
        self.topics = Q.api_topics({})
        self.topic_by_id = {t["id"]: t for t in self.topics}
        self.topic_kids = {}
        for t in self.topics:
            t["cids"] = [(int(x.split(":")[0]), x.split(":")[1]) for x in (t["concepts"] or "").split(",") if x]
            self.topic_kids.setdefault(("t", t["parent_id"]) if t["parent_id"] else ("s", t["source_id"]), []).append(t)
        self.history, self.hpos = [], -1
        self.topic = None
        self.page_i = 0
        self.free = None          # (pdf_page, half) when browsing the book outside the current section
        self.zoom = 1.0

        self.cfg = P.load_config()
        self.hist = P.History(int(self.cfg["history"].get("max_entries", 200)))
        self.fit_mode = "width" if self.cfg["app"].get("fit") == "width" else "page"
        self.setCentralWidget(self.build_books_tab())
        self.settings = QSettings("french-grammar-db", "desktop")
        self.d_hier = self.make_window(ui("Hiérarchies"), "hierarchies", self.build_diagram_tab())
        self.d_phrase = self.make_window(ui("Phrase"), "phrase", self.build_phrase_tab())
        self.d_search = self.make_window(ui("Recherche"), "search", self.build_search_tab())
        tb = QToolBar(ui("Outils")); tb.setObjectName("tools"); tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonIconOnly)
        from PyQt5.QtCore import QSize
        tb.setIconSize(QSize(26, 26))
        self.addToolBar(Qt.TopToolBarArea, tb)
        tb.addWidget(QLabel(ui("  <b>Référence grammaticale</b>   ")))
        menu = self.menuBar().addMenu(ui("Fenêtres"))
        for d, label, key, tip in ((self.d_hier, "Hiérarchies", "Ctrl+1", ui("Les arbres des notions : natures, catégories du verbe, unités, fonctions")),
                                   (self.d_search, "Recherche", "Ctrl+2", ui("Chercher une notion, un titre de section ou un passage des livres")),
                                   (self.d_phrase, "Phrase", "Ctrl+3", ui("Analyser une phrase et poser une question à son sujet"))):
            act = QAction(tool_icon(label), ui(label), self); act.setShortcut(QKeySequence(key))
            shortcut = act.shortcut().toString(QKeySequence.NativeText)
            act.setToolTip(f"<b>{ui(label)}</b><br>{tip}<br>({shortcut})")
            act.triggered.connect(lambda _, d=d: self.launch(d))
            tb.addAction(act); menu.addAction(act)
        tb.addSeparator()
        for label, fn, tip in (("back", self.go_back, "<b>Précédent</b><br>(⌘[)"), ("forward", self.go_forward, "<b>Suivant</b><br>(⌘])")):
            act = QAction(tool_icon(label), tip, self); act.triggered.connect(fn); act.setToolTip(tip); tb.addAction(act)
        menu.addSeparator()
        act = QAction(ui("Fermer les fenêtres d'outils"), self); act.triggered.connect(self.close_tools); menu.addAction(act)
        menu.addSeparator()
        act = QAction(ui("Préférences… (config.toml)"), self); act.setShortcut(QKeySequence("Ctrl+,"))
        act.triggered.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(P.ensure_config()))); menu.addAction(act)
        act = QAction(ui("Effacer l'historique"), self); act.triggered.connect(self.clear_history); menu.addAction(act)
        if self.cfg.get("error"):
            QTimer.singleShot(500, lambda: self.statusBar().showMessage("Préférences illisibles : " + self.cfg["error"], 15000))
        english_checkbox(self.en_box, self.settings, 'grammar')
        for wdg, kind in ((self.q, "search"), (self.f_text, "filter"), (self.p_q, "question")):
            self.attach_history(wdg, kind)
        self.refresh_sentence_menu()
        recent = self.hist.get("sentence")
        if recent:
            self.p_text.setPlainText(recent[0])
        if self.settings.value("geometry3"):
            self.restoreGeometry(self.settings.value("geometry3"))

        cnt = self.meta["counts"]
        sb = QStatusBar(); self.setStatusBar(sb)
        totals = caption(ui('{} notions · {} sections · {} passages · {} exemples · {} règles').format(
            cnt['concepts'], cnt['topics'], cnt['passages'], cnt['examples'], cnt['rules']))
        totals.setToolTip(str(Q.DB_PATH))
        sb.addWidget(totals, 1)
        QShortcut(QKeySequence.Back, self, self.go_back)
        QShortcut(QKeySequence("Ctrl+["), self, self.go_back)
        QShortcut(QKeySequence.Forward, self, self.go_forward)
        QShortcut(QKeySequence("Ctrl+]"), self, self.go_forward)
        QShortcut(QKeySequence.Find, self, lambda: (self.show_dock(self.d_search), self.q.setFocus(), self.q.selectAll()))

        for c in self.concepts:
            if c["depth"] <= 1:
                self.diagram.open.add(c["id"])
        self.diagram.draw()
        self.draw_tree()

    # -------------------------------------------------------------- windows
    def make_window(self, title, name, widget):
        """A tool window: a separate top-level window (not docked), its size and place remembered."""
        w = ToolWindow(self, name)
        w.setWindowTitle(ui('{} — Base grammaticale du français').format(title))
        lay = QVBoxLayout(w); lay.setContentsMargins(0, 0, 0, 0); lay.addWidget(widget)
        w.hide()
        return w

    def show_dock(self, d):
        self.launch(d)

    def launch(self, d):
        """Show a tool window (first time: placed over the main window, or where it was last time) and bring it to the front."""
        if not d.placed:
            d.placed = True
            if self.settings.value("win/" + d.name):
                d.restoreGeometry(self.settings.value("win/" + d.name))
            else:
                g = self.geometry()
                i = (self.d_hier, self.d_search, self.d_phrase).index(d)
                w, h = (int(g.width() * 0.8), int(g.height() * 0.85)) if d is not self.d_search else (620, int(g.height() * 0.7))
                d.setGeometry(g.x() + 40 + 40 * i, g.y() + 60 + 30 * i, w, h)
        d.show(); d.raise_(); d.activateWindow()

    # -------------------------------------------------------------- history of inputs
    def attach_history(self, line_edit, kind):
        """Completion from earlier inputs of the same kind (typed text matches anywhere, most recent first)."""
        model = QStringListModel(self.hist.get(kind))
        comp = QCompleter(model, line_edit)
        comp.setCaseSensitivity(Qt.CaseInsensitive); comp.setFilterMode(Qt.MatchContains)
        line_edit.setCompleter(comp)
        self._hist_models = getattr(self, "_hist_models", {}); self._hist_models[kind] = model

    def remember(self, kind, value):
        self.hist.add(kind, value)
        if kind in getattr(self, "_hist_models", {}):
            self._hist_models[kind].setStringList(self.hist.get(kind))
        if kind == "sentence":
            self.refresh_sentence_menu()

    def refresh_sentence_menu(self):
        m = self.p_recent.menu(); m.clear()
        answers = self.hist.data.get("answers", {})
        for t in self.hist.get("sentence")[:30]:
            n = len(answers.get(t, []))
            act = m.addAction((t if len(t) < 90 else t[:87] + "…") + (ui('   ({} réponse{})').format(n, 's' if n > 1 else '') if n else ""))
            act.triggered.connect(lambda _, t=t: (self.p_text.setPlainText(t), self.analyze_sentence()))
        self.p_recent.setEnabled(bool(m.actions()))

    def clear_history(self):
        self.hist.data = {}; self.hist.save()
        for kind, model in getattr(self, "_hist_models", {}).items():
            model.setStringList([])
        self.refresh_sentence_menu()
        self.statusBar().showMessage(ui("Historique effacé."), 5000)

    def close_tools(self):
        for d in (self.d_hier, self.d_search, self.d_phrase):
            d.close()

    def closeEvent(self, ev):
        self.settings.setValue("geometry3", self.saveGeometry())
        for d in (self.d_hier, self.d_search, self.d_phrase):
            if d.placed:
                self.settings.setValue("win/" + d.name, d.saveGeometry())
            d.close()
        super().closeEvent(ev)

    # -------------------------------------------------------------- tab 1: diagram + concept panel
    def build_diagram_tab(self):
        w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(6, 6, 6, 6)
        bar = QHBoxLayout()
        self.tree_boxes = {}
        for t in self.meta["trees"]:
            cb = QCheckBox(t["name"]); cb.setChecked(t["slug"] in ("pos", "function"))
            stroke = TREE_COLORS.get(t["slug"], ("#333",))[0]
            cb.setStyleSheet(f"QCheckBox {{ color: {stroke}; font-weight: 600; }}")
            cb.toggled.connect(self.trees_changed)
            self.tree_boxes[t["slug"]] = cb; bar.addWidget(cb)
        bar.addStretch()
        lay.addLayout(bar)
        bar = QHBoxLayout()
        for label, fn in ((ui("Tout déplier"), self.expand_all), (ui("Replier"), self.collapse_all)):
            b = QPushButton(label); b.clicked.connect(fn); bar.addWidget(b)
        self.en_box = QCheckBox(ui("noms anglais")); self.en_box.toggled.connect(self.en_changed); bar.addWidget(self.en_box)
        bar.addStretch()
        bar.addWidget(QLabel(ui("Ctrl/⌘ + molette : zoom")))
        lay.addLayout(bar)
        split = QSplitter()
        self.diagram = Diagram(self)
        self.concept_view = Browser(self)
        self.concept_view.setHtml("<p class='muted'>Cliquez sur une notion du diagramme pour voir sa définition, ses exemples "
                                  "et les sections des livres qui la traitent.</p>")
        split.addWidget(self.diagram); split.addWidget(self.concept_view)
        split.setSizes([800, 560])
        lay.addWidget(split, 1)
        return w

    def trees_changed(self):
        self.diagram.trees = {k for k, cb in self.tree_boxes.items() if cb.isChecked()}
        self.diagram.draw()

    def en_changed(self, on):
        self.diagram.show_en = on; self.diagram.draw()

    def expand_all(self):
        self.diagram.open = {c["id"] for c in self.concepts}; self.diagram.draw()

    def collapse_all(self):
        self.diagram.open = {c["id"] for c in self.concepts if c["depth"] < 1}; self.diagram.draw()

    def select_concept(self, cid, record=True):
        d = self.diagram
        c = self.concept_by_id[cid]
        p = c
        while p["parent_id"]:
            d.open.add(p["parent_id"]); p = self.concept_by_id[p["parent_id"]]
        if p["slug"] not in d.trees:
            self.tree_boxes[p["slug"]].setChecked(True)          # redraws
        if self.children.get(cid):
            d.open.add(cid)
        d.sel = cid
        QTimer.singleShot(0, lambda: (d.draw(), d.reveal(cid)))
        self.show_dock(self.d_hier)
        self.concept_view.setHtml(self.concept_html(Q.api_concept({}, cid)))
        if record:
            self.record(("concept", cid))

    def concept_html(self, c):
        anc, p = [], self.concept_by_id.get(c["parent_id"]) if c["parent_id"] else None
        while p:
            anc.insert(0, p); p = self.concept_by_id.get(p["parent_id"]) if p["parent_id"] else None
        pill = lambda x, tree=None: (f"<a href='concept:{x['id']}' style='color:{TREE_COLORS.get(tree or x.get('tree'), ('#2f5aa8',))[0]}'>"
                                     f"{esc(x['name'])}</a>")
        h = f"<div class='crumbs'>{' › '.join(pill(a) for a in anc)}</div>"
        h += f"<h2>{esc(c['name'])} <span class='en'>{esc(c.get('name_en') or '')}</span></h2>"
        curated = [d for d in c["definitions"] if d["origin"] == "curated"]
        books = [d for d in c["definitions"] if d["origin"] != "curated"]
        h += "".join(f"<p class='def'>{esc(d['text'])}</p>" for d in curated)
        if c["children"]:
            h += "<h3>Sous-notions</h3>" + " · ".join(pill(x, c["tree"]) for x in c["children"])
        if c["realized_by"]:
            h += "<h3>Peut être rempli par (nature)</h3>" + " · ".join(pill(x) for x in c["realized_by"])
        if c["realizes"]:
            h += "<h3>Fonctions possibles</h3>" + " · ".join(pill(x, "function") for x in c["realizes"])
        if c["related"]:
            h += "<h3>Voir aussi</h3>" + " · ".join(pill(x) for x in c["related"])
        ex_cur = [e for e in c["examples"] if e["origin"] == "curated"]
        ex_book = [e for e in c["examples"] if e["origin"] != "curated"]
        if ex_cur:
            h += "<h3>Exemples</h3>"
            for e in ex_cur:
                t, pos, out = e["text"], 0, ""
                for s in e["spans"]:
                    out += esc(t[pos:s["start_char"]]) + "<mark>" + esc(t[s["start_char"]:s["end_char"]]) + "</mark>"; pos = s["end_char"]
                h += f"<div>{out + esc(t[pos:])}</div>"
        if books:
            h += "<h3>Définitions des livres</h3>"
            for d in books:
                h += (f"<div class='bookdef'><span class='src'>&nbsp;{esc(d['source'])}&nbsp;</span> <span class='loc'>{loc(d)}</span> "
                      f"<a href='topic:{d['topic_id']}'>{esc(d['topic_path'] or '')}</a><br>{esc(d['text'])}</div>")
        if ex_book:
            h += "<h3>Exemples cités par les livres</h3>"
            for e in ex_book[:30]:
                h += (f"<div>« {esc(e['text'])} » <i class='muted'>{esc(e.get('citation') or '')}</i> "
                      f"<span class='src'>&nbsp;{esc(e['source'])}&nbsp;</span> <a href='topic:{e['topic_id']}'>{loc(e)}</a></div>")
        h += "<h3>Sections des livres</h3>"
        if not c["references"]:
            h += "<p class='muted'>Aucune section de livre n’a été alignée sur cette notion (voir la notion parente).</p>"
        by = {}
        for r in c["references"]:
            by.setdefault(r["source"], []).append(r)
        for src, rs in by.items():
            h += f"<p><b>{esc(src)}</b></p><table cellspacing='0' cellpadding='2'>"
            for r in rs[:60]:
                h += (f"<tr><td class='loc'>{REL.get(r['relation'], r['relation'])}</td><td><a href='topic:{r['topic_id']}'>{esc(r['path'])}</a></td>"
                      f"<td class='loc'>{loc(r)}</td></tr>")
            h += "</table>"
            if len(rs) > 60:
                h += ui("<p class='muted'>… {} autres</p>").format(len(rs) - 60)
        labels = {}
        for l in c["labels"]:
            if l["label_type"] != "preferred":
                labels.setdefault(l["source"] or "termes", []).append(l["label"])
        if labels:
            h += "<h3>Termes</h3>" + "".join(f"<div><b>{esc(k)}</b> : {' · '.join(esc(x) for x in dict.fromkeys(v))}</div>" for k, v in labels.items())
        if c["rules"]:
            h += ui('<h3>Règles (extraites, à relire) — {}</h3>').format(len(c['rules']))
            for r in c["rules"][:40]:
                h += (f"<p><span class='kind'>{esc(r['rule_type'])}</span> {esc(r['statement'])} "
                      f"<span class='src'>&nbsp;{esc(r['source'])}&nbsp;</span> <a href='topic:{r['topic_id']}'>{loc(r)}</a></p>")
        return h

    # -------------------------------------------------------------- tab 2: book outlines
    def build_books_tab(self):
        split = QSplitter()
        left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(6, 6, 6, 6)
        row = QHBoxLayout()
        self.f_source = QComboBox(); self.f_source.addItem(ui("Tous les livres"), None)
        for s in self.meta["sources"]:
            self.f_source.addItem(s["short_title"], s["id"])
        self.f_text = QLineEdit(); self.f_text.setPlaceholderText(ui("Filtrer les titres…")); self.f_text.setClearButtonEnabled(True)
        row.addWidget(self.f_source); row.addWidget(self.f_text)
        ll.addLayout(row)
        self.f_concept = QComboBox(); self.f_concept.addItem(ui("Toutes les notions"), None)
        for c in self.ordered_concepts():
            self.f_concept.addItem("   " * c["depth"] + c["name"], c["id"])
        # Long indented concept names can otherwise widen the entire reader.
        self.f_concept.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        ll.addWidget(self.f_concept)
        self.f_linked = QCheckBox(ui("seulement les sections liées à une notion")); ll.addWidget(self.f_linked)
        self.tree = QTreeWidget(); self.tree.setHeaderLabels(["Section", "Page"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree.header().setStretchLastSection(False)
        self.tree.itemClicked.connect(lambda it, col: it.data(0, Qt.UserRole) and self.open_topic(it.data(0, Qt.UserRole)))
        self.tree.itemActivated.connect(lambda it, col: it.data(0, Qt.UserRole) and self.open_topic(it.data(0, Qt.UserRole)))
        ll.addWidget(self.tree)
        legend = QLabel(" ".join(f"<span style='color:{TREE_COLORS[k][0]}'>■ {n}</span>" for k, n in (
            ("pos", "nature"), ("verbcat", "verbe"), ("unit", "unités"), ("function", "fonction"))) + " <span style='color:#1f2328'>■ sans notion</span>")
        legend.setToolTip("Couleur d'une section : l'arbre de la première notion qu'elle traite (hors mentions de l'index).\n"
                          "Fond jaune : titre qui correspond au filtre.")
        legend.setStyleSheet("font-size:12px")
        ll.addWidget(legend)
        self.section_count = caption()
        ll.addWidget(self.section_count)
        self._filter_timer = QTimer(singleShot=True, interval=250, timeout=self.draw_tree)
        self.f_text.textChanged.connect(lambda: self._filter_timer.start())
        for wdg in (self.f_source, self.f_concept):
            wdg.currentIndexChanged.connect(self.draw_tree)
        self.f_linked.toggled.connect(self.draw_tree)

        right = QWidget(); rl = QVBoxLayout(right); rl.setContentsMargins(6, 6, 6, 6)
        # one line over the viewer: section title, book and page, notions (full path in the tooltip)
        self.topic_head = QLabel(ui("<span style='color:#667085'>Choisissez une section dans l’arbre.</span>"))
        self.topic_head.setTextFormat(Qt.RichText); self.topic_head.setWordWrap(False)
        self.topic_head.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.topic_head.linkActivated.connect(lambda u: self.follow(QUrl(u)))
        self.guide = QLabel()
        self.guide.setAlignment(Qt.AlignCenter)
        self.guide.setWordWrap(True)
        self.guide.setStyleSheet("background:white; padding:32px; border:1px solid #d6e1e5; border-radius:9px")
        self.guide.setText('<h2 style="color:#14675f">' + ui("Ouvrez un livre") + '</h2><p>' +
                           ui("Dépliez un titre à gauche et choisissez une section pour lire le texte ou la page du PDF.") +
                           '</p><p>' + QKeySequence(QKeySequence.Find).toString(QKeySequence.NativeText) +
                           '  ·  ' + ui("Chercher dans les livres") + '</p>')
        rl.addWidget(self.guide, 1)
        self.topic_head.hide()
        rl.addWidget(self.topic_head)
        self.ttabs = QTabWidget()
        self.ttabs.hide()
        self.topic_text = Browser(self)
        self.ttabs.addTab(self.topic_text, ui("Texte (OCR)"))
        pdfw = QWidget(); pl = QVBoxLayout(pdfw); pl.setContentsMargins(0, 0, 0, 0)
        nav = QHBoxLayout()
        self.b_prev = QToolButton(text="◀"); self.b_next = QToolButton(text="▶")
        self.b_prev.clicked.connect(lambda: self.step(-1))
        self.b_next.clicked.connect(lambda: self.step(+1))
        self.page_label = QLabel()
        self.page_spin = QSpinBox(); self.page_spin.setPrefix("PDF p. "); self.page_spin.setKeyboardTracking(False)
        self.page_spin.valueChanged.connect(self.goto_pdf_page)
        self.fit_box = QComboBox()
        for label, mode in ((ui("Page entière"), "page"), (ui('Largeur'), "width")):
            self.fit_box.addItem(label, mode)
        self.fit_box.currentIndexChanged.connect(lambda: (setattr(self, "fit_mode", self.fit_box.currentData()), self.set_zoom(1.0)))
        self.b_zoom_out = QToolButton(text="−"); self.b_zoom_in = QToolButton(text="+")
        self.b_zoom_out.clicked.connect(lambda: self.set_zoom(self.zoom / 1.2))
        self.b_zoom_in.clicked.connect(lambda: self.set_zoom(self.zoom * 1.2))
        self.b_zoom_in.setToolTip(ui("Agrandir (au-delà de l'ajustement)")); self.b_zoom_out.setToolTip(ui("Réduire"))
        self.b_open = QPushButton(ui("Ouvrir le PDF à cette page ↗")); self.b_open.clicked.connect(self.open_current_pdf)
        decorate(self.b_open, "external", compact=True)
        for control, name, label in (
                (self.b_prev, "back", ui("Page précédente")), (self.b_next, "next", ui("Page suivante")),
                (self.b_zoom_out, "minus", ui("Réduire")), (self.b_zoom_in, "plus", ui("Agrandir"))):
            control.setText("")
            control.setIcon(icon(name))
            control.setToolTip(label)
            control.setAccessibleName(label)
        self.page_label.setWordWrap(True)
        self.page_label.setStyleSheet("font-size:13px")
        self.page_label.setMinimumWidth(82)
        nav.setSpacing(4)
        for wdg in (self.b_prev, self.page_label, self.b_next, self.page_spin, self.fit_box, self.b_zoom_out, self.b_zoom_in):
            nav.addWidget(wdg)
        nav.addStretch(); nav.addWidget(self.b_open)
        pl.addLayout(nav)
        self.page_img = QLabel(alignment=Qt.AlignHCenter | Qt.AlignTop)
        self.page_scroll = FitScroll(self)
        self.page_scroll.setWidget(self.page_img)
        self.page_scroll.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.zoom_input = PdfZoom(self.page_scroll, lambda: self.zoom, self.set_zoom, lambda: self.cur_page)
        self.page_menu = PdfMenu(self.page_scroll)
        self.page_menu.button(self.b_prev, "Alt+PgUp")
        self.page_menu.button(self.b_next, "Alt+PgDown")
        jump = self.page_menu.command(ui("Aller à la page du PDF…"), "Ctrl+G", self.focus_page_number)
        self.page_spin.setToolTip(jump.text() + "  ·  " + jump.shortcut().toString(QKeySequence.NativeText))
        self.page_menu.addSeparator()
        self.page_menu.button(self.b_zoom_out, "Ctrl+-")
        self.page_menu.button(self.b_zoom_in, "Ctrl++")
        self.page_menu.command(ui("Ajuster à la largeur"), "Ctrl+0", lambda: self.fit_page("width"))
        self.page_menu.command(ui("Page entière"), "Ctrl+Shift+0", lambda: self.fit_page("page"))
        self.page_menu.addSeparator()
        self.page_menu.button(self.b_open)
        pl.addWidget(self.page_scroll)
        self.ttabs.addTab(pdfw, ui("Page du PDF"))
        self.ttabs.setCurrentIndex(0 if self.cfg["app"].get("default_view") == "texte" else 1)   # PDF page by default
        self.fit_box.setCurrentIndex(1 if self.fit_mode == "width" else 0)
        self.ttabs.currentChanged.connect(lambda i: i == 1 and self.topic and self.show_page(self.page_i))
        rl.addWidget(self.ttabs)
        split.addWidget(left); split.addWidget(right); split.setSizes([400, 700])
        return split

    def ordered_concepts(self):
        out = []

        def walk(pid):
            for c in self.children.get(pid, []):
                out.append(c); walk(c["id"])
        walk(None)
        return out

    def descendants(self, cid):
        out, stack = set(), [cid]
        while stack:
            x = stack.pop(); out.add(x)
            stack.extend(c["id"] for c in self.children.get(x, []))
        return out

    def draw_tree(self):
        src, txt = self.f_source.currentData(), fold(self.f_text.text().strip())
        cid, linked = self.f_concept.currentData(), self.f_linked.isChecked()
        desc = self.descendants(cid) if cid else set()
        filtering = bool(txt or cid or linked)
        visible = set()
        if filtering:
            for t in self.topics:
                if src and t["source_id"] != src:
                    continue
                ok = ((not txt or txt in fold(f"{t['number_label'] or ''} {t['title']}"))
                      and (not cid or any(c in desc for c, _ in t["cids"]))
                      and (not linked or any(r != "mentions" for _, r in t["cids"])))
                if ok:
                    p = t
                    while p and p["id"] not in visible:
                        visible.add(p["id"]); p = self.topic_by_id.get(p["parent_id"])
        self.tree.setUpdatesEnabled(False)
        self.tree.clear()
        bold = QFont(); bold.setBold(True)
        self._items = {}

        def add(parent_item, key):
            for t in self.topic_kids.get(key, []):
                if filtering and t["id"] not in visible:
                    continue
                label = (f"{t['number_label']}  " if t["number_label"] else "") + t["title"]
                it = QTreeWidgetItem(parent_item, [label, f"p. {t['printed_page']}" if t["printed_page"] else f"PDF {t['pdf_page']}"])
                it.setData(0, Qt.UserRole, t["id"])
                it.setToolTip(0, label)
                main = next((c for c, r in t["cids"] if r != "mentions"), None)
                if main:
                    it.setForeground(0, QBrush(QColor(TREE_COLORS.get(self.concept_by_id[main]["tree"], ("#1f2328",))[0])))
                if txt and txt in fold(label):
                    it.setBackground(0, QBrush(QColor("#fff2b8")))
                self._items[t["id"]] = it
                add(it, ("t", t["id"]))
                if filtering:
                    it.setExpanded(True)

        for s in self.meta["sources"]:
            if src and s["id"] != src:
                continue
            if filtering and not any(t["id"] in visible for t in self.topic_kids.get(("s", s["id"]), [])):
                continue
            top = QTreeWidgetItem(self.tree, [s["short_title"], f"{s['pdf_pages']} p."])
            top.setFont(0, bold)
            add(top, ("s", s["id"]))
            top.setExpanded(filtering or bool(src))
        self.section_count.setText(ui("Sections  {} / {}").format(len(self._items), len(self.topics)))
        self.tree.setUpdatesEnabled(True)
        if self.topic and self.topic["id"] in self._items:
            self.tree.setCurrentItem(self._items[self.topic["id"]])

    def open_topic(self, tid, record=True):
        t = Q.api_topic({}, tid)
        if not t:
            return
        self.guide.hide()
        self.topic_head.show()
        self.ttabs.show()
        self.topic, self.page_i = t, 0
        if self.f_text.text().strip():
            self.remember("filter", self.f_text.text())
        it = self._items.get(tid)
        if it is None and (self.f_text.text() or self.f_concept.currentData() or self.f_linked.isChecked()):
            self.f_text.clear(); self.f_concept.setCurrentIndex(0); self.f_linked.setChecked(False)
            self.draw_tree(); it = self._items.get(tid)
        if it:
            self.tree.setCurrentItem(it); self.tree.scrollToItem(it)
        title = esc(((t['number_label'] or '') + ' ' + t['title']).strip())
        head = (f"<b style='font-size:14px'>{title}</b> &nbsp;<span style='color:#667085'>{esc(t['source'])}"
                + (f", p. {esc(t['printed_page'])}" if t["printed_page"] else f", PDF p. {t['pdf_page']}") + "</span>")
        if t["concepts"]:
            head += " &nbsp;· " + ", ".join(
                f"<a href='concept:{c['id']}' style='color:{TREE_COLORS.get(c['tree'], ('#2f5aa8',))[0]}; text-decoration:none'>{esc(c['name'])}</a>"
                for c in t["concepts"][:8])
        self.topic_head.setText(head)
        self.topic_head.setToolTip(" › ".join([t["source"]] + [((a["number_label"] or "") + " " + a["title"]).strip() for a in t["ancestors"]]
                                              + [((t["number_label"] or "") + " " + t["title"]).strip()]))
        self.topic_text.setHtml(self.topic_text_html(t))
        src = self.sources[t["source_id"]]
        self.page_spin.blockSignals(True)
        self.page_spin.setRange(1, src["pdf_pages"] or 1)
        self.page_spin.blockSignals(False)
        if self.ttabs.currentIndex() == 1:
            self.show_page(0)
        if record:
            self.record(("topic", tid))

    def topic_text_html(self, t):
        h = ""
        if t["children"]:
            h += "<p class='muted'>Sous-sections : " + " · ".join(
                f"<a href='topic:{c['id']}'>{esc(((c['number_label'] or '') + ' ' + c['title']).strip())}</a>" for c in t["children"]) + "</p>"
        last = None
        for p in t["passages"]:
            key = (p["pdf_page"], p["pdf_half"] or "")
            if key != last:
                i = next((k for k, pg in enumerate(t["pages"]) if (pg["pdf_page"], pg["pdf_half"] or "") == key), 0)
                h += (f"<p class='pagebreak'><a href='page:{i}'>{'page ' + esc(p['printed_page']) + ' · ' if p['printed_page'] else ''}"
                      f"PDF {p['pdf_page']}{' ' + p['pdf_half'] if p['pdf_half'] else ''} — voir la page</a></p>")
                last = key
            kind = p["kind"]
            label = f"<span class='kind'>{esc(kind)}</span> " if kind not in ("explanation", "heading") else ""
            h += f"<p class='p-{kind}'>{label}{esc(p['text'])}</p>"
        if not t["passages"]:
            h += "<p class='muted'>Pas de texte pour cette section.</p>"
        if t["refs_out"]:
            h += "<h3>Renvois</h3>" + "".join(
                f"<div><a href='topic:{r['topic_id']}'>{esc(r['raw_text'])}</a> → {esc(r['title'] or '')} {('p. ' + esc(r['printed_page'])) if r['printed_page'] else ''}</div>"
                for r in t["refs_out"] if r["topic_id"])
        return h

    # pages: within the section (◀ ▶), or anywhere in the book (spin box)
    def focus_page_number(self):
        self.page_spin.setFocus(Qt.ShortcutFocusReason)
        self.page_spin.selectAll()

    def step(self, d):
        if self.free is None:
            self.show_page(self.page_i + d)
            return
        n, half = self.free                      # browsing outside the section: page by page (half by half for spreads)
        if half:
            if (half, d) == ("L", 1):
                half = "R"
            elif (half, d) == ("R", -1):
                half = "L"
            else:
                n, half = n + d, ("L" if d > 0 else "R")
        else:
            n += d
        self.goto_pdf_page(n, half)

    def show_page(self, i):
        t = self.topic
        if not t:
            return
        self.free = None
        pages = t["pages"] or [dict(pdf_page=t["pdf_page"], pdf_half=t["pdf_half"], printed_page=t["printed_page"])]
        self.page_i = i = max(0, min(i, len(pages) - 1))
        p = pages[i]
        hl = None
        if i == 0 and t["y"] is not None:
            y1 = t["end_y"] if (t["end_pdf_page"] == p["pdf_page"] and t["end_y"] is not None) else 1e5
            hl = (t["y"], y1)
        self.render(p["pdf_page"], p["pdf_half"] or "", hl)
        self.page_label.setText(f"{'page ' + p['printed_page'] + ' · ' if p.get('printed_page') else ''}PDF {p['pdf_page']}"
                                f"{' ' + p['pdf_half'] if p.get('pdf_half') else ''}  ({i + 1}/{len(pages)})")
        self.b_prev.setEnabled(i > 0); self.b_next.setEnabled(i < len(pages) - 1)

    def fit_area(self):
        vp = self.page_scroll.maximumViewportSize()
        return (vp.width() - 16, vp.height() - 4)        # leave room for a vertical scroll bar

    def fit_page(self, mode):
        if self.fit_box.currentData() == mode:
            self.set_zoom(1.0)
        else:
            self.fit_box.setCurrentIndex(self.fit_box.findData(mode))

    def render(self, pdf_page, half, hl=None):
        self.cur_page = (self.topic["code"], pdf_page, half, hl)
        self.page_img.setPixmap(render_page(self.topic["code"], pdf_page, half, hl, self.zoom, self.fit_area(), self.fit_mode))
        self.page_img.adjustSize()
        self.page_spin.blockSignals(True); self.page_spin.setValue(pdf_page); self.page_spin.blockSignals(False)

    def goto_pdf_page(self, n, half=None):
        if not self.topic:
            return
        last = self.sources[self.topic["source_id"]]["pdf_pages"]
        n = max(1, min(n, last))
        if half is None:
            half = "L" if self.sources[self.topic["source_id"]]["layout"] == "spread" else ""
        self.free = (n, half)
        self.ttabs.setCurrentIndex(1)
        self.render(n, half)
        self.page_label.setText(ui('PDF {}{} (feuilleter)').format(n, ' ' + half if half else ''))
        self.b_prev.setEnabled(n > 1 or half == "R"); self.b_next.setEnabled(n < last or half == "L")

    def set_zoom(self, z):
        self.zoom = max(0.25, min(z, 5.0))
        self.rerender()

    def rerender(self):
        if getattr(self, "cur_page", None) and self.ttabs.currentIndex() == 1:
            code, pg, half, hl = self.cur_page
            self.page_img.setPixmap(render_page(code, pg, half, hl, self.zoom, self.fit_area(), self.fit_mode))
            self.page_img.adjustSize()

    def open_current_pdf(self):
        if self.topic:
            pg = getattr(self, "cur_page", None)
            open_pdf_at(self.topic["code"], pg[1] if pg else self.topic["pdf_page"])

    # -------------------------------------------------------------- tab 3: search
    def build_search_tab(self):
        w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(6, 6, 6, 6)
        self.q = QLineEdit(); self.q.setPlaceholderText(ui("Rechercher une notion, un titre, un passage…  (⌘F)"))
        self.q.setClearButtonEnabled(True)
        self.results = QListWidget(); self.results.setWordWrap(True); self.results.setAlternatingRowColors(True)
        self._search_timer = QTimer(singleShot=True, interval=300, timeout=self.run_search)
        self.q.textChanged.connect(lambda: self._search_timer.start())
        self.q.returnPressed.connect(self.run_search)
        self.results.itemActivated.connect(self.open_result)
        self.results.itemClicked.connect(self.open_result)
        self.search_count = caption()
        lay.addWidget(self.q)
        lay.addWidget(self.results)
        lay.addWidget(self.search_count)
        return w

    def run_search(self):
        self.results.clear()
        res = Q.api_search({"q": [self.q.text()]})
        self.search_count.setText(ui("Résultats affichés") + f"  {len(res)}")
        names = {"concept": ui("Notion"), "topic": "Section", "passage": ui("Texte")}
        for r in res:
            it = QListWidgetItem(f"[{names[r['kind']]}]  {r['title']}\n        {r['sub'] or ''}")
            it.setData(Qt.UserRole, (r["kind"], r["id"]))
            if r["kind"] == "concept":
                f = QFont(); f.setBold(True); it.setFont(f)
            self.results.addItem(it)
        if not res and len(self.q.text().strip()) >= 2:
            self.results.addItem(ui("Aucun résultat."))

    def open_result(self, it):
        d = it.data(Qt.UserRole)
        if d:
            self.remember("search", self.q.text())
            self.select_concept(d[1]) if d[0] == "concept" else self.open_topic(d[1])

    # -------------------------------------------------------------- links and history
    def follow(self, url):
        s = url.toString()
        kind, _, val = s.partition(":")
        if kind == "concept":
            self.select_concept(int(val))
        elif kind == "pconcept":
            self.phrase_concept(int(val))
        elif kind == "ptoken":
            self.phrase_token(int(val))
        elif kind == "topic" and val not in ("None", ""):
            self.open_topic(int(val))
            self.raise_(); self.activateWindow()          # the reference may be behind a tool window
        elif kind == "replace":
            self.p_text.setPlainText(self._replacements[int(val)])
            self.analyze_sentence()
        elif kind == "page":
            self.ttabs.setCurrentIndex(1); self.show_page(int(val))

    # -------------------------------------------------------------- tab 4: sentence analysis
    EXAMPLES = ["Le petit chat que Marie a adopté dort sur le canapé parce qu'il est fatigué.", "Je me demande si elle viendra demain.",
                "Les enfants ont été grondés par leur mère.", "Ne mange pas ces pommes vertes !",
                "Quand il pleut, nous restons à la maison et nous lisons des livres.", "Pierre trouve ce film ennuyeux.",
                "Il faut que tu finisses ton travail avant le dîner."]

    def build_phrase_tab(self):
        split = QSplitter()
        left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(6, 6, 6, 6)
        self.p_text = QPlainTextEdit(self.EXAMPLES[0]); self.p_text.setMaximumHeight(64)
        f = self.p_text.font(); f.setPointSize(15); self.p_text.setFont(f)
        ll.addWidget(self.p_text)
        row = QHBoxLayout()
        go = QPushButton(ui("Analyser")); go.setDefault(True); go.clicked.connect(self.analyze_sentence); row.addWidget(go)
        QShortcut(QKeySequence("Ctrl+Return"), self.p_text, self.analyze_sentence)
        go.setProperty("primary", True)
        go.setText(ui("Analyser") + "  ·  " + QKeySequence("Ctrl+Return").toString(QKeySequence.NativeText))
        examples = QToolButton(text=ui("Exemples"))
        examples.setPopupMode(QToolButton.InstantPopup)
        examples.setMenu(QMenu(examples))
        for sentence in self.EXAMPLES:
            examples.menu().addAction(sentence, lambda _, text=sentence: (
                self.p_text.setPlainText(text), self.analyze_sentence()))
        row.addWidget(examples)
        self.p_recent = QToolButton(text=ui("Phrases récentes"))
        self.p_recent.setPopupMode(QToolButton.InstantPopup)
        self.p_recent.setMenu(QMenu(self.p_recent)); self.p_recent.setToolTip(ui("Les phrases déjà analysées (avec le nombre de réponses de OpenAI gardées)"))
        row.addWidget(self.p_recent)
        row.addStretch()
        ll.addLayout(row)
        self.p_sentence = Browser(self)
        self.p_sentence.setMaximumHeight(52)
        self.p_sentence.hide()
        ll.addWidget(self.p_sentence)
        qrow = QHBoxLayout()
        self.p_q = QLineEdit(); self.p_q.setPlaceholderText(ui("Une question sur cette phrase ?  ex. : Pourquoi « que » et pas « qui » ?"))
        self.p_q.setStyleSheet("QLineEdit { border:1px solid #9aa4b2; border-radius:5px; padding:4px 6px; background:white; }"
                               "QLineEdit:focus { border:2px solid #2f5aa8; }")
        self.p_q.returnPressed.connect(self.ask_question)
        btn = ("QPushButton { background:#2f5aa8; color:white; border-radius:5px; padding:5px 12px; }"
               "QPushButton:disabled { background:#9aa9c4; }")
        self.p_ask = QPushButton(ui("Demander à OpenAI")); self.p_ask.clicked.connect(self.ask_question); self.p_ask.setStyleSheet(btn)
        self.p_ask.setMinimumWidth(self.p_ask.fontMetrics().horizontalAdvance("OpenAI réfléchit…") + 40)
        qrow.addWidget(QLabel("Question :")); qrow.addWidget(self.p_q, 1); qrow.addWidget(self.p_ask)
        ll.addLayout(qrow)
        self.p_status = QLabel()
        self.p_status.setWordWrap(True); self.p_status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        ll.addWidget(self.p_status)
        vsplit = QSplitter(Qt.Vertical)
        self.p_answer = Browser(self)
        self.p_view = QGraphicsView(QGraphicsScene(self))
        self.p_view.setRenderHint(QPainter.Antialiasing); self.p_view.setRenderHint(QPainter.TextAntialiasing)
        self.p_view.setBackgroundBrush(QBrush(QColor("#f7f6f2")))
        self.p_view.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.p_view.hide()
        self.p_table = Browser(self)
        self.p_table.setHtml('<h2>' + ui("Analyse de la phrase") + '</h2><p>' +
                             ui("Écrivez une phrase et cliquez sur Analyser, ou choisissez un exemple. Cliquez ensuite sur un mot du diagramme pour explorer la grammaire.") + '</p>')
        for wdg in (self.p_view, self.p_table):
            vsplit.addWidget(wdg)
        vsplit.setSizes([420, 330])
        ll.addWidget(vsplit, 1)
        self.p_history, self.p_worker = [], None
        self.p_panel = Browser(self)
        self.p_panel.setHtml("<p class='muted'>Analysez une phrase, puis cliquez sur un mot, une fonction (au-dessus des flèches) "
                             "ou un groupe (sous les mots) pour voir la notion et les sections des livres qui en traitent.</p>")
        self.p_rtabs = QTabWidget()
        self.p_rtabs.addTab(self.p_answer, "OpenAI"); self.p_rtabs.addTab(self.p_panel, ui("Notion"))
        split.addWidget(left); split.addWidget(self.p_rtabs); split.setSizes([900, 560])
        self.phrase, self.p_sel = None, None
        return split

    def phrase_concept(self, cid):
        self.p_rtabs.setCurrentWidget(self.p_panel)
        self.p_panel.setHtml(f"<p><a href='concept:{cid}'>voir dans le diagramme des notions ↗</a></p>" + self.concept_html(Q.api_concept({}, cid)))

    def phrase_token(self, i):
        self.p_sel = i
        self.draw_phrase()
        t = self.phrase["tokens"][i]
        n = (t["function"] or t["nature"] or [None])[0]
        if n:
            self.phrase_concept(n["id"])

    def draw_phrase(self):
        self.p_view.show()
        self.p_sentence.show()
        a = self.phrase
        toks = a["tokens"]
        col = lambda tree: TREE_COLORS.get(tree, ("#667085",))[0]
        self.p_sentence.setHtml(" ".join(f"<a href='pconcept:{n['id']}' style='color:{col(n['tree'])}' title='{esc(n['why'])}'>{esc(n['name'])}</a> ·"
                                         for n in a["sentence"]) + ui(" <span class='muted'>analyse automatique ({}), à vérifier</span>").format(esc(a['model'])))
        sc = self.p_view.scene(); sc.clear()
        f_tok, f_small, f_tiny = QFont(), QFont(), QFont()
        f_tok.setPointSize(16); f_small.setPointSize(10); f_tiny.setPointSize(9)
        fm_tok, fm_small, fm_tiny = QFontMetrics(f_tok), QFontMetrics(f_small), QFontMetrics(f_tiny)
        vshort = lambda t: " · ".join([v["name"].lower() for v in t["verb"] if v["slug"] != "indicatif" or len(t["verb"]) == 1][-2:])
        cx, cw, x = [], [], 10
        for t in toks:
            w = max(fm_tok.horizontalAdvance(t["text"]), fm_small.horizontalAdvance(t["pos_fr"]), fm_tiny.horizontalAdvance(vshort(t)), 18) + 20
            cx.append(x + w / 2); cw.append(w); x += w
        arcs = [dict(t=t, lo=min(t["i"], t["head"]), hi=max(t["i"], t["head"])) for t in toks if t["head"] != t["i"] and t["pos"] != "PUNCT"]
        arcs.sort(key=lambda r: r["hi"] - r["lo"])
        for r in arcs:
            r["level"] = 1 + max([o["level"] for o in arcs if o is not r and "level" in o and o["lo"] >= r["lo"] and o["hi"] <= r["hi"]] or [0])
        LH = 26
        base = 20 + max([r["level"] for r in arcs] or [1]) * LH

        def text_item(s, font, color, x, y, link=None, tip=None, bold=False):
            it = ClickText(s, link, self)
            if bold:
                font = QFont(font); font.setBold(True)
            it.setFont(font); it.setBrush(QBrush(QColor(color)))
            br = it.boundingRect()
            it.setPos(x - br.width() / 2, y - br.height() / 2)
            if tip:
                it.setToolTip(tip)
            sc.addItem(it)
            return it

        pen = QPen(QColor("#9aa3b2"), 1.2)
        for r in arcs:
            t = r["t"]
            x1, x2 = cx[t["head"]], cx[t["i"]]
            sg = 1 if x2 > x1 else -1
            xs, y = x1 + sg * 6, base - r["level"] * LH
            path = QPainterPath(QPointF(xs, base)); path.lineTo(xs, y + 8); path.quadTo(xs, y, xs + sg * 8, y)
            path.lineTo(x2 - sg * 8, y); path.quadTo(x2, y, x2, y + 8); path.lineTo(x2, base - 2)
            pi = QGraphicsPathItem(path); pi.setPen(pen); sc.addItem(pi)
            head = QPainterPath(QPointF(x2 - 4, base - 8)); head.lineTo(x2, base - 1); head.lineTo(x2 + 4, base - 8); head.closeSubpath()
            hi = QGraphicsPathItem(head); hi.setBrush(QBrush(QColor("#9aa3b2"))); hi.setPen(QPen(Qt.NoPen)); sc.addItem(hi)
            n = t["arc_notion"]
            lw = fm_small.horizontalAdvance(t["label"]) + 8
            bg = QGraphicsRectItem((x1 + x2) / 2 - lw / 2, y - 8, lw, 16); bg.setBrush(QBrush(QColor("#f7f6f2"))); bg.setPen(QPen(Qt.NoPen)); sc.addItem(bg)
            text_item(t["label"], f_small, col("function") if n else "#667085", (x1 + x2) / 2, y,
                      f"pconcept:{n['id']}" if n else None, f"{n['name']} — {n['why']}" if n else t["dep"])
        for t in toks:
            i = t["i"]
            text_item(t["text"], f_tok, "#2f5aa8" if self.p_sel == i else "#1f2328", cx[i], base + 20, f"ptoken:{i}",
                      f"{t['lemma']} · {t['pos']} {t['morph']}", bold=self.p_sel == i)
            if t["pos_fr"]:
                n0 = (t["nature"] or [None])[0]
                text_item(t["pos_fr"], f_small, col("pos"), cx[i], base + 40, f"pconcept:{n0['id']}" if n0 else None, n0["name"] if n0 else t["pos"])
            if t["verb"]:
                text_item(vshort(t), f_tiny, col("verbcat"), cx[i], base + 54, f"pconcept:{t['verb'][-1]['id']}", ", ".join(v["name"] for v in t["verb"]))
        spans = sorted(a["spans"], key=lambda sp: (0 if sp["layer"] == "proposition" else 1, -(sp["end"] - sp["start"])))
        rows = []
        for sp in spans:
            r = next((k for k, row in enumerate(rows) if all(sp["end"] < o["start"] or sp["start"] > o["end"] for o in row)), None)
            if r is None:
                rows.append([]); r = len(rows) - 1
            rows[r].append(sp); sp["row"] = r
        by = base + 72
        for sp in spans:
            x1, x2 = cx[sp["start"]] - cw[sp["start"]] / 2 + 4, cx[sp["end"]] + cw[sp["end"]] / 2 - 4
            y = by + sp["row"] * 32
            color = QColor(col("unit") if sp["layer"] == "proposition" else "#8fbfae")
            path = QPainterPath(QPointF(x1, y - 6)); path.lineTo(x1, y)
            # interrupted where the span skips words (the main clause around a subordinate one)
            for k in range(sp["start"], sp["end"] + 1):
                if k not in sp.get("tokens", range(sp["start"], sp["end"] + 1)) and toks[k]["pos"] != "PUNCT":
                    path.lineTo(cx[k] - cw[k] / 2, y); path.moveTo(cx[k] + cw[k] / 2, y)
            path.lineTo(x2, y); path.lineTo(x2, y - 6)
            pi = QGraphicsPathItem(path); pi.setPen(QPen(color, 1.5)); sc.addItem(pi)
            name = sp["notion"]["name"].replace("Subordonnée ", "sub. ", 1).replace("Proposition ", "prop. ", 1)
            text_item(name, f_small, col("unit"), (x1 + x2) / 2, y + 12, f"pconcept:{sp['notion']['id']}",
                      f"{sp['notion']['name']} : « {sp['text']} » — {sp['notion']['why']}")
        sc.setSceneRect(sc.itemsBoundingRect().adjusted(-10, -10, 20, 20))
        # table of words
        pills = lambda lst: ", ".join(f"<a href='pconcept:{n['id']}' style='color:{col(n['tree'])}' title='{esc(n['why'])}'>{esc(n['name'])}</a>" for n in lst)
        h = ("<table cellspacing='0' cellpadding='3' width='100%'><tr><th align='left'>Mot</th><th align='left'>Nature</th>"
             "<th align='left'>Verbe</th><th align='left'>Fonction</th><th align='left' class='loc'>spaCy</th></tr>")
        for t in toks:
            if t["pos"] == "PUNCT":
                continue
            bg = " bgcolor='#e8eefb'" if self.p_sel == t["i"] else ""
            h += (f"<tr{bg}><td><a href='ptoken:{t['i']}'><b>{esc(t['text'])}</b></a> <span class='loc'>{esc(t['lemma'] if t['lemma'] != t['text'].lower() else '')}</span></td>"
                  f"<td>{pills(t['nature'])}</td><td>{pills(t['verb'])}</td><td>{pills(t['function']) or ('<span class=loc>' + esc(t['label']) + '</span>')}</td>"
                  f"<td class='loc'>{esc(t['pos'])} · {esc(t['dep'])} → {esc(toks[t['head']]['text'])}</td></tr>")
        h += "</table>"
        if a["spans"]:
            h += "<h3>Groupes et propositions</h3>" + "".join(
                f"<div><a href='pconcept:{sp['notion']['id']}' style='color:{col('unit')}'>{esc(sp['notion']['name'])}</a> « {esc(sp['text'])} » "
                f"<span class='loc'>{esc(sp['notion']['why'])}</span></div>" for sp in a["spans"])
        self.p_table.setHtml(h)


    def record(self, entry):
        if self.hpos >= 0 and self.history[self.hpos] == entry:
            return
        del self.history[self.hpos + 1:]
        self.history.append(entry); self.hpos = len(self.history) - 1

    def visit(self, entry):
        (self.select_concept if entry[0] == "concept" else self.open_topic)(entry[1], record=False)

    def go_back(self):
        if self.hpos > 0:
            self.hpos -= 1; self.visit(self.history[self.hpos])

    def go_forward(self):
        if self.hpos < len(self.history) - 1:
            self.hpos += 1; self.visit(self.history[self.hpos])
