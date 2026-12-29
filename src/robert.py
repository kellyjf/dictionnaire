"""Browse OCR readings independently of generated dictionary senses."""
from interface_language import ui
from desktop_style import THEME, caption, decorate
from sense_view import ExampleDelegate, example_html, paragraph, table
from html import escape
import hashlib
from collections import defaultdict
from reference import PageView
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QColor, QKeySequence
from PyQt5.QtWidgets import (QComboBox, QHBoxLayout, QLineEdit,
    QMessageBox, QPushButton, QShortcut,
    QSplitter, QTextBrowser, QVBoxLayout, QWidget, QTableWidget, QTableWidgetItem,
    QAbstractItemView, QHeaderView)


def luna_examples(db, article):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='exemples_robert_luna'").fetchone():
        return {}
    return dict(db.execute("""SELECT c.id,l.exemple FROM collocations_robert c
        JOIN articles_robert a ON a.id=c.article_id
        JOIN exemples_robert_luna l ON l.id=c.id AND l.lemme=a.lemme
          AND l.entete=coalesce(a.entete,'') AND l.construction=c.construction
          AND l.expression=c.expression AND l.page_pdf=c.page_pdf
        WHERE c.article_id=? AND trim(coalesce(c.exemple,''))='' AND l.exemple<>''""", (article,)))


def dictionary_combinations(db, lemma, original):
    """Append article-wide combinations only when the user opens the tab."""
    articles = db.execute("SELECT id,entete FROM articles_robert WHERE lemme=? ORDER BY id",
                          (lemma,)).fetchall()
    if not articles:
        return original

    def display():
        html = [original]
        for article, title in articles:
            generated = luna_examples(db, article)
            rows = []
            for rid, word, pattern, printed in db.execute("""
                    SELECT c.id,c.expression,c.construction,c.exemple
                    FROM collocations_robert c LEFT JOIN frequencies f ON f.word=c.expression
                    WHERE c.article_id=? ORDER BY f.frequency DESC,c.expression,c.id""", (article,)):
                sentence = example_html(generated.get(rid, printed), generated=rid in generated)
                rows.append((escape(word), escape(pattern), sentence))
            link = f'<a href="robert:{article}">Le Robert · {escape(title or lemma)}</a>'
            label = ui('Tous les sens')
            if generated:
                label += ' · <span style="color:#635490">GPT-6 Luna (' + str(len(generated)) + ')</span>'
            html.append(paragraph(f'<b>{link}</b> · {label}', margin='12px 0 6px 0'))
            html.append(table((ui('Associé'), ui('Forme'), ui('Exemple')), (23, 27, 50), rows))
        return ''.join(html)

    return display


def matches(db, query):
    """Return article ids for a literal sequence of tokens in partner text."""
    if not any(ch.isalnum() for ch in query):
        return set()
    phrase = '"' + query.replace('"', '""') + '"'
    return {r[0] for r in db.execute('''
        SELECT DISTINCT c.article_id FROM recherche_robert r
        JOIN collocations_robert c ON c.id=r.rowid
        WHERE recherche_robert MATCH ?''', (phrase,))}


class Combinations(QWidget):
    def __init__(self, parent, term, fold):
        super().__init__(parent, Qt.Window)
        self.setStyleSheet(THEME)
        self.app = parent
        self.db, self.fold = parent.db, fold
        self.setWindowTitle(ui('Le Robert · Dictionnaire des combinaisons de mots'))
        self.resize(1340, 800)
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.search = QLineEdit(placeholderText=ui('Rechercher un nom ou un mot associé…'))
        self.search.setClearButtonEnabled(True)
        bar.addWidget(self.search, 1)
        self.open_button = QPushButton(ui('Voir dans le dictionnaire'))
        self.open_button.clicked.connect(self.open_word)
        bar.addWidget(decorate(self.open_button, "book"))
        layout.addLayout(bar)
        self.info = caption()
        layout.addWidget(self.info)
        split = QSplitter()
        split.setHandleWidth(10)
        self.items = QTableWidget(0, 2)
        self.items.setHorizontalHeaderLabels([ui('Mot'), ui('Fréq.')])
        self.items.horizontalHeaderItem(1).setToolTip(ui('Fréquence par million · livres et films'))
        self.items.setColumnWidth(1, 80)
        self.items.setShowGrid(False)
        self.items.setAlternatingRowColors(True)
        self.items.setStyleSheet('QTableWidget::item {padding:2px 4px}')
        rows = self.items.verticalHeader()
        rows.setDefaultSectionSize(rows.defaultSectionSize()+4)
        self.items.verticalHeader().hide()
        self.items.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.items.setSelectionMode(QAbstractItemView.SingleSelection)
        self.items.setEditTriggers(QAbstractItemView.NoEditTriggers)
        index = self.items.horizontalHeader()
        index.setSectionResizeMode(0, QHeaderView.Stretch)
        index.setSortIndicatorShown(True)
        index.setSortIndicator(1, Qt.DescendingOrder)
        index.setSectionsClickable(True)
        index.sectionClicked.connect(lambda: self.filter(self.article if self.items.rowCount() else None))
        self.items.cellClicked.connect(lambda row, col: self.open_word() if col == 0 else None)
        pane = QSplitter(Qt.Vertical)
        self.variants = QComboBox()
        self.variants.setMaximumWidth(380)
        self.variants.setToolTip(ui('Articles pour ce mot'))
        self.variants.currentIndexChanged.connect(self.show_article)
        bar.insertWidget(1, self.variants)
        self.variants.hide()
        self.table = QTableWidget(0, 5)
        self.table.setItemDelegateForColumn(3, ExampleDelegate(self.table, lambda text: self.app.speak(text)))
        QShortcut(QKeySequence('Esc'), self, activated=parent.silence)
        self.table.setHorizontalHeaderLabels([ui('Associé'), ui('Fréq.'), ui('Forme'), ui('Exemple'), 'PDF'])
        self.table.horizontalHeaderItem(1).setToolTip(
            ui('Fréquence du mot associé seul, moyenne des livres et des films par million de mots.'))
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setShowGrid(False)
        self.table.setTextElideMode(Qt.ElideNone)
        self.table.setStyleSheet('QTableWidget::item {padding:7px;border-bottom:1px solid #e6eeed}')
        header = self.table.horizontalHeader()
        for col in (0, 2, 3):
            header.setSectionResizeMode(col, QHeaderView.Stretch)
        for col in (1, 4):
            header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        header.setMinimumSectionSize(65)
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)
        self.sort_col, self.descending = 1, True
        header.setSortIndicator(1, Qt.DescendingOrder)
        header.sectionClicked.connect(self.sort_by)
        self.resize_timer = QTimer(self, singleShot=True, interval=80)
        self.resize_timer.timeout.connect(self.table.resizeRowsToContents)
        header.sectionResized.connect(lambda: self.resize_timer.start())
        self.table.currentCellChanged.connect(self.preview)
        self.table.cellClicked.connect(self.click_cell)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.cell_menu)
        pane.addWidget(self.table)
        self.text = QTextBrowser()
        self.text.document().setDocumentMargin(18)
        self.text.setOpenLinks(False)
        self.text.anchorClicked.connect(lambda url: self.source_page(int(url.path())))
        self.text.setContextMenuPolicy(Qt.CustomContextMenu)
        self.text.customContextMenuRequested.connect(lambda pos: parent.menu(self.text, pos))
        split.addWidget(self.items)
        pane.addWidget(self.text)
        pane.setSizes([530, 150])
        split.addWidget(pane)
        self.pdf = PageView(compact=True)
        split.addWidget(self.pdf)
        close = QPushButton(ui('Fermer le PDF'))
        close.clicked.connect(self.pdf.hide)
        self.pdf.layout().addWidget(close)
        split.setSizes([244, 616, 480])
        split.setStretchFactor(1, 1)
        split.setStretchFactor(2, 1)
        self.pdf.hide()
        layout.addWidget(split, 1)
        layout.addWidget(caption(ui('OCR non vérifié · Par million : fréquence du mot associé seul (livres et films) · — : fréquence inconnue')))
        self.articles = [(i, name, fold(name), page, freq) for i, name, page, freq in self.db.execute(
            'SELECT a.id,a.lemme,a.page_pdf,f.frequency FROM articles_robert a '
            'LEFT JOIN frequencies f ON f.word=a.lemme ORDER BY a.id')]
        self.items.currentCellChanged.connect(self.display)
        self.timer = QTimer(self, singleShot=True, interval=180)
        self.timer.timeout.connect(self.filter)
        self.search.setText(term)
        self.search.textChanged.connect(lambda: self.timer.start())
        self.search.returnPressed.connect(self.filter)
        self.open_button.setAutoDefault(False)
        self.filter()
        self.search.selectAll()
        self.search.setFocus()

    def filter(self, selected=None):
        self.timer.stop()
        self.items.setRowCount(0)
        self.article = None
        self.rows = []
        self.table.setRowCount(0)
        self.text.clear()
        query = self.search.text().strip()
        key = self.fold(query)
        related = matches(self.db, query)
        self.variants.hide()
        self.groups = defaultdict(list)
        for i, name, norm, page, freq in self.articles:
            if norm.startswith(key) or i in related:
                order = 0 if norm == key else 1 if i in related else 2
                self.groups[name].append((order, freq is None, -(freq or 0), norm, i, name, page))
        candidates = []
        for group in self.groups.values():
            candidates.append(min(group, key=lambda c: (c[4] != selected, c[0])))
        header = self.items.horizontalHeader()
        desc = header.sortIndicatorOrder() == Qt.DescendingOrder
        candidates.sort(key=lambda c: c[3], reverse=desc and not header.sortIndicatorSection())
        if header.sortIndicatorSection():
            candidates.sort(key=lambda c: (c[1], c[2] if desc else -c[2]))
        self.items.setRowCount(len(candidates))
        focus = 0
        for r, (order, missing, neg, _, i, name, page) in enumerate(candidates):
            if i == selected or (selected is None and order < candidates[focus][0]):
                focus = r
            item = QTableWidgetItem(name)
            item.setToolTip(ui('Dictionnaire · PDF {}').format(page))
            item.setForeground(QColor('#14675f'))
            font = item.font()
            font.setUnderline(True)
            item.setFont(font)
            item.setData(Qt.UserRole, (i, name))
            self.items.setItem(r, 0, item)
            freq = QTableWidgetItem('—' if missing else f'{-neg:.0f}')
            freq.setTextAlignment(Qt.AlignCenter)
            self.items.setItem(r, 1, freq)
        total = len({article[1] for article in self.articles})
        self.info.setText(ui('Mots  {} / {}    ·    Cliquez sur la fréquence pour lire l’article ou sur la page pour voir le PDF.')
                          .format(len(candidates), total))
        self.open_button.setEnabled(bool(candidates))
        if candidates:
            self.items.setCurrentCell(focus, 1)
        elif not self.articles:
            self.text.setPlainText(ui('Pour importer le dictionnaire, exécutez python src/ocr.py.'))
        else:
            self.text.setPlainText(ui('Aucun résultat. Essayez une autre forme du mot.'))

    def display(self, row, col, previous, old_col):
        if row < 0 or row == previous:
            return
        selected, name = self.items.item(row, 0).data(Qt.UserRole)
        self.variants.blockSignals(True)
        self.variants.clear()
        for index, variant in enumerate(self.groups[name], 1):
            article, page = variant[4], variant[6]
            title, = self.db.execute('SELECT entete FROM articles_robert WHERE id=?', (article,)).fetchone()
            gloss = title[title.index('('):] if '(' in title and '+' not in title else ''
            self.variants.addItem(f'{index} · {name} {gloss} · PDF {page}', (article, name, gloss, page))
            self.variants.setItemData(index-1, title, Qt.ToolTipRole)
            if article == selected:
                self.variants.setCurrentIndex(index-1)
        self.variants.blockSignals(False)
        self.variants.setVisible(self.variants.count() > 1)
        self.show_article()

    def show_article(self):
        article, name, gloss, page = self.variants.currentData()
        self.items.item(self.items.currentRow(), 0).setData(Qt.UserRole, (article,name))
        self.article = article
        self.source = f'Le Robert · {name} · PDF {page}'
        self.heading = f'{escape(name)} {escape(gloss)}'
        self.generated = luna_examples(self.db, article)
        self.rows = self.db.execute("""
            SELECT c.expression,f.frequency,c.construction,c.exemple,c.page_pdf,c.id
            FROM collocations_robert c LEFT JOIN frequencies f ON f.word=c.expression
            WHERE c.article_id=? ORDER BY c.id""", (article,)).fetchall()
        if self.generated:
            self.rows = [(word, freq, pattern, self.generated.get(rid, example), page, rid)
                         for word, freq, pattern, example, page, rid in self.rows]
        self.fill()

    def sort_by(self, col):
        self.descending = not self.descending if col == self.sort_col else col == 1
        self.sort_col = col
        self.table.horizontalHeader().setSortIndicator(
            col, Qt.DescendingOrder if self.descending else Qt.AscendingOrder)
        row = self.table.currentRow()
        self.fill(self.rows[row][5] if row >= 0 else None)

    def fill(self, selected=None):
        col = self.sort_col
        self.rows.sort(key=lambda r: (self.fold(r[0]), self.fold(r[2]), r[5]))
        known = [r for r in self.rows if r[col] is not None]
        missing = [r for r in self.rows if r[col] is None]
        known.sort(key=lambda r: r[col] if col in (1,4) else self.fold(r[col]),
                   reverse=self.descending)
        self.rows = known + missing
        query = self.fold(self.search.text().strip())
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.rows))
        focus = None
        for i, (word, freq, pattern, example, page, rid) in enumerate(self.rows):
            match = bool(query and query in self.fold(word))
            if rid == selected or (selected is None and focus is None and match):
                focus = i
            value = '—' if freq is None else f'{freq:.0f}'
            for j, label in enumerate((word, value, pattern, example or '', str(page))):
                cell = QTableWidgetItem(label)
                cell.setToolTip(label)
                if j == 1:
                    cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if j in (0, 4):
                    cell.setForeground(QColor('#14675f'))
                    font = cell.font()
                    font.setUnderline(True)
                    cell.setFont(font)
                if j == 3 and rid in self.generated:
                    cell.setForeground(QColor('#635490'))
                    cell.setToolTip('GPT-6 Luna · ' + label)
                if match and j == 0:
                    cell.setBackground(QColor('#ffebac'))
                self.table.setItem(i, j, cell)
        self.table.blockSignals(False)
        self.table.resizeRowsToContents()
        if self.rows:
            self.table.setCurrentCell(focus or 0, 0)
            self.table.scrollToItem(self.table.currentItem(), QAbstractItemView.PositionAtCenter)
            self.preview()
        else:
            self.text.setHtml(self.heading)

    def preview(self, *_):
        row = self.table.currentRow()
        if not 0 <= row < len(self.rows):
            return
        word, _, pattern, example, page, rid = self.rows[row]
        credit = '<small>GPT-6 Luna · </small>' if rid in self.generated else ''
        self.source = f'Le Robert · {self.items.item(self.items.currentRow(), 0).data(Qt.UserRole)[1]} · PDF {page}'
        self.text.setHtml(f'<b>{self.heading}</b> · <a href="{page}">PDF {page}</a>'
                          f'<p>{escape(pattern)} · <b>{escape(word)}</b></p>'
                          + (f'<p>{credit}{escape(example)}</p>' if example else ''))

    def click_cell(self, row, col):
        if col == 0:
            self.app.lookup_word(self.rows[row][0])
        elif col == 4:
            self.source_page(self.rows[row][4])

    def cell_menu(self, pos):
        cell = self.table.itemAt(pos)
        if cell:
            self.table.setCurrentItem(cell)
            self.app.menu(self.table, pos)

    def open_word(self):
        name = self.items.item(self.items.currentRow(), 0).data(Qt.UserRole)[1]
        self.app.lookup_word(name)

    def source_page(self, number):
        from ocr import PDF
        try:
            digest = self.db.execute('SELECT sha256_pdf FROM pages_robert WHERE page_pdf=?',
                                     (number,)).fetchone()[0]
            if self.pdf.path != PDF and hashlib.sha256(PDF.read_bytes()).hexdigest() != digest:
                raise ValueError(ui('Le PDF ne correspond pas à la source importée.'))
            self.pdf.show()
            self.pdf.open(PDF, number)
        except (OSError, ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, ui('Source PDF'), str(exc))
