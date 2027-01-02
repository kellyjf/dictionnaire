"""A word's conjugations, with one pair of simple and compound tenses per table."""
from html import escape
import sqlite3

from PyQt5.QtCore import QObject, QRunnable, Qt, QThreadPool, QUrl, pyqtSignal
from PyQt5.QtGui import QKeySequence, QTextDocument
from PyQt5.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton,
                             QShortcut, QTabBar, QTextBrowser, QVBoxLayout)

import conjugations as verbs
from desktop_style import THEME, caption, decorate, icon
from interface_language import current_language, ui
from sense_view import example_html, paragraph, table


# Keep French grammatical terms visible in both interfaces.
PAGES = {
    'Indicatif': [('Présent', 'Passé composé'), ('Imparfait', 'Plus-que-parfait'),
                  ('Futur simple', 'Futur antérieur'), ('Passé simple', 'Passé antérieur')],
    'Subjonctif': [('Présent', 'Passé'), ('Imparfait', 'Plus-que-parfait')],
    'Conditionnel': [('Présent', 'Passé première forme'), ('Passé deuxième forme',)],
    'Impératif': [('Présent', 'Passé')],
    'Tournures': [('Futur proche', 'Passé récent')],
}


def tr(fr, en):
    return en if current_language() == 'en' else fr


def pages(forms):
    for mood, pairs in PAGES.items():
        tenses = forms.get('Tournure de phrase' if mood == 'Tournures' else mood)
        if tenses:
            yield mood, (tenses, pairs)
    if any(m in forms for m in ('Infinitif', 'Participe', 'Gérondif')):
        yield tr('Autres formes', 'Other forms'), None


def render(forms, page):
    parts = []
    if page is None:
        for mood in ('Infinitif', 'Participe', 'Gérondif'):
            rows = []
            for tense, entries in forms.get(mood, {}).items():
                for person, text in entries.items():
                    label = tense + (' · ' + person if person else '')
                    rows.append((escape(label), example_html(text)))
            if rows:
                parts.append(table([mood, ui('Forme')], [44, 56], rows))
    else:
        tenses, pairs = page
        for names in pairs:
            names = [name for name in names if name in tenses]
            if not names:
                continue
            rows = [[example_html(tenses[name].get(person)) or '—' for name in names]
                    for person in verbs.PERSONS if any(person in tenses[name] for name in names)]
            parts.append(table(names, [100 // len(names)] * len(names), rows))
    return paragraph('', margin='0 0 4px 0').join(parts)


class Results(QObject):
    ready = pyqtSignal(int, object, str)


class Fetch(QRunnable):
    """Only HTTPS and parsing run here. SQLite belongs to the GUI thread."""
    def __init__(self, request, word, group, known):
        super().__init__()
        self.request, self.word, self.group, self.known = request, word, group, known
        self.results = Results()

    def run(self):
        additions = {}

        def lookup(word):
            key = verbs.base(word)
            entry = self.known.get(key) or additions.get(key)
            if entry is None:
                entry = verbs.fetch(word)
                if entry:
                    additions[key] = entry
            return entry

        try:
            entry = self.known.get(verbs.base(self.word))
            if entry is None:
                entry = verbs.resolve(self.word, self.group, lookup)
                if entry:
                    additions[verbs.base(self.word)] = entry
            if entry:
                for name in verbs.auxiliaries(entry, self.word):
                    if name and name != entry.auxiliary and not lookup(name):
                        raise ValueError(name)
            self.results.ready.emit(self.request, additions, '')
        except Exception as exc:
            self.results.ready.emit(self.request, {}, str(exc) or type(exc).__name__)


class Conjugations(QDialog):
    def __init__(self, owner):
        super().__init__(owner, Qt.Window)
        self.owner = owner
        self.request = 0
        self.setStyleSheet(THEME)
        self.resize(744, 630)
        self.setMinimumSize(460, 320)
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        self.title = QLabel()
        self.title.setTextFormat(Qt.PlainText)
        self.title.setWordWrap(True)
        self.title.setStyleSheet('font:bold 25px Georgia; color:#15384b')
        header.addWidget(self.title, 1)
        self.info = caption()
        header.addWidget(self.info)
        self.auxiliary = QComboBox()
        self.auxiliary.setAccessibleName(ui('Auxiliaire'))
        self.auxiliary.setToolTip(tr('Choisir selon le sens du verbe', 'Choose according to the verb’s meaning'))
        self.auxiliary.currentIndexChanged.connect(self.populate)
        header.addWidget(self.auxiliary)
        self.retry = decorate(QPushButton(ui('Réessayer')), 'refresh')
        self.retry.clicked.connect(lambda: self.open_verb(self.word, self.group, self.transitivity))
        header.addWidget(self.retry)
        layout.addLayout(header)
        self.tabs = QTabBar()
        self.tabs.setObjectName('sections')
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.currentChanged.connect(self.display)
        layout.addWidget(self.tabs)
        self.text = QTextBrowser()
        self.text.setOpenLinks(False)
        self.text.setAccessibleName(ui('Conjugaison'))
        self.text.document().setDocumentMargin(10)
        self.text.anchorClicked.connect(self.play)
        self.text.setContextMenuPolicy(Qt.CustomContextMenu)
        self.text.customContextMenuRequested.connect(lambda pos: owner.menu(self.text, pos))
        layout.addWidget(self.text, 1)
        self.note = caption()
        self.note.setTextFormat(Qt.PlainText)
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        QShortcut(QKeySequence.Close, self, activated=self.close)
        self.finished.connect(lambda _: owner.silence())

    def play(self, url):
        if url.scheme() == 'example':
            self.owner.speak(url.path(QUrl.FullyDecoded))

    def open_verb(self, word, group='', transitivity=''):
        self.request += 1
        self.word, self.group, self.transitivity = verbs.normalize(word), group, transitivity
        self.title.setText(self.word)
        self.setWindowTitle(ui('Conjugaison') + ' · ' + self.word)
        self.info.clear()
        self.tabs.hide()
        self.retry.hide()
        self.auxiliary.hide()
        self.note.clear()
        self.text.clear()
        self.known = {}
        keys = {verbs.base(word), 'être', 'avoir'}
        if pattern := verbs.pattern(verbs.base(word), group):
            keys.add(pattern[0])
        for key in keys:
            entry = verbs.cached(self.owner.db, key)
            if entry:
                self.known[key] = entry
        entry = self.known.get(verbs.base(word))
        if entry and all(not a or a == entry.auxiliary or a in self.known
                         for a in verbs.auxiliaries(entry, word)):
            self.show_entry(entry)
        else:
            self.text.setPlainText(tr('Chargement depuis conjugaison.app…', 'Loading from conjugaison.app…'))
            worker = Fetch(self.request, self.word, self.group, self.known)
            worker.results.ready.connect(self.received)
            QThreadPool.globalInstance().start(worker)

    def received(self, request, additions, error):
        if request != self.request:
            return
        key = verbs.base(self.word)
        if error or (key not in additions and key not in self.known):
            self.text.setPlainText(tr('Chargement impossible. Vérifiez la connexion et réessayez.',
                                      'Could not load the table. Check your connection and retry.') if error
                                   else tr('Aucune table disponible pour ce verbe.',
                                           'No table available for this verb.'))
            self.note.setText(error)
            self.retry.show()
            return
        self.known.update(additions)
        self.show_entry(self.known[key])
        try:
            verbs.store(self.owner.db, additions.values())
        except sqlite3.Error as exc:
            self.note.setText(tr('Table non enregistrée', 'Table could not be saved') + ' · ' + str(exc))

    def show_entry(self, entry):
        self.entry = entry
        self.title.setText(self.word if self.word != verbs.base(self.word) else entry.verb)
        choices = verbs.auxiliaries(entry, self.word)
        info = [tr('Groupe {}', 'Group {}').format(entry.group)]
        if entry.impersonal or self.word == 's’agir':
            info.append(tr('Impersonnel', 'Impersonal'))
        if choices[0]:
            info.append(ui('Auxiliaire') + (' ' + choices[0] if len(choices) == 1 else ''))
        self.info.setText('   ·   '.join(info))
        self.auxiliary.blockSignals(True)
        self.auxiliary.clear()
        self.auxiliary.addItems(choices)
        if len(choices) > 1 and self.transitivity.startswith('transitif direct'):
            self.auxiliary.setCurrentText('avoir')
        self.auxiliary.blockSignals(False)
        self.auxiliary.setVisible(len(choices) > 1)
        self.populate(reset=True)

    def populate(self, *, reset=False):
        aux = self.auxiliary.currentText()
        helper = self.known.get(aux) if aux != self.entry.auxiliary else None
        self.forms = verbs.conjugate(self.entry, self.word, helper)
        notes = ['conjugaison.app · CC0']
        if self.entry.model == '—':
            notes = [tr('Infinitif seulement', 'Infinitive only')]
        elif self.entry.model:
            notes.append(tr('Modèle', 'Pattern') + ' · ' + self.entry.model)
        if self.entry.verb != self.word and self.word == verbs.base(self.word):
            notes.append(tr('Seule la forme pronominale est disponible.',
                            'Only the pronominal form is available.'))
        elif self.word != verbs.base(self.word):
            notes.append(tr('L’accord du participe dépend de la construction.',
                            'Participle agreement depends on the construction.'))
        self.note.setText('    ·    '.join(notes))
        current = 0 if reset else self.tabs.currentIndex()
        self.tabs.blockSignals(True)
        while self.tabs.count():
            self.tabs.removeTab(0)
        self.sections = []
        for label, page in pages(self.forms):
            self.tabs.addTab(label)
            self.sections.append(page)
        self.tabs.setCurrentIndex(current if 0 <= current < self.tabs.count() else 0)
        self.tabs.blockSignals(False)
        self.tabs.show()
        self.display(self.tabs.currentIndex())

    def display(self, index):
        if index >= 0:
            self.text.document().addResource(QTextDocument.ImageResource, QUrl('icon:sound'),
                                             icon('sound').pixmap(40, 40).toImage())
            self.text.setHtml(render(self.forms, self.sections[index]))
            self.text.verticalScrollBar().setValue(0)
