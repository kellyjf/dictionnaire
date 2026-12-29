"""Browse the dictionary's expressions and maintain the reader's own examples."""
from html import escape
import sqlite3

from PyQt5.QtCore import Qt, QStringListModel, QSignalBlocker, QUrl
from PyQt5.QtGui import QDesktopServices, QKeySequence
from PyQt5.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
                             QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget,
                             QListWidgetItem, QMessageBox, QPushButton, QShortcut,
                             QSplitter, QTextBrowser, QVBoxLayout)

import dictionary_expressions as catalog
from desktop_style import THEME, caption, decorate, icon
from interface_language import ui
from dictionary_expressions import search_key
from sense_view import example_html, paragraph, table


def word_label(entry):
    lid, lemma, category, gender, query = entry
    return ' · '.join(filter(None, (lemma, category, gender, query if query != lemma else '')))


def word_links(entry, words):
    return ' &nbsp; · &nbsp; '.join(
        f'<a href="lexeme:{lid}" title="{escape(word_label(words[lid]))}">{escape(words[lid][1])}</a>'
        for lid in entry.words if lid in words)


def source_html(source):
    if not source:
        return ''
    text = escape(source)
    url = QUrl(source)
    if url.isValid() and url.scheme() in ('http', 'https') and url.host() and not any(c.isspace() for c in source):
        text = f'<a href="{text}">{text}</a>'
    return f'<small><b>Source</b> &nbsp;{text}</small>'


def open_source(url):
    if url.isValid() and url.scheme() in ('http', 'https') and url.host():
        QDesktopServices.openUrl(url)


def expression_panel(entries, words, *, current_word=False):
    """Place personal uses on the word, independent of the active sense."""
    actions = [f'<a href="expressions:all">{ui("Parcourir les expressions")}</a>']
    if current_word:
        actions.append(f'<a href="expressions:add">＋ {ui("Ajouter une expression")}</a>')
    rows = []
    for e in entries:
        scheme = 'edit-expression' if e.personal else 'edit-original'
        edit = f'<a href="{scheme}:{e.id}">{ui("Modifier")}</a>'
        links = '' if current_word else word_links(e, words)
        marker = ui('Mes expressions') + ' · ' if e.personal else ''
        label = f'<b>{escape(e.phrase)}</b><br><small>{marker}{edit}</small>'
        if links:
            label += '<br>' + links
        body = escape(e.definition)
        if e.source:
            body += ('<br>' if body else '') + source_html(e.source)
        rows.append((label, body, example_html(e.example)))
    return (paragraph(' &nbsp; · &nbsp; '.join(actions)) +
            table(('Expression', ui('Définition'), ui('Exemple')), (27,34,39), rows))


class ExpressionEditor(QDialog):
    def __init__(self, parent, dictionary, entry=None, lid=None, phrase=''):
        super().__init__(parent)
        self.dictionary = dictionary
        self.entry = entry
        self.setStyleSheet(THEME)
        self.setWindowTitle(ui('Modifier une expression') if entry else ui('Ajouter une expression'))
        self.resize(600, 510)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.phrase = QLineEdit(entry.phrase if entry else phrase)
        self.phrase.setPlaceholderText('se jeter à l’eau')
        self.definition = QLineEdit(entry.definition if entry else '')
        self.definition.setPlaceholderText(ui('Sens ou traduction (facultatif)'))
        self.example = QLineEdit(entry.example if entry else '')
        self.example.setPlaceholderText('Je me jette à l’eau.')
        self.source = QLineEdit(entry.source if entry else '')
        self.source.setPlaceholderText(ui('Lien, livre, page ou autre référence (facultatif)'))
        form.addRow('Expression', self.phrase)
        form.addRow(ui('Définition'), self.definition)
        form.addRow(ui('Exemple'), self.example)
        form.addRow('Source', self.source)
        layout.addLayout(form)
        help_text = QLabel(ui('Cochez les mots où afficher cette expression. Vous pouvez aussi la garder seule.'))
        help_text.setWordWrap(True)
        layout.addWidget(help_text)
        self.query = QLineEdit(placeholderText=ui('Rechercher un mot à lier…'))
        self.query.setClearButtonEnabled(True)
        layout.addWidget(self.query)
        self.words = QListWidget()
        self.words.setAccessibleName(ui('Mots liés'))
        self.words.setUniformItemSizes(True)
        self.words.setAlternatingRowColors(True)
        self.words.setStyleSheet('QListWidget::item {padding:4px 8px}')
        layout.addWidget(self.words, 1)
        self.selected = list(entry.words) if entry else ([lid] if lid is not None else [])
        self.summary = caption()
        self.summary.setTextFormat(Qt.PlainText)
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.notice = caption()
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.save_button = self.buttons.button(QDialogButtonBox.Save)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.labels = {i: search_key(row[1]) for i, row in dictionary.entries.items()}
        self.forms = {i: [search_key(use.form) for use in uses.values()]
                      for i, uses in dictionary.pronominal.items()}
        self.query.textChanged.connect(self.filter)
        self.words.itemChanged.connect(self.toggle)
        self.phrase.textChanged.connect(self.validate)
        self.filter()
        self.validate()
        self.phrase.setFocus()

    def filter(self):
        key = search_key(self.query.text().strip())
        matches = [i for i, label in self.labels.items() if label.startswith(key) or
                   any(form.startswith(key) for form in self.forms.get(i, ()))]
        matches.sort(key=lambda i: (self.labels[i] != key, i not in self.selected))
        with QSignalBlocker(self.words):
            self.words.clear()
            for i in matches[:60]:
                entry = self.dictionary.entries[i]
                item = QListWidgetItem(word_label(entry), self.words)
                item.setData(Qt.UserRole, i)
                item.setCheckState(Qt.Checked if i in self.selected else Qt.Unchecked)
        self.count = ui('Résultats  {} / {}').format(len(matches), len(self.labels))
        if len(matches) > 60:
            self.count += ui('  ·  {} affichés').format(60)
        self.show_links()

    def toggle(self, item):
        lid = item.data(Qt.UserRole)
        if item.checkState() == Qt.Checked:
            self.selected.append(lid)
        else:
            self.selected.remove(lid)
        self.show_links()

    def show_links(self):
        names = ', '.join(self.dictionary.entries[i][1] for i in self.selected)
        self.summary.setText(self.count + '    ·    ' + ui('Mots liés') + '  ' + (names or '—'))

    def validate(self):
        key = catalog.phrase_key(self.phrase.text())
        revision = self.entry and (not self.entry.personal or self.entry.original_id is not None)
        duplicate = not revision and any(
            catalog.phrase_key(e.phrase) == key and e != self.entry and e.original_id is None
            for e in self.dictionary.personal_expressions.values())
        self.notice.setText(ui('Cette expression figure déjà dans Mes expressions.') if duplicate else '')
        self.notice.setVisible(duplicate)
        self.save_button.setEnabled(bool(key) and not duplicate)

    def accept(self):
        if not self.save_button.isEnabled():
            return
        try:
            self.saved = catalog.save(self.dictionary.db, self.phrase.text(), self.definition.text(),
                                      self.example.text(), self.selected, self.entry, self.source.text())
        except sqlite3.Error as error:
            QMessageBox.warning(self, ui('Enregistrement impossible'), str(error))
            return
        super().accept()


class ExpressionBrowser(QDialog):
    def __init__(self, dictionary):
        super().__init__(dictionary)
        self.dictionary = dictionary
        self.setWindowTitle('Expressions')
        self.setStyleSheet(THEME)
        self.resize(900, 555)
        box = QVBoxLayout(self)
        top = QHBoxLayout()
        prompt = ui('Expression, mot, définition, exemple ou source…')
        self.query = QLineEdit(placeholderText=prompt)
        self.query.setToolTip(prompt)
        self.query.setClearButtonEnabled(True)
        self.mine = QCheckBox(ui('Mes expressions'))
        self.mine.setToolTip(ui('Afficher seulement mes expressions'))
        self.add = decorate(QPushButton(ui('Ajouter une expression')), 'plus', primary=True, shortcut='Ctrl+N')
        top.addWidget(self.query, 1)
        top.addWidget(self.mine)
        top.addWidget(self.add)
        box.addLayout(top)
        split = QSplitter()
        self.list = QListView()
        self.list.setEditTriggers(QListView.NoEditTriggers)
        self.list.setAccessibleName('Expressions')
        self.list.setUniformItemSizes(True)
        self.list.setAlternatingRowColors(True)
        self.list.setStyleSheet('QListView {background:white;alternate-background-color:#f6f9fa;'
                                'border:1px solid #ced9de;border-radius:7px} QListView::item {padding:7px}'
                                'QListView::item:selected {background:#d5edeb;color:#143a40}')
        self.model = QStringListModel(self)
        self.list.setModel(self.model)
        self.details = QTextBrowser()
        self.details.setOpenLinks(False)
        self.details.document().setDocumentMargin(15)
        self.details.document().addResource(self.details.document().ImageResource, QUrl('icon:sound'),
                                            icon('sound').pixmap(40,40).toImage())
        self.details.document().setDefaultStyleSheet('a {color:#14675f}')
        split.addWidget(self.list)
        split.addWidget(self.details)
        split.setSizes([400,475])
        split.setChildrenCollapsible(False)
        box.addWidget(split, 1)
        footer = QHBoxLayout()
        self.count = caption()
        self.edit = decorate(QPushButton(ui('Modifier')), 'edit')
        self.remove = decorate(QPushButton(ui('Supprimer…')), 'minus')
        self.open_word = decorate(QPushButton(ui('Voir dans le dictionnaire')), 'book')
        self.close_button = QPushButton(ui('Fermer'))
        footer.addWidget(self.count, 1)
        for button in (self.edit, self.remove, self.open_word, self.close_button):
            footer.addWidget(button)
        box.addLayout(footer)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        self.add.clicked.connect(self.create)
        self.edit.clicked.connect(lambda: self.dictionary.edit_expression(self.current(), parent=self))
        self.remove.clicked.connect(self.delete)
        self.close_button.clicked.connect(self.close)
        self.open_word.clicked.connect(self.view)
        self.details.anchorClicked.connect(self.link)
        self.list.doubleClicked.connect(self.view)
        self.list.selectionModel().currentChanged.connect(self.describe)
        self.query.textChanged.connect(self.filter)
        self.mine.toggled.connect(self.filter)
        QShortcut(QKeySequence.New, self, activated=self.create)
        QShortcut(QKeySequence.Find, self, activated=self.query.setFocus)
        self.reload()
        self.query.setFocus()

    def reload(self, saved=None):
        entries = list(catalog.entries(self.dictionary.db, self.dictionary.personal_expressions))
        entries.sort(key=lambda e: search_key(e.phrase))
        self.index = []
        for e in entries:
            words = ', '.join(self.dictionary.entries[i][1] for i in e.words)
            label = ('★ ' if e.personal else '') + e.phrase + ('   ·   ' + words if words else '')
            self.index.append((e, label, search_key(' '.join((label, e.definition, e.example, e.source)))))
        self.filter()
        if saved:
            if not saved.personal:
                self.mine.setChecked(False)
            if saved not in self.matches:
                self.query.clear()
            self.list.setCurrentIndex(self.model.index(self.matches.index(saved)))
            self.list.scrollTo(self.list.currentIndex(), QListView.PositionAtCenter)

    def filter(self):
        terms = search_key(self.query.text()).split()
        mine = self.mine.isChecked()
        rows = [(e, label) for e, label, text in self.index
                if (not mine or e.personal) and all(t in text for t in terms)]
        self.matches = [e for e, _ in rows]
        self.model.setStringList([label for _, label in rows])
        self.count.setText(f'{len(rows):,} / {len(self.index):,}')
        self.list.setCurrentIndex(self.model.index(0))
        self.describe()

    def current(self):
        i = self.list.currentIndex().row()
        return self.matches[i] if 0 <= i < len(self.matches) else None

    def describe(self):
        e = self.current()
        self.edit.setEnabled(bool(e))
        self.remove.setVisible(bool(e and e.personal))
        if e and e.personal:
            label = ui('Restaurer l’original…') if e.original_id is not None else ui('Supprimer…')
            self.remove.setText(label)
            self.remove.setToolTip(label)
            self.remove.setAccessibleName(label)
        self.open_word.setEnabled(bool(e))
        if not e:
            self.details.setPlainText(ui('Aucun résultat.') + ' ' + ui('Ajoutez une expression pour la retrouver ici.'))
            return
        origin = ui('Mes expressions') if e.personal else ui('Dictionnaire')
        links = word_links(e, self.dictionary.entries)
        self.details.setHtml(f'<small style="color:#496075">{origin}</small>'
                             f'<h2 style="color:#116d65">{example_html(e.phrase)}</h2>'
                             f'<p>{links}</p><p>{escape(e.definition)}</p>'
                             f'<p><i>{example_html(e.example)}</i></p><p>{source_html(e.source)}</p>')

    def create(self):
        phrase = self.query.text().strip() if not self.matches else ''
        self.dictionary.edit_expression(parent=self, phrase=phrase)

    def delete(self):
        e = self.current()
        if not e or not e.personal:
            return
        prompt = (ui('Restaurer l’original et retirer vos modifications à « {} » ?')
                  if e.original_id is not None else ui('Supprimer « {} » et ses liens ?'))
        if QMessageBox.question(self, ui('Mes expressions'), prompt.format(e.phrase),
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            try:
                catalog.delete(self.dictionary.db, e)
            except sqlite3.Error as error:
                QMessageBox.warning(self, ui('Enregistrement impossible'), str(error))
                return
            self.dictionary.expressions_changed(restored=e.original_id)

    def link(self, url):
        if url.scheme() == 'lexeme':
            self.hide()
            self.dictionary.view_expression(self.current(), int(url.path()))
        elif url.scheme() == 'example':
            self.dictionary.detail_link(url)
        else:
            open_source(url)

    def view(self):
        if entry := self.current():
            self.hide()
            self.dictionary.view_expression(entry)
