"""Browse OCR readings independently of generated dictionary senses."""
from html import escape
import hashlib
from itertools import groupby
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea,
    QSplitter, QTextBrowser, QVBoxLayout, QWidget)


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
        self.text = QTextBrowser()
        self.text.document().setDocumentMargin(18)
        self.text.setOpenLinks(False)
        self.text.anchorClicked.connect(lambda url: self.source(int(url.path())))
        self.text.setContextMenuPolicy(Qt.CustomContextMenu)
        self.text.customContextMenuRequested.connect(lambda pos: parent.menu(self.text, pos))
        split.addWidget(self.items)
        split.addWidget(self.text)
        split.setSizes([270, 730])
        layout.addWidget(split, 1)
        layout.addWidget(QLabel('Transcription OCR non vérifiée · Cliquez sur un numéro de page pour voir le scan.'))
        self.articles = [(i, name, fold(name), page) for i, name, page in self.db.execute(
            'SELECT id,lemme,page_pdf FROM articles_robert ORDER BY id')]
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
        self.text.clear()
        query = self.search.text().strip()
        key = self.fold(query)
        related = matches(self.db, query)
        candidates = []
        for i, name, norm, page in self.articles:
            if norm.startswith(key) or i in related:
                order = 0 if norm == key else 1 if i in related else 2
                candidates.append((order, i, name, page))
        for order, i, name, page in sorted(candidates):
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
        html = [f'<h1>{escape(name)}</h1><p>{escape(gloss)} <a href="{page}">PDF {page}</a></p>']
        rows = self.db.execute('''SELECT construction,page_pdf,expression,exemple
            FROM collocations_robert WHERE article_id=? ORDER BY id''', (article,))
        key = self.fold(self.search.text().strip())
        for (pattern, number), group in groupby(rows, key=lambda r: r[:2]):
            html.append(f'<h3 style="color:#14675f">{escape(pattern)} · <a href="{number}">p. {number}</a></h3>')
            parts = []
            for _, _, phrase, example in group:
                value = escape(phrase)
                if key and key in self.fold(phrase):
                    value = f'<b style="background:#ffebac">{value}</b>'
                if example:
                    value += f' <i style="color:#536675">— {escape(example)}</i>'
                parts.append(value)
            html.append('<p>' + ' &nbsp;•&nbsp; '.join(parts) + '</p>')
        self.text.setHtml(''.join(html))
        self.text.verticalScrollBar().setValue(0)

    def open_word(self):
        name = self.items.currentItem().data(Qt.UserRole)[1]
        self.app.tabs.setCurrentIndex(0)
        self.app.follow(name)

    def source(self, number):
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
