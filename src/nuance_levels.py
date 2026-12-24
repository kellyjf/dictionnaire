"""Local CECR estimates for nuance words, drawn from dictionary senses."""
from interface_language import ui
from collections import defaultdict

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel,
                             QMessageBox, QPushButton, QVBoxLayout)
import sqlite3

from nuance_format import lemma
from nuances import key
from study_collections import add_tags

LEVELS = ('A1', 'A2', 'B1', 'B2', 'C1', 'C2')
VARIABLE = 'Niveaux variables'
DIFFERENT = 'Profils différents'


# Provisional learner estimates for the source vocabulary, not official CEFR ratings.
# Match whole expressions only. Never infer a phrase's level from one of its words.
FALLBACK = {key(term): level for level, terms in {
    'A2': 'tout à coup',
    'B1': 'coup d’œil|durant|en effet|lorsque|quelques fois|selon',
    'B2': 'double sens|s’instruire|décombres|déchetterie|dérouté|glossaire|fainéantise',
    'C1': ('calomniateur|zeppelin|émoluments|spationaute|pugnace|cadreur|périphrase|'
           'cosmologie|débrayage|défectuosité|destitution|démystifier|dénué|dénutrition|'
           'égocentrisme|flétri|subside|usité|viticole'),
    'C2': ('ébaubi|aérostat|taïkonaute|ostraciser|diapré|valétudinaire|sérier|ramier|'
           'concussion|prévarication|marivaudage|cosmogonie|cosmographie|démythifier|'
           'dilapidateur|égotisme|vinicole'),
}.items() for term in terms.split('|')}


def word_levels(db, groups):
    groups = list(groups)
    wanted = {key(lemma(word)) for group in groups for word in group.terms()}
    levels = defaultdict(set)
    for word, level in db.execute('''SELECT l.lemme, d.niveau_cecr FROM lexemes l
            JOIN sens s ON s.lexeme_id=l.id JOIN details_sens d ON d.sens_id=s.id
            WHERE d.niveau_cecr IS NOT NULL'''):
        name = key(word)
        if level in LEVELS:
            levels[name].add(level)
    # Use a recorded inflection only when it resolves to one lemma.
    missing = wanted - levels.keys()
    forms = defaultdict(set)
    if missing:
        for form, word in db.execute('''SELECT f.forme, l.lemme FROM formes_flechies f
                JOIN lexemes l ON l.id=f.lexeme_id'''):
            name = key(form)
            if name in missing:
                forms[name].add(key(word))
    aliases = {form: next(iter(words)) for form, words in forms.items() if len(words) == 1}
    for group in groups:
        group.cecr = {}
        group.provisional = set()
        for word in group.terms():
            name = key(lemma(word))
            recorded = levels[aliases.get(name, name)]
            if not recorded and name in FALLBACK:
                group.provisional.add(word)
                group.cecr[word] = (FALLBACK[name],)
            else:
                group.cecr[word] = tuple(sorted(recorded))


def group_tags(group, members):
    profiles = {p for p in group.cecr.values() if p}
    selected = profiles if members else {group.cecr.get(group.title, ())}
    tags = set().union(*selected)
    if any(len(p) > 1 for p in selected):
        tags.add(VARIABLE)
    if members and len(profiles) > 1:
        tags.add(DIFFERENT)
    return tags


class LevelDialog(QDialog):
    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        self.setWindowTitle(ui('Étiqueter par niveau CECR'))
        self.resize(510, 360)
        layout = QVBoxLayout(self)
        self.scope = QComboBox()
        visible = {browser.index.topLevelItem(i).data(0, Qt.UserRole)
                   for i in range(browser.index.topLevelItemCount())}
        self.scope.addItem(ui('Résultats affichés'), visible)
        self.scope.addItem(ui('Tous les groupes'), set(browser.catalogue.groups))
        self.scope.addItem(ui('Sélection Livret'), browser.marked)
        untagged = set(browser.catalogue.groups).difference(*browser.organization.members.values())
        self.scope.addItem(ui('Sans étiquette'), untagged)
        for cid, name in browser.organization.names.items():
            self.scope.addItem(ui('Étiquette · ') + name, browser.organization.members[cid])
        layout.addWidget(self.scope)
        self.members = QCheckBox(ui('Inclure tous les mots du groupe, en plus du titre'))
        self.members.setChecked(True)
        layout.addWidget(self.members)
        note = QLabel(ui('Niveaux estimés d’après les sens du dictionnaire. Un mot peut avoir plusieurs niveaux.'))
        note.setWordWrap(True)
        layout.addWidget(note)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.boxes = {}
        active = browser.level_filter.currentData()
        choices = (*LEVELS, VARIABLE, DIFFERENT)
        for tag in choices:
            box = QCheckBox(tag)
            box.setChecked(tag == active if active in choices else tag in LEVELS)
            self.boxes[tag] = box
            (row if tag in LEVELS else layout).addWidget(box)
            box.toggled.connect(self.preview)
        self.boxes[VARIABLE].setText(ui('Niveaux variables · plusieurs niveaux pour un même mot'))
        self.boxes[DIFFERENT].setText(ui('Profils différents · niveaux distincts entre les mots du groupe'))
        self.single = QCheckBox(ui('Regrouper les correspondances sous une seule étiquette'))
        layout.addWidget(self.single)
        self.target = QComboBox()
        self.target.setEditable(True)
        self.target.setInsertPolicy(QComboBox.NoInsert)
        self.target.addItems(browser.organization.names.values())
        self.target.setCurrentIndex(-1)
        self.target.lineEdit().setPlaceholderText(ui('Choisir ou saisir une étiquette'))
        layout.addWidget(self.target)
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.PlainText)
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        cancel = QPushButton(ui('Annuler'))
        cancel.clicked.connect(self.reject)
        self.apply = QPushButton(ui('Ajouter les étiquettes'))
        self.apply.clicked.connect(self.save)
        buttons.addWidget(cancel)
        buttons.addWidget(self.apply)
        self.scope.currentIndexChanged.connect(self.preview)
        self.members.toggled.connect(self.preview)
        self.single.toggled.connect(self.preview)
        self.target.currentTextChanged.connect(self.preview)
        self.preview()

    def preview(self):
        members = self.members.isChecked()
        self.boxes[DIFFERENT].setEnabled(members)
        self.target.setVisible(self.single.isChecked())
        selected = {tag for tag, box in self.boxes.items() if box.isEnabled() and box.isChecked()}
        self.pending = defaultdict(set)
        org = self.browser.organization
        existing = {name.casefold(): org.members[cid] for cid, name in org.names.items()}
        matched = unknown = 0
        for gid in self.scope.currentData():
            group = self.browser.catalogue.groups.get(gid)
            if not group:
                continue
            tags = group_tags(group, members)
            if not tags:
                unknown += 1
            hits = tags & selected
            if not hits:
                continue
            matched += 1
            if self.single.isChecked():
                hits = {self.target.currentText().strip()}
            for tag in hits:
                if tag and gid not in existing.get(tag.casefold(), ()):
                    self.pending[tag].add(gid)
        count = sum(map(len, self.pending.values()))
        labels = ' · '.join(f'{tag} ({len(ids)})' for tag, ids in sorted(self.pending.items()))
        self.summary.setText(ui('{} groupes correspondants · {} sans niveau connu\n{} associations à ajouter. Étiquettes existantes conservées.\n{}').format(matched, unknown, count, labels))
        self.apply.setEnabled(bool(count))

    def save(self):
        try:
            add_tags(self.browser.catalogue.path, self.pending)
        except sqlite3.Error as exc:
            QMessageBox.warning(self, ui('CECR'), str(exc))
            return
        self.accept()
