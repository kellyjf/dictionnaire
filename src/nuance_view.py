"""Nuances browser and dictionary panel."""
from interface_language import current_language, english_checkbox, ui
from collections import defaultdict
from contextlib import closing, ExitStack
from dataclasses import dataclass, field
from datetime import datetime
from html import escape
from math import ceil
import sqlite3
from urllib.parse import quote

from PyQt5.QtCore import Qt, QUrl, QSaveFile, QIODevice
from PyQt5.QtGui import QFont, QFontMetricsF, QImage, QTextDocument
from PyQt5.QtWidgets import (QComboBox, QShortcut, QMenu, QPushButton, QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QLabel, QLineEdit,
                             QCheckBox, QFileDialog, QMessageBox, QHeaderView, QTreeWidget, QTreeWidgetItem, QTextBrowser, QTabWidget)

import study_collections as study
from nuance_tags import TagPicker
from nuance_chapters import CHAPTERS
from nuance_levels import LEVELS, VARIABLE, DIFFERENT, LevelDialog, group_tags, word_levels
from cards import button
from booklet_dialog import BookletDialog, selection, save_selection
from media_generation import GenerationDialog
from library_db import store_file
from nuance_format import lemma, summary_runs
from nuances import DB, ROOT, hidden_groups, key, personal, remove_group
from reference import PageView
from sense_view import table

PDF = ROOT / 'sources/Nuances.pdf'
PICTURES = ROOT / 'exports/nuances'


def write_picture(db, gid, image, rollback):
    """Keep the visible PNG and its library copy in sync through the caller's commit."""
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    if not db.execute('SELECT 1 FROM groupes WHERE id=?', (gid,)).fetchone():
        raise ValueError(ui('Groupe introuvable ou modifié.'))
    path = PICTURES / f'{gid}.png'
    if path.is_file():
        archive = PICTURES / 'originals'
        archive.mkdir(exist_ok=True)
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        previous = archive / f'{gid}-{stamp}.png'
        sequence = 1
        while previous.exists():
            previous = archive / f'{gid}-{stamp}-{sequence:04d}.png'
            sequence += 1
        path.rename(previous)
        rollback.callback(previous.replace, path)
    if image is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        out = QSaveFile(str(path))
        if not out.open(QIODevice.WriteOnly) or not image.save(out, 'PNG') or not out.commit():
            raise OSError(out.errorString())
        rollback.callback(path.unlink, missing_ok=True)
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='library_files'").fetchone():
        if image is None:
            db.execute('DELETE FROM library_files WHERE name=?', (str(path.relative_to(ROOT)),))
        else:
            store_file(db, path, ROOT)


def summary_html(text, terms, english=False, compact=False):
    color = '#386fa2' if english else '#20334a'
    emphasis = '#315f8b' if english else '#14675f'
    result = []
    in_list = False
    for bullet, runs in summary_runs(text, terms, english):
        chunks = []
        for kind, word in runs:
            if kind == 'quote':
                style = 'font-style:italic;color:' + ('#315f8b' if english else '#465e72')
                example = escape(word).replace('« ', '«&nbsp;').replace(' »', '&nbsp;»')
                chunks.append(f'<span style="{style}">{example}</span>')
            elif kind == 'term':
                chunks.append(f'<b style="color:{emphasis}">{escape(word)}</b>')
            else:
                chunks.append(escape(word))
        body = ''.join(chunks)
        if english:
            body = f'<i>{body}</i>'
        top = 5 if compact else 8
        if english and not result:
            top = 21
        if bullet != in_list:
            result.append('<ul style="margin:0">' if bullet else '</ul>')
            in_list = bullet
        tag = 'li' if bullet else 'p'
        result.append(f'<{tag} style="margin:{top}px 0 0 0;line-height:130%;color:{color}">{body}</{tag}>')
    if in_list:
        result.append('</ul>')
    return ''.join(result)


@dataclass
class Group:
    id: int
    title: str
    explanation: str
    model: str
    words: list = field(default_factory=list)
    pages: set = field(default_factory=set)
    contrasts: dict = field(default_factory=dict)
    english: str = ""
    cecr: dict = field(default_factory=dict)
    provisional: set = field(default_factory=set)
    chapter: int = 0
    created_here: bool = False

    def level_label(self, word):
        prefix = '≈' if word in self.provisional else ''
        return prefix + (' · '.join(self.cecr.get(word, ())) or '—')

    @property
    def picture(self):
        return PICTURES / f'{self.id}.png'

    def image_prompt(self):
        if current_language() == 'en':
            lines = [
                "Create a horizontal teaching illustration in gouache on ivory paper with ink outlines.",
                "Draw one panel per term, in order. Use concrete scenes to show how the meanings differ.",
                "Under each scene, write only the exact French term, including accents. Do not translate "
                "the labels or add other text.",
                "French labels in order: " + " · ".join(self.terms()),
            ]
            if self.english.strip():
                lines.append("Meaning and usage: " + self.english.strip())
            else:
                if self.explanation:
                    lines.append("French source notes: " + self.explanation)
                for term in self.terms():
                    context = [s for s in self.contrasts.get(term, ()) if s]
                    if context:
                        lines.append("French reference: " + " — ".join([term, *context]))
            return "\n".join(lines)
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

    def comparison(self, column=20, sizes=None):
        if not self.contrasts:
            return ''
        rows = []
        for word in self.terms():
            nuance, example = self.contrasts.get(word, (ui('En attente'), '—'))
            size = f'font-size:{sizes[word]}px;' if sizes and word in sizes else ''
            link = (f'<a href="word:{quote(lemma(word), safe="")}" style="color:#14675f;{size}">'
                    f'<b>{escape(word)}</b></a>')
            if word in self.cecr:
                levels = self.level_label(word)
                link += f'<br><small style="color:#53697a">{levels}</small>'
            rows.append((link, escape(nuance), escape(example)))
        middle = round((100-column)*.475)
        return table((ui('Mot'), 'Nuance', ui('Exemple en contexte')), (column, middle, 100-column-middle), rows)

    def terms(self):
        return list(dict.fromkeys([self.title, *self.words]))

    def html(self, compact=False, picture="", show_english=True, column=20, sizes=None):
        links = ' &nbsp;·&nbsp; '.join(
            f'<a style="color:#14675f" href="word:{quote(lemma(w), safe="")}">{escape(w)}</a>'
            for w in self.terms())
        text = summary_html(self.explanation, self.terms(), compact=compact)
        if show_english:
            text += summary_html(self.english, self.terms(), english=True, compact=compact)
        if not text and not self.contrasts:
            text = ui('<p>Explication en attente.</p>')
        if compact:
            source = f'<a href="nuance:{self.id}">' + ui('Ouvrir dans Nuances ↗') + '</a>'
        else:
            source = ' &nbsp; '.join(f'<a href="scan:{n}">PDF {n} ↗</a>' for n in sorted(self.pages))
        credit = ui('Explication · {}').format(escape(self.model)) if self.model else ''
        comparison = '' if compact else self.comparison(column, sizes)
        body = comparison or f'<p style="font-weight:bold">{links}</p>'
        body += picture
        if comparison and text:
            body += '<h4 style="color:#14675f">' + ui('À retenir') + '</h4>'
        chapter = escape(ui(CHAPTERS[self.chapter]))
        return (f'<h2 style="color:#20334a">{escape(self.title)}</h2>'
                f'<div style="color:#14675f;font-size:13px">{chapter}</div>'
                f'{body}{text}'
                f'<p style="font-size:13px;color:#53697a">{credit} &nbsp; {source}</p>')


class Catalogue:
    def __init__(self, path=DB):
        self.path = path
        self.groups = {}
        self.hidden = {}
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
                hidden = hidden_groups(db)
                for gid, title, text, model, word, page in db.execute("""
                    SELECT g.id,g.titre,e.texte,a.modele,m.mot,m.page
                    FROM groupes g JOIN mots m ON m.groupe_id=g.id
                    LEFT JOIN explications e ON e.groupe_id=g.id
                    LEFT JOIN appels a ON a.id=e.appel_id ORDER BY m.position"""):
                    if gid in hidden:
                        continue
                    if gid not in groups:
                        groups[gid] = Group(gid, title, text, model)
                    groups[gid].words.append(word)
                    if page:
                        groups[gid].pages.add(page)
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='explications_en'").fetchone():
                    for gid, english in db.execute('SELECT groupe_id,texte FROM explications_en'):
                        if gid in groups:
                            groups[gid].english = english
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='chapitres_nuances'").fetchone():
                    for gid, chapter in db.execute('SELECT groupe_id,chapitre FROM chapitres_nuances'):
                        if gid in groups:
                            groups[gid].chapter = chapter
                edits = personal(db)
                if edits:
                    for gid, in db.execute('SELECT groupe_id FROM nuances_personnelles WHERE titre_source IS NULL'):
                        if gid in groups:
                            groups[gid].created_here = True
                for gid, pages in edits.items():
                    if gid in groups:
                        groups[gid].pages.update(pages)
                        groups[gid].model = 'Édition personnelle'
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='contrastes'").fetchone():
                    for gid, word, nuance, example in db.execute(
                            'SELECT groupe_id,mot,nuance,exemple FROM contrastes'):
                        if gid in groups:
                            groups[gid].contrasts[word] = (nuance, example)
        except (OSError, sqlite3.Error) as exc:
            self.error = ui('Index des nuances indisponible · {}').format(exc)
            return
        self.groups, self.stamp, self.error, self.hidden = groups, stamp, '', hidden
        self.by_word.clear()
        for group in groups.values():
            for name in {key(lemma(w)) for w in group.terms()}:
                self.by_word[name].append(group)

    def matching(self, *words):
        found = {g.id: g for word in words for g in self.by_word.get(key(word), ())}
        return list(found.values())

    def panel(self, *words, show_english=True, links=None):
        return '<hr>'.join((links(g.id) if links else '') + g.html(True, show_english=show_english)
                           for g in self.matching(*words))


class ComparisonView(QTextBrowser):
    """Keep the illustration and text together in one scrolling document."""

    def __init__(self):
        super().__init__()
        self.group = None
        self.picture = QImage()
        self.show_english = True
        self.links_html = ''

    def show_group(self, group):
        self.group = group
        self.picture = QImage(str(group.picture)) if group and group.picture.is_file() else QImage()
        if group:
            self.render_group()

    def word_layout(self):
        # Match the table's 99% width, seven-pixel cell padding and borders.
        available = max(1, (self.viewport().width() - 2*self.document().documentMargin())*.99)
        font = QFont(self.document().defaultFont())
        font.setBold(True)
        metrics = QFontMetricsF(font)
        widths = {term: metrics.horizontalAdvance(term) for term in self.group.terms()}
        column = min(34, max(20, ceil(100*(max(widths.values()) + 19)/available)))
        room = available*column/100 - 19
        base = font.pixelSize() if font.pixelSize() > 0 else metrics.height()*.8
        sizes = {term: max(12, int(base*room/width)) for term, width in widths.items()
                 if width > max(room, 0) and base > 12}
        return column, sizes

    def render_group(self):
        picture = ''
        if not self.picture.isNull():
            available = max(1, self.viewport().width() - 48)
            scale = min(1, available / self.picture.width(), 320 / self.picture.height())
            width, height = round(self.picture.width()*scale), round(self.picture.height()*scale)
            self.document().addResource(QTextDocument.ImageResource, QUrl('nuance:picture'), self.picture)
            picture = (f'<p align="center"><img src="nuance:picture" width="{width}" '
                       f'height="{height}"></p>')
        column, sizes = self.word_layout()
        self.setHtml(self.links_html + self.group.html(picture=picture, show_english=self.show_english,
                                                       column=column, sizes=sizes))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.group and event.oldSize().width() != event.size().width():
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
        repo = getattr(app, 'relationships', None)
        self.catalogue = Catalogue(repo.path) if repo and repo.enabled and repo.path else Catalogue()
        self.settings = app.recent_settings
        self.last_group = (self.settings.value('nuances/lastGroup', 0, type=int)
                           if self.settings is not None else None)
        self.group = None
        self.last_word = (self.settings.value('nuances/lastWord', '', type=str)
                          if self.settings is not None else '')
        self.setWindowTitle(ui('Nuances · Dictionnaire'))
        self.resize(1190, 680)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.search = QLineEdit(placeholderText=ui('Rechercher un mot, un exemple ou une nuance…'))
        self.search.setClearButtonEnabled(True)
        top.addWidget(self.search, 1)
        self.all_words = QCheckBox(ui('Tous les mots'))
        self.all_words.setToolTip(ui('Une ligne par mot et par groupe'))
        top.addWidget(self.all_words)
        top.addWidget(button(ui('Actualiser'), lambda: self.refresh()))
        self.attach = QPushButton('Image…')
        menu = QMenu(self.attach)
        menu.addAction(ui('Fichier…'), self.attach_picture)
        self.generate_action = menu.addAction(ui('Illustrer avec OpenAI…'), self.generate_picture)
        self.attach.setMenu(menu)
        top.addWidget(self.attach)
        self.card = button(ui('Créer une carte'), self.make_card)
        top.addWidget(self.card)
        layout.addLayout(top)
        tools = QHBoxLayout()
        tools.addWidget(button(ui('Nouveau groupe…'), lambda: self.edit_group(None)))
        self.edit = button(ui('Modifier…'), lambda: self.edit_group(self.group))
        tools.addWidget(self.edit)
        self.manage = QPushButton()
        self.manage.setAccessibleName(ui('Supprimer, masquer ou restaurer un groupe'))
        self.manage.setToolTip(self.manage.accessibleName())
        self.manage_menu = QMenu(self.manage)
        self.remove_action = self.manage_menu.addAction(ui('Supprimer le groupe…'), self.remove_current)
        self.restore_menu = self.manage_menu.addMenu(ui('Restaurer un groupe masqué'))
        self.manage.clicked.connect(self.manage_groups)
        tools.addWidget(self.manage)
        tools.addStretch()
        self.organization = study.Organization()
        self.tag_filter = QComboBox()
        self.tag_filter.setMinimumWidth(180)
        self.tag_filter.setMaximumWidth(270)
        self.tag_filter.currentIndexChanged.connect(lambda: self.filter())
        filters = QHBoxLayout()
        filters.addWidget(self.tag_filter, 1)
        self.sync_tags()
        self.level_filter = QComboBox()
        self.level_filter.addItem(ui('Tous niveaux'))
        for level in (*LEVELS, VARIABLE, DIFFERENT, 'Sans niveau'):
            self.level_filter.addItem(ui(level), level)
        self.level_filter.currentIndexChanged.connect(lambda: self.filter())
        self.level_filter.setToolTip(ui('Niveaux des mots du groupe ou du mot affiché en mode Tous les mots'))
        filters.addWidget(self.level_filter)
        filters.addWidget(button(ui('CECR…'), self.tag_levels))
        self.marked = set()
        self.include = QCheckBox(ui('Livret'))
        self.include.setToolTip(ui('Inclure ce groupe dans le prochain livret PDF'))
        self.include.clicked.connect(self.toggle_mark)
        tools.addWidget(self.include)
        self.print_button = button(ui('Exporter en PDF…'), self.booklet)
        tools.addWidget(self.print_button)
        layout.addLayout(tools)
        panes = QSplitter()
        self.index = QTreeWidget()
        self.index.setContextMenuPolicy(Qt.CustomContextMenu)
        self.index.customContextMenuRequested.connect(self.group_menu)
        self.index.setHeaderLabels([ui('Mot'), 'Nuance', ui('Autres mots'), ui('Étiquettes'), ui('CECR')])
        self.index.headerItem().setToolTip(2, ui('Autres membres du groupe'))
        self.index.setRootIsDecorated(False)
        self.index.setUniformRowHeights(True)
        self.index.setAlternatingRowColors(True)
        self.index.setStyleSheet('QTreeWidget::item {padding:5px 2px}')
        header = self.index.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setMinimumSectionSize(45)
        self.index.setHorizontalScrollMode(QTreeWidget.ScrollPerPixel)
        for col, width in enumerate((97, 102, 163, 101, 85)):
            if col == 3:
                header.setSectionResizeMode(col, QHeaderView.Stretch)
                continue
            if self.settings is not None:
                width = self.settings.value(f'nuances/columnWidth/{col}', width, type=int)
            header.resizeSection(col, width)
        if self.settings is not None:
            header.sectionResized.connect(self.save_column_width)
        self.secondary_font = self.index.font()
        self.secondary_font.setPixelSize(13)
        header.setStyleSheet('QHeaderView::section {font-size:13px}')
        header.moveSection(4, 2)
        self.index.headerItem().setToolTip(4, ui('Niveaux du mot affiché, tous sens confondus'))
        self.index.itemClicked.connect(self.edit_tags)
        shortcut = QShortcut(Qt.Key_Return, self.index)
        shortcut.setContext(Qt.WidgetShortcut)
        shortcut.activated.connect(lambda: self.edit_tags(self.index.currentItem(), self.index.currentColumn()))
        self.index.setColumnHidden(0, True)
        self.index.setSortingEnabled(True)
        self.index.sortItems(1, Qt.AscendingOrder)
        index_panel = QWidget()
        column = QVBoxLayout(index_panel)
        column.setContentsMargins(0, 0, 0, 0)
        self.chapter_filter = QComboBox()
        self.chapter_filter.addItem(ui('Tous les chapitres'))
        for chapter, name in enumerate(CHAPTERS):
            self.chapter_filter.addItem(ui(name), chapter)
        self.chapter_filter.currentIndexChanged.connect(lambda: self.filter())
        filters.insertWidget(0, self.chapter_filter, 1)
        layout.addLayout(filters)
        column.addWidget(self.index, 1)
        self.count = QLabel()
        self.count.setStyleSheet('font-weight:600; padding:3px 6px')
        column.addWidget(self.count)
        panes.addWidget(index_panel)
        self.tabs = QTabWidget()
        self.text = ComparisonView()
        self.english = QCheckBox(ui("Afficher l’anglais"))
        english_checkbox(self.english, self.settings, 'nuances')
        self.text.show_english = self.english.isChecked()
        self.english.toggled.connect(self.change_english)
        self.tabs.setCornerWidget(self.english)
        self.text.setOpenLinks(False)
        self.text.document().setDocumentMargin(20)
        self.text.setContextMenuPolicy(Qt.CustomContextMenu)
        self.text.customContextMenuRequested.connect(lambda pos: app.menu(self.text, pos))
        self.text.anchorClicked.connect(self.link)
        self.viewer = PageView()
        self.tabs.addTab(self.text, ui('Explication'))
        self.tabs.addTab(self.viewer, ui('Index original'))
        self.tabs.currentChanged.connect(self.show_scan)
        panes.addWidget(self.tabs)
        panes.setSizes([540, 650])
        layout.addWidget(panes, 1)
        self.search.textChanged.connect(lambda: self.filter())
        self.all_words.toggled.connect(self.change_mode)
        self.index.currentItemChanged.connect(self.select)
        if self.settings is not None and self.settings.value('nuances/allWords', False, type=bool):
            self.all_words.setChecked(True)

    def panel(self, *words):
        return self.catalogue.panel(*words, show_english=self.english.isChecked(),
                                    links=getattr(self.app, 'member_links', None))

    def change_english(self, enabled):
        self.text.show_english = enabled
        if self.text.group:
            self.text.render_group()

    def save_column_width(self, column, old, width):
        # Hiding the word column also emits sectionResized with zero width.
        if column != 3 and width > 0:
            self.settings.setValue(f'nuances/columnWidth/{column}', width)

    def change_mode(self, enabled):
        if self.settings is not None:
            self.settings.setValue('nuances/allWords', enabled)
        self.search.setPlaceholderText(ui('Rechercher un mot…') if enabled else
                                       ui('Rechercher un mot, un exemple ou une nuance…'))
        self.index.setColumnHidden(0, not enabled)
        self.index.sortItems(0 if enabled else 1, Qt.AscendingOrder)
        self.filter(self.group.id if self.group else None)

    def sync_tags(self, reset=False):
        selected = None if reset else self.tag_filter.currentData()
        self.tag_filter.blockSignals(True)
        self.tag_filter.clear()
        for name, cid in self.organization.filters():
            self.tag_filter.addItem(name, cid)
        self.tag_filter.setCurrentIndex(max(0, self.tag_filter.findData(selected)))
        self.tag_filter.blockSignals(False)

    def tag_levels(self):
        dialog = LevelDialog(self)
        if dialog.exec_():
            self.organization = study.Organization.load(self.catalogue.path)
            self.sync_tags()
            self.filter(self.group.id if self.group else None)
        dialog.deleteLater()

    def edit_tags(self, item, column):
        if item is None or column != 3:
            return
        gid = item.data(0, Qt.UserRole)
        dialog = TagPicker(self, self.catalogue.groups[gid])
        before = self.organization
        dialog.exec_()
        dialog.deleteLater()
        if self.organization != before:
            self.sync_tags()
            self.filter(gid)

    def booklet(self):
        dialog = BookletDialog(self)
        dialog.exec_()
        dialog.deleteLater()

    def show_marks(self):
        self.include.setEnabled(bool(self.group))
        self.include.setChecked(bool(self.group and self.group.id in self.marked))
        self.print_button.setText(ui('Exporter en PDF…') + f' ({len(self.marked)})')

    def set_marks(self, ids):
        try:
            save_selection(self.catalogue.path, ids - self.marked, self.marked - ids)
        except sqlite3.Error as exc:
            self.show_marks()
            QMessageBox.warning(self, ui('Livret'), str(exc))
            return False
        self.marked = ids
        self.show_marks()
        return True

    def toggle_mark(self, checked):
        if self.group:
            gid = {self.group.id}
            self.set_marks(self.marked | gid if checked else self.marked - gid)

    def refresh(self, gid=None):
        self.catalogue.reload()
        self.restore_menu.clear()
        for hidden, title in self.catalogue.hidden.items():
            self.restore_menu.addAction(title.replace('&', '&&'),
                                        lambda checked=False, i=hidden: self.restore_group(i))
        self.restore_menu.setEnabled(bool(self.catalogue.hidden))
        try:
            word_levels(self.app.db, self.catalogue.groups.values())
            self.organization = study.Organization.load(self.catalogue.path)
            self.marked = selection(self.catalogue.path) & self.catalogue.groups.keys()
        except sqlite3.Error as exc:
            QMessageBox.warning(self, ui('Livret'), str(exc))
        self.sync_tags(reset=gid is not None)
        if gid is not None:
            self.chapter_filter.blockSignals(True)
            self.chapter_filter.setCurrentIndex(0)
            self.chapter_filter.blockSignals(False)
            self.level_filter.blockSignals(True)
            self.level_filter.setCurrentIndex(0)
            self.level_filter.blockSignals(False)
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

    def matching_words(self, group, terms, term, expanded, level):
        """Share search and CECR semantics with the PDF selection dialog."""
        profile = group_tags(group, True)
        names = [self.app.fold(w) for w in terms]
        for word in terms if expanded else [group.title]:
            levels = group.cecr.get(word, ())
            if level:
                criteria = profile
                if expanded and level != DIFFERENT:
                    criteria = set(levels)
                    if len(levels) > 1:
                        criteria.add(VARIABLE)
                matches_level = not criteria if level == 'Sans niveau' else level in criteria
                if not matches_level:
                    continue
            folded = self.app.fold(word)
            candidates = [folded] if expanded else names
            rank = (0 if term in candidates else 1 if any(w.startswith(term) for w in candidates)
                    else 2 if any(term in w for w in candidates) else 3)
            if rank == 3 and (expanded or not self.match_text(group, term)):
                continue
            yield word, folded, rank

    def filter(self, gid=None):
        term = self.app.fold(self.search.text().strip())
        expanded = self.all_words.isChecked()
        if gid is None and not term:
            gid = self.last_group
        self.index.blockSignals(True)
        self.index.setSortingEnabled(False)
        self.index.clear()
        selected = None
        best = 4
        cid = self.tag_filter.currentData()
        level = self.level_filter.currentData()
        chapter = self.chapter_filter.currentData()
        total = 0
        visible_groups = set()
        for group in self.catalogue.groups.values():
            terms = group.terms()
            total += len(terms) if expanded else 1
            if chapter is not None and group.chapter != chapter:
                continue
            if not self.organization.matches(group.id, cid):
                continue
            tags = self.organization.labels(group.id)
            title = self.app.fold(group.title)
            for word, folded, rank in self.matching_words(group, terms, term, expanded, level):
                levels = group.cecr.get(word, ())
                others = ', '.join(t for t in terms if t != word)
                visible_groups.add(group.id)
                item = IndexRow(self.index, [word, group.title, others or '—'])
                item.setData(0, Qt.UserRole, group.id)
                for col, value in enumerate((folded, title, self.app.fold(others))):
                    item.setData(col, Qt.UserRole + 1, value)
                    item.setToolTip(col, '\n'.join(f"{t} · {group.level_label(t)}"
                                                   for t in terms))
                item.setFont(2, self.secondary_font)
                item.setFont(4, self.secondary_font)
                item.setText(4, group.level_label(word))
                item.setData(4, Qt.UserRole + 1, ','.join(levels) or 'Z')
                tip = group.level_label(word) if levels else ui('Niveau inconnu')
                if word in group.provisional:
                    tip += ui(' · estimation provisoire')
                item.setToolTip(4, word + ' · ' + tip)
                prefix = f'▾ {len(tags)} · ' if len(tags) > 1 else '▾  '
                item.setText(3, prefix + (', '.join(tags) or ui('Ajouter…')))
                item.setData(3, Qt.UserRole + 1, self.app.fold(', '.join(tags)))
                item.setToolTip(3, ' · '.join(tags) or ui('Choisir des étiquettes'))
                preferred = self.last_word if expanded and gid == self.last_group and self.last_word in terms else group.title
                if group.id == gid and (best != -1 or word == preferred):
                    selected, best = item, -1
                elif term and rank < best:
                    selected, best = item, rank
        self.index.setSortingEnabled(True)
        self.index.blockSignals(False)
        count = self.index.topLevelItemCount()
        summary = ui('Lignes  {} / {}').format(count, total)
        if expanded:
            summary += ui('   ·   Groupes  {} / {}').format(len(visible_groups), len(self.catalogue.groups))
        self.count.setText(summary)
        if count:
            item = selected or self.index.topLevelItem(0)
            self.index.setCurrentItem(item)
            self.index.scrollToItem(item)
        else:
            self.select(None)

    def showEvent(self, event):
        super().showEvent(event)
        if self.index.currentItem():
            self.index.scrollToItem(self.index.currentItem(), QTreeWidget.PositionAtCenter)

    def match_text(self, group, term):
        return (term in self.app.fold(group.explanation or '') or term in self.app.fold(group.english) or
                any(term in self.app.fold(value) for row in group.contrasts.values() for value in row))

    def group_menu(self, pos):
        item = self.index.itemAt(pos)
        if item is not None:
            self.index.setCurrentItem(item)
            self.manage_menu.popup(self.index.viewport().mapToGlobal(pos))

    def manage_groups(self):
        if self.catalogue.hidden:
            self.manage_menu.popup(self.manage.mapToGlobal(self.manage.rect().bottomLeft()))
        else:
            self.remove_action.trigger()

    def remove_current(self):
        group = self.group
        if not group:
            return
        question = (ui('Supprimer définitivement le groupe « {} » ? Les cartes seront conservées.')
                    if group.created_here else
                    ui('Masquer le groupe « {} » ? Vous pourrez le restaurer depuis ce menu.'))
        box = QMessageBox(QMessageBox.Question, self.remove_action.text(), '', parent=self)
        box.setTextFormat(Qt.PlainText)
        box.setText(question.format(group.title))
        box.setInformativeText(' · '.join(group.terms()))
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.No)
        if box.exec_() != QMessageBox.Yes:
            return
        try:
            with closing(sqlite3.connect(self.catalogue.path)) as db:
                remove_group(db, group.id, group.title, delete=group.created_here)
        except (sqlite3.Error, ValueError) as exc:
            QMessageBox.warning(self, 'Nuances', str(exc))
            return
        self.refresh_groups()

    def restore_group(self, gid):
        try:
            with closing(sqlite3.connect(self.catalogue.path)) as db, db:
                db.execute('DELETE FROM nuances_masquees WHERE groupe_id=?', (gid,))
        except sqlite3.Error as exc:
            QMessageBox.warning(self, 'Nuances', str(exc))
            return
        self.refresh_groups(gid)

    def refresh_groups(self, gid=None):
        self.catalogue.stamp = None
        self.refresh(gid)
        if self.app.current in self.app.entries:
            self.app.update_relationships(self.app.title.text(), self.app.lookup_term, self.app.current)
            self.app.describe()
        elif self.app.title.text():
            term = self.app.title.text()
            self.app.update_relationships(term, term)
            self.app.show_reference_sections(term, self.app.match_expression(term))

    def edit_group(self, group):
        from nuance_editor import GroupEditor
        dialog = GroupEditor(self, self.catalogue.path, group)
        if dialog.exec_():
            self.refresh_groups(dialog.gid)
            self.tabs.setCurrentIndex(0)
            self.app.present(self)
            self.index.setFocus()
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
            self, ui('Illustration du groupe'), '', 'Images (*.png *.jpg *.jpeg *.webp)')
        if not name:
            return
        self.save_picture(QImage(name))

    def save_picture(self, image):
        if image.isNull():
            QMessageBox.warning(self, 'Image', ui('Image illisible.'))
            return
        path = self.group.picture
        if path.exists() and QMessageBox.question(
                self, 'Image', ui('Remplacer l’illustration de ce groupe ?')) != QMessageBox.Yes:
            return
        try:
            with closing(sqlite3.connect(self.catalogue.path)) as db, ExitStack() as rollback:
                with db:
                    write_picture(db, self.group.id, image, rollback)
                rollback.pop_all()
        except (OSError, sqlite3.Error, ValueError) as exc:
            QMessageBox.warning(self, 'Image', str(exc))
            return
        self.tabs.setCurrentIndex(0)
        self.select(self.index.currentItem())

    def select(self, item):
        self.group = self.catalogue.groups[item.data(0, Qt.UserRole)] if item else None
        if self.group:
            self.last_group = self.group.id
            self.last_word = item.text(0)
            if self.settings is not None:
                self.settings.setValue('nuances/lastGroup', self.last_group)
                self.settings.setValue('nuances/lastWord', self.last_word)
                self.settings.sync()
        self.tabs.setCurrentIndex(0)
        self.tabs.setTabEnabled(1, bool(self.group and self.group.pages and PDF.is_file()))
        self.card.setEnabled(bool(self.group and (self.group.explanation or self.group.english or self.group.contrasts)))
        self.show_marks()
        self.edit.setEnabled(bool(self.group))
        self.remove_action.setEnabled(bool(self.group))
        self.remove_action.setText(ui('Supprimer le groupe…') if self.group and self.group.created_here
                                   else ui('Masquer le groupe…'))
        self.manage.setText(ui('Retirer ou restaurer') + ' ▾' if self.catalogue.hidden else self.remove_action.text())
        self.manage.setEnabled(bool(self.group or self.catalogue.hidden))
        self.attach.setEnabled(bool(self.group))
        self.generate_action.setText(ui('Régénérer avec OpenAI…') if self.group and self.group.picture.is_file()
                                     else ui('Illustrer avec OpenAI…'))
        if self.group and hasattr(self.app, 'member_links'):
            self.text.links_html = self.app.member_links(self.group.id)
        self.text.show_group(self.group)
        if not self.group:
            self.text.setPlainText(self.catalogue.error or ui('Aucun groupe trouvé.'))

    def link(self, url):
        if url.scheme() in ('linkgroup', 'linked'):
            self.app.follow_member(url, self)
        elif url.scheme() == 'scan':
            if not PDF.is_file():
                QMessageBox.warning(self, 'Nuances', ui('Nuances.pdf introuvable'))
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
        if self.group and (self.group.explanation or self.group.english or self.group.contrasts):
            self.app.edit_card(dict(kind='Vocabulaire', context='Nuances',
                front='Quelle différence ?\n' + ' · '.join(self.group.terms()),
                back='\n\n'.join(filter(None, (self.group.explanation, self.group.english))) or '\n'.join(
                    ' · '.join(filter(None, (term, *self.group.contrasts[term]))) for term in self.group.terms()),
                source='Nuances · ' + self.group.title), self.links())
