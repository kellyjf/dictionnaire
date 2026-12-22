"""Browse OCR readings independently of generated dictionary senses."""
from html import escape
import hashlib
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QImage, QPixmap, QColor
from PyQt5.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea,
    QSplitter, QTextBrowser, QVBoxLayout, QWidget, QTableWidget, QTableWidgetItem,
    QAbstractItemView, QHeaderView)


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
        super().__init__(parent)
        self.app = parent
        self.db, self.fold = parent.db, fold
        self.setWindowTitle('Le Robert · Dictionnaire des combinaisons de mots')
        self.resize(1020, 720)
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.search = QLineEdit(placeholderText='Rechercher un nom ou un mot associé…')
        self.search.setClearButtonEnabled(True)
        bar.addWidget(self.search)
        self.open_button = QPushButton('Voir dans le dictionnaire')
        self.open_button.clicked.connect(self.open_word)
        bar.addWidget(self.open_button)
        layout.addLayout(bar)
        self.info = QLabel()
        layout.addWidget(self.info)
        split = QSplitter()
        self.items = QListWidget()
        pane = QSplitter(Qt.Vertical)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(['Mot associé', 'Par million', 'Construction', 'Exemple', 'PDF'])
        self.table.horizontalHeaderItem(1).setToolTip(
            'Fréquence du mot associé seul, moyenne des livres et des films par million de mots.')
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setShowGrid(False)
        self.table.setStyleSheet('QTableWidget::item {padding:5px;border-bottom:1px solid #e6eeed}')
        header = self.table.horizontalHeader()
        for col in (0, 2, 3):
            header.setSectionResizeMode(col, QHeaderView.Stretch)
        for col in (1, 4):
            header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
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
        split.setSizes([270, 730])
        layout.addWidget(split, 1)
        layout.addWidget(QLabel('OCR non vérifié · Par million : fréquence du mot associé seul (livres et films) · — : fréquence inconnue'))
        self.articles = [(i, name, fold(name), page, freq) for i, name, page, freq in self.db.execute(
            'SELECT a.id,a.lemme,a.page_pdf,f.frequency FROM articles_robert a '
            'LEFT JOIN frequencies f ON f.word=a.lemme ORDER BY a.id')]
        self.items.currentItemChanged.connect(self.display)
        self.timer = QTimer(self, singleShot=True, interval=180)
        self.timer.timeout.connect(self.filter)
        self.search.setText(term)
        self.search.textChanged.connect(lambda: self.timer.start())
        self.search.returnPressed.connect(self.filter)
        self.open_button.setAutoDefault(False)
        self.filter()
        self.search.selectAll()
        self.search.setFocus()

    def filter(self):
        self.timer.stop()
        self.items.clear()
        self.rows = []
        self.table.setRowCount(0)
        self.text.clear()
        query = self.search.text().strip()
        key = self.fold(query)
        related = matches(self.db, query)
        candidates = []
        for i, name, norm, page, freq in self.articles:
            if norm.startswith(key) or i in related:
                order = 0 if norm == key else 1 if i in related else 2
                candidates.append((order, freq is None, -(freq or 0), norm, i, name, page))
        for order, _, _, _, i, name, page in sorted(candidates):
            label = f'{name}   ·   p. {page}' + ('   ↗' if order == 1 else '')
            item = QListWidgetItem(label, self.items)
            item.setData(Qt.UserRole, (i, name))
        self.info.setText(f'{len(candidates)} articles · ↗ mot associé · Effacez la recherche pour tout parcourir')
        self.open_button.setEnabled(bool(candidates))
        if candidates:
            self.items.setCurrentRow(0)
        elif not self.articles:
            self.text.setPlainText('Pour importer le dictionnaire, exécutez python src/ocr.py.')
        else:
            self.text.setPlainText('Aucun résultat. Essayez une autre forme du mot.')

    def display(self, item):
        if not item:
            return
        article, name = item.data(Qt.UserRole)
        title, page = self.db.execute('SELECT entete,page_pdf FROM articles_robert WHERE id=?',
                                      (article,)).fetchone()
        gloss = title[title.index('('):] if '(' in title and '+' not in title else ''
        self.article = article
        self.source = f'Le Robert · {name} · PDF {page}'
        self.heading = f'{escape(name)} {escape(gloss)}'
        self.rows = self.db.execute("""
            SELECT c.expression,f.frequency,c.construction,c.exemple,c.page_pdf,c.id
            FROM collocations_robert c LEFT JOIN frequencies f ON f.word=c.expression
            WHERE c.article_id=? ORDER BY c.id""", (article,)).fetchall()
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
        alpha = lambda r: (self.fold(r[0]), self.fold(r[2]), r[5])
        self.rows.sort(key=alpha)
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
            value = '—' if freq is None else f'{freq:.3f}'.replace('.', ',')
            for j, label in enumerate((word, value, pattern, example or '', str(page))):
                cell = QTableWidgetItem(label)
                cell.setToolTip(label)
                if j == 1:
                    cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if j == 4:
                    cell.setForeground(QColor('#14675f'))
                    font = cell.font()
                    font.setUnderline(True)
                    cell.setFont(font)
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
        word, _, pattern, example, page, _ = self.rows[row]
        self.source = f'Le Robert · {self.items.currentItem().data(Qt.UserRole)[1]} · PDF {page}'
        self.text.setHtml(f'<b>{self.heading}</b> · <a href="{page}">PDF {page}</a>'
                          f'<p>{escape(pattern)} · <b>{escape(word)}</b></p>'
                          + (f'<p>{escape(example)}</p>' if example else ''))

    def click_cell(self, row, col):
        if col == 4:
            self.source_page(self.rows[row][4])

    def cell_menu(self, pos):
        cell = self.table.itemAt(pos)
        if cell:
            self.table.setCurrentItem(cell)
            self.app.menu(self.table, pos)

    def open_word(self):
        name = self.items.currentItem().data(Qt.UserRole)[1]
        self.app.tabs.setCurrentIndex(0)
        self.app.follow(name)

    def source_page(self, number):
        from ocr import PDF
        import pymupdf
        try:
            digest = self.db.execute('SELECT sha256_pdf FROM pages_robert WHERE page_pdf=?',
                                     (number,)).fetchone()[0]
            if hashlib.sha256(PDF.read_bytes()).hexdigest() != digest:
                raise ValueError('Le PDF ne correspond pas à la source importée.')
            with pymupdf.open(PDF) as doc:
                pix = doc[number-1].get_pixmap(matrix=pymupdf.Matrix(1.8, 1.8))
                image = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
        except (OSError, ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, 'Source PDF', str(exc))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(f'Le Robert · PDF {number}')
        scroll = QScrollArea()
        label = QLabel()
        label.setPixmap(QPixmap.fromImage(image))
        scroll.setWidget(label)
        QVBoxLayout(dialog).addWidget(scroll)
        dialog.resize(1120, 820)
        dialog.exec_()
        dialog.deleteLater()
