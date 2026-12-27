"""Bilingual teacher preview, catalog browser and frozen PDF proof."""
from datetime import datetime
from html import escape
from pathlib import Path
import sqlite3

from PyQt5.QtCore import Qt, QSignalBlocker
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QSizePolicy,
    QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
    QSplitter, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)

from booklet_dialog import show_export
from desktop_style import caption, decorate
from interface_language import current_language, english_checkbox
from library_db import ROOT
from mission_catalog import Catalog, content, resolve, review, source_details
from mission_lessons import Conflict
import mission_handouts as pdf


def tr(fr,en):
    return en if current_language()=='en' else fr


def kind_name(key):
    names = {'facilitator':('Animation','Facilitator'),
             'mission':('Mission','Mission'), 'situation':('Situation','Situation'),
             'use':('Connecteur','Connector'), 'example':('Exemple','Example'),
             'function':('Fonction','Function'), 'semantic_goal':('Intention','Intention'),
             'conversation_context':('Contexte','Context'), 'pattern':('Modèle','Pattern'),
             'starter':('Amorce','Starter'), 'activity':('Activité','Activity'),
             'goal':('Objectif','Objective'), 'theme':('Thème','Theme'),
             'vocabulary':('Vocabulaire','Vocabulary'), 'partner':('Partenaire','Partner'),
             'key':('Corrigé','Answer key'), 'follow_up':('Reprise','Follow-up'),
             'prompt':('Orateur','Speaker'), 'reference':('Référence','Reference'),
             'speaker':('Orateur','Speaker'), 'teacher':('Animation','Teacher')}
    return tr(*names.get(key,(key,key)))


def warning(parent, error):
    message = (tr('Ce brouillon a changé. Rechargez la leçon avant de réessayer.',
                  'Draft changed. Reload the lesson before trying again.')
               if isinstance(error, Conflict) else str(error))
    QMessageBox.warning(parent,'Missions',message)


def guarded(parent, callback):
    def run(*args):
        try:
            callback()
        except (ValueError, sqlite3.Error, OSError) as error:
            warning(parent,error)
    return run


def button(parent, label, callback, icon=None, primary=False):
    b = decorate(QPushButton(label), icon, primary=primary)
    b.clicked.connect(guarded(parent,callback))
    return b


def row(box, *widgets):
    bar = QHBoxLayout()
    box.addLayout(bar)
    for widget in widgets:
        if widget is None:
            bar.addStretch()
        else:
            bar.addWidget(widget)
    return bar


def combo(items=()):
    field = QComboBox()
    field.setMinimumContentsLength(5)
    field.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    for label,key in items:
        field.addItem(label,key)
    return field


def table(headings, stretch):
    view = QTableWidget(0,len(headings))
    view.setHorizontalHeaderLabels(headings)
    view.horizontalHeader().setSectionResizeMode(stretch,QHeaderView.Stretch)
    view.verticalHeader().hide()
    view.verticalHeader().setDefaultSectionSize(34)
    view.setEditTriggers(QAbstractItemView.NoEditTriggers)
    view.setSelectionBehavior(QAbstractItemView.SelectRows)
    view.setSelectionMode(QAbstractItemView.SingleSelection)
    view.setAlternatingRowColors(True)
    view.setShowGrid(False)
    view.setWordWrap(False)
    return view


def check_resource(parent, db, resource):
    dialog = QDialog(parent)
    dialog.setWindowTitle(tr('Vérifier la ressource','Review resource'))
    dialog.resize(570,370)
    box = QVBoxLayout(dialog)
    text = QTextBrowser()
    text.setPlainText('\n\n'.join(filter(None, (resource.key, *content(db,resource)))))
    box.addWidget(text)
    approved = QCheckBox(tr('J’ai vérifié le français et la traduction.','I checked the French and the translation.'))
    rights = QCheckBox(tr('Je peux distribuer ce texte.','I have permission to distribute this text.'))
    approved.setChecked(resource.state=='approved')
    rights.setChecked(bool(resource.cleared))
    box.addWidget(approved)
    box.addWidget(rights)
    controls = QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
    controls.accepted.connect(dialog.accept)
    controls.rejected.connect(dialog.reject)
    box.addWidget(controls)
    if dialog.exec_():
        review(db,resource,approved.isChecked(),rights.isChecked())
    dialog.deleteLater()


class Explorer(QWidget):
    def __init__(self, window, ids):
        super().__init__()
        self.window = window
        self.db = window.db
        self.catalog = Catalog(self.db)
        self.catalog.refresh()
        self.history = []
        self.checked = set()
        self.pins = set()
        box = QVBoxLayout(self)
        self.back = button(self,tr('Retour','Back'),self.previous,'back')
        self.query = QLineEdit(placeholderText=tr('Mot ou identifiant…','Word or ID…'))
        self.query.setClearButtonEnabled(True)
        self.query.returnPressed.connect(self.search)
        self.travel = QCheckBox(tr('Voyage','Travel'))
        self.goal = QCheckBox('Condition')
        self.roots = ((self.travel,ids['travel']), (self.goal,ids['condition']))
        keys = sorted({r.kind for r in self.catalog.items.values()},key=kind_name)
        self.kind = combo([(tr('Tout type','All types'),None)]+[(kind_name(k),k) for k in keys])
        self.kind.setMinimumWidth(145)
        self.go = button(self,tr('Chercher','Find'),self.search,'search',True)
        row(box,self.back,self.query,self.kind,self.travel,self.goal,self.go)
        self.preview = QCheckBox(tr('Inclure les contenus à vérifier','Include pending material'))
        self.preview.setChecked(True)
        self.all = QCheckBox(tr('Tous les résultats','Show all results'))
        self.count = caption()
        row(box,self.preview,self.all,None,self.count)
        self.results = table([tr('Ressource','Resource'),'Type',tr('État','Status'),tr('Rang','Rank')],0)
        self.results.setColumnWidth(1,104)
        self.results.setColumnWidth(2,107)
        self.results.setColumnWidth(3,63)
        self.results.currentCellChanged.connect(self.describe)
        self.results.itemChanged.connect(self.mark)
        self.results.cellDoubleClicked.connect(guarded(self,self.source))
        self.details = QTextBrowser()
        self.details.setOpenLinks(False)
        self.details.anchorClicked.connect(self.open_rehearsal)
        self.details.setMinimumWidth(200)
        split = QSplitter()
        split.addWidget(self.results)
        split.addWidget(self.details)
        split.setSizes([575,390])
        box.addWidget(split,1)
        self.pin = button(self,tr('Épingler','Pin'),self.toggle_pin)
        self.related = button(self,tr('Liens','Related'),self.find_related,'pairs')
        self.original = button(self,'Source',self.source,'external')
        self.check = button(self,tr('Vérifier','Review'),self.review_current,'edit')
        self.add = button(self,tr('Ajouter à la leçon','Add to lesson'),window.add_checked,'plus',True)
        self.selection = caption()
        row(box,self.pin,self.related,self.original,self.check,None,self.selection,self.add)
        self.user_sorted = False
        self.results.horizontalHeader().sectionClicked.connect(lambda: setattr(self,'user_sorted',True))
        self.last = None
        self.anchor = None
        self.search()

    def selected(self):
        item = self.results.item(self.results.currentRow(),0)
        return item.data(Qt.UserRole) if item else None

    def search(self):
        filters = dict(query=self.query.text(),kind=self.kind.currentData(),language=current_language(),
                       preview=self.preview.isChecked(),all=self.all.isChecked(),
                       roots=(self.anchor,) if self.anchor else tuple(k for check,k in self.roots if check.isChecked()),
                       anchor=self.anchor)
        if self.last and self.last != filters:
            self.history.append((self.last,self.selected(),self.results.verticalScrollBar().value()))
        self.last = filters
        self.fill()

    def find_related(self):
        self.anchor = self.selected()
        self.query.clear()
        self.kind.setCurrentIndex(0)
        for check,_ in self.roots:
            check.setChecked(False)
        self.search()

    def previous(self):
        if not self.history:
            return
        filters,selected,scroll = self.history.pop()
        self.anchor = filters['anchor']
        self.query.setText(filters['query'])
        self.kind.setCurrentIndex(self.kind.findData(filters['kind']))
        for check,k in self.roots:
            check.setChecked(not self.anchor and k in filters['roots'])
        self.preview.setChecked(filters['preview'])
        self.all.setChecked(filters['all'])
        self.last = filters
        self.fill(selected)
        self.results.verticalScrollBar().setValue(scroll)

    def fill(self, selected=None):
        self.back.setEnabled(bool(self.history))
        result = self.catalog.find_resources(self.last,sorted(self.pins))
        for check,_ in self.roots:
            check.setEnabled(not self.anchor)
        self.query.setPlaceholderText(('↳ '+self.catalog.items[self.anchor].fr) if self.anchor in self.catalog.items
                                      else tr('Mot ou identifiant…','Word or ID…'))
        self.matches = {m.resource.id:m for m in result.rows}
        self.count.setText(tr('{} affichés · {} / {}','{} shown · {} / {}').format(
            len(result.rows),result.matched,result.total))
        view = self.results
        with QSignalBlocker(view):
            sort = view.horizontalHeader()
            col,order = sort.sortIndicatorSection(),sort.sortIndicatorOrder()
            view.setSortingEnabled(False)
            view.clearContents()
            view.setRowCount(len(result.rows))
            for i,m in enumerate(result.rows):
                r = m.resource
                status = (tr('Prêt','Ready') if r.eligible else tr('Aperçu','Preview')
                          if r.state!='approved' or r.conflict else tr('Privé','Private'))
                label = r.fr if m.label==r.fr else r.fr+'  ·  '+m.label
                for j,value in enumerate([('★ ' if m.pinned else '')+label,kind_name(r.kind),status,m.score]):
                    cell = QTableWidgetItem()
                    cell.setData(Qt.DisplayRole,value)
                    cell.setToolTip(str(value))
                    if j==0:
                        cell.setData(Qt.UserRole,r.id)
                        cell.setCheckState(Qt.Checked if r.id in self.checked else Qt.Unchecked)
                    view.setItem(i,j,cell)
            view.horizontalHeader().setSortIndicator(col if self.user_sorted else -1,order)
            view.setSortingEnabled(True)
            if selected in self.matches:
                view.setCurrentCell(next(i for i in range(view.rowCount())
                                         if view.item(i,0).data(Qt.UserRole)==selected),0)
            elif result.rows:
                view.setCurrentCell(0,0)
        self.describe()
        self.update_selection()
        if result.missing_pins:
            self.window.statusBar().showMessage(tr('Épingles indisponibles','Unavailable pins')+
                                                f' · {len(result.missing_pins)}')

    def open_rehearsal(self, url):
        key = url.path()
        if url.scheme() == 'conversation' and key in ('15.1', '15.4'):
            guarded(self, lambda: self.window.open_dialogue(key))()
        if url.scheme() == 'workshop' and key in self.window.workshop.session.uses:
            self.window.tabs.setCurrentWidget(self.window.workshop)
            self.window.workshop.choose(key)

    def describe(self):
        rid = self.selected()
        for b in (self.pin,self.original,self.check,self.related):
            b.setEnabled(bool(rid))
        if not rid:
            self.details.setPlainText(tr('Aucun résultat. Élargissez les critères.',
                                         'No results. Try a broader search.'))
            return
        self.pin.setText(tr('Détacher','Unpin') if rid in self.pins else tr('Épingler','Pin'))
        m = self.matches[rid]
        r = m.resource
        reason = ''.join('<li>'+escape(x)+'</li>' for x in sorted(m.reasons,key=len))
        status = {'approved': tr('approuvé','approved'), 'needs_review':tr('à vérifier','pending')}
        source = 'Atlas · '+status.get(r.source_state,r.source_state) if r.source_state else ''
        workshop = ''
        if r.kind == 'use' and r.key in self.window.workshop.session.uses:
            workshop = (f'<p><a href="workshop:{r.key}">' +
                        tr('Essayer dans l’atelier','Try in workshop') + '</a></p>')
        elif r.kind == 'mission' and r.key in ('15.1', '15.4'):
            workshop = (f'<p><a href="conversation:{r.key}">' +
                        tr('Essayer la conversation','Try this conversation') + '</a></p>')
        self.details.setHtml('<h2 style="color:#14675f">'+escape(r.fr)+'</h2>'+escape(r.en)+
            '<p>'+escape(r.key)+' &nbsp; '+escape(source)+'</p>'+workshop+'<b>'+
            (tr('Diffusion autorisée','Cleared for print') if r.eligible else
             tr('Aperçu privé','Private preview'))+'</b><ul>'+reason+'</ul>')

    def mark(self,item):
        if item.column()==0:
            rid = item.data(Qt.UserRole)
            (self.checked.add if item.checkState()==Qt.Checked else self.checked.discard)(rid)
            self.update_selection()

    def update_selection(self):
        self.selection.setText(tr('{} cochés · {} masqués','{} checked · {} hidden').format(
            len(self.checked),len(self.checked-self.matches.keys())))
        self.add.setEnabled(bool(self.checked and self.window.current and self.window.current.steps))

    def toggle_pin(self):
        rid = self.selected()
        self.pins.symmetric_difference_update([rid])
        self.fill(rid)

    def source(self):
        r = resolve(self.db,self.selected())
        dialog = QDialog(self)
        dialog.resize(620,425)
        dialog.setWindowTitle(tr('Source · aperçu privé','Source · private preview'))
        box = QVBoxLayout(dialog)
        text = QTextBrowser()
        text.setPlainText(source_details(self.db,r))
        box.addWidget(text)
        box.addWidget(button(dialog,tr('Fermer','Close'),dialog.accept))
        dialog.exec_()
        dialog.deleteLater()

    def review_current(self):
        rid = self.selected()
        check_resource(self,self.db,self.matches[rid].resource)
        self.fill(rid)
        self.window.show_items()

class Proof(QWidget):
    """The bytes shown in the preview are the same bytes saved to disk."""
    def __init__(self, window, settings):
        super().__init__()
        self.window = window
        self.data = None
        self.revision = combo()
        self.role = combo([(kind_name(key),key) for key in pdf.ROLES])
        self.paper = combo([(p,p) for p in pdf.PAPERS])
        self.up = combo([(str(n)+' ×',n) for n in (1,2,4)])
        self.cut = QCheckBox(tr('Couper et empiler','Cut and stack'))
        self.english = QCheckBox(tr('Traductions anglaises','English translations'))
        english_checkbox(self.english,settings,'missions')
        self.quality = combo([(tr(fr,en),key) for key,fr,en in (
            ('high','Haute','High'),('standard','Standard','Standard'),('compact','Compact','Compact'),
            ('subcompact','Très compact','Subcompact'),('smallest','Compression maximale','Maximum compression'))])
        self.quality.setCurrentIndex(1)
        if settings is not None:
            for field,name in ((self.quality,'quality'),(self.paper,'paper'),(self.up,'up')):
                key = 'handouts/'+name
                value = settings.value(key,field.currentData(),type=type(field.currentData()))
                if field.findData(value)>=0:
                    field.setCurrentIndex(field.findData(value))
                field.currentIndexChanged.connect(
                    lambda _,f=field,k=key: settings.setValue(k,f.currentData()))
            self.cut.setChecked(self.up.currentData()>1 and settings.value('handouts/cut',False,type=bool))
            self.cut.toggled.connect(lambda flag: settings.setValue('handouts/cut',flag))
        self.sheet = combo()
        self.sheet.setMinimumWidth(200)
        self.summary = caption()
        self.save = button(self,tr('Exporter le PDF','Export PDF'),self.write,'backup',True)
        self.image = QLabel()
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setMinimumSize(200,150)
        self.image.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        box = QVBoxLayout(self)
        row(box,self.revision,self.role,self.paper,self.up,self.cut,self.quality)
        row(box,self.english,None,self.summary,self.sheet,self.save)
        self.help = caption()
        box.addWidget(self.image,1)
        box.addWidget(self.help)
        for field in (self.revision,self.role,self.paper,self.up,self.quality):
            field.currentIndexChanged.connect(guarded(self,self.refresh))
        for field in (self.cut,self.english):
            field.toggled.connect(guarded(self,self.refresh))
        self.sheet.currentIndexChanged.connect(self.show_sheet)

    def refresh(self):
        self.save.setEnabled(False)
        self.data = None
        self.image.clear()
        self.sheet.clear()
        self.summary.clear()
        self.help.clear()
        self.cut.setEnabled(self.up.currentData()>1)
        if not self.cut.isEnabled():
            with QSignalBlocker(self.cut):
                self.cut.setChecked(False)
        rid = self.revision.currentData()
        if not rid:
            self.image.setText(tr('Publiez une leçon pour préparer les fiches.',
                                  'Publish a lesson to prepare handouts.'))
            return
        layout = pdf.plan(self.window.lessons.frozen(rid),self.role.currentData(),self.up.currentData(),
                          self.cut.isChecked(),self.english.isChecked())
        self.data = pdf.render(layout,self.paper.currentData(),self.quality.currentData())
        self.count = len(layout.pages)
        self.summary.setText(f'{self.count} pages  ·  {len(self.data)/1000:.0f} kB')
        for i,numbers in enumerate(layout.sheets,1):
            slots = '  '.join(str(n+1) if n is not None else '–' for n in numbers)
            self.sheet.addItem(tr('Feuille ','Sheet ')+str(i)+'   /   '+slots)
        self.help.setText(tr('Recto uniquement. Empilez de gauche à droite, puis de haut en bas.',
                             'Single-sided. Stack left to right, then top to bottom.') if layout.cut else
                          tr('Lecture continue · En-têtes et sommaire cliquables',
                             'Reader · Clickable headers and contents'))
        self.save.setEnabled(True)

    def show_sheet(self):
        if self.data and self.sheet.currentIndex()>=0:
            import pymupdf
            with pymupdf.open(stream=self.data,filetype='pdf') as doc:
                page = doc[self.sheet.currentIndex()]
                scale = min(2,self.image.width()/page.rect.width,self.image.height()/page.rect.height)
                pixmap = QPixmap()
                pixmap.loadFromData(page.get_pixmap(matrix=pymupdf.Matrix(scale,scale)).tobytes('png'))
                self.image.setPixmap(pixmap)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.show_sheet()

    def write(self):
        name = datetime.now().strftime('missions-'+self.role.currentData()+'-%Y%m%d-%H%M%S.pdf')
        path,_ = QFileDialog.getSaveFileName(self,'PDF',str(ROOT/'exports'/name),'PDF (*.pdf)')
        if path:
            path = Path(path)
            if path.suffix.lower()!='.pdf':
                raise ValueError('PDF · .pdf')
            pdf.export(path,self.data)
            show_export(self,path,self.count)
