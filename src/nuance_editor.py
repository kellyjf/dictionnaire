"""Editor for imported and personal comparisons."""
from interface_language import ui
from nuance_chapters import CHAPTERS, assign
from contextlib import closing
import sqlite3
import re

from PyQt5.QtCore import QThread, Qt
from PyQt5.QtGui import QImage, QPixmap
from media_generation import GenerationDialog
from nuance_tags import CheckRowDelegate
from study_collections import Organization

from PyQt5.QtWidgets import (QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QHeaderView,
                             QCheckBox, QComboBox, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QTableWidget,
                             QScrollArea, QTableWidgetItem, QVBoxLayout, QWidget,
                             QLineEdit, QListWidget, QListWidgetItem)
from nuances import MODEL, TRANSLATOR, SCHEMA, draft_group, key, save_english, save_group, suggest_members, translate_summary


class DraftWorker(QThread):
    def __init__(self, terms=None, summary=None, suggest=False):
        super().__init__()
        self.suggest = suggest
        self.terms = terms
        self.summary = summary
        self.result = None
        self.error = None

    def run(self):
        try:
            if self.suggest:
                self.result = suggest_members(self.terms)
            elif self.summary:
                self.result = translate_summary(self.summary)
            else:
                self.result = draft_group(self.terms)
        except ValueError:
            self.error = ui('Comparaison incomplète ou termes différents. Le brouillon est conservé.')
        except Exception as exc:
            self.error = ui('OpenAI · {}. Vérifiez la clé dans Paramètres et la connexion.').format(type(exc).__name__)


class MemberPicker(QDialog):
    def __init__(self, parent, candidates):
        super().__init__(parent)
        self.setWindowTitle(ui('Termes proposés'))
        self.resize(630, 320)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(ui('Cochez les termes à ajouter à la comparaison.')))
        self.options = []
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        rows = QGridLayout(content)
        rows.setColumnStretch(1, 1)
        rows.setVerticalSpacing(12)
        for row, (term, reason) in enumerate(candidates):
            check = QCheckBox(term.replace('&', '&&'))
            self.options.append((term, check))
            rows.addWidget(check, row, 0, Qt.AlignTop)
            detail = QLabel(reason)
            detail.setTextFormat(Qt.PlainText)
            detail.setWordWrap(True)
            rows.addWidget(detail, row, 1)
        rows.setRowStretch(len(candidates), 1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        buttons = QDialogButtonBox()
        buttons.addButton(ui('Annuler'), QDialogButtonBox.RejectRole)
        buttons.addButton(ui('Ajouter la sélection'), QDialogButtonBox.AcceptRole)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    def selected(self):
        return [term for term, check in self.options if check.isChecked()]


class CollectionPicker(QDialog):
    """Keep membership changes local until the new group is saved."""

    def __init__(self, parent, names, selected):
        super().__init__(parent)
        self.setWindowTitle(ui('Collections'))
        self.resize(380, 350)
        layout = QVBoxLayout(self)
        line = QHBoxLayout()
        self.name = QLineEdit(placeholderText=ui('Nouvelle collection…'))
        self.name.setClearButtonEnabled(True)
        line.addWidget(self.name)
        add = QPushButton(ui('Ajouter'))
        add.setAutoDefault(False)
        add.clicked.connect(self.add_name)
        self.name.returnPressed.connect(self.add_name)
        line.addWidget(add)
        layout.addLayout(line)
        self.list = QListWidget()
        self.list.setItemDelegate(CheckRowDelegate(self.list))
        self.list.setStyleSheet('QListWidget::item {padding:5px}')
        layout.addWidget(self.list)
        self.items = {}
        for name in [*names, *selected]:
            self.add_item(name, name in selected)
        buttons = QDialogButtonBox()
        buttons.addButton(ui('Annuler'), QDialogButtonBox.RejectRole).setAutoDefault(False)
        buttons.addButton('OK', QDialogButtonBox.AcceptRole).setAutoDefault(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def add_item(self, name, checked):
        item = self.items.get(name.casefold())
        if item is None:
            item = QListWidgetItem(name, self.list)
            self.items[name.casefold()] = item
        item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        return item

    def add_name(self):
        name = self.name.text().strip()
        if name:
            self.list.scrollToItem(self.add_item(name, True))
            self.name.clear()

    def selected(self):
        return [item.text() for item in self.items.values() if item.checkState() == Qt.Checked]


class GroupEditor(QDialog):
    def __init__(self, parent, path, group=None):
        super().__init__(parent)
        self.path = path
        self.suggestions = []
        self.job = self.draft = self.translation = None
        self.gid = group.id if group else None
        self.pending_image = None
        self.collections = []
        self.setWindowTitle(ui('Modifier le groupe') if group else ui('Nouveau groupe'))
        self.resize(940, 560)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(ui('Le premier terme donne son titre au groupe.')))
        chapter_line = QHBoxLayout()
        chapter_line.addWidget(QLabel(ui('Chapitre')))
        self.chapter = QComboBox()
        self.chapter.addItems([ui(name) for name in CHAPTERS])
        self.original_chapter = group.chapter if group else 0
        self.chapter.setCurrentIndex(self.original_chapter)
        chapter_line.addWidget(self.chapter, 1)
        layout.addLayout(chapter_line)
        if group is None:
            self.collections_button = QPushButton(ui('Collections…'))
            self.collections_button.setAutoDefault(False)
            self.collections_button.clicked.connect(self.choose_collections)
            chapter_line.addWidget(self.collections_button)
            self.resize(940, 670)
            entry = QHBoxLayout()
            self.terms = QPlainTextEdit()
            self.terms.setPlaceholderText(ui('Liste facultative · séparez les termes par des virgules, des points-virgules ou des retours à la ligne.\nEx. regarder, observer, jeter un coup d’œil'))
            self.terms.setMaximumHeight(68)
            entry.addWidget(self.terms, 1)
            self.prefill = QPushButton(ui('Préremplir avec OpenAI · payant'))
            self.prefill.setAutoDefault(False)
            self.prefill.clicked.connect(self.generate)
            actions = QVBoxLayout()
            self.suggest = QPushButton(ui('Suggérer des termes · payant'))
            self.suggest.setAutoDefault(False)
            self.suggest.clicked.connect(self.suggest_clicked)
            actions.addWidget(self.suggest)
            actions.addWidget(self.prefill)
            entry.addLayout(actions)
            layout.addLayout(entry)
            layout.addWidget(QLabel(ui('Chaque bouton envoie les termes à {}. Si la liste est vide, la colonne Mot ou expression est utilisée.').format(MODEL)))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([ui('Mot ou expression'), 'Nuance', ui('Exemple en contexte')])
        self.table.setColumnWidth(0, 185)
        for col in (1, 2):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(74)
        layout.addWidget(self.table)
        for term in group.terms() if group else ('', ''):
            self.append(term, *(group.contrasts.get(term, ('', '')) if group else ('', '')))
        bar = QHBoxLayout()
        layout.addLayout(bar)
        for label, action in [('Ajouter un terme', lambda: self.append()),
                              ('Retirer la ligne', self.remove), ('Monter', lambda: self.move(-1)),
                              ('Descendre', lambda: self.move(1))]:
            button = QPushButton(ui(label))
            button.setAutoDefault(False)
            button.clicked.connect(action)
            bar.addWidget(button)
        headings = QHBoxLayout()
        headings.addWidget(QLabel(ui('À retenir · Français')), 1)
        headings.addWidget(QLabel('Key takeaway · English'))
        self.translate = QPushButton(ui('Traduire en anglais · payant'))
        self.translate.setToolTip(ui('Envoyer le résumé français à {} pour le traduire.').format(TRANSLATOR))
        self.translate.setAutoDefault(False)
        self.translate.clicked.connect(self.translate_clicked)
        headings.addWidget(self.translate)
        layout.addLayout(headings)
        summaries = QHBoxLayout()
        self.summary = QPlainTextEdit()
        self.english = QPlainTextEdit()
        for field in (self.summary, self.english):
            field.setMaximumHeight(135)
            summaries.addWidget(field)
        layout.addLayout(summaries)
        self.summary.setPlainText((group.explanation or '') if group else '')
        self.english.setPlainText(group.english if group else '')
        self.original = self.rows(), self.summary.toPlainText()
        self.original_english = self.english.toPlainText()
        self.error = QLabel()
        self.error.setStyleSheet('color:#a32b26')
        layout.addWidget(self.error)
        buttons = QDialogButtonBox()
        buttons.addButton(ui('Annuler'), QDialogButtonBox.RejectRole)
        buttons.addButton(ui('Enregistrer'), QDialogButtonBox.AcceptRole)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        footer = QHBoxLayout()
        if group is None:
            self.illustrate = QPushButton(ui('Illustrer avec OpenAI…'))
            self.illustrate.setAutoDefault(False)
            self.illustrate.clicked.connect(self.generate_image)
            footer.addWidget(self.illustrate)
            self.thumbnail = QLabel()
            footer.addWidget(self.thumbnail)
            self.discard_image = QPushButton(ui('Retirer l’image'))
            self.discard_image.setAutoDefault(False)
            self.discard_image.clicked.connect(self.clear_image)
            self.discard_image.hide()
            footer.addWidget(self.discard_image)
        footer.addStretch()
        footer.addWidget(buttons)
        layout.addLayout(footer)
        self.table.setCurrentCell(0, 0)

    def choose_collections(self):
        try:
            names = Organization.load(self.path).names.values()
        except sqlite3.Error as exc:
            self.error.setText(str(exc))
            return
        picker = CollectionPicker(self, names, self.collections)
        if picker.exec_():
            picker.add_name()
            self.collections = picker.selected()
            label = ui('Collections…')
            if self.collections:
                label += f' ({len(self.collections)})'
            self.collections_button.setText(label)
            self.collections_button.setToolTip(' · '.join(self.collections))
        picker.deleteLater()

    def append(self, term='', nuance='', example=''):
        row = self.table.rowCount()
        self.table.insertRow(row)
        for col, text in enumerate((term, nuance, example)):
            self.table.setItem(row, col, QTableWidgetItem(text))
        self.table.setCurrentCell(row, 0)

    def remove(self):
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)

    def move(self, delta):
        row = self.table.currentRow()
        target = row + delta
        if row < 0 or not 0 <= target < self.table.rowCount():
            return
        for col in range(3):
            item = self.table.takeItem(row, col)
            self.table.setItem(row, col, self.table.takeItem(target, col))
            self.table.setItem(target, col, item)
        self.table.setCurrentCell(target, 0)

    def rows(self):
        return [[self.table.item(i, j).text().strip() for j in range(3)]
                for i in range(self.table.rowCount())]

    def seed_terms(self):
        return [w.strip() for w in re.split(r'[,;\n]', self.terms.toPlainText()) if w.strip()]

    def suggest_clicked(self):
        terms = [row[0] for row in self.rows() if row[0]] + self.seed_terms()
        if not terms:
            self.error.setText(ui('Saisissez au moins un mot ou une expression.'))
            return
        unique = {}
        for term in terms:
            unique.setdefault(key(term), term)
        self.suggest.setText(ui('Recherche en cours…'))
        self.start_job(DraftWorker(list(unique.values()), suggest=True))

    def add_suggestions(self, seeds, candidates):
        if not candidates:
            self.error.setText(ui('Aucun terme supplémentaire proposé.'))
            return
        picker = MemberPicker(self, candidates)
        if picker.exec_() and picker.selected():
            rows = self.rows()
            existing = {key(row[0]) for row in rows}
            for i in reversed(range(len(rows))):
                if not any(rows[i]):
                    self.table.removeRow(i)
            for term in seeds + picker.selected():
                if key(term) not in existing:
                    self.append(term)
                    existing.add(key(term))
            self.terms.clear()
        picker.deleteLater()

    def generate(self):
        if self.job:
            return
        rows = self.rows()
        existing = [row[0] for row in rows if row[0]]
        terms = self.seed_terms() or existing
        if len(terms) < 2 or len({key(w) for w in terms}) != len(terms):
            self.error.setText(ui('Saisissez au moins deux termes distincts, sans doublons.'))
            return
        if (self.summary.toPlainText().strip() or self.english.toPlainText().strip() or any(r[1] or r[2] for r in rows)
                or (existing and existing != terms)):
            if QMessageBox.question(self, ui('Préremplir'), ui('Remplacer le tableau et les deux résumés par la réponse ?'),
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
        self.prefill.setText(ui('Comparaison en cours…'))
        self.start_job(DraftWorker(terms))

    def clear_image(self):
        self.pending_image = None
        self.thumbnail.clear()
        self.discard_image.hide()
        self.illustrate.setText(ui('Illustrer avec OpenAI…'))

    def generate_image(self):
        from nuance_view import Group
        rows = [row for row in self.rows() if any(row)]
        terms = [row[0] for row in rows] if rows else self.seed_terms()
        if len(terms) < 2 or not all(terms) or len({key(w) for w in terms}) != len(terms):
            self.error.setText(ui('Saisissez au moins deux termes distincts, sans doublons.'))
            return
        self.error.clear()
        draft = Group(0, terms[0], self.summary.toPlainText().strip(), '', words=terms,
                      english=self.english.toPlainText().strip(),
                      contrasts={term: (nuance, example) for term, nuance, example in rows})
        dialog = GenerationDialog(self, draft.image_prompt(), True)
        dialog.setWindowTitle('Illustration · ' + draft.title)
        try:
            if not dialog.exec_():
                return
            image = QImage.fromData(dialog.file[1])
            if image.isNull():
                self.error.setText(ui('Image illisible.'))
                return
            if not rows:
                self.table.setRowCount(0)
                for term in terms:
                    self.append(term)
                self.terms.clear()
            self.pending_image = image
            self.thumbnail.setPixmap(QPixmap.fromImage(image).scaled(
                96, 48, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.discard_image.show()
            self.illustrate.setText(ui('Régénérer avec OpenAI…'))
        finally:
            dialog.deleteLater()

    def translate_clicked(self):
        summary = self.summary.toPlainText().strip()
        if not summary:
            self.error.setText(ui('Saisissez d’abord le résumé français.'))
            return
        if self.english.toPlainText().strip() and QMessageBox.question(
                self, ui('Traduire'), ui('Remplacer le résumé anglais ?'), QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No) != QMessageBox.Yes:
            return
        self.translate.setText(ui('Traduction en cours…'))
        self.start_job(DraftWorker(summary=summary))

    def start_job(self, job):
        self.error.clear()
        self.setEnabled(False)
        self.job = job
        self.job.finished.connect(self.complete)
        self.job.start()

    def complete(self):
        job, self.job = self.job, None
        job.deleteLater()
        self.setEnabled(True)
        if job.suggest:
            self.suggest.setText(ui('Suggérer des termes · payant'))
        elif job.summary:
            self.translate.setText(ui('Traduire en anglais · payant'))
        else:
            self.prefill.setText(ui('Préremplir avec OpenAI · payant'))
        if job.error:
            self.error.setText(job.error)
            return
        if job.suggest:
            candidates, record = job.result
            self.suggestions.append(record)
            self.add_suggestions(job.terms, candidates)
            return
        if job.summary:
            english, self.translation = job.result
            self.english.setPlainText(english)
            return
        rows, summary, english, chapter, self.draft = job.result
        if self.chapter.currentIndex() == 0:
            self.chapter.setCurrentIndex(chapter)
        self.translation = None
        self.english.setPlainText(english)
        self.table.setRowCount(0)
        for row in rows:
            self.append(*row)
        self.table.setCurrentCell(0, 0)
        self.summary.setPlainText(summary)
        self.terms.clear()

    def reject(self):
        if not self.job:
            super().reject()

    def accept(self):
        if self.job:
            return
        rows = self.rows()
        try:
            with closing(sqlite3.connect(self.path)) as db:
                summary = self.summary.toPlainText()
                english = self.english.toPlainText()
                if self.gid is not None and (rows, summary) == self.original:
                    # A translation alone must preserve the French text and Astra source links.
                    db.executescript(SCHEMA)
                    with db:
                        if self.chapter.currentIndex() != self.original_chapter:
                            assign(db, self.gid, self.chapter.currentIndex())
                        if english != self.original_english or self.translation:
                            save_english(db, self.gid, english, self.translation)
                else:
                    self.gid = save_group(db, self.gid, rows, summary, self.draft, english, self.translation,
                                          self.suggestions, chapter=self.chapter.currentIndex(),
                                          collections=self.collections)
        except (sqlite3.Error, ValueError) as exc:
            self.error.setText(str(exc))
            return
        super().accept()
