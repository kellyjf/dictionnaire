"""Shared page viewer and cross-book search for the difficulties collection."""

from interface_language import ui
from desktop_style import THEME, decorate, caption
from pathlib import Path
from contextlib import closing
import shutil
import sqlite3
import sys

from PyQt5.QtCore import Qt, QTimer, QProcess
from PyQt5.QtGui import QPixmap, QImage, QPainter, QColor
from PyQt5.QtWidgets import (
    QWidget,
    QComboBox,
    QHeaderView,
    QLabel,
    QHBoxLayout,
    QVBoxLayout,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QLineEdit,
    QFileDialog,
    QMessageBox,
    QTextBrowser,
    QTabWidget,
)
import pymupdf as pdf

from cards import button
from pdf_zoom import PdfZoom
import difficulty_index as layout_index
import difficulty_entries
import re
from library_db import component, consolidated, store_file

ROOT = Path(__file__).resolve().parents[1]
BOOKS = ROOT / "sources/difficultes"
INDEX = component("difficultes.db")


class PageView(QWidget):
    def __init__(self, compact=False, *, focus_entry=False):
        super().__init__()
        self.path = self.doc = None
        self.focus_entry = focus_entry
        self.auto_fit = False
        self.zoom = 1
        self.query = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        self.prev = button("‹", lambda: self.number.stepDown())
        self.next = button("›", lambda: self.number.stepUp())
        self.number = QSpinBox()
        self.number.setKeyboardTracking(False)
        self.number.setPrefix("PDF ")
        self.mark = None
        self.print_label = QLabel()
        self.number.valueChanged.connect(self.turn)
        self.number.setMinimum(1)
        zoom_out = button("−", lambda: self.scale(self.zoom / 1.25))
        fit = button(ui("Page entière"), lambda: self.scale(1))
        zoom_in = button("+", lambda: self.scale(self.zoom * 1.25))
        if compact:
            bar.setSpacing(5)
            for control, name, label in (
                    (self.prev, "back", ui("Page précédente")), (self.next, "next", ui("Page suivante")),
                    (zoom_out, "minus", ui("Réduire")), (fit, "fit", ui("Page entière")),
                    (zoom_in, "plus", ui("Agrandir"))):
                control.setText(label)
                decorate(control, name, compact=True)
        for w in (self.prev, self.number, self.next, self.print_label, zoom_out, fit, zoom_in):
            bar.addWidget(w)
            if compact and w is self.print_label:
                bar.addStretch()
        layout.addLayout(bar)
        self.scroll = QScrollArea()
        self.scroll.setAlignment(Qt.AlignCenter)
        self.scroll.setStyleSheet("QScrollArea {background:#e0e7e7;border:none}")
        self.image = QLabel()
        self.scroll.setWidget(self.image)
        self.zoom_input = PdfZoom(
            self.scroll, lambda: self.zoom, self.scale, lambda: (self.path, self.number.value())
        )
        self.scroll.setMinimumSize(240, 160)
        layout.addWidget(self.scroll, 1)
        self.delay = QTimer(self, interval=65, singleShot=True)
        self.delay.timeout.connect(self.paint_page)
        self.changed = None

    def open(self, path, number, query="", mark=None):
        self.mark = (number, mark) if mark else None
        if path != self.path:
            copy = ROOT / "exports" / (path.stem + " - OCR.pdf")
            doc = pdf.open(copy if copy.exists() and copy.stat().st_mtime >= path.stat().st_mtime else path)
            if not len(doc) or doc.needs_pass:
                doc.close()
                raise ValueError(ui("PDF vide ou protégé."))
            if self.doc:
                self.doc.close()
            self.path, self.doc = path, doc
            self.zoom = 1
        self.query = query
        self.number.blockSignals(True)
        self.number.setMaximum(len(self.doc))
        if self.focus_entry:
            self.number.setToolTip(f"PDF 1 – {len(self.doc)}")
            self.auto_fit = True
        else:
            self.number.setSuffix(f" / {len(self.doc)}")
        self.number.setValue(number)
        self.number.blockSignals(False)
        self.turn()

    def turn(self):
        if self.doc:
            printed = layout_index.printed(
                layout_index.edition(self.path, len(self.doc)), self.number.value()
            )
            printed_label = 'p. {}' if self.focus_entry else ui('Imprimé · {}')
            self.print_label.setText(printed_label.format(printed) if printed else "")
            self.prev.setEnabled(self.number.value() > 1)
            self.next.setEnabled(self.number.value() < len(self.doc))
            self.scroll.verticalScrollBar().setValue(0)
            if self.changed:
                self.changed(self.path, self.number.value())
            self.paint_page()

    def scale(self, zoom):
        self.auto_fit = False
        self.zoom = min(5, max(0.5, zoom))
        self.paint_page()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.delay.start()

    def paint_page(self):
        self.delay.stop()
        if not self.doc:
            return
        p = self.doc[self.number.value() - 1]
        size = self.scroll.maximumViewportSize()
        dpr = self.devicePixelRatioF()
        scale = min((size.width() - 4) / p.rect.width, (size.height() - 4) / p.rect.height)
        marked = self.mark and self.mark[0] == self.number.value()
        left, right = 0, p.rect.width
        if self.auto_fit:
            # Fit a full column, even when the heading marker covers only one word.
            if marked:
                edition = layout_index.edition(self.path, len(self.doc))
                split = difficulty_entries.column_split(edition, self.number.value(), right)
                if self.mark[1][0] < split:
                    right = split
                elif split < right:
                    left = split
            self.zoom = max(1, (size.width() - 16) / (right - left) / max(0.05, scale))
        scale = min(5000 / max(p.rect.width, p.rect.height), max(0.05, scale * self.zoom * dpr))
        pix = p.get_pixmap(matrix=pdf.Matrix(scale, scale), colorspace=pdf.csRGB)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
        if self.query.strip():
            painter = QPainter(img)
            for hit in p.search_for(self.query.strip()):
                rect = (hit * p.rotation_matrix * pdf.Matrix(scale, scale)).irect
                painter.fillRect(rect.x0, rect.y0, rect.width, rect.height, QColor(255, 193, 0, 92))
            painter.end()
        if marked:
            x, y, w, h = self.mark[1]
            painter = QPainter(img)
            painter.setPen(QColor("#e27513"))
            painter.fillRect(
                int(x * scale) - 4,
                int(y * scale) - 2,
                int(w * scale) + 8,
                int(h * scale) + 4,
                QColor(255, 196, 0, 55),
            )
            painter.drawRect(int(x * scale) - 4, int(y * scale) - 2, int(w * scale) + 8, int(h * scale) + 4)
            painter.end()
        result = QPixmap.fromImage(img)
        result.setDevicePixelRatio(dpr)
        self.image.setPixmap(result)
        self.image.adjustSize()
        if marked and (self.auto_fit or self.zoom > 1):
            # A marked heading can be in either column, well beyond the first viewport.
            x, y, w, h = self.mark[1]
            viewport = self.scroll.viewport().size()
            center = (left + right) / 2 if self.auto_fit else x + w / 2
            self.scroll.horizontalScrollBar().setValue(int(center * scale / dpr - viewport.width() / 2))
            self.scroll.verticalScrollBar().setValue(int(y * scale / dpr - viewport.height() / 6))


def index_book(path, destination):
    """Run in a separate process so large scans never block Qt."""
    with pdf.open(path) as doc, closing(sqlite3.connect(destination)) as db, db:
        pages = difficulty_entries.page_table(db)
        db.execute(
            f"CREATE TABLE IF NOT EXISTS {pages}(book TEXT, page INTEGER, body TEXT, PRIMARY KEY(book,page))"
        )
        rows = []
        model = ROOT / "data/tessdata"
        for n, p in enumerate(doc, 1):
            text = p.get_text(sort=True)
            if not text.strip() and p.get_images():
                kwargs = dict(tessdata=str(model)) if (model / "fra.traineddata").exists() else {}
                tp = p.get_textpage_ocr(language="fra", dpi=300, full=True, **kwargs)
                text = p.get_text(textpage=tp, sort=True)
            rows.append((path.name, n, text))
            if n % 10 == 0:
                print(n, flush=True)
        # Finish OCR before taking the shared library's write lock.
        if consolidated(destination):
            store_file(db, path)
        db.execute(f"DELETE FROM {pages} WHERE book=?", (path.name,))
        db.executemany(f"INSERT INTO {pages} VALUES (?,?,?)", rows)
        db.execute("CREATE TABLE IF NOT EXISTS books(name TEXT PRIMARY KEY, stamp INTEGER)")
        db.execute("INSERT OR REPLACE INTO books VALUES (?,?)", (path.name, path.stat().st_mtime_ns))


class Difficulties(QWidget):
    def __init__(self, app, directory=BOOKS, index=INDEX):
        super().__init__(app, Qt.Window)
        self.setStyleSheet(THEME)
        self.app, self.directory, self.index = app, directory, index
        self.resize(1150, 820)
        self.setWindowTitle(ui("Difficultés du français"))
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.search = QLineEdit(placeholderText=ui("Chercher dans tous les ouvrages…"))
        self.search.setClearButtonEnabled(True)
        toggle = button("Index", lambda: self.tree.setVisible(not self.tree.isVisible()))
        self.scope = QComboBox()
        self.scope.currentIndexChanged.connect(self.populate)
        bar.addWidget(toggle)
        bar.addWidget(self.scope)
        bar.addWidget(self.search, 1)
        bar.addWidget(decorate(button(ui("Ajouter des PDF"), self.add), "plus"))
        bar.addWidget(decorate(button(ui("Actualiser"), self.reload), "refresh", compact=True))
        layout.addLayout(bar)
        split = QSplitter()
        layout.addWidget(split, 1)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([ui("Rubrique"), ui("Livre"), ui("Impr."), "PDF"])
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, 4):
            self.tree.header().setSectionResizeMode(col, QHeaderView.ResizeToContents)
        self.tree.setWordWrap(True)
        self.tree.headerItem().setToolTip(2, ui("Numéro imprimé dans le livre"))
        self.tree.headerItem().setToolTip(3, ui("Page du fichier PDF"))
        split.setHandleWidth(10)
        self.viewer = PageView(compact=True)
        self.viewer.changed = self.display_text
        self.text = QTextBrowser()
        self.text.setContextMenuPolicy(Qt.CustomContextMenu)
        self.text.customContextMenuRequested.connect(lambda pos: app.menu(self.text, pos))
        self.tabs = QTabWidget()
        self.tabs.addTab(self.viewer, ui("Page du PDF"))
        self.tabs.addTab(self.text, ui("Texte sélectionnable"))
        split.addWidget(self.tree)
        split.addWidget(self.tabs)
        split.setSizes([475, 675])
        self.info = caption()
        footer = QHBoxLayout()
        footer.addWidget(self.info,1)
        self.compare = decorate(button(ui('Comparer avec une règle')+'…',self.compare_section),
                                'grammar',shortcut='Alt+R')
        self.compare.setShortcut('Alt+R')
        self.compare.setVisible(bool(getattr(app,'rule_book',None)))
        self.compare.setEnabled(False)
        footer.addWidget(self.compare)
        layout.addLayout(footer)
        self.tree.currentItemChanged.connect(self.select)
        self.tree.itemClicked.connect(self.return_to_entry)
        self.timer = QTimer(self, interval=220, singleShot=True)
        self.timer.timeout.connect(self.populate)
        self.search.textChanged.connect(lambda: self.timer.start())
        self.search.returnPressed.connect(self.populate)
        self.worker = QProcess(self)
        self.worker.finished.connect(self.completed)
        self.worker.readyReadStandardOutput.connect(self.progress)
        self.books = {}
        self.outlines = {}
        self.pages = {}
        self.queue = []

    def add(self):
        paths, _ = QFileDialog.getOpenFileNames(self, ui("Ouvrages de difficultés"), "", "PDF (*.pdf *.PDF)")
        self.directory.mkdir(parents=True, exist_ok=True)
        for name in paths:
            dest = self.directory / Path(name).name
            if not dest.exists():
                shutil.copy2(name, dest)
            elif Path(name).resolve() != dest.resolve():
                QMessageBox.warning(
                    self, ui("Fichier existant"), ui('{} existe déjà. Choisissez un autre nom.').format(dest.name)
                )
        self.reload()

    def open_indexed(self, item, page):
        path = difficulty_entries.source(self.directory, item.book)
        if not path.is_file():
            self.tabs.hide()
            self.compare.setEnabled(False)
            self.info.setText(ui('PDF introuvable · {}').format(item.book))
            return
        if path not in self.books:
            self.reload(indexed_only=True)
        if path not in self.books:
            return
        if not 1 <= page <= self.books[path][0]:
            self.tabs.hide()
            self.compare.setEnabled(False)
            self.info.setText(ui('Source modifiée ou ambiguë. Vérifiez le lien.'))
            return
        self.scope.blockSignals(True)
        for i in range(self.scope.count()):
            if self.scope.itemData(i) == path:
                self.scope.setCurrentIndex(i)
                break
        self.scope.blockSignals(False)
        self.search.setText(item.title)
        self.populate()
        nodes = self.tree.findItems('', Qt.MatchContains | Qt.MatchRecursive)
        found = [node for node in nodes
                 if node.data(0, Qt.UserRole) == (str(path), item.page, item.mark)]
        if len(found) == 1:
            node = found[0]
            if node.parent():
                node.parent().setExpanded(True)
            self.tree.setCurrentItem(node)
            self.tree.scrollToItem(node)
        self.tabs.setCurrentIndex(0)
        self.tabs.show()
        mark = item.mark if page == item.page else None
        self.viewer.open(path, page, item.title, mark)

    def reload(self, *, indexed_only=False):
        if self.worker.state():
            return
        self.queue.clear()
        self.books.clear()
        self.outlines.clear()
        self.pages.clear()
        if indexed_only:
            db = difficulty_entries.connect(self.index)
        else:
            self.index.parent.mkdir(exist_ok=True, parents=True)
            db = sqlite3.connect(self.index)
            db.execute("CREATE TABLE IF NOT EXISTS books(name TEXT PRIMARY KEY, stamp INTEGER)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS layouts(book TEXT PRIMARY KEY,stamp INTEGER,version INTEGER)"
            )
            stamps = dict(db.execute("SELECT * FROM books"))
            layouts = dict(
                db.execute("SELECT book,stamp FROM layouts WHERE version=?", (layout_index.VERSION,))
            )
        if indexed_only:
            indexed = {row[0] for row in db.execute(f'SELECT DISTINCT book FROM {difficulty_entries.page_table(db)}')}
        self.scope.blockSignals(True)
        self.scope.clear()
        self.scope.addItem(ui("Tous les ouvrages"), None)
        paths = list(self.directory.glob("*.[pP][dD][fF]"))
        if self.directory == BOOKS:
            paths.extend(p for p in BOOKS.parent.glob("*.pdf") if "difficulte" in self.app.fold(p.stem))
        for path in sorted({p.name: p for p in paths}.values()):
            try:
                with pdf.open(path) as doc:
                    if not len(doc) or doc.needs_pass:
                        raise ValueError(ui("PDF vide ou protégé."))
                    self.books[path] = (len(doc), doc.get_toc())
            except (RuntimeError, ValueError, OSError) as exc:
                QMessageBox.warning(self, "PDF", str(exc))
                continue
            book = layout_index.edition(path, self.books[path][0])
            self.scope.addItem(book or path.stem[:28], path)
            stamp = path.stat().st_mtime_ns
            if indexed_only and path.name not in indexed:
                continue
            if indexed_only or stamps.get(path.name) == stamp:
                self.read_pages(db, path)
            else:
                self.queue.append((path, False))
            if book:
                if indexed_only or layouts.get(path.name) == stamp:
                    self.read_outline(db, path)
                else:
                    self.queue.append((path, True))
        self.scope.blockSignals(False)
        db.close()
        if not indexed_only:
            self.populate()
            self.advance()

    def read_pages(self, db, path):
        for page, text in db.execute(
            f"SELECT page,body FROM {difficulty_entries.page_table(db)} WHERE book=? ORDER BY page", (path.name,)
        ):
            body = " ".join(text.split())
            self.pages[path, page] = (text, self.app.fold(body), body)

    def read_outline(self, db, path):
        entries = {}
        for i, page, x, y, w, h, title, section, preview in db.execute(
            "SELECT entry,page,x,y,w,h,title,section,preview FROM outline WHERE book=? ORDER BY rowid",
            (path.name,),
        ):
            if not section:
                entries[i] = []
            entries[i].append((title, page, (x, y, w, h), section, preview))
        self.outlines[path] = entries.values()

    def advance(self):
        if self.queue:
            self.active, self.layout_job = self.queue.pop(0)
            self.info.setText("Indexation · " + self.active.name)
            self.worker.start(
                sys.executable,
                [
                    str(Path(layout_index.__file__ if self.layout_job else __file__).resolve()),
                    str(self.active),
                    str(self.index),
                ],
            )

    def progress(self):
        page = bytes(self.worker.readAllStandardOutput()).decode().strip().splitlines()
        if page:
            self.info.setText(ui('Indexation · {} · p. {}').format(self.active.name, page[-1]))

    def completed(self, code, status):
        if code or status != QProcess.NormalExit:
            QMessageBox.warning(
                self,
                ui("Indexation"),
                bytes(self.worker.readAllStandardError()).decode(errors="replace")[-500:],
            )
        else:
            db = sqlite3.connect(self.index)
            (self.read_outline if self.layout_job else self.read_pages)(db, self.active)
            db.close()
            self.populate()
        self.advance()

    def alphabet(self, paths, key):
        entries = []
        for path in paths:
            for group in self.outlines.get(path, ()):
                title = group[0][0]
                if key and key not in self.app.fold(title):
                    continue
                name = re.sub(r"^(?:\([^)]+\) |[SD][’']|SE |\[)", "", title)
                entries.append((self.app.fold(name).replace("œ", "oe"), path, group))
        letters = {}
        first = None
        for name, path, group in sorted(entries, key=lambda row: row[0]):
            letter = name[0].upper() if name else "?"
            if letter not in letters:
                letters[letter] = QTreeWidgetItem(self.tree, [letter])
            book = layout_index.edition(path, self.books[path][0])
            heading = letters[letter]
            for title, page, mark, section, preview in group:
                label = f"{section}  {preview}" if section else title
                parent = heading if section else letters[letter]
                node = QTreeWidgetItem(
                    parent,
                    [
                        label,
                        book if not section else "",
                        str(layout_index.printed(book, page) or ""),
                        str(page),
                    ],
                )
                node.setForeground(0, QColor("#984260" if section else "#594883"))
                node.setData(0, Qt.UserRole, (str(path), page, mark))
                node.setData(0, Qt.UserRole+1, (title,section))
                node.setToolTip(0, label)
                if not section:
                    heading = node
                    if first is None or self.app.fold(title) == key:
                        first = node
        if key:
            for node in letters.values():
                node.setExpanded(True)
        return first, len(entries)

    def populate(self):
        self.timer.stop()
        self.tree.clear()
        key = self.app.fold(" ".join(self.search.text().split()))
        paths = [p for p in self.books if self.scope.currentData() in (None, p)]
        first, count = self.alphabet(paths, key)
        for path in paths:
            if not key and path in self.outlines:
                continue
            length, toc = self.books[path]
            book = layout_index.edition(path, length)
            root = QTreeWidgetItem(["Texte · " + book if book else path.stem])
            stack = {0: root}
            if key:
                rows = []
                for page in range(1, length + 1):
                    _, norm, body = self.pages.get((path, page), ("", "", ""))
                    start = norm.find(key)
                    if start >= 0:
                        rows.append((1, f"{body[max(0, start - 25) : start + 65]}", page))
            elif sum(1 for _, _, page in toc if 1 <= page <= length) > 1:
                rows = toc
            else:
                rows = []
                for page in range(1, length + 1):
                    if (page - 1) % 25 == 0:
                        rows.append((1, f"Pages {page}–{min(page + 24, length)}", 0))
                    text = self.pages.get((path, page), ("",))[0].strip()
                    line = " ".join(text.partition("\n")[0].split()).strip("0123456789 ")
                    rows.append((2, f"p. {page}  {line[:42]}", page))
            for level, label, page in rows:
                node = QTreeWidgetItem(stack.get(level - 1, root), [label])
                stack[level] = node
                if 1 <= page <= length:
                    node.setText(2, str(layout_index.printed(book, page) or ""))
                    node.setText(3, str(page))
                    node.setData(0, Qt.UserRole, (str(path), page))
                    if first is None:
                        first = node
                    count += 1
            if root.childCount():
                self.tree.addTopLevelItem(root)
                root.setExpanded(True)
        if first:
            if not key and self.outlines and first.parent():
                self.select(first)
            else:
                self.tree.setCurrentItem(first)
                self.tree.scrollToItem(first)
        else:
            self.select(None)
        self.info.setText(
            ui('{} résultats  ·  Ouvrages  {} / {}').format(count, len(paths), len(self.books))
            if self.books
            else ui("Ajoutez vos PDF ou placez-les dans sources/difficultes/.")
        )

    def return_to_entry(self, node, column):
        data = node.data(0, Qt.UserRole)
        if data and data[1] != self.viewer.number.value():
            self.select(node)

    def select(self, node):
        data = node.data(0, Qt.UserRole) if node else None
        self.compare.setEnabled(False)
        if node and not data:
            return
        self.tabs.setVisible(bool(data))
        if data:
            self.viewer.open(Path(data[0]), data[1], self.search.text(), *data[2:])

    def compare_section(self):
        node = self.tree.currentItem()
        if not node or not node.data(0,Qt.UserRole+1):
            return
        path,page,mark = node.data(0,Qt.UserRole)
        title,section = node.data(0,Qt.UserRole+1)
        book = Path(path).name
        try:
            with closing(difficulty_entries.connect(self.index)) as db:
                found = db.execute('''SELECT entry FROM outline WHERE book=? AND page=? AND title=?
                    AND section=? AND x=? AND y=? AND w=? AND h=?''',(book,page,title,section,*mark)).fetchall()
        except (sqlite3.Error,OSError):
            found = []
        if len(found)!=1:
            self.info.setText(ui('Source modifiée ou ambiguë. Vérifiez le lien.'))
            return
        heading = difficulty_entries.Heading(book,title,page,mark,None,'',found[0][0])
        choices = difficulty_entries.sections(self.index,heading)
        if section:
            choices = [item for item in choices if item.section==section and item.mark==mark and item.page==page]
        self.app.choose_passage(choices,self.compare,True)

    def display_text(self, path, page):
        node = self.tree.currentItem()
        data = node.data(0,Qt.UserRole) if node else None
        self.compare.setEnabled(bool(data and len(data)==3 and data[:2]==(str(path),page)
                                     and self.viewer.mark==(page,data[2])))
        self.source = f"{path.stem} · PDF {page}"
        self.text.setPlainText(self.pages.get((path, page), (ui("Indexation en attente…"),))[0])
        if self.search.text():
            self.text.find(self.search.text())


if __name__ == "__main__":
    index_book(Path(sys.argv[1]), Path(sys.argv[2]))
