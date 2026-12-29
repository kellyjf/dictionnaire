"""Search the trial's expressions and choose one for a lesson review."""
from html import escape

from PyQt5.QtCore import QStringListModel
from PyQt5.QtWidgets import (QCheckBox, QDialog, QLineEdit, QListView, QSplitter,
                             QTextBrowser, QVBoxLayout)

from desktop_style import caption
from mission_expressions import search_key
from mission_views import button, explain, row, tr


class ExpressionBrowser(QDialog):
    def __init__(self, parent, entries, selected=None, lesson=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Expressions · dictionnaire', 'Expressions · dictionary'))
        self.resize(760, 480)
        self.entries = entries
        self.keys = [(search_key(e.phrase+' '+e.headword), search_key(e.definition+' '+e.example))
                     for e in entries]
        box = QVBoxLayout(self)
        self.for_lesson = None
        if lesson:
            self.for_lesson = QCheckBox(tr('Ajouter à la fiche de la leçon actuelle','Add to current student handout'))
            self.for_lesson.setChecked(True)
            info = caption(lesson)
            info.setWordWrap(True)
            row(box,self.for_lesson,info).setStretch(1,1)
        self.query = QLineEdit(placeholderText=tr('Expression ou mot vedette…', 'Phrase or headword…'))
        self.query.setClearButtonEnabled(True)
        self.full = QCheckBox(tr('Chercher aussi dans les exemples et définitions', 'Search definitions and examples too'))
        self.count = caption()
        row(box, self.query, self.full, self.count)
        split = QSplitter()
        self.list = QListView()
        self.list.setEditTriggers(QListView.NoEditTriggers)
        self.model = QStringListModel(self)
        self.list.setModel(self.model)
        self.list.setUniformItemSizes(True)
        self.list.setAlternatingRowColors(True)
        self.list.setStyleSheet('QListView {background:white;alternate-background-color:#f2f6f6}'
                                ' QListView::item {padding:6px} QListView::item:selected {background:#d5edeb;color:#143a40}')
        self.details = QTextBrowser()
        split.addWidget(self.list)
        split.addWidget(self.details)
        split.setSizes([340,390])
        box.addWidget(split, 1)
        self.use = button(self, tr('Choisir cette expression','Use this expression'),self.accept,'plus',True)
        self.use.setDefault(True)
        if self.for_lesson:
            def destination(current):
                self.use.setText(tr('Voir la fiche…','Review handout…') if current else
                                 tr('Pour la prochaine leçon','Use for next lesson'))
            self.for_lesson.toggled.connect(destination)
            destination(True)
        explain(self.use,'Seule l’expression sera proposée sur la fiche de révision.',
                'Only the French phrase will be included in the proposed review.')
        note = caption(tr('Définition et exemple privés.','Definition and example stay private.'))
        row(box, note, None, button(self,tr('Annuler','Cancel'),self.reject),self.use)
        self.list.selectionModel().currentChanged.connect(self.describe)
        self.list.doubleClicked.connect(self.accept)
        self.query.textChanged.connect(self.filter)
        self.full.toggled.connect(self.filter)
        self.filter()
        if selected in entries:
            self.list.setCurrentIndex(self.model.index(entries.index(selected)))
            self.list.scrollTo(self.list.currentIndex(), QListView.PositionAtCenter)
        self.query.setFocus()

    def filter(self):
        terms = search_key(self.query.text()).split()
        full = self.full.isChecked()
        self.matches = [e for e,(label,body) in zip(self.entries,self.keys)
                        if all(t in label or (full and t in body) for t in terms)]
        self.model.setStringList([e.phrase+'   ·   '+e.headword for e in self.matches])
        self.count.setText(f'{len(self.matches):,} / {len(self.entries):,}')
        self.list.setCurrentIndex(self.model.index(0))
        self.describe()

    def describe(self):
        i = self.list.currentIndex().row()
        self.chosen = self.matches[i] if i >= 0 else None
        self.use.setEnabled(self.chosen is not None)
        if not self.chosen:
            self.details.setPlainText(tr('Aucun résultat.','No matches.') if self.entries else
                tr('Cette copie ne contient pas de catalogue d’expressions.',
                   'This trial has no expression catalog.'))
            return
        e = self.chosen
        self.details.setHtml(f'<h2 style="color:#116d65">{escape(e.phrase)}</h2>'
            f'<b>{escape(e.headword)}</b> · #{e.id}<p>{escape(e.definition)}</p>'
            f'<p><i>{escape(e.example)}</i></p>')


def choose_expression(parent, entries, selected):
    browser = ExpressionBrowser(parent, entries, selected)
    accepted = browser.exec_()
    browser.deleteLater()
    return browser.chosen if accepted else None
