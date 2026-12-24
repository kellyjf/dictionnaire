"""Choose and verify a portable library backup without blocking Qt."""
from PyQt5.QtCore import QThread, Qt, pyqtSignal
from PyQt5.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                             QProgressBar, QPushButton, QVBoxLayout)
from pathlib import Path

from backup import Drive, backup, choices, remember
from library_db import DB


class BackupWorker(QThread):
    progress = pyqtSignal(str)

    def __init__(self, drive):
        super().__init__()
        self.drive = drive
        self.result = self.error = None

    def run(self):
        try:
            self.result = backup(self.drive, self.progress.emit)
        except Exception as exc:
            self.error = str(exc)


class BackupDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.job = None
        self.setWindowTitle('Sauvegarder la bibliothèque')
        self.setMinimumWidth(580)
        layout = QVBoxLayout(self)
        size = DB.stat().st_size / 1024**3
        layout.addWidget(QLabel(f'Bibliothèque SQLite · 1 fichier · environ {size:.2f} Gio'))
        layout.addWidget(QLabel('Copie privée non chiffrée. Chaque sauvegarde crée un nouveau fichier.'))
        self.destinations = QComboBox()
        self.destinations.setPlaceholderText('Choisissez une destination')
        layout.addWidget(self.destinations)
        line = QHBoxLayout()
        layout.addLayout(line)
        self.refresh = QPushButton('Actualiser')
        self.browse = QPushButton('Autre dossier…')
        line.addWidget(self.refresh)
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
        self.close_button = QPushButton('Fermer')
        self.save = QPushButton('Sauvegarder')
        actions.addStretch()
        actions.addWidget(self.close_button)
        actions.addWidget(self.save)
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
        self.status.setText('Ne débranchez pas le support pendant la sauvegarde.'
                            if self.destinations.count() else 'Branchez une clé USB puis cliquez sur Actualiser.')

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
        self.busy(True)
        self.job = BackupWorker(drive)
        self.job.progress.connect(self.status.setText)
        self.job.finished.connect(self.complete)
        self.job.start()

    def busy(self, running):
        self.bar.setVisible(running)
        for control in (self.destinations, self.save, self.refresh, self.close_button, self.browse):
            control.setEnabled(not running)

    def complete(self):
        self.busy(False)
        if self.job.result:
            remember(self.job.drive)
            self.status.setText(f'Sauvegarde vérifiée dans {self.job.result}\n'
                                'Éjectez le support avant de le débrancher.')
        else:
            self.status.setText(f'Échec de la sauvegarde · {self.job.error}')
        self.job.deleteLater()
        self.job = None

    def reject(self):
        if not self.job:
            super().reject()
