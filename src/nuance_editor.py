"""Offline editor for imported and personal comparisons."""
from contextlib import closing
import sqlite3

from PyQt5.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
                             QLabel, QPlainTextEdit, QPushButton, QTableWidget,
                             QTableWidgetItem, QVBoxLayout)
from nuances import save_group


class GroupEditor(QDialog):
    def __init__(self, parent, path, group=None):
        super().__init__(parent)
        self.path = path
        self.gid = group.id if group else None
        self.setWindowTitle('Modifier le groupe' if group else 'Nouveau groupe')
        self.resize(940, 560)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('Le premier terme donne son titre au groupe. Les modifications restent locales.'))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(['Mot ou expression', 'Nuance', 'Exemple en contexte'])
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
            button = QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(action)
            bar.addWidget(button)
        layout.addWidget(QLabel('À retenir'))
        self.summary = QPlainTextEdit()
        self.summary.setMaximumHeight(105)
        self.summary.setPlainText((group.explanation or '') if group else '')
        layout.addWidget(self.summary)
        self.error = QLabel()
        self.error.setStyleSheet('color:#a32b26')
        layout.addWidget(self.error)
        buttons = QDialogButtonBox()
        buttons.addButton('Annuler', QDialogButtonBox.RejectRole)
        buttons.addButton('Enregistrer', QDialogButtonBox.AcceptRole)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)
        self.table.setCurrentCell(0, 0)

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

    def accept(self):
        rows = [[self.table.item(i, j).text() for j in range(3)] for i in range(self.table.rowCount())]
        try:
            with closing(sqlite3.connect(self.path)) as db:
                self.gid = save_group(db, self.gid, rows, self.summary.toPlainText())
        except (sqlite3.Error, ValueError) as exc:
            self.error.setText(str(exc))
            return
        super().accept()
