"""Nuances browser and dictionary panel."""
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from html import escape
import sqlite3
from urllib.parse import quote

from PyQt5.QtCore import Qt, QUrl, QSaveFile, QIODevice
from PyQt5.QtGui import QImage, QTextDocument
from PyQt5.QtWidgets import (QMenu, QPushButton, QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QLabel, QLineEdit,
                             QCheckBox, QFileDialog, QMessageBox, QHeaderView, QTreeWidget, QTreeWidgetItem, QTextBrowser, QTabWidget)

from cards import button
from media_generation import GenerationDialog
from library_db import consolidated, store_file
from nuances import DB, ROOT, key, personal
from reference import PageView
from sense_view import table

PDF = ROOT / 'sources/Nuances.pdf'
PICTURES = ROOT / 'exports/nuances'


def lemma(label):
    return label.partition(' (')[0]


@dataclass
class Group:
    id: int
    title: str
    explanation: str
    model: str
    words: list = field(default_factory=list)
    pages: set = field(default_factory=set)
    contrasts: dict = field(default_factory=dict)

    @property
    def picture(self):
        return PICTURES / f'{self.id}.png'

    def image_prompt(self):
        lines = [
            "Illustration pédagogique horizontale en gouache sur papier ivoire, contours à l’encre.",
            "Une vignette par terme, dans l’ordre. Montre la différence par des scènes concrètes.",
            "Sous chaque scène, écris seulement le terme exact avec ses accents. Aucun autre texte.",
        ]
        if self.explanation:
            lines.append(self.explanation)
        for term in self.terms():
            lines.append(" — ".join([term, *self.contrasts.get(term, ())]))
        return "\n".join(lines)

    def comparison(self):
        if not self.contrasts:
            return ''
        rows = []
        for word in self.terms():
            nuance, example = self.contrasts.get(word, ('En attente', '—'))
            link = (f'<a href="word:{quote(lemma(word), safe="")}" style="color:#14675f">'
                    f'<b>{escape(word)}</b></a>')
            rows.append((link, escape(nuance), escape(example)))
        return table(('Mot', 'Nuance', 'Exemple en contexte'), (20, 38, 42), rows)

    def terms(self):
        return list(dict.fromkeys([self.title, *self.words]))

    def html(self, compact=False, picture=""):
        links = ' &nbsp;·&nbsp; '.join(
            f'<a style="color:#14675f" href="word:{quote(lemma(w), safe="")}">{escape(w)}</a>'
            for w in self.terms())
        text = escape(self.explanation or ('' if self.contrasts else 'Explication en attente.')).replace('\n', '<br>')
        if compact:
            source = f'<a href="nuance:{self.id}">Ouvrir dans Nuances ↗</a>'
        else:
            source = ' &nbsp; '.join(f'<a href="scan:{n}">PDF {n} ↗</a>' for n in sorted(self.pages))
        credit = f'Explication · {escape(self.model)}' if self.model else ''
        comparison = '' if compact else self.comparison()
        body = comparison or f'<p style="font-weight:bold">{links}</p>'
        if comparison and self.explanation:
            body += '<h4 style="color:#14675f">À retenir</h4>'
        return (f'<h2 style="color:#20334a">{escape(self.title)}</h2>'
                f'{picture}{body}<p>{text}</p>'
                f'<p style="font-size:13px;color:#53697a">{credit} &nbsp; {source}</p>')


class Catalogue:
    def __init__(self, path=DB):
        self.path = path
        self.groups = {}
        self.by_word = defaultdict(list)
        self.stamp = None
        self.error = ''

    def reload(self):
        try:
            stamp = self.path.stat().st_mtime_ns
            if self.stamp == stamp:
                return
            groups = {}
            with closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=ro',
                                         uri=True, timeout=0.3)) as db:
                for gid, title, text, model, word, page in db.execute("""
                    SELECT g.id,g.titre,e.texte,a.modele,m.mot,m.page
                    FROM groupes g JOIN mots m ON m.groupe_id=g.id
                    LEFT JOIN explications e ON e.groupe_id=g.id
                    LEFT JOIN appels a ON a.id=e.appel_id ORDER BY m.position"""):
                    if gid not in groups:
                        groups[gid] = Group(gid, title, text, model)
                    groups[gid].words.append(word)
                    if page:
                        groups[gid].pages.add(page)
                for gid, pages in personal(db).items():
                    if gid in groups:
                        groups[gid].pages.update(pages)
                        groups[gid].model = 'Édition personnelle'
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='contrastes'").fetchone():
                    for gid, word, nuance, example in db.execute(
                            'SELECT groupe_id,mot,nuance,exemple FROM contrastes'):
                        if gid in groups:
                            groups[gid].contrasts[word] = (nuance, example)
        except (OSError, sqlite3.Error) as exc:
            self.error = f'Index des nuances indisponible · {exc}'
            return
        self.groups, self.stamp, self.error = groups, stamp, ''
        self.by_word.clear()
        for group in groups.values():
            for name in {key(lemma(w)) for w in group.terms()}:
                self.by_word[name].append(group)

    def panel(self, *words):
        found = {g.id: g for word in words for g in self.by_word.get(key(word), ())}
        return '<hr>'.join(g.html(True) for g in found.values())


class ComparisonView(QTextBrowser):
    """Keep the illustration and text together in one scrolling document."""

    def __init__(self):
        super().__init__()
        self.group = None
        self.picture = QImage()

    def show_group(self, group):
        self.group = group
        self.picture = QImage(str(group.picture)) if group and group.picture.is_file() else QImage()
        if group:
            self.render_group()

    def render_group(self):
        picture = ''
        if not self.picture.isNull():
            available = max(1, self.viewport().width() - 48)
            scale = min(1, available / self.picture.width(), 320 / self.picture.height())
            width, height = round(self.picture.width()*scale), round(self.picture.height()*scale)
            self.document().addResource(QTextDocument.ImageResource, QUrl('nuance:picture'), self.picture)
            picture = (f'<p align="center"><img src="nuance:picture" width="{width}" '
                       f'height="{height}"></p>')
        self.setHtml(self.group.html(picture=picture))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.group and not self.picture.isNull() and event.oldSize().width() != event.size().width():
            position = self.verticalScrollBar().value()
            self.render_group()
            self.verticalScrollBar().setValue(position)


class IndexRow(QTreeWidgetItem):
    def __lt__(self, other):
        column = self.treeWidget().sortColumn()
        return self.data(column, Qt.UserRole + 1) < other.data(column, Qt.UserRole + 1)


class Nuances(QWidget):
    def __init__(self, app):
        super().__init__(app, Qt.Window)
        self.app = app
        self.catalogue = Catalogue()
        self.settings = app.recent_settings
        self.last_group = (self.settings.value('nuances/lastGroup', 0, type=int)
                           if self.settings is not None else None)
        self.group = None
        self.setWindowTitle('Nuances · Dictionnaire')
        self.resize(1000, 680)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.search = QLineEdit(placeholderText='Rechercher un mot, un exemple ou une nuance…')
        self.search.setClearButtonEnabled(True)
        top.addWidget(self.search, 1)
        self.all_words = QCheckBox('Tous les mots')
        self.all_words.setToolTip('Une ligne par mot et par groupe')
        top.addWidget(self.all_words)
        self.count = QLabel()
        top.addWidget(self.count)
        top.addWidget(button('Actualiser', lambda: self.refresh()))
        self.attach = QPushButton('Image…')
        menu = QMenu(self.attach)
        menu.addAction('Fichier…', self.attach_picture)
        self.generate_action = menu.addAction('Illustrer avec OpenAI…', self.generate_picture)
        self.attach.setMenu(menu)
        top.addWidget(self.attach)
        self.card = button('Créer une carte', self.make_card)
        top.addWidget(self.card)
        layout.addLayout(top)
        tools = QHBoxLayout()
        tools.addWidget(button('Nouveau groupe…', lambda: self.edit_group(None)))
        self.edit = button('Modifier…', lambda: self.edit_group(self.group))
        tools.addWidget(self.edit)
        tools.addStretch()
        layout.addLayout(tools)
        panes = QSplitter()
        self.index = QTreeWidget()
        self.index.setHeaderLabels(['Mot', 'Nuance', 'Nombre'])
        self.index.headerItem().setToolTip(2, 'Nombre de termes dans le groupe')
        self.index.setRootIsDecorated(False)
        self.index.setUniformRowHeights(True)
        self.index.setAlternatingRowColors(True)
        self.index.setStyleSheet('QTreeWidget::item {padding:5px 2px}')
        header = self.index.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.index.setColumnHidden(0, True)
        self.index.setSortingEnabled(True)
        self.index.sortItems(1, Qt.AscendingOrder)
        panes.addWidget(self.index)
        self.tabs = QTabWidget()
        self.text = ComparisonView()
        self.text.setOpenLinks(False)
        self.text.document().setDocumentMargin(20)
        self.text.setContextMenuPolicy(Qt.CustomContextMenu)
        self.text.customContextMenuRequested.connect(lambda pos: app.menu(self.text, pos))
        self.text.anchorClicked.connect(self.link)
        self.viewer = PageView()
        self.tabs.addTab(self.text, 'Explication')
        self.tabs.addTab(self.viewer, 'Index original')
        self.tabs.currentChanged.connect(self.show_scan)
        panes.addWidget(self.tabs)
        panes.setSizes([380, 620])
        layout.addWidget(panes, 1)
        self.search.textChanged.connect(lambda: self.filter())
        self.all_words.toggled.connect(self.change_mode)
        self.index.currentItemChanged.connect(self.select)

    def change_mode(self, enabled):
        self.search.setPlaceholderText('Rechercher un mot…' if enabled else
                                       'Rechercher un mot, un exemple ou une nuance…')
        self.index.setColumnHidden(0, not enabled)
        self.index.sortItems(0 if enabled else 1, Qt.AscendingOrder)
        self.filter(self.group.id if self.group else None)

    def refresh(self, gid=None):
        self.catalogue.reload()
        if gid is None and not self.group:
            gid = self.last_group
        if gid is not None:
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
        elif self.group:
            gid = self.group.id
        self.filter(gid)
        self.search.setFocus()
        self.search.selectAll()

    def filter(self, gid=None):
        term = self.app.fold(self.search.text().strip())
        expanded = self.all_words.isChecked()
        self.index.blockSignals(True)
        self.index.setSortingEnabled(False)
        self.index.clear()
        selected = None
        best = 4
        for group in self.catalogue.groups.values():
            terms = group.terms()
            title = self.app.fold(group.title)
            names = [self.app.fold(w) for w in terms]
            for word in terms if expanded else [group.title]:
                folded = self.app.fold(word)
                candidates = [folded] if expanded else names
                rank = (0 if term in candidates else 1 if any(w.startswith(term) for w in candidates)
                        else 2 if any(term in w for w in candidates) else 3)
                if rank == 3 and (expanded or not self.match_text(group, term)):
                    continue
                item = IndexRow(self.index, [word, group.title, str(len(terms))])
                item.setData(0, Qt.UserRole, group.id)
                for col, value in enumerate((folded, title, len(terms))):
                    item.setData(col, Qt.UserRole + 1, value)
                    item.setToolTip(col, ' · '.join(terms))
                item.setTextAlignment(2, Qt.AlignCenter)
                if group.id == gid and (best != -1 or word == group.title):
                    selected, best = item, -1
                elif term and rank < best:
                    selected, best = item, rank
        self.index.setSortingEnabled(True)
        self.index.blockSignals(False)
        count = self.index.topLevelItemCount()
        self.count.setText(f'{count} entrées' if expanded else f'{count} groupes')
        if count:
            item = selected or self.index.topLevelItem(0)
            self.index.setCurrentItem(item)
            self.index.scrollToItem(item)
        else:
            self.select(None)

    def match_text(self, group, term):
        return (term in self.app.fold(group.explanation or '') or
                any(term in self.app.fold(value) for row in group.contrasts.values() for value in row))

    def edit_group(self, group):
        from nuance_editor import GroupEditor
        dialog = GroupEditor(self, self.catalogue.path, group)
        if dialog.exec_():
            self.catalogue.stamp = None
            self.refresh(dialog.gid)
            if self.app.current in self.app.entries:
                self.app.describe()
            elif self.app.title.text():
                self.app.follow(self.app.title.text())
        dialog.deleteLater()

    def generate_picture(self):
        if not self.group:
            return
        dialog = GenerationDialog(self, self.group.image_prompt(), True)
        dialog.setWindowTitle('Illustration · ' + self.group.title)
        if dialog.exec_():
            self.save_picture(QImage.fromData(dialog.file[1]))
        dialog.deleteLater()

    def attach_picture(self):
        if not self.group:
            return
        name, _ = QFileDialog.getOpenFileName(
            self, 'Illustration du groupe', '', 'Images (*.png *.jpg *.jpeg *.webp)')
        if not name:
            return
        self.save_picture(QImage(name))

    def save_picture(self, image):
        if image.isNull():
            QMessageBox.warning(self, 'Image', 'Image illisible.')
            return
        path = self.group.picture
        if path.exists() and QMessageBox.question(
                self, 'Image', 'Remplacer l’illustration de ce groupe ?') != QMessageBox.Yes:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            out = QSaveFile(str(path))
            if not out.open(QIODevice.WriteOnly) or not image.save(out, 'PNG') or not out.commit():
                raise OSError(out.errorString())
            if consolidated(self.catalogue.path):
                with closing(sqlite3.connect(self.catalogue.path)) as db, db:
                    store_file(db, path)
        except (OSError, sqlite3.Error) as exc:
            QMessageBox.warning(self, 'Image', str(exc))
            return
        self.tabs.setCurrentIndex(0)
        self.select(self.index.currentItem())

    def select(self, item):
        self.group = self.catalogue.groups[item.data(0, Qt.UserRole)] if item else None
        if self.group and self.group.id != self.last_group:
            self.last_group = self.group.id
            if self.settings is not None:
                self.settings.setValue('nuances/lastGroup', self.last_group)
        self.tabs.setCurrentIndex(0)
        self.tabs.setTabEnabled(1, bool(self.group and self.group.pages and PDF.is_file()))
        self.card.setEnabled(bool(self.group and (self.group.explanation or self.group.contrasts)))
        self.edit.setEnabled(bool(self.group))
        self.attach.setEnabled(bool(self.group))
        self.generate_action.setText('Régénérer avec OpenAI…' if self.group and self.group.picture.is_file()
                                     else 'Illustrer avec OpenAI…')
        self.text.show_group(self.group)
        if not self.group:
            self.text.setPlainText(self.catalogue.error or 'Aucun groupe trouvé.')

    def link(self, url):
        if url.scheme() == 'scan':
            if not PDF.is_file():
                self.count.setText('Nuances.pdf introuvable')
                return
            self.tabs.blockSignals(True)
            self.tabs.setCurrentIndex(1)
            self.tabs.blockSignals(False)
            self.show_scan(1, int(url.path()))
        elif url.scheme() == 'word':
            self.app.tabs.setCurrentIndex(0)
            self.app.search.setText(url.path())
            self.app.follow(url.path())
            self.app.present(self.app)

    def show_scan(self, index, page=None):
        if index == 1 and self.group and self.group.pages and PDF.is_file():
            self.viewer.open(PDF, page or min(self.group.pages))

    def links(self):
        return [('nuance', str(self.group.id), 'Nuances · ' + self.group.title)] if self.group else []

    def make_card(self):
        if self.group and (self.group.explanation or self.group.contrasts):
            self.app.edit_card(dict(kind='Vocabulaire', context='Nuances',
                front='Quelle différence ?\n' + ' · '.join(self.group.terms()),
                back=self.group.explanation or '\n'.join(
                    ' · '.join(filter(None, (term, *self.group.contrasts[term]))) for term in self.group.terms()),
                source='Nuances · ' + self.group.title), self.links())
