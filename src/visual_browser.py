"""Choose sections, edit vocabulary and preview an illustrated edition."""
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import sqlite3
import unicodedata

from PyQt5.QtCore import QSize, Qt, QThread, QTimer
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QFileDialog,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QPushButton, QSizePolicy, QSplitter, QTableWidget, QTableWidgetItem,
    QToolBar, QVBoxLayout, QWidget)
from PIL import Image

from booklet_dialog import show_export
from desktop_style import THEME, TOOLBAR, icon, tool
from interface_language import ui, current_language
from reference import PageView
from visual_book import load_topics
from visual_catalog import PDF, ROOT, key
from visual_pdf import export, page_terms, topic_pages, preview


def tr(fr,en):
    return en if current_language()=='en' else fr


def search_key(text):
    folded = text.casefold().replace('œ','oe').replace('’',"'")
    return ''.join(c for c in unicodedata.normalize('NFD',folded) if not unicodedata.combining(c))


class Writer(QThread):
    def run(self):
        try:
            self.pages = export(self.path,self.topics,**self.options)
        except Exception as exc:
            self.error = str(exc) or type(exc).__name__


class VisualBrowser(QMainWindow):
    def __init__(self,app):
        super().__init__(app,Qt.Window)
        self.app = app
        self.db = app.db
        self.settings = app.recent_settings
        self.topics = load_topics(self.db)
        self.topic = self.job = self.original = None
        self.pages = []
        self.pix = QPixmap()
        self.setWindowTitle(ui('Dictionnaire visuel'))
        self.setStyleSheet(THEME)
        self.resize(1390,840)
        self.timer = QTimer(self,singleShot=True,interval=80)
        self.timer.timeout.connect(self.paint_page)
        bar = self.bar = QToolBar()
        bar.setStyleSheet(TOOLBAR)
        bar.setMovable(False)
        self.addToolBar(bar)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(tr('Filtrer les mots…','Filter words…'))
        self.search.setMaximumWidth(300)
        bar.addWidget(self.search)
        for symbol,label,method,shortcut in [
            ('search',ui('Rechercher'),lambda:self.search.setFocus(),'Ctrl+F'),
            ('plus',tr('Ajouter un mot','Add a word'),self.add_term,'Ctrl+N'),
            ('minus',tr('Retirer de la sélection','Exclude selected word'),self.exclude,'Ctrl+-'),
            ('image',tr('Choisir une image','Choose an image'),self.attach,'Ctrl+I'),
            ('refresh',tr('Rétablir l’image','Restore original image'),self.restore_image,''),
            ('book',tr('Ouvrir le PDF original','Open original PDF'),self.open_pdf,'Ctrl+O'),
            ('fit',tr('Agrandir la page','Enlarge page'),self.enlarge,'Ctrl+L')]:
            action = bar.addAction(icon(symbol),label,method)
            if shortcut:
                action.setShortcut(shortcut)
                action.setToolTip(f'{label} · {shortcut}')
        self.sections = QListWidget()
        self.sections.setMinimumWidth(130)
        left = QWidget()
        pane = QVBoxLayout(left)
        pane.addWidget(QLabel(tr('THÈMES À EXPORTER','SECTIONS TO EXPORT')))
        pane.addWidget(self.sections)
        buttons = QHBoxLayout()
        pane.addLayout(buttons)
        for label,value in [(tr('Tous','All'),True),(tr('Aucun','None'),False)]:
            b = QPushButton(label)
            b.clicked.connect(lambda _,v=value:self.mark(v))
            buttons.addWidget(b)
        for topic in self.topics:
            item = QListWidgetItem(topic.title,self.sections)
            item.setToolTip(topic.english)
            item.setCheckState(Qt.Checked if topic.included else Qt.Unchecked)
            item.setSizeHint(QSize(0,30))
        middle = QWidget()
        layout = QVBoxLayout(middle)
        header = QHBoxLayout()
        layout.addLayout(header)
        self.title = QLabel()
        self.title.setWordWrap(True)
        self.title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.title.setStyleSheet('font-size:17px;font-weight:bold;color:#14675f')
        header.addWidget(self.title,1)
        self.diagrams = QCheckBox(tr('Planches légendées','Labeled scenes'))
        header.addWidget(self.diagrams)
        self.table = QTableWidget(0,6)
        self.table.setHorizontalHeaderLabels(['PDF', 'Image',tr('Français','French'),tr('Anglais','English'),
                                              tr('API','IPA'),ui('Exemple')])
        self.table.horizontalHeaderItem(1).setToolTip(tr(
            '◆ Légende dans une planche. Cochez un mot sans image pour en choisir une.',
            '◆ Scene label. Check a word without artwork to choose an image.'))
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setMinimumSectionSize(38)
        for col,width in enumerate([48,58,166,145,105,220]):
            self.table.setColumnWidth(col,width)
        self.table.setToolTip(tr('Double-cliquez pour modifier. Enregistrement automatique.',
                                 'Double-click to edit. Changes save automatically.'))
        layout.addWidget(self.table)
        line = QHBoxLayout()
        layout.addLayout(line)
        for label,state in [(tr('Cocher','Check'),True),(tr('Décocher','Uncheck'),False)]:
            b = QPushButton(label)
            b.setToolTip(ui('Cocher les résultats') if state else ui('Décocher les résultats'))
            b.clicked.connect(lambda _,v=state:self.mark_rows(v))
            line.addWidget(b)
        line.addStretch()
        self.count = QLabel()
        line.addWidget(self.count)
        right = QWidget()
        layout = QVBoxLayout(right)
        nav = QHBoxLayout()
        layout.addLayout(nav)
        self.page = QComboBox()
        self.page.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.page.setMinimumContentsLength(8)
        for delta,symbol,label in [(-1,'back',tr('Précédent','Previous')),(1,'next',tr('Suivant','Next'))]:
            button = tool(symbol,label)
            button.clicked.connect(lambda _,d=delta:self.page.setCurrentIndex(
                max(0,min(self.page.count()-1,self.page.currentIndex()+d))))
            nav.addWidget(button)
            if delta<0:
                nav.addWidget(self.page,1)
        self.preview = QLabel()
        self.preview.setToolTip(tr("Double-cliquez pour agrandir","Double-click to enlarge"))
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setWordWrap(True)
        self.preview.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.preview.setStyleSheet('background:#e0ebec;border-radius:8px')
        self.preview.mouseDoubleClickEvent = lambda _:self.enlarge()
        layout.addWidget(self.preview,1)
        self.caption = QLabel()
        self.caption.setWordWrap(True)
        self.caption.setTextFormat(Qt.PlainText)
        self.caption.setMinimumHeight(66)
        layout.addWidget(self.caption)
        split = QSplitter()
        for part in (left,middle,right):
            split.addWidget(part)
        split.splitterMoved.connect(self.scale_preview)
        split.setSizes([225,688,475])
        split.setStretchFactor(1,1)
        root = QWidget()
        box = QVBoxLayout(root)
        box.addWidget(split)
        self.setCentralWidget(root)
        bottom = QHBoxLayout()
        box.addLayout(bottom)
        self.paper = QComboBox()
        self.paper.addItems(['Letter','A4'])
        self.paper.setToolTip(tr('Les feuilles sont au format portrait.','All sheets print in portrait.'))
        self.up = QComboBox()
        for n in (1,2,4):
            self.up.addItem(ui('1 page par feuille') if n==1 else ui('{} pages par feuille').format(n), n)
        self.cut = QCheckBox(ui('Couper et empiler'))
        self.cut.setEnabled(False)
        self.up.currentIndexChanged.connect(lambda i:self.cut.setEnabled(i>0))
        self.quality = QComboBox()
        self.quality.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.quality.setMinimumContentsLength(12)
        self.quality.setAccessibleName(ui('Qualité des images'))
        for value,label in [('smallest','Compression maximale · 432 px'),('subcompact','Ultra-compact · 576 px'),
                            ('compact','Compact · 768 px'),('standard','Standard · 1 024 px'),
                            ('high','Haute qualité · 1 550 px')]:
            self.quality.addItem(ui(label),value)
        self.quality.setCurrentIndex(3)
        self.full_booklet = QCheckBox(tr('Couverture, sommaire et index','Cover, contents and index'))
        self.full_booklet.setChecked(True)
        self.full_booklet.setToolTip(tr('Décochez pour exporter uniquement les pages de vocabulaire.',
                                        'Uncheck to export only the vocabulary pages.'))
        if self.settings is not None:
            for name,control in [('paper',self.paper),('up',self.up),('quality',self.quality)]:
                control.setCurrentIndex(self.settings.value('visual/'+name,control.currentIndex(),type=int))
            self.cut.setChecked(self.settings.value('visual/cut',False,type=bool))
        self.write = QPushButton(tr('Exporter en PDF…','Export PDF…'))
        self.write.clicked.connect(self.generate)
        self.write.setShortcut('Ctrl+P')
        for w in [self.paper,self.up,self.cut,QLabel('Images'),self.quality]:
            bottom.addWidget(w)
        bottom.setStretchFactor(self.quality,1)
        options = QHBoxLayout()
        box.addLayout(options)
        options.addWidget(self.full_booklet)
        options.addStretch()
        options.addWidget(self.write)
        self.sections.itemChanged.connect(self.select_topic)
        self.sections.currentRowChanged.connect(self.show_topic)
        self.diagrams.toggled.connect(self.toggle_scenes)
        self.table.itemChanged.connect(self.edit_term)
        self.table.currentCellChanged.connect(self.follow_term)
        self.search.textChanged.connect(self.filter)
        self.page.currentIndexChanged.connect(lambda _:self.timer.start())
        self.up.currentIndexChanged.connect(lambda _:self.timer.start())
        if self.topics:
            last = self.settings.value('visual/topic',1,type=int) if self.settings is not None else 1
            self.sections.setCurrentRow(next((i for i,t in enumerate(self.topics) if t.id==last),0))
        else:
            bar.setEnabled(False)
            root.setEnabled(False)
            self.preview.setText(tr('Importez le catalogue avec src/visual_catalog.py.',
                                    'Import the catalog with src/visual_catalog.py.'))

    def locate(self,page,word):
        if self.job:
            return
        if page<=1:
            return
        self.search.clear()
        for i,topic in enumerate(self.topics):
            matches = [j for j,t in enumerate(topic.terms) if t.page==page]
            if matches:
                self.sections.setCurrentRow(i)
                row = next((j for j in matches if topic.terms[j].original==key(word)),matches[0])
                self.table.setCurrentCell(row,2)
                self.follow_term()
                break

    def mark(self,state):
        for i in range(self.sections.count()):
            self.sections.item(i).setCheckState(Qt.Checked if state else Qt.Unchecked)

    def select_topic(self,item):
        topic = self.topics[self.sections.row(item)]
        topic.included = item.checkState()==Qt.Checked
        self.save(topic)
        self.counts()

    def toggle_scenes(self,on):
        self.topic.diagrams = on
        self.save(self.topic)
        self.repage()
        self.follow_term()

    def save(self,topic):
        try:
            topic.save(self.db)
        except sqlite3.Error as exc:
            QMessageBox.warning(self,self.windowTitle(),str(exc))

    def show_topic(self,i):
        if i<0:
            return
        self.topic = t = self.topics[i]
        self.title.setText(t.title)
        self.title.setToolTip(t.title)
        self.diagrams.blockSignals(True)
        self.diagrams.setChecked(t.diagrams)
        self.diagrams.blockSignals(False)
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.table.setRowCount(len(t.terms))
        self.caption.clear()
        labels = {}
        for scene in t.scenes:
            for target,*_ in scene.points:
                labels.setdefault(target.uid,[]).append(scene.title)
        for row,term in enumerate(t.terms):
            for col,value in enumerate([term.included,term.illustrated,term.fr,term.en,term.ipa,term.example]):
                cell = QTableWidgetItem()
                if col<2:
                    cell.setFlags(Qt.ItemIsUserCheckable|Qt.ItemIsEnabled|Qt.ItemIsSelectable)
                    cell.setCheckState(Qt.Checked if value else Qt.Unchecked)
                    if col==1 and term.uid in labels:
                        cell.setText('◆')
                        cell.setToolTip(' · '.join(labels[term.uid]))
                else:
                    cell.setText(value)
                    cell.setToolTip(value)
                self.table.setItem(row,col,cell)
        self.table.blockSignals(False)
        self.filter()
        self.repage(0)
        if self.settings is not None:
            self.settings.setValue('visual/topic',t.id)

    def filter(self):
        q = search_key(self.search.text().strip())
        for row,t in enumerate(self.topic.terms):
            self.table.setRowHidden(row,bool(q and q not in search_key(' '.join((t.fr,t.en,t.ipa,t.example,t.heading)))))
        row = self.table.currentRow()
        if q and (row < 0 or self.table.isRowHidden(row)):
            visible = next((i for i in range(self.table.rowCount()) if not self.table.isRowHidden(i)), -1)
            self.table.setCurrentCell(visible, 2)
        self.counts()

    def counts(self):
        shown = sum(not self.table.isRowHidden(r) for r in range(self.table.rowCount()))
        self.count.setText(f'{shown} / {self.table.rowCount()}')
        selected = [t for t in self.topics if t.included]
        words = sum(w.included for t in selected for w in t.terms)
        self.statusBar().showMessage(tr('Sélection PDF','PDF selection')+
            f'   ·   {len(selected)} / {len(self.topics)}   ·   {words} '+tr('mots','words'))
        self.write.setEnabled(bool(words))

    def mark_rows(self,on):
        self.table.blockSignals(True)
        for row,t in enumerate(self.topic.terms):
            if not self.table.isRowHidden(row):
                t.included = on
                self.table.item(row,0).setCheckState(Qt.Checked if on else Qt.Unchecked)
        self.table.blockSignals(False)
        self.save(self.topic)
        self.repage()
        self.follow_term()

    def edit_term(self,item):
        t = self.topic.terms[item.row()]
        col = item.column()
        if col==0:
            t.included = item.checkState()==Qt.Checked
        elif col==1:
            if item.checkState()==Qt.Checked and not (t.custom or self.has_art(t)):
                self.table.setCurrentCell(item.row(),1)
                item.setCheckState(Qt.Unchecked)
                self.attach()
                return
            t.illustrated = item.checkState()==Qt.Checked
        else:
            value = item.text().strip()
            if col==2 and not value:
                item.setText(t.fr)
                return
            setattr(t,('fr','en','ipa','example')[col-2],value)
            self.table.blockSignals(True)
            item.setToolTip(value)
            self.table.blockSignals(False)
            self.filter()
        self.save(self.topic)
        self.repage()
        self.follow_term()

    def current(self):
        row = self.table.currentRow()
        return self.topic.terms[row] if row>=0 and not self.table.isRowHidden(row) else None

    def exclude(self):
        if self.current():
            self.table.item(self.table.currentRow(),0).setCheckState(Qt.Unchecked)

    def add_term(self):
        if not self.topic:
            return
        word,ok = QInputDialog.getText(self,tr('Ajouter un mot','Add a word'),tr('Français','French'))
        if ok and word.strip():
            self.search.clear()
            self.topic.add(word.strip())
            self.save(self.topic)
            self.show_topic(self.sections.currentRow())
            self.table.setCurrentCell(self.table.rowCount()-1,3)
            self.table.editItem(self.table.currentItem())

    def attach(self):
        t = self.current()
        if not t:
            return
        name,_ = QFileDialog.getOpenFileName(self,'Image','','Images (*.png *.jpg *.jpeg *.webp)')
        if not name:
            return
        try:
            path = Path(name)
            with Image.open(path) as im:
                im.verify()
            data = path.read_bytes()
            target = ROOT/'exports/visuals/custom'/(sha256(data).hexdigest()+path.suffix.lower())
            target.parent.mkdir(exist_ok=True,parents=True)
            if not target.exists():
                target.write_bytes(data)
            t.custom = str(target.relative_to(ROOT))
            t.illustrated = True
            self.refresh_image()
        except (ValueError,OSError) as exc:
            QMessageBox.warning(self,'Image',str(exc))

    def has_art(self,t):
        return bool((not t.pos and t.file and not t.file.endswith('.pdf')) or
                    any(p[0] is t for scene in self.topic.scenes for p in scene.points))

    def restore_image(self):
        if self.current():
            t = self.current()
            t.custom = ''
            t.illustrated = self.has_art(t)
            self.refresh_image()

    def refresh_image(self):
        self.save(self.topic)
        row = self.table.currentRow()
        self.show_topic(self.sections.currentRow())
        self.table.setCurrentCell(row,2)

    def repage(self,index=None):
        previous = self.page.currentIndex() if index is None else index
        self.pages = topic_pages(self.topic,[t for t in self.topic.terms if t.included])
        self.page.blockSignals(True)
        self.page.clear()
        for i,(_,title,_) in enumerate(self.pages,1):
            self.page.addItem(f'{i}   ·   {title}')
        self.page.setCurrentIndex(max(0,min(previous,len(self.pages)-1)))
        self.page.blockSignals(False)
        self.counts()
        self.timer.start()

    def follow_term(self,*_):
        term = self.current()
        if not term:
            self.caption.clear()
            return
        self.caption.setText('  ·  '.join(s for s in (term.fr,term.en,term.example) if s))
        for i,(kind,title,data) in enumerate(self.pages):
            if any(term is t for t in page_terms(kind,data)):
                self.page.setCurrentIndex(i)
                break

    def paint_page(self):
        self.pix = QPixmap()
        if self.pages:
            try:
                self.pix.loadFromData(preview(self.topic,self.pages[self.page.currentIndex()],self.up.currentData()))
            except (OSError,ValueError,RuntimeError) as exc:
                self.preview.setText(str(exc))
                return
            self.scale_preview()
        else:
            self.preview.setText(tr('Aucun mot sélectionné','No words selected'))

    def scale_preview(self):
        if not self.pix.isNull():
            self.preview.setPixmap(self.pix.scaled(self.preview.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'pix'):
            self.scale_preview()

    def enlarge(self):
        if self.pix.isNull():
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(self.page.currentText())
        layout = QVBoxLayout(dialog)
        label = QLabel()
        size = self.screen().availableGeometry().size()*.86
        label.setPixmap(self.pix.scaled(size,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        layout.addWidget(label)
        dialog.exec_()

    def open_pdf(self):
        if not self.original:
            self.original = PageView(compact=True)
            self.original.setParent(self,Qt.Window)
            self.original.resize(1120,850)
        t = self.current()
        try:
            self.original.open(PDF,t.page if t and t.page else 1,t.fr if t else '')
            self.app.present(self.original)
        except (OSError,RuntimeError,ValueError) as exc:
            QMessageBox.warning(self,'PDF',str(exc))

    def generate(self):
        if self.job:
            return
        default = ROOT/'exports'/('Visuel - Sélection '+datetime.now().strftime('%Y%m%d-%H%M%S')+'.pdf')
        name,_ = QFileDialog.getSaveFileName(self,tr('Exporter en PDF…','Export PDF…'),str(default),'PDF (*.pdf)')
        if not name:
            return
        path = Path(name).with_suffix('.pdf')
        if path.resolve()==PDF.resolve():
            QMessageBox.warning(self,'PDF',tr('Conservez le PDF original.','Choose a different name to preserve the original PDF.'))
            return
        if self.settings is not None:
            for key,control in [('paper',self.paper),('up',self.up),('quality',self.quality)]:
                self.settings.setValue('visual/'+key,control.currentIndex())
            self.settings.setValue('visual/cut',self.cut.isChecked())
        job = self.job = Writer(self)
        job.error = None
        job.path = path
        job.topics = deepcopy(self.topics)
        job.options = dict(up=self.up.currentData(),cut=self.cut.isChecked(),paper=self.paper.currentText(),
                           quality=self.quality.currentData(),full_booklet=self.full_booklet.isChecked())
        job.finished.connect(self.complete)
        self.bar.setEnabled(False)
        self.centralWidget().setEnabled(False)
        self.timer.stop()
        self.statusBar().showMessage(tr('Création du PDF…','Building PDF…'))
        job.start()

    def complete(self):
        job,self.job = self.job,None
        self.bar.setEnabled(True)
        self.centralWidget().setEnabled(True)
        self.counts()
        job.deleteLater()
        if job.error:
            QMessageBox.warning(self,'PDF',job.error)
        else:
            show_export(self,job.path,job.pages)

    def closeEvent(self,event):
        if self.job:
            event.ignore()
        else:
            super().closeEvent(event)
