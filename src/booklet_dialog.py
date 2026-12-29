"""Print selection and PDF export for Nuances."""
from interface_language import english_checkbox, ui
from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

from PyQt5.QtCore import QProcess, QThread, QTimer, Qt, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout,
                             QLabel, QLineEdit, QListWidget, QListWidgetItem,
                             QMessageBox, QPushButton, QVBoxLayout)
from library_db import ROOT
from booklet_material import collect
from nuance_tags import CheckRowDelegate


def selection(path):
    if not path.is_file():
        return set()
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='livret_nuances'").fetchone():
            return set()
        return {gid for gid, in db.execute('SELECT groupe_id FROM livret_nuances')}


def save_selection(path, added, removed):
    with closing(sqlite3.connect(path, timeout=3)) as db, db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('''CREATE TABLE IF NOT EXISTS livret_nuances(
                      groupe_id INTEGER PRIMARY KEY REFERENCES groupes ON DELETE CASCADE)''')
        db.executemany('DELETE FROM livret_nuances WHERE groupe_id=?', [(i,) for i in removed])
        db.executemany('INSERT OR IGNORE INTO livret_nuances VALUES(?)', [(i,) for i in added])


def show_export(parent, path, pages):
    box = QMessageBox(QMessageBox.Information, ui('Livret'), ui('{} pages de lecture\n{}').format(pages, path),
                      QMessageBox.Close, parent)
    if path.is_file():
        box.setInformativeText(ui('Taille du PDF · {:.2f} Mo').format(path.stat().st_size / 1_000_000))
    open_pdf = box.addButton(ui('Ouvrir le PDF'), QMessageBox.ActionRole)
    mac = sys.platform == 'darwin'
    reveal = box.addButton(ui('Afficher dans le Finder') if mac else ui('Ouvrir le dossier'),
                           QMessageBox.ActionRole)
    box.exec_()
    if box.clickedButton() is open_pdf:
        ok = QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
    elif box.clickedButton() is reveal:
        if mac:
            ok = QProcess.startDetached('/usr/bin/open', ['-R', str(path)])
        else:
            ok = QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
    else:
        return
    if not ok:
        QMessageBox.warning(parent, ui('Livret'), ui('Ouverture impossible. PDF enregistré sous {}').format(path))


class Export(QThread):
    def __init__(self, path, groups, paper, up, english, thematic, collections, cut_stack, quality,
                 *, full_booklet=True, material=None):
        super().__init__()
        self.path = path
        self.args = groups, paper, up
        self.english = english
        self.thematic = thematic
        self.collections = collections
        self.cut_stack = cut_stack
        self.quality = quality
        self.full_booklet = full_booklet
        self.material = material
        self.error = None

    def run(self):
        try:
            from booklet import export_booklet
            with TemporaryDirectory(dir=self.path.parent) as folder:
                temp = Path(folder)/'livret.pdf'
                self.pages = export_booklet(temp, *self.args, english=self.english, thematic=self.thematic,
                                            collections=self.collections, cut_stack=self.cut_stack,
                                            quality=self.quality, full_booklet=self.full_booklet,
                                            material=self.material)
                temp.replace(self.path)
        except ImportError:
            self.error = ui('Installez les dépendances de requirements.txt, puis relancez l’application.')
        except Exception as exc:
            self.error = str(exc) or type(exc).__name__


class BookletDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.browser = parent
        self.job = None
        self.setWindowTitle(ui('Livret de nuances'))
        self.resize(680, 540)
        layout = QVBoxLayout(self)
        self.search = QLineEdit(placeholderText=ui('Rechercher un groupe ou un terme…'))
        self.search.setClearButtonEnabled(True)
        self.search.setText(parent.search.text())
        self.all_words = QCheckBox(ui('Tous les mots'))
        self.all_words.setChecked(parent.all_words.isChecked())
        filters = QHBoxLayout()
        filters.addWidget(self.search, 1)
        self.presence = QCheckBox(ui("Avec illustration uniquement"))
        self.presence.setToolTip(ui("Limiter la liste et le PDF sans modifier les cases cochées"))
        filters.addWidget(self.all_words)
        filters.addWidget(self.presence)
        layout.addLayout(filters)
        choices = QHBoxLayout()
        self.scope = QComboBox()
        self.scope.addItems([ui('Sélection Livret'), ui('Tous les résultats')])
        self.current_id = parent.group.id if parent.group else None
        if self.current_id is not None:
            self.scope.addItem(ui('Groupe actuel'), self.current_id)
        self.scope.setToolTip(ui('Choisir les groupes à imprimer. Le groupe actuel conserve la sélection Livret.'))
        self.collection = QComboBox()
        self.chapter = QComboBox()
        self.level = QComboBox()
        for target, source in ((self.collection, parent.tag_filter), (self.chapter, parent.chapter_filter),
                               (self.level, parent.level_filter)):
            for i in range(source.count()):
                target.addItem(source.itemText(i), source.itemData(i))
            target.setCurrentIndex(source.currentIndex())
        for box in (self.scope, self.collection, self.chapter, self.level):
            choices.addWidget(box, 6 if box is self.collection else 5)
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            if box is not self.scope:
                box.currentIndexChanged.connect(lambda: self.filter(self.search.text()))
        self.filters = (self.search, self.all_words, self.presence, self.collection, self.chapter, self.level)
        layout.addLayout(choices)
        self.illustrated = {g.id for g in parent.catalogue.groups.values() if g.picture.is_file()}
        self.list = QListWidget()
        self.list.setItemDelegate(CheckRowDelegate(self.list))
        layout.addWidget(self.list)
        for g in sorted(parent.catalogue.groups.values(), key=lambda g: parent.app.fold(g.title)):
            tags = ', '.join(parent.organization.labels(g.id))
            label = '   ·   '.join(g.terms()) + ('    —   ' + tags if tags else '')
            item = QListWidgetItem(label, self.list)
            item.setToolTip(label)
            item.setData(Qt.UserRole, g.id)
            item.setCheckState(Qt.Checked if g.id in parent.marked else Qt.Unchecked)
        self.search.textChanged.connect(self.filter)
        self.all_words.toggled.connect(lambda: self.filter(self.search.text()))
        self.presence.toggled.connect(lambda: self.filter(self.search.text()))
        self.list.itemChanged.connect(self.update_count)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.mark_buttons = []
        for label, state in [(ui('Cocher les résultats'), Qt.Checked), (ui('Décocher les résultats'), Qt.Unchecked)]:
            button = QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _, s=state: self.mark(s))
            self.mark_buttons.append(button)
            bar.addWidget(button)
        self.count = QLabel()
        bar.addWidget(self.count)
        line = QHBoxLayout()
        layout.addLayout(line)
        self.paper = QComboBox()
        self.paper.addItems(['Letter', 'A4'])
        self.mode = QComboBox()
        for up in (1, 2, 4):
            self.mode.addItem(ui('1 page par feuille') if up == 1 else ui('{} pages par feuille').format(up), up)
        self.cut_stack = QCheckBox(ui('Couper et empiler'))
        self.english = QCheckBox(ui('Inclure l’anglais'))
        english_checkbox(self.english, parent.settings, 'booklet')
        self.order = QComboBox()
        self.order.addItem(ui('Par chapitre'), True)
        self.order.addItem(ui('Ordre alphabétique'), False)
        for control in (self.paper, self.mode, self.cut_stack, self.order):
            line.addWidget(control)
        content = QHBoxLayout()
        self.full_booklet = QCheckBox(ui('Couverture, sommaire et index'))
        self.full_booklet.setChecked(True)
        self.full_booklet.setToolTip(ui('Décochez pour imprimer uniquement les pages des groupes.'))
        self.expressions = QCheckBox(ui('Expressions'))
        self.expressions.setToolTip(ui('Tableau des expressions de chaque membre avec sens et exemples.'))
        self.collocations = QCheckBox(ui('Collocations'))
        self.collocations.setToolTip(ui('Liste des collocations du mot et de ses sens, sans doublons.'))
        for box in (self.full_booklet, self.expressions, self.collocations, self.english):
            content.addWidget(box)
        layout.addLayout(content)
        if parent.settings is not None:
            self.expressions.setChecked(parent.settings.value('nuances/pdfExpressions', False, type=bool))
            self.collocations.setChecked(parent.settings.value('nuances/pdfCollocations', False, type=bool))
        images = QHBoxLayout()
        images.addWidget(QLabel(ui('Qualité des images')))
        self.quality = QComboBox()
        for key, label in [('smallest', 'Compression maximale · 432 px'),
                           ('subcompact', 'Ultra-compact · 576 px'), ('compact', 'Compact · 768 px'),
                           ('standard', 'Standard · 1 024 px'), ('high', 'Haute qualité · 1 550 px')]:
            self.quality.addItem(ui(label), key)
        saved = parent.settings.value('nuances/pdfQuality', 'standard') if parent.settings is not None else 'standard'
        index = self.quality.findData(saved)
        self.quality.setCurrentIndex(index if index >= 0 else self.quality.findData('standard'))
        images.addWidget(self.quality, 1)
        layout.addLayout(images)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.measure = QTimer(self)
        self.measure.setSingleShot(True)
        self.measure.timeout.connect(self.handout_size)
        self.mode.currentIndexChanged.connect(self.instructions)
        self.paper.currentIndexChanged.connect(self.instructions)
        for box in (self.cut_stack, self.full_booklet, self.english, self.expressions, self.collocations):
            box.toggled.connect(self.instructions)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        close = QPushButton(ui('Annuler'))
        close.clicked.connect(self.reject)
        self.save = QPushButton(ui('Enregistrer la sélection'))
        self.save.clicked.connect(self.save_marks)
        self.export = QPushButton(ui('Exporter en PDF…'))
        self.export.clicked.connect(self.generate)
        for btn in (close, self.save, self.export):
            btn.setAutoDefault(False)
            actions.addWidget(btn)
        self.scope.currentIndexChanged.connect(self.change_scope)
        self.filter(self.search.text())
        if (self.search.text().strip() or self.collection.currentIndex() or self.chapter.currentIndex()
                or self.level.currentIndex() or not parent.marked):
            self.scope.setCurrentIndex(1)

    def change_scope(self, index):
        # Preserve the user's pending checkmarks while displaying the filtered list.
        self.list.blockSignals(True)
        for item in self.items():
            if index:
                item.setData(Qt.CheckStateRole, None)
            else:
                item.setCheckState(Qt.Checked if item.data(Qt.UserRole) in self.ids else Qt.Unchecked)
        self.list.blockSignals(False)
        for control in self.filters:
            control.setEnabled(not self.current_only())
        for control in [*self.mark_buttons, self.save]:
            control.setVisible(not index)
        self.filter(self.search.text())

    def current_only(self):
        return self.scope.currentData() is not None

    def instructions(self):
        self.measure.stop()
        mode = self.mode.currentData()
        self.cut_stack.setEnabled(mode > 1)
        if mode == 1:
            self.cut_stack.setChecked(False)
        if not self.full_booklet.isChecked() and not self.cut_stack.isChecked():
            self.hint.setText(ui('Fiche · uniquement les groupes choisis. Un groupe long peut occuper plusieurs pages.'))
            if mode == 1 and len(self.print_ids) == 1:
                self.measure.start(120)
            return
        if mode == 1:
            self.hint.setText(ui('Couverture, sommaire cliquable et signets. Un groupe peut occuper plusieurs pages.'))
            return
        if not self.cut_stack.isChecked():
            self.hint.setText(ui('Lecture · couverture pleine page. Le sommaire, chaque chapitre et l’index commencent sur une nouvelle feuille.'))
            return
        order = (ui('gauche, droite') if mode == 2 else ui('haut gauche, haut droite, bas gauche, bas droite'))
        self.hint.setText(ui('Imprimez en recto simple, taille réelle, une feuille PDF par feuille. Placez la feuille 1 dessus, face visible. Coupez sur les traits. Ordre des piles de haut en bas : ') + order + ui('. Retirez les blancs à la fin.'))

    def print_content(self):
        groups = [self.browser.catalogue.groups[i] for i in self.print_ids]
        # The export worker cannot share the GUI SQLite connection.
        app = self.browser.app
        return groups, collect(app.db, groups, expressions=self.expressions.isChecked(),
                               collocations=self.collocations.isChecked(), aliases=app.aliases)

    def handout_size(self):
        """Use the export layout to flag a continuation page before saving."""
        try:
            from booklet import MARGIN, PAPERS, plan_booklet
            groups, material = self.print_content()
            width, height = PAPERS[self.paper.currentText()]
            pages, _ = plan_booklet(groups, width-2*MARGIN, height, pictures=True, compact=False,
                                    english=self.english.isChecked(), thematic=self.order.currentData(),
                                    full_booklet=False, material=material)
        except (ImportError, OSError, ValueError, sqlite3.Error):
            self.hint.setText(ui('Nombre de pages indisponible.'))
            return
        self.hint.setText(ui('Fiche · 1 page') if len(pages) == 1 else
                          ui('Fiche · {} pages. Décochez des options pour réduire la longueur.').format(len(pages)))

    def items(self):
        return (self.list.item(i) for i in range(self.list.count()))

    def matches_filters(self, gid, query=""):
        if self.current_only():
            return gid == self.current_id
        org = self.browser.organization
        cid = self.collection.currentData()
        group = self.browser.catalogue.groups[gid]
        return ((not self.presence.isChecked() or gid in self.illustrated)
                and self.chapter.currentData() in (None, group.chapter)
                and org.matches(gid, cid)
                and any(self.browser.matching_words(group, group.terms(), query,
                                                    self.all_words.isChecked(), self.level.currentData())))

    def filter(self, text):
        fold = self.browser.app.fold
        query = fold(text.strip())
        for item in self.items():
            gid = item.data(Qt.UserRole)
            item.setHidden(not self.matches_filters(gid, query))
        self.update_count()

    def mark(self, state):
        self.list.blockSignals(True)
        for item in self.items():
            if not item.isHidden():
                item.setCheckState(state)
        self.list.blockSignals(False)
        self.update_count()

    def update_count(self):
        if self.scope.currentIndex():
            self.print_ids = {item.data(Qt.UserRole) for item in self.items() if not item.isHidden()}
            prefix = ''
        else:
            self.ids = {item.data(Qt.UserRole) for item in self.items() if item.checkState() == Qt.Checked}
            self.print_ids = {gid for gid in self.ids if self.matches_filters(gid)}
            prefix = ui('{} cochés · ').format(len(self.ids))
        self.count.setText(ui('{}{} dans le PDF').format(prefix, len(self.print_ids)))
        self.export.setEnabled(bool(self.print_ids))
        self.instructions()

    def save_marks(self):
        if self.browser.set_marks(self.ids):
            self.accept()

    def cover_collections(self):
        org = self.browser.organization
        cid = self.collection.currentData()
        if cid in org.names:
            return {gid: [org.names[cid]] for gid in self.print_ids}
        return {gid: org.labels(gid) for gid in self.print_ids}

    def generate(self):
        name = ROOT/'exports'/datetime.now().strftime('Nuances-%Y%m%d-%H%M%S.pdf')
        name.parent.mkdir(exist_ok=True)
        result, _ = QFileDialog.getSaveFileName(self, ui('Exporter le livret'), str(name), 'PDF (*.pdf)')
        if not result:
            return
        path = Path(result)
        if path.suffix.lower() != '.pdf':
            QMessageBox.warning(self, ui('Livret'), ui('Choisissez un nom de fichier terminé par .pdf.'))
            return
        if not self.scope.currentIndex() and not self.browser.set_marks(self.ids):
            return
        try:
            groups, material = self.print_content()
        except sqlite3.Error as exc:
            QMessageBox.warning(self, ui('Livret'), str(exc))
            return
        self.job = Export(path, groups, self.paper.currentText(), self.mode.currentData(),
                          self.english.isChecked(), self.order.currentData(), self.cover_collections(),
                          self.cut_stack.isChecked(), self.quality.currentData(),
                          full_booklet=self.full_booklet.isChecked(), material=material)
        self.measure.stop()
        self.setEnabled(False)
        self.export.setText(ui('Création du PDF…'))
        self.job.finished.connect(self.complete)
        self.job.start()

    def complete(self):
        job, self.job = self.job, None
        self.setEnabled(True)
        self.export.setText(ui('Exporter en PDF…'))
        if job.error:
            QMessageBox.warning(self, ui('Livret'), job.error)
        else:
            if self.browser.settings is not None:
                self.browser.settings.setValue('nuances/pdfQuality', job.quality)
                self.browser.settings.setValue('nuances/pdfExpressions', self.expressions.isChecked())
                self.browser.settings.setValue('nuances/pdfCollocations', self.collocations.isChecked())
            show_export(self, job.path, job.pages)
            self.accept()
        job.deleteLater()

    def reject(self):
        if not self.job:
            super().reject()
