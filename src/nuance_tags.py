"""Edit all tags on one nuance group without leaving its index row."""
from interface_language import ui
import sqlite3

from PyQt5.QtCore import QEvent, Qt
from PyQt5.QtWidgets import (QDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QMessageBox, QPushButton, QStyledItemDelegate, QVBoxLayout)

import study_collections as study


class CheckRowDelegate(QStyledItemDelegate):
    """Use the full row as the checkbox target, keeping Qt keyboard handling."""

    def editorEvent(self, event, model, option, index):
        if event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            flags = index.flags()
            if flags & Qt.ItemIsEnabled and flags & Qt.ItemIsUserCheckable:
                state = index.data(Qt.CheckStateRole)
                if state is not None:
                    return model.setData(index, Qt.Unchecked if state else Qt.Checked, Qt.CheckStateRole)
        return super().editorEvent(event, model, option, index)


class TagPicker(QDialog):
    def __init__(self, browser, group):
        super().__init__(browser)
        self.browser = browser
        self.gid = group.id
        self.setWindowTitle(ui('Étiquettes · ') + group.title)
        self.resize(380, 350)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(ui('Cochez les étiquettes à associer au groupe.')))
        row = QHBoxLayout()
        self.name = QLineEdit(placeholderText=ui('Chercher ou créer une étiquette…'))
        self.name.setClearButtonEnabled(True)
        row.addWidget(self.name)
        self.add = QPushButton(ui('Ajouter'))
        row.addWidget(self.add)
        layout.addLayout(row)
        self.tags = QListWidget()
        self.tags.setItemDelegate(CheckRowDelegate(self.tags))
        self.tags.setAlternatingRowColors(True)
        self.tags.setStyleSheet('QListWidget::item {padding:5px}')
        layout.addWidget(self.tags)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.rename = QPushButton(ui('Renommer…'))
        self.remove = QPushButton(ui('Supprimer…'))
        done = QPushButton(ui('Fermer'))
        for btn in (self.add, self.rename, self.remove, done):
            btn.setAutoDefault(False)
        actions.addWidget(self.rename)
        actions.addWidget(self.remove)
        actions.addStretch()
        actions.addWidget(done)
        self.name.textChanged.connect(self.filter)
        self.name.returnPressed.connect(self.create)
        self.add.clicked.connect(self.create)
        self.tags.itemChanged.connect(self.assign)
        self.tags.currentItemChanged.connect(self.enable_actions)
        self.rename.clicked.connect(self.rename_tag)
        self.remove.clicked.connect(self.delete_tag)
        done.clicked.connect(self.accept)
        self.populate()

    def populate(self):
        org = self.browser.organization
        self.tags.blockSignals(True)
        self.tags.clear()
        for cid, name in org.names.items():
            item = QListWidgetItem(name, self.tags)
            item.setData(Qt.UserRole, cid)
            item.setCheckState(Qt.Checked if self.gid in org.members[cid] else Qt.Unchecked)
        self.tags.blockSignals(False)
        self.filter()

    def enable_actions(self):
        item = self.tags.currentItem()
        for btn in (self.rename, self.remove):
            btn.setEnabled(item is not None and not item.isHidden())

    def filter(self):
        query = self.name.text().strip().casefold()
        for i in range(self.tags.count()):
            item = self.tags.item(i)
            item.setHidden(query not in item.text().casefold())
        self.add.setEnabled(bool(query))
        self.enable_actions()

    def save(self, operation, *args):
        try:
            operation(self.browser.catalogue.path, *args)
            self.browser.organization = study.Organization.load(self.browser.catalogue.path)
            return True
        except sqlite3.Error as exc:
            QMessageBox.warning(self, ui('Étiquettes'), str(exc))
            return False

    def assign(self, item):
        if not self.save(study.assign, item.data(Qt.UserRole), self.gid, item.checkState() == Qt.Checked):
            self.tags.blockSignals(True)
            item.setCheckState(Qt.Unchecked if item.checkState() else Qt.Checked)
            self.tags.blockSignals(False)

    def create(self):
        name = self.name.text().strip()
        if not name:
            return
        for cid, existing in self.browser.organization.names.items():
            if existing.casefold() == name.casefold():
                saved = self.save(study.assign, cid, self.gid, True)
                break
        else:
            saved = self.save(study.create, name, self.gid)
        if saved:
            self.name.clear()
            self.populate()
            self.name.setFocus()

    def rename_tag(self):
        item = self.tags.currentItem()
        name, ok = QInputDialog.getText(self, ui('Renommer partout'), ui('Nom de l’étiquette'), text=item.text())
        if ok and name.strip() and self.save(study.rename, item.data(Qt.UserRole), name):
            self.name.clear()
            self.populate()

    def delete_tag(self):
        item = self.tags.currentItem()
        if QMessageBox.question(self, ui('Étiquettes'),
                ui('Supprimer « {} » de tous les groupes ? Les groupes seront conservés.').format(item.text()),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            if self.save(study.remove, item.data(Qt.UserRole)):
                self.populate()
