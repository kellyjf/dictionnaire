"""Bilingual teacher preview, catalog browser and frozen PDF proof."""
from contextlib import ExitStack
from datetime import datetime
from html import escape
import json
from pathlib import Path
import sqlite3

from PyQt5.QtCore import Qt, QSignalBlocker
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QShortcut,
    QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton,
    QTreeWidget, QTreeWidgetItem, QSplitter, QListWidget, QListWidgetItem, QStackedWidget, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)

from booklet_dialog import show_export
from desktop_style import caption, decorate, tool
from mission_pdf_viewer import HandoutViewer
from mission_schedule import schedules
from interface_language import current_language, english_checkbox
from library_db import ROOT
from mission_activity import GUIDES, activity_choices
from mission_catalog import Catalog, content, example_context, resolve, review, source_details
from missions_source import ATLAS
from mission_lessons import Conflict
import mission_handouts as pdf


def tr(fr,en):
    return en if current_language()=='en' else fr


def kind_name(key):
    names = {'facilitator':('Animation','Facilitator'),
             'difficulty':('Difficulté','Difficulty'), 'nuance':('Nuance','Nuance'),
             'rule':('Grammaire','Grammar'), 'expression':('Expression','Expression'),
             'handout':('Fiche commune','Shared handout'),
             'mission':('Mission','Mission'), 'situation':('Situation','Situation'),
             'use':('Connecteur','Connector'), 'example':('Exemple','Example'),
             'function':('Fonction','Function'), 'semantic_goal':('Intention','Intention'),
             'conversation_context':('Contexte','Context'), 'pattern':('Modèle','Pattern'),
             'starter':('Amorce','Starter'), 'activity':('Activité','Activity'),
             'goal':('Objectif','Objective'), 'theme':('Thème','Theme'),
             'vocabulary':('Vocabulaire','Vocabulary'), 'partner':('À révéler en séance','Live cue'),
             'key':('Corrigé','Answer key'), 'follow_up':('Reprise','Follow-up'),
             'prompt':('Consigne commune','Shared prompt'), 'reference':('Référence','Reference'),
             'participant':('Participant','Participant'), 'animator':('Animateur','Animator')}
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


def delete_note(parent,book,note):
    message = tr('Supprimer cette note privée ?', 'Delete this private note?')
    if note.status=='queued':
        message += tr(' Sa reformulation sera retirée de la file.',
                      ' This will also remove the queued rewrite.')
    elif note.status=='used':
        message += tr(' La reformulation déjà utilisée restera dans la leçon.',
                      ' The rewrite already used in a lesson will remain there.')
    if QMessageBox.question(parent,'Missions',message,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
        book.change_note(note)
        return True
    return False


def explain(control, fr, en):
    text = tr(fr,en)
    control.setToolTip(text)
    control.setStatusTip(text)
    control.setAccessibleDescription(text)
    return control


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


def review_status(r):
    if r.conflict:
        return tr('Conflit','Conflict'),tr('Résolvez le conflit de source avant la diffusion.',
                                            'Resolve the source conflict before publication.')
    if r.eligible:
        return tr('Prêt','Ready'),tr('Texte relu et diffusion autorisée pour cette version.',
                                     'Wording reviewed and distribution allowed for this version.')
    if r.state=='approved':
        return tr('Privé','Private'),tr('Texte relu. La diffusion reste à autoriser dans Texte et droits.',
                                        'Wording reviewed. Distribution permission is still missing in Text and rights.')
    return tr('Aperçu','Preview'),tr('Texte à vérifier. Utilisez Texte et droits ou la liste de publication.',
                                     'Wording needs review. Use Text and rights or review it when publishing.')


class ResourceDetails(QTextBrowser):
    """Use the same activity actions for a search result and a highlighted link."""
    def __init__(self,window,catalog):
        super().__init__()
        self.window = window
        self.catalog = catalog
        self.choices = []
        self.setOpenLinks(False)
        self.anchorClicked.connect(self.activate)
        self.document().setDefaultStyleSheet(
            'a {color:#076962} p {margin:6px 0} h3 {margin:5px 0;color:#14675f}'
            '.hint {color:#435d71;font-size:13px} .action {font-size:15px}')

    def activities(self,resource):
        self.draft = self.window.current
        self.choices = activity_choices(self.catalog,resource,self.draft)
        if not self.choices:
            if resource.kind=='activity':
                return '<p>'+tr('Dans Leçon, choisissez un modèle à ajouter.',
                                'Choose a template in Lesson to append an activity.')+'</p>'
            return '<p>'+tr('Aucune activité adaptée à cette ressource.',
                            'No matching activity for this resource.')+'</p>'
        title = tr('Activités proposées','Suggested activities')
        lines = ['<p><b>'+title+'</b></p>']
        if not self.draft:
            lines.append('<p>'+tr('Choisissez ou créez une leçon pour ajouter une activité.',
                                  'Choose or create a lesson to add an activity.')+'</p>')
        for index,c in enumerate(self.choices):
            name = escape(tr(*c.title))
            if c.linked:
                action = tr('Voir','View')+f' #{c.existing} · '+name
            elif c.existing:
                action = tr('Joindre à','Attach to')+f' #{c.existing} · '+name
            else:
                action = tr('+ Ajouter','+ Add')+' · '+name
            if self.draft:
                link = f'<a class="action" href="plan:{index}"><b>{action}</b></a>'
                preview = f'<a href="proof:{index}">'+tr('Aperçu','Preview')+'</a>'
            else:
                link,preview = name,''
            line = f'{link} &nbsp;<span class="hint">{c.step.minutes}&nbsp;min</span>'
            if c.linked:
                info = tr('Déjà dans la leçon','Already in the lesson')
            else:
                info = tr(*c.need.help)
                if c.need.role!='prompt':
                    info = tr('Animateur uniquement','Animator only')+' · '+info
                if not c.existing:
                    gaps = [n for n in GUIDES[c.template] if n.required and n!=c.need]
                    if gaps:
                        info += ' '+tr('À choisir','Still needed')+' · '+', '.join(tr(*g.title) for g in gaps)
            shade = '#f2f5f7' if c.existing else '#e9f5f2'
            lines.append(f'<table width="100%" cellspacing="0" cellpadding="4" bgcolor="{shade}">'
                         f'<tr><td>{line}<br><span class="hint">{escape(info)} &nbsp; {preview}</span>'
                         '</td></tr></table>')
        return ''.join(lines)

    def activate(self,url):
        if url.scheme() not in ('plan','proof') or not url.path().isdigit():
            return
        index = int(url.path())
        if self.window.current!=self.draft or not self.draft or index>=len(self.choices):
            return
        choice = self.choices[index]
        guarded(self,lambda:self.window.choose_activity(choice,preview=url.scheme()=='proof'))()


class RelatedPane(QStackedWidget):
    """Inspect one source's links without disturbing the list or any checked resources."""
    def __init__(self,window,original,catalog):
        super().__init__()
        self.window = window
        self.catalog = catalog
        self.addWidget(original)
        page = QWidget()
        self.addWidget(page)
        box = QVBoxLayout(page)
        box.setContentsMargins(0,0,0,0)
        self.title = caption()
        self.title.setWordWrap(True)
        self.done = button(self,tr('Fermer','Done'),self.dismiss)
        self.source = button(self,tr('Source','Source'),self.show_source)
        row(box,self.title,self.source,self.done).setStretch(0,1)
        self.list = QListWidget()
        self.list.setAccessibleName(tr('Ressources liées','Related resources'))
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.currentItemChanged.connect(self.describe)
        self.detail = ResourceDetails(window,catalog)
        self.detail.setMinimumHeight(40)
        box.addWidget(self.list,2)
        box.addWidget(self.detail,3)
        QShortcut('Esc',page,activated=self.dismiss,context=Qt.WidgetWithChildrenShortcut)

    def show_links(self,rid):
        result = self.catalog.find_resources(dict(roots=(rid,),anchor=rid,language=current_language(),
                                                  preview=True,all=True))
        name = self.catalog.items[rid].label(current_language())
        self.title.setText(tr('Liens','Links')+f' ({result.matched}) · '+(name[:30]+'…' if len(name)>32 else name))
        self.title.setToolTip(name)
        self.list.clear()
        for m in result.rows:
            r = m.resource
            label = r.fr if r.kind=='example' else m.label
            item = QListWidgetItem(kind_name(r.kind)+' · '+label,self.list)
            item.setData(Qt.UserRole,m)
            item.setToolTip(label)
        self.list.setCurrentRow(0)
        self.describe(self.list.currentItem())
        self.setCurrentIndex(1)
        self.list.setFocus()

    def describe(self,item):
        self.source.setEnabled(bool(item))
        if not item:
            self.detail.choices = []
            self.detail.setPlainText(tr('Aucun lien enregistré pour cette ressource.',
                                        'No links are recorded for this resource.'))
            return
        m = item.data(Qt.UserRole)
        r = m.resource
        status = ' · '.join(review_status(r)) if self.window.lessons.require_review else ''
        info = '<br>'.join(escape(t) for t in (*m.reasons,status) if t)
        self.detail.setHtml('<b>'+escape(r.fr)+'</b> '+escape(r.en)+
                            self.detail.activities(r)+'<p>'+info+'</p>')

    def show_source(self):
        self.window.explorer.source(self.list.currentItem().data(Qt.UserRole).resource.id)

    def dismiss(self):
        self.setCurrentIndex(0)


class Explorer(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.db = window.db
        self.catalog = Catalog(self.db)
        self.catalog.refresh()
        self.history = []
        self.checked = set()
        self.pins = set()
        box = QVBoxLayout(self)
        guide = caption(tr('Sélectionnez une ressource pour voir les activités proposées. Cochez les missions ou contextes pour Nouvelle leçon.',
                           'Select a resource to see suggested activities. Check missions or contexts for New lesson.'))
        guide.setWordWrap(True)
        self.expressions = button(self,'Expressions…',window.browse_expressions,'search')
        explain(self.expressions,'Choisir une expression pour les fiches de la leçon actuelle ou de la prochaine leçon.',
                'Choose a dictionary expression for the current student handouts or the next lesson.')
        row(box,guide,self.expressions).setStretch(0,1)
        self.back = button(self,tr('Retour','Back'),self.previous,'back')
        self.query = QLineEdit(placeholderText=tr('Mot ou identifiant…','Word or ID…'))
        self.query.setClearButtonEnabled(True)
        self.query.returnPressed.connect(self.search)
        self.links = QPushButton()
        self.link_menu = QMenu(self.links)
        self.links.setMenu(self.link_menu)
        self.link_filters = {}
        self.link_menu.addAction(tr('Effacer les filtres de liens','Clear link filters'),self.clear_links)
        self.link_menu.addSeparator()
        self.kind = combo([(tr('Tout type','All types'),None)])
        self.refresh_types()
        self.kind.setMinimumWidth(145)
        self.go = button(self,tr('Chercher','Find'),self.search,'search',True)
        row(box,self.back,self.query,self.kind,self.go)
        self.preview = QCheckBox(tr('Inclure les aperçus','Include pending'))
        self.preview.setChecked(True)
        self.all = QCheckBox(tr('Tout afficher','Show all results'))
        self.count = caption()
        row(box,self.links,self.preview,self.all,None,self.count)
        self.results = table([tr('Ressource','Resource'),'Type',tr('État','Status'),tr('Rang','Rank')],0)
        self.results.setColumnWidth(1,98)
        self.results.setColumnWidth(2,90)
        self.results.setColumnWidth(3,55)
        self.results.horizontalHeaderItem(2).setToolTip(tr(
            'Aperçu · à relire\nPrivé · relu sans autorisation de diffusion\nPrêt · relu et autorisé',
            'Preview · needs review\nPrivate · reviewed without distribution permission\nReady · reviewed and cleared'))
        self.results.currentCellChanged.connect(self.describe)
        self.results.itemChanged.connect(self.mark)
        self.results.cellDoubleClicked.connect(guarded(self,self.source))
        self.details = ResourceDetails(window,self.catalog)
        self.details.anchorClicked.connect(self.open_rehearsal)
        self.details.setMinimumWidth(200)
        self.details.setAccessibleName(tr('Détails de la ressource sélectionnée','Selected resource details'))
        split = QSplitter()
        split.setChildrenCollapsible(False)
        split.addWidget(self.results)
        self.related_pane = RelatedPane(window,self.details,self.catalog)
        split.addWidget(self.related_pane)
        split.setSizes([520,445])
        box.addWidget(split,1)
        self.pin = button(self,tr('Épingler','Pin'),self.toggle_pin)
        self.related = button(self,tr('Voir les liens','Find links'),self.find_related)
        self.original = button(self,tr('Voir la source','View source'),self.source)
        self.check = button(self,tr('Texte et droits','Text and rights'),self.review_current)
        self.journal_checks = QCheckBox(tr('Pour le journal','Select for journal'))
        explain(self.journal_checks,'Afficher les cases permettant de lier des ressources aux notes privées du journal.',
                'Show checkboxes for linking other resources to private journal notes.')
        self.journal_checks.toggled.connect(lambda:self.fill(self.selected()))
        self.selection = caption()
        for control in (self.pin,self.related,self.original,self.check):
            control.setProperty('compact',True)
        row(box,self.pin,self.related,self.original,self.check,None,self.journal_checks,self.selection)
        self.user_sorted = False
        self.results.horizontalHeader().sectionClicked.connect(lambda: setattr(self,'user_sorted',True))
        self.last = None
        for field,fr,en in (
                (self.back,'Rétablir la recherche et la sélection précédentes.','Restore the previous search, highlighted row and scroll position.'),
                (self.kind,'Filtrer immédiatement par type de ressource.','Filter the list immediately by resource type.'),
                (self.links,'Limiter les résultats aux ressources liées à tous les éléments choisis.',
                 'Show resources linked to every selected topic or speaking goal. This only filters the list.'),
                (self.preview,'Ajouter les textes à vérifier en conservant les textes relus.',
                 'Add texts awaiting review and keep the reviewed results visible.'),
                (self.all,'Afficher toutes les ressources correspondantes.',
                 'Show all matching resources instead of a shortlist.'),
                (self.go,'Rechercher un mot ou un identifiant. Entrée lance la recherche.','Search by word or ID. Press Return to search.'),
                (self.pin,'Placer cette ressource en tête des résultats correspondants.','Keep this resource near the top when it matches a search.'),
                (self.related,'Voir les ressources liées à côté de la liste. Les cases restent cochées.',
                 'See related resources beside this list. Your checked items stay selected.'),
                (self.original,'Lire le texte et ses références en privé.','Read the original material and its source details privately.'),
                (self.check,'Vérifier le texte et autoriser sa diffusion séparément.','Check the wording and set distribution permission separately for this resource.'),
                (self.selection,'Les cases servent à préparer une leçon ou à lier une note privée.',
                 'Checks are used for New lesson or private journal notes. Activity choices use only the highlighted row.')):
            explain(field,fr,en)
        self.kind.currentIndexChanged.connect(self.search)
        for field in (self.all,self.preview):
            field.toggled.connect(self.search)
        self.review_controls()

    def review_controls(self):
        enabled = self.window.lessons.require_review
        self.preview.setVisible(enabled)
        self.results.setColumnHidden(2,not enabled)
        self.check.setVisible(enabled)
        with self.changing_filters():
            self.preview.setChecked(True)
            self.all.setChecked(not enabled)
        if self.last:
            self.last = dict(self.last,preview=True,all=self.all.isChecked())
            self.fill(self.selected())
        else:
            self.search()

    def refresh_types(self):
        self.catalog.refresh()
        topics = [r for r in self.catalog.items.values() if self.catalog.edges.get(r.id)
                  and r.kind in ('theme','situation','goal','semantic_goal','conversation_context','mission')]
        for r in sorted(topics,key=lambda r:(kind_name(r.kind),r.label(current_language()))):
            if r.id not in self.link_filters:
                action = self.link_menu.addAction(kind_name(r.kind)+' · '+r.label(current_language()))
                action.setCheckable(True)
                action.toggled.connect(self.search)
                self.link_filters[r.id] = action
        with QSignalBlocker(self.kind):
            for k in sorted({r.kind for r in self.catalog.items.values()},key=kind_name):
                if self.kind.findData(k)<0:
                    self.kind.addItem(kind_name(k),k)

    def changing_filters(self):
        stack = ExitStack()
        for field in (self.kind,*self.link_filters.values(),self.all,self.preview):
            stack.enter_context(QSignalBlocker(field))
        return stack

    def clear_links(self):
        with self.changing_filters():
            for action in self.link_filters.values():
                action.setChecked(False)
        self.search()

    def selected(self):
        item = self.results.item(self.results.currentRow(),0)
        return item.data(Qt.UserRole) if item else None

    def search(self):
        filters = dict(query=self.query.text(),kind=self.kind.currentData(),language=current_language(),
                       preview=not self.window.lessons.require_review or self.preview.isChecked(),all=self.all.isChecked(),
                       roots=tuple(k for k,a in self.link_filters.items() if a.isChecked()))
        if self.last and self.last != filters:
            self.history.append((self.last,self.selected(),self.results.verticalScrollBar().value()))
        self.last = filters
        self.fill(self.selected() if self.sender() in (self.preview, self.all) else None)

    def find_related(self):
        self.related_pane.show_links(self.selected())

    def previous(self):
        if not self.history:
            return
        filters,selected,scroll = self.history.pop()
        if not self.window.lessons.require_review:
            filters = dict(filters,preview=True)
        self.query.setText(filters['query'])
        with self.changing_filters():
            self.kind.setCurrentIndex(self.kind.findData(filters['kind']))
            for k,check in self.link_filters.items():
                check.setChecked(k in filters['roots'])
            self.preview.setChecked(filters['preview'])
            self.all.setChecked(filters['all'])
        self.last = filters
        self.fill(selected)
        self.results.verticalScrollBar().setValue(scroll)

    def fill(self, selected=None):
        self.back.setEnabled(bool(self.history))
        result = self.catalog.find_resources(self.last,sorted(self.pins))
        n = len(self.last['roots'])
        self.links.setText(tr('Filtrer par lien','Link filters')+(f' ({n})' if n else ''))
        self.links.setToolTip(self.links.statusTip()+''.join(
            '\n• '+self.catalog.items[k].label(current_language()) for k in self.last['roots'] if k in self.catalog.items))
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
                status,explanation = review_status(r) if self.window.lessons.require_review else ('','')
                label = m.label if r.kind in ('mission','conversation_context','activity') or m.label==r.fr else r.fr+'  ·  '+m.label
                for j,value in enumerate([('★ ' if m.pinned else '')+label,kind_name(r.kind),status,m.score]):
                    cell = QTableWidgetItem()
                    cell.setData(Qt.DisplayRole,value)
                    cell.setToolTip(explanation if j==2 else str(value))
                    if j==0:
                        cell.setData(Qt.UserRole,r.id)
                        goal = r.kind in ('mission','conversation_context')
                        if goal or self.journal_checks.isChecked() or r.id in self.checked:
                            cell.setCheckState(Qt.Checked if r.id in self.checked else Qt.Unchecked)
                            purpose = (tr('Nouvelle leçon et notes privées','New lesson and private notes')
                                       if goal else tr('Notes privées','Private notes'))
                            cell.setToolTip(str(value)+'\n'+tr('Case à cocher','Checkbox')+' · '+purpose)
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
        if url.scheme() == 'workshop' and key in self.window.workshop.family_for:
            self.window.tabs.setCurrentWidget(self.window.workshop)
            self.window.workshop.open_connector(key)

    def describe(self):
        self.related_pane.dismiss()
        rid = self.selected()
        for b in (self.pin,self.original,self.check,self.related):
            b.setEnabled(bool(rid))
        if not rid:
            self.details.choices = []
            self.details.setPlainText(tr('Aucun résultat. Élargissez les critères.',
                                         'No results. Try a broader search.'))
            return
        self.pin.setText(tr('Détacher','Unpin') if rid in self.pins else tr('Épingler','Pin'))
        m = self.matches[rid]
        r = m.resource
        reason = ''.join('<li>'+escape(x)+'</li>' for x in sorted(m.reasons,key=len))
        status,explanation = review_status(r)
        origin = r.origin
        use = ''
        more = ''
        if r.kind=='example':
            more = example_context(self.db,r,current_language()=='en')
            if r.origin==ATLAS:
                origin = tr('Atlas · Exemples de connecteurs','Atlas · Connector examples')
                use = tr('Gardez le connecteur et changez la situation. Demandez au partenaire ce qui relie les deux idées.',
                         'Keep the connector and change the situation. Ask the partner how the two ideas are linked.')
            else:
                origin = tr('Atlas · Modèles de conversation','Atlas · Conversation patterns')
                use = tr('Gardez le début de la phrase et inventez une autre fin. Demandez une précision.',
                         'Keep the sentence opening and invent a new ending. Ask a follow-up question.')
        elif r.kind=='use':
            row = self.db.execute('SELECT nuance_fr,nuance_en,sentence_fr FROM lm_atlas_usage WHERE id=?',
                                  (r.key,)).fetchone()
            if row:
                more = '\n'.join(filter(None,[tr(row[0],row[1] or row[0]),row[2]]))
        elif r.kind in ('pattern','starter','function','semantic_goal'):
            rows = self.db.execute('''SELECT f.stem_fr,e.text_fr FROM lm_frame f
                LEFT JOIN lm_ending e ON e.frame_id=f.resource_id WHERE f.resource_id=?
                ORDER BY e.position LIMIT 3''',(r.id,)).fetchall()
            if rows:
                more = '\n'.join(filter(None,[rows[0][0],*[x[1] for x in rows]]))
        elif r.kind=='activity':
            row = self.db.execute('SELECT minutes,steps_json FROM lm_activity WHERE resource_id=?',(r.id,)).fetchone()
            if row:
                more = f'{row[0]} min · '+tr(*json.loads(row[1]))
        elif r.kind=='conversation_context':
            more = '\n'.join(tr(fr,en or fr) for fr,en in self.db.execute(
                'SELECT goal_fr,goal_en FROM lm_mission WHERE context_id=? ORDER BY resource_id',(r.id,)))
        if r.source_state and self.window.lessons.require_review:
            state = {'approved':tr('approuvé','approved'),'needs_review':tr('à vérifier','pending')}
            origin += ' · '+tr('avis de la source','source review')+' · '+state.get(r.source_state,r.source_state)
        workshop = ''
        if r.kind == 'use' and r.key in self.window.workshop.family_for:
            workshop = (f'<p><a href="workshop:{r.key}">' +
                        tr('Essayer dans l’atelier','Try in workshop') + '</a> · '+
                        tr('Entraînement privé','Private practice')+'</p>')
        elif r.kind == 'mission' and r.key in ('15.1', '15.4'):
            workshop = (f'<p><a href="conversation:{r.key}">' +
                        tr('Répéter en privé','Rehearse privately') + '</a></p>')
        if r.kind=='mission':
            goal = self.db.execute('SELECT goal_fr,goal_en FROM lm_mission WHERE resource_id=?',(r.id,)).fetchone()
            if goal:
                workshop = '<p>'+escape(tr(goal[0],goal[1] or goal[0]))+'</p>'+workshop
        notice = ('<p><b>'+status+'</b> · '+explanation+'</p>') if self.window.lessons.require_review else ''
        self.details.setHtml('<b>'+kind_name(r.kind)+' · '+escape(r.key)+'</b>'+
            ('<br><span style="color:#51697a">'+escape(m.reasons[0])+'</span>' if m.reasons else '')+
            '<h3>'+escape(r.fr)+'</h3>'+escape(r.en)+self.details.activities(r)+workshop+
            '<p><b>Source</b> · '+escape(origin)+'</p>'+
            ('<p>'+escape(more).replace('\n','<br>')+'</p>' if more else '')+
            ('<p><b>'+tr('En classe','In class')+'</b><br>'+escape(use)+'</p>' if use else '')+
            notice+
            ('<b>'+tr('Liens pédagogiques','Teaching links')+'</b><ul>'+reason+'</ul>' if len(m.reasons)>1 else ''))

    def mark(self,item):
        if item.column()==0:
            rid = item.data(Qt.UserRole)
            (self.checked.add if item.checkState()==Qt.Checked else self.checked.discard)(rid)
            self.update_selection()

    def update_selection(self):
        self.selection.setText(tr('{} cochés · {} masqués','{} checked · {} hidden').format(
            len(self.checked),len(self.checked-self.matches.keys())))

    def toggle_pin(self):
        rid = self.selected()
        self.pins.symmetric_difference_update([rid])
        self.fill(rid)

    def source(self,rid=None):
        r = resolve(self.db,rid or self.selected())
        dialog = QDialog(self)
        dialog.resize(620,425)
        dialog.setWindowTitle(tr('Source · aperçu privé','Source · private preview'))
        box = QVBoxLayout(dialog)
        text = QTextBrowser()
        text.setPlainText(source_details(self.db,r,show_review=self.window.lessons.require_review))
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
        self.meeting = caption()
        self.meeting.setTextFormat(Qt.PlainText)
        self.meeting.setWordWrap(True)
        self.meeting_info = None
        self.journal_link = button(self,tr('Séance et journal →','Meeting and journal →'),
                                   lambda:window.tabs.setCurrentWidget(window.journal))
        explain(self.journal_link,'Choisir ou modifier la séance dans le journal.',
                'Choose or edit the meeting in the journal.')
        self.role = combo([(kind_name(key),key) for key in pdf.ROLES])
        self.paper = combo([(p,p) for p in pdf.PAPERS])
        self.up = combo([(str(n)+' ×',n) for n in (1,2,4)])
        self.up.setMinimumContentsLength(2)
        self.cut = QCheckBox(tr('Couper et empiler','Cut and stack'))
        self.duplex = QCheckBox(tr('Recto verso','Two-sided'))
        self.duplex.setToolTip(tr('Retourner sur le bord long à 4, court à 2.',
                                  'Flip on the long edge at 4-up, short edge at 2-up.'))
        self.english = QCheckBox(tr('En anglais','English instructions'))
        for control in (self.cut,self.duplex,self.english):
            control.setStyleSheet('QCheckBox {font-size:14px}')
        self.english.setToolTip(tr('Les mots et exemples à pratiquer restent en français.',
                                   'Words and examples to practise stay in French.'))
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
        self.settings = settings
        self.cut_preference = settings.value('handouts/cut',False,type=bool) if settings is not None else False
        self.duplex_preference = settings.value('handouts/duplex',True,type=bool) if settings is not None else True
        self.sheet = combo()
        self.sheet.setMinimumWidth(195)
        self.summary = caption()
        self.save = button(self,tr('Exporter le PDF','Export PDF'),self.write,'backup',True)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabel(tr('Fiches et contenu','Handouts and contents'))
        self.tree.setMinimumWidth(145)
        self.tree.setIndentation(14)
        self.tree.setAlternatingRowColors(True)
        self.tree.setStyleSheet('QTreeWidget::item {padding:5px 1px}')
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.currentItemChanged.connect(self.select_content)
        self.viewer = HandoutViewer()
        self.viewer.setAccessibleName(tr('Aperçu PDF','PDF preview'))
        self.viewer.setToolTip(tr('Molette ou pincement pour zoomer. Faites glisser la page pour la déplacer.',
                                  'Use the wheel or pinch to zoom. Drag to pan. Use the arrow keys to turn pages.'))
        self.image = self.viewer.image
        self.viewer.turn.connect(self.turn)
        self.split = QSplitter()
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(self.tree)
        self.split.addWidget(self.viewer)
        self.split.setSizes([230,650])
        self.previous = self.command('back',tr('Page précédente','Previous page'),'Left',lambda:self.turn(-1))
        self.next = self.command('next',tr('Page suivante','Next page'),'Right',lambda:self.turn(1))
        self.shrink = self.command('minus',tr('Réduire','Zoom out'),'Ctrl+-',lambda:self.viewer.set_zoom(self.viewer.zoom/1.2))
        self.enlarge = self.command('plus',tr('Agrandir','Zoom in'),'Ctrl++',lambda:self.viewer.set_zoom(self.viewer.zoom*1.2))
        self.fit = self.command('fit',tr('Page entière','Fit page'),'Ctrl+0',lambda:self.viewer.set_zoom(1))
        self.percent = caption('100%')
        self.viewer.magnification.connect(lambda z:self.percent.setText(f'{z:.0%}'))
        self.shortcuts = []
        for key,cmd in [('PgUp',self.previous),('PgDown',self.next),('Ctrl+=',self.enlarge)]:
            self.shortcuts.append(QShortcut(QKeySequence(key),self,activated=cmd.click,context=Qt.WidgetWithChildrenShortcut))
        box = QVBoxLayout(self)
        self.revision.setMinimumWidth(110)
        self.role.setMinimumWidth(115)
        row(box,self.revision,self.role,self.meeting,self.journal_link).setStretch(2,1)
        self.role_hint = caption()
        self.role_hint.setWordWrap(True)
        box.addWidget(self.role_hint)
        row(box,self.english,self.cut,self.duplex,None,self.paper,self.up,self.quality)
        row(box,self.previous,self.sheet,self.next,self.shrink,self.percent,self.enlarge,self.fit,self.save).setStretch(1,1)
        self.help = caption()
        self.help.setWordWrap(True)
        box.addWidget(self.split,1)
        row(box,self.help,self.summary).setStretch(0,1)
        self.layouts = {}
        self.pages = {}
        self.logical = 0
        self.key = None
        for field in (self.revision,self.paper,self.up,self.quality,self.english):
            signal = field.toggled if field==self.english else field.currentIndexChanged
            signal.connect(guarded(self,self.refresh))
        self.role.currentIndexChanged.connect(guarded(self,self.switch_role))
        self.cut.toggled.connect(lambda value:self.preference('cut',value))
        self.duplex.toggled.connect(lambda value:self.preference('duplex',value))
        self.sheet.currentIndexChanged.connect(self.show_sheet)
        self.options()

    def command(self,name,label,key,callback):
        control = tool(name,label)
        control.clicked.connect(guarded(self,callback))
        shortcut = QShortcut(QKeySequence(key),self,activated=control.click,context=Qt.WidgetWithChildrenShortcut)
        control.setToolTip(label+'  ·  '+shortcut.key().toString(QKeySequence.NativeText))
        return control

    def preference(self,name,value):
        if name=='cut':
            self.cut_preference = value
        else:
            self.duplex_preference = value
        if self.settings is not None:
            self.settings.setValue('handouts/'+name,value)
        guarded(self,self.refresh)()

    def options(self):
        multi = self.up.currentData()>1
        self.cut.setVisible(multi)
        self.duplex.setVisible(multi)
        self.cut.setEnabled(multi)
        with QSignalBlocker(self.cut),QSignalBlocker(self.duplex):
            self.cut.setChecked(multi and self.cut_preference)
            self.duplex.setEnabled(multi)
            self.duplex.setChecked(multi and self.duplex_preference)

    def refresh(self):
        self.options()
        self.save.setEnabled(False)
        self.data = None
        self.viewer.clear()
        self.sheet.clear()
        self.summary.clear()
        self.help.clear()
        self.layouts.clear()
        self.pages.clear()
        rid = self.revision.currentData()
        mid = self.window.meetings.currentData()
        meeting = self.meeting_info = schedules(self.window.db,rid).get(mid) if rid and mid else None
        label = (meeting.label(current_language()=='en') if meeting else
                 tr('Choisissez une séance pour cette édition.','Select a meeting for this edition.') if rid else '')
        self.meeting.setText(label if len(label)<61 else label[:58]+'…')
        self.meeting.setToolTip(label)
        self.role_hint.clear()
        if rid!=self.key:
            self.logical = 0
            self.key = rid
        with QSignalBlocker(self.tree):
            self.tree.clear()
        if not rid:
            self.viewer.clear(tr('Publiez une leçon pour préparer les fiches.',
                                 'Publish a lesson to prepare handouts.'))
            self.navigation()
            return
        packet = self.window.lessons.frozen(rid)
        for role in pdf.ROLES:
            layout = pdf.plan(packet,role,self.up.currentData(),self.cut.isChecked(),self.english.isChecked(),
                              duplex=self.duplex.isChecked(),meeting=meeting)
            self.layouts[role] = layout
            parent = QTreeWidgetItem(self.tree,[kind_name(role)])
            parent.setData(0,Qt.UserRole,(role,0))
            labels = {num:title for title,num,_ in layout.bookmarks}
            labels[0] = tr('Couverture','Cover')
            for i,page in enumerate(layout.pages):
                label = labels.get(i,page.heading)
                item = QTreeWidgetItem(parent,[f'{i+1:02}  {label}'])
                item.setData(0,Qt.UserRole,(role,i))
                item.setToolTip(0,item.text(0))
                self.pages[role,i] = item
        self.switch_role(self.logical or 0)
        self.help.setText(pdf.print_instructions(layout.up,layout.duplex,current_language()=='en') if layout.cut else
                          tr('Flèches pour naviguer · Molette ou pincement pour zoomer · Glisser pour déplacer',
                             'Arrows to turn pages · Wheel or pinch to zoom · Drag to pan'))
        published = [x['id'] for step in packet['steps'] for x in step['items'] if x['role']=='handout']
        if published!=self.window.handout_ids:
            self.help.setText(tr('La fiche du brouillon diffère de cette édition. Publiez pour imprimer les modifications.',
                                 'This edition differs from the draft student handout. Publish to print your changes.')
                              +'\n'+self.help.text())

    def select_content(self,item,previous):
        if not item:
            return
        role,n = item.data(0,Qt.UserRole)
        if not item.parent():
            item.setExpanded(True)
        if self.role.currentData()!=role or n==0:
            self.viewer.set_zoom(1)
        if self.role.currentData()!=role:
            with QSignalBlocker(self.role):
                self.role.setCurrentIndex(self.role.findData(role))
            self.switch_role(n)
        else:
            self.go_to(n)

    def switch_role(self,n=0):
        role = self.role.currentData()
        if role not in self.layouts:
            return
        self.save.setEnabled(False)
        self.role_hint.setText(tr(*{
            'participant': ('Participant · Envoyez cette fiche à tout le groupe. Les binômes inversent les rôles.',
                            'Participant · Send this handout to everyone. Partners take turns speaking and listening.'),
            'animator': ('Animateur · Dossier privé avec les consignes à révéler en séance, les conseils et les réponses.',
                         'Animator · Keep this packet private. It includes live cues, teaching notes and answers.'),
        }[role]))
        layout = self.layouts[role]
        self.data = pdf.render(layout,self.paper.currentData(),self.quality.currentData())
        self.count = len(layout.pages)
        self.summary.setText(f'{self.count} pages  ·  {len(self.data)/1000:.0f} kB')
        with QSignalBlocker(self.sheet):
            self.sheet.clear()
            for i,numbers in enumerate(layout.sheets,1):
                slots = '  '.join(str(x+1) if x is not None else '–' for x in numbers)
                number = (i+1)//2 if layout.duplex else i
                side = ''
                if layout.duplex:
                    side = tr(' recto',' front') if i % 2 else tr(' verso',' back')
                self.sheet.addItem(tr('Feuille ','Sheet ')+str(number)+side+'   /   '+slots)
        self.go_to(min(n,self.count-1))
        self.save.setEnabled(True)

    def go_to(self,n):
        layout = self.layouts[self.role.currentData()]
        self.logical = n
        with QSignalBlocker(self.sheet):
            self.sheet.setCurrentIndex(next(i for i,side in enumerate(layout.sheets) if n in side))
        self.show_sheet()

    def turn(self,delta):
        i = self.sheet.currentIndex()+delta
        if 0<=i<self.sheet.count():
            self.sheet.setCurrentIndex(i)

    def navigation(self):
        index = self.sheet.currentIndex()
        self.previous.setEnabled(index>0)
        self.next.setEnabled(0<=index<self.sheet.count()-1)
        for control in (self.shrink,self.enlarge,self.fit):
            control.setEnabled(bool(self.data))

    def show_sheet(self):
        i = self.sheet.currentIndex()
        if not self.data or i<0:
            return
        role = self.role.currentData()
        layout = self.layouts[role]
        side = layout.sheets[i]
        if self.logical not in side:
            self.logical = next((n for n in side if n is not None),None)
        slot = side.index(self.logical) if self.logical is not None else None
        up = 1 if self.logical==0 and not layout.cut else layout.up
        self.viewer.display(self.data,i,slot,up)
        self.navigation()
        if self.logical is None:
            return
        item = self.pages[role,self.logical]
        with QSignalBlocker(self.tree):
            item.parent().setExpanded(True)
            self.tree.setCurrentItem(item)
            self.tree.scrollToItem(item)
        cols = min(up,2)
        rows = up//cols
        self.viewer.ensureVisible(round((slot%cols+.5)*self.image.width()/cols),
                                  round((slot//cols+.5)*self.image.height()/rows),
                                  self.viewer.viewport().width()//2,self.viewer.viewport().height()//2)

    def write(self):
        if not self.meeting_info:
            self.window.tabs.setCurrentWidget(self.window.journal)
            self.window.statusBar().showMessage(tr('Choisissez ou planifiez la séance avant l’export.',
                                                    'Select or schedule a meeting before exporting.'))
            return
        if self.meeting_info.pending and QMessageBox.question(self,'Missions',tr(
                'Le lieu reste à confirmer. Exporter la fiche avec « À confirmer » ?',
                'The location is missing. Export with “To be confirmed” on the cover?'),
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        name = datetime.now().strftime('missions-'+self.role.currentData()+'-%Y%m%d-%H%M%S.pdf')
        path,_ = QFileDialog.getSaveFileName(self,'PDF',str(ROOT/'exports'/name),'PDF (*.pdf)')
        if path:
            path = Path(path)
            if path.suffix.lower()!='.pdf':
                raise ValueError('PDF · .pdf')
            pdf.export(path,self.data)
            show_export(self,path,self.count)
