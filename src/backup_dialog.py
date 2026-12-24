"""Choose and verify a portable library backup without blocking Qt."""
from interface_language import ui
from desktop_style import THEME, decorate
from PyQt5.QtCore import QThread, Qt, pyqtSignal
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                             QProgressBar, QPushButton, QVBoxLayout)
from pathlib import Path

from backup import Drive, backup, choices, remember


class BackupWorker(QThread):
    progress = pyqtSignal(str)

    def __init__(self, drive, split=False):
        super().__init__()
        self.drive = drive
        self.split = split
        self.result = self.error = None

    def run(self):
        try:
            self.result = backup(self.drive, self.progress.emit, split=self.split)
        except Exception as exc:
            self.error = str(exc)


class BackupDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setStyleSheet(THEME)
        self.job = None
        self.setWindowTitle(ui('Sauvegarder la bibliothèque'))
        self.setMinimumWidth(580)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(ui('ZIP · Bibliothèque, PDF, médias, préférences et progrès Voyelles')))
        layout.addWidget(QLabel(ui('Copie privée non chiffrée. Découpage automatique si nécessaire sur FAT32.')))
        self.split = QCheckBox(ui('Séparer les bases et les fichiers en plusieurs ZIP'))
        layout.addWidget(self.split)
        self.estimate = QLabel()
        layout.addWidget(self.estimate)
        self.destinations = QComboBox()
        self.destinations.setPlaceholderText(ui('Choisissez une destination'))
        line = QHBoxLayout()
        layout.addLayout(line)
        self.refresh = QPushButton(ui('Actualiser'))
        self.browse = QPushButton(ui('Autre dossier…'))
        line.addWidget(self.destinations, 1)
        line.addWidget(decorate(self.refresh, "refresh", compact=True))
        line.addWidget(self.browse)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.hide()
        layout.addWidget(self.bar)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.close_button = QPushButton(ui('Fermer'))
        self.save = QPushButton(ui('Sauvegarder'))
        actions.addStretch()
        actions.addWidget(self.close_button)
        actions.addWidget(decorate(self.save, "backup", primary=True))
        self.refresh.clicked.connect(self.reload)
        self.browse.clicked.connect(self.choose)
        self.close_button.clicked.connect(self.reject)
        self.save.clicked.connect(self.start)
        self.destinations.currentIndexChanged.connect(self.selection)
        self.reload()

    def reload(self):
        self.destinations.clear()
        items, last = choices()
        for item in items:
            try:
                self.destinations.addItem(item.label(), item)
            except OSError:
                continue
        preferred = -1
        if last >= 0:
            preferred = next((i for i in range(self.destinations.count())
                              if self.destinations.itemData(i) == items[last]), -1)
        self.destinations.setCurrentIndex(preferred)
        self.selection()

    def selection(self):
        self.save.setEnabled(self.destinations.currentIndex() >= 0)
        self.status.setText(ui('Ne débranchez pas le support pendant la sauvegarde.')
                            if self.destinations.count() else ui('Branchez une clé USB puis cliquez sur Actualiser.'))

    def choose(self):
        folder = QFileDialog.getExistingDirectory(self, 'Destination de la sauvegarde')
        if folder:
            item = Drive(Path(folder), '')
            try:
                self.destinations.addItem(item.label(), item)
                self.destinations.setCurrentIndex(self.destinations.count()-1)
            except OSError as exc:
                self.status.setText(str(exc))

    def start(self):
        drive = self.destinations.currentData()
        if not drive or self.job:
            return
        self.estimate.clear()
        self.busy(True)
        self.job = BackupWorker(drive, self.split.isChecked())
        self.job.progress.connect(self.show_progress)
        self.job.finished.connect(self.complete)
        self.job.start()

    def show_progress(self, message):
        if ' ZIP · ≈ ' in message:
            self.estimate.setText(message)
        else:
            self.status.setText(ui(message))

    def busy(self, running):
        self.bar.setVisible(running)
        for control in (self.split, self.destinations, self.save, self.refresh, self.close_button, self.browse):
            control.setEnabled(not running)

    def complete(self):
        self.busy(False)
        if self.job.result:
            remember(self.job.drive)
            self.status.setText(ui('Sauvegarde vérifiée dans {}\nÉjectez le support avant de le débrancher.').format(self.job.result))
        else:
            self.status.setText(ui('Échec de la sauvegarde · {}').format(self.job.error))
        self.job.deleteLater()
        self.job = None

    def reject(self):
        if not self.job:
            super().reject()
