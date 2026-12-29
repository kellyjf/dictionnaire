"""Offline editor for the first Missions course, agenda and meeting journal."""
from datetime import datetime
from dataclasses import replace
import json
from pathlib import Path

from PyQt5.QtCore import Qt, QSettings, QSignalBlocker
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QSpinBox, QSplitter,
    QSizePolicy, QTabWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)

from desktop_style import THEME, TOOLBAR, caption, icon, tool
from interface_language import current_language
from mission_activity import GUIDES, apply_choice, missing, needs
from mission_activity_dialog import ActivityEditor, ActivityPreview, ResourceGuide, guidance
from mission_catalog import resolve
from mission_lessons import Lessons, Selection, Step, check_prompt, move
from mission_pilot import classroom_text, install_pilot, live_cue
from mission_planning import (ACTIVITIES, HandoutItem, ORIGIN as PLANNER, REVIEW, WELCOME, CLOSING, FREE,
                              before_closing, draft_times)
from mission_schedule import schedules
from mission_topics import REVIEW_KINDS
from mission_workshop import ConnectorWorkshop
from mission_views import (Explorer, Proof, RelatedPane, button, check_resource, combo, delete_note, explain, guarded, kind_name,
                           row, table, tr)
from missions_source import digest


def form(parent,title,fields):
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    box = QFormLayout(dialog)
    for name,control in fields:
        box.addRow(name,control)
    buttons = QDialogButtonBox(QDialogButtonBox.Cancel|QDialogButtonBox.Ok)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    box.addRow(buttons)
    dialog.resize(590,dialog.sizeHint().height())
    accepted = dialog.exec_()
    dialog.deleteLater()
    return accepted


def spin(value, high=360, low=1):
    field = QSpinBox()
    field.setRange(low,high)
    field.setValue(value)
    return field


def choices(field, items, select=None):
    with QSignalBlocker(field):
        field.clear()
        for value,label in items:
            field.addItem(label,value)
        if select is not None and field.findData(select)>=0:
            field.setCurrentIndex(field.findData(select))


def short_text(value=''):
    edit = QPlainTextEdit(value)
    edit.setMaximumHeight(90)
    return edit


class Missions(QMainWindow):
    def __init__(self, db, settings=None, speak=None, silence=None):
        super().__init__()
        self.db = db
        required = settings.value('requireReview',False,type=bool) if settings is not None else False
        self.lessons = Lessons(db,require_review=required)
        self.ids = install_pilot(db)
        self.settings = settings
        self.speak = speak
        self.dialogue = None
        self.console = None
        self.setWindowTitle(tr('Missions · Préparer un cours','Missions · Plan a course'))
        self.setStyleSheet(THEME)
        self.resize(1120,740)
        self.setMinimumSize(800,560)
        self.current = None
        self.next_expression = None
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self.courses,self.lessons_box = combo(),combo()
        self.courses.setMinimumWidth(138)
        self.lessons_box.setMinimumWidth(195)
        self.courses.currentIndexChanged.connect(self.load_plan)
        self.lessons_box.currentIndexChanged.connect(self.load_lesson)
        self.workshop = ConnectorWorkshop(db, speak, silence)
        self.workshop.require_review = required
        self.workshop.show_builder()
        self.explorer = Explorer(self)
        self.proof = Proof(self,settings)
        self.agenda = self.make_agenda()
        self.journal = self.make_journal()
        menu = self.menuBar().addMenu('Missions')
        for view, name, label in (
                (self.explorer,'search',tr('Explorer','Explorer')),
                (self.agenda,'cards',tr('Leçon','Lesson')),
                (self.journal,'history',tr('Séance et journal','Meeting and journal')),
                (self.proof,'book',tr('Fiches PDF','Handouts')),
                (self.workshop,'pairs',tr('Atelier','Workshop'))):
            i = self.tabs.addTab(view,icon(name),label)
            action = menu.addAction(label,lambda checked=False,n=i:self.tabs.setCurrentIndex(n))
            action.setShortcut(f'Ctrl+{i+1}')
            help_text = {
                self.explorer: tr('Chercher des missions et leurs ressources.','Find speaking goals and related material.'),
                self.agenda: tr('Modifier les activités et les minutes du brouillon.','Edit the activities and timing of the draft.'),
                self.journal: tr('Animer une édition publiée et prendre des notes privées.','Run a published lesson and keep private notes.'),
                self.proof: tr('Prévisualiser et imprimer une édition publiée.','Preview and print a published edition.'),
                self.workshop: tr('Essayer des connecteurs en privé.','Try connectors privately.')}[view]
            self.tabs.setTabToolTip(i, help_text+'  ·  '+action.shortcut().toString(QKeySequence.NativeText))
            action.setStatusTip(help_text)
        bar = self.addToolBar('Missions')
        bar.setStyleSheet(TOOLBAR)
        bar.setMovable(False)
        for field,label,hint in (
                (self.courses,tr('Cours','Course'),tr('Un cours réunit plusieurs leçons.','A course groups lessons in teaching order.')),
                (self.lessons_box,tr('Leçon','Lesson'),tr('Une leçon organise les activités pour travailler une ou plusieurs missions.',
                                                          'A lesson is a timed agenda for practising one or more speaking goals.'))):
            field.setAccessibleName(label)
            field.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
            field.setToolTip(hint)
            field.setStatusTip(hint)
            bar.addWidget(caption('  '+label+' '))
            bar.addWidget(field)
        menu.addSeparator()
        self.console_action = menu.addAction(tr('Console de séance', 'Meeting console'),
                                             guarded(self, self.open_console))
        self.console_action.setShortcut('Ctrl+7')
        preferences = menu.addMenu(tr('Préférences','Preferences'))
        self.require_review = preferences.addAction(tr('Exiger la vérification des textes et des droits',
                                                       'Require text and rights review'))
        self.require_review.setCheckable(True)
        self.require_review.setChecked(required)
        self.require_review.setStatusTip(tr('Afficher les états des ressources et la liste de contrôle avant publication.',
                                            'Show resource statuses and require the checklist before publishing.'))
        self.require_review.toggled.connect(self.change_review)
        practice = self.menuBar().addMenu(tr('Entraînement privé','Private practice'))
        practice.setToolTipsVisible(True)
        menu.setToolTipsVisible(True)
        for name,label,callback,shortcut in (
                ('plus',tr('Nouvelle leçon…','New lesson…'),self.new_lesson,'Ctrl+N'),
                ('chat',tr('Répéter une conversation…','Rehearse a conversation…'),self.open_dialogue,'Ctrl+6'),
                ('back',tr('Leçon plus tôt','Move lesson earlier'),lambda:self.shift_lesson(-1),'Ctrl+Shift+Up'),
                ('next',tr('Leçon plus tard','Move lesson later'),lambda:self.shift_lesson(1),'Ctrl+Shift+Down'),
                ('refresh',tr('Recharger','Reload'),self.reload,'Ctrl+R'),
                ('history',tr('Retour de recherche','Search history'),self.explorer.previous,'Alt+Left'),
                ('edit',tr('Modifier l’activité','Edit activity'),self.edit_step,'Ctrl+E'),
                ('pairs',tr('Choisir les ressources…','Choose resources…'),self.choose_resources,'Ctrl+Shift+G'),
                ('cards',tr('Aperçu de l’activité…','Preview activity…'),self.preview_activity,'Ctrl+Shift+P'),
                ('book',tr('Voir les fiches','Show handouts'),lambda:self.tabs.setCurrentWidget(self.proof),'Ctrl+P'),
                ('search','Expressions…',self.browse_expressions,'Ctrl+Shift+E'),
                ('learn',tr('Aide','Help'),self.lesson_help,'Ctrl+F1')):
            action = (practice if name=='chat' else menu).addAction(icon(name),label,guarded(self,callback))
            action.setShortcut(shortcut)
            hint = {
                'plus':tr('Choisir des missions et prévisualiser les activités avant de créer un brouillon.',
                          'Choose speaking goals and preview the activities before creating a draft.'),
                'chat':tr('Essayer un dialogue en privé sans modifier la leçon.','Try a dialogue privately without changing the lesson.'),
                'search':self.explorer.expressions.toolTip(),
                'learn':tr('Comprendre les missions, les leçons et les fiches.','How missions, lessons and handouts fit together.'),
            }.get(name,label)+'  ·  '+action.shortcut().toString(QKeySequence.NativeText)
            action.setToolTip(hint)
            action.setStatusTip(hint)
            if name in ('pairs','cards'):
                control = self.choose if name=='pairs' else self.preview
                action.setEnabled(control.isEnabled())
                control.setToolTip(control.toolTip()+'  ·  '+action.shortcut().toString(QKeySequence.NativeText))
                control.command = action
            if name in ('plus','learn'):
                bar.addAction(action)
                tool = bar.widgetForAction(action)
                tool.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
                tool.setToolTip(hint)
                tool.setStatusTip(hint)
                if name=='plus':
                    tool.setIcon(icon('plus','#ffffff'))
                    tool.setStyleSheet('QToolButton {background:#116d65;color:white;font-weight:bold;padding:7px}')
        self.statusBar().setStyleSheet('QStatusBar {background:#e7eff1; padding:4px; color:#415365}')
        self.tabs.currentChanged.connect(self.on_tab)
        self.load_courses(settings.value('lastCourse') if settings else None,
                          settings.value('lastLesson') if settings else None)

    def change_review(self, required):
        self.lessons.require_review = self.workshop.require_review = required
        if self.settings is not None:
            self.settings.setValue('requireReview',required)
        self.explorer.review_controls()
        self.resource_check.setVisible(required)
        self.show_items()
        if self.workshop.groups:
            self.workshop.refresh()

    @property
    def course(self):
        return self.courses.currentData()

    def open_dialogue(self, key='15.1'):
        from mission_dialogue import Dialogue
        from mission_scenes import conversations
        if not self.dialogue:
            self.dialogue = Dialogue(conversations(self.db), key, self.speak, self)
            self.dialogue.setAttribute(Qt.WA_DeleteOnClose)
            self.dialogue.finished.connect(self.dialogue_closed)
            self.dialogue.open()

    def dialogue_closed(self):
        self.dialogue = None

    def closeEvent(self, event):
        if self.console and not self.console.close():
            event.ignore()
            return
        if self.workshop.recorder:
            self.workshop.recorder.close()
        if self.dialogue and not self.dialogue.close():
            event.ignore()
            return
        super().closeEvent(event)

    @property
    def lesson(self):
        return self.lessons_box.currentData()

    def reload(self):
        self.load_courses(self.course,self.lesson)

    def load_courses(self, course=None, lesson=None):
        self.refresh_templates()
        choices(self.courses,self.db.execute('SELECT id,title FROM lm_course ORDER BY rowid DESC'),course)
        self.load_plan(lesson=lesson)

    def load_plan(self, *args, lesson=None):
        self.plan = self.lessons.plan(self.course)
        choices(self.lessons_box,self.plan,lesson)
        self.load_lesson()

    def load_lesson(self):
        for field in (self.courses,self.lessons_box):
            field.setToolTip(field.currentText()+'  ·  '+field.statusTip())
        self.current = self.lessons.draft(self.lesson) if self.lesson else None
        if self.current and self.settings is not None:
            self.settings.setValue('lastCourse',self.course)
            self.settings.setValue('lastLesson',self.lesson)
        self.agenda.setEnabled(bool(self.current))
        self.journal.setEnabled(bool(self.current))
        self.proof.data = None
        revisions = self.db.execute("""SELECT id,number FROM lm_revision WHERE lesson_id=?
            AND status='published' ORDER BY number DESC""",(self.lesson,)).fetchall()
        choices(self.proof.revision,[(rid,tr('Édition ','Edition ')+str(n)) for rid,n in revisions])
        self.show_steps()
        self.refresh_journal()
        self.on_tab()

    def on_tab(self):
        if self.tabs.currentWidget()==self.explorer:
            scroll = self.explorer.results.verticalScrollBar()
            value = scroll.value()
            self.explorer.fill(self.explorer.selected())
            scroll.setValue(value)
        if self.tabs.currentWidget() == self.workshop:
            self.statusBar().showMessage(tr(
                'Atelier privé   ·   Vos essais ne modifient pas la leçon.',
                'Private workshop   ·   Your practice leaves the lesson unchanged.'))
            return
        if self.tabs.currentWidget()==self.proof:
            self.proof.refresh()
        self.statusBar().showMessage(
            (tr('Cours hors ligne','Offline course')+'   ·   '+self.lessons_box.currentText()) if self.current
            else tr('Choisissez Nouvelle leçon pour créer un cours.', 'Choose New lesson to start a course.'))

    def lesson_help(self):
        QMessageBox.information(self,tr('Préparer une leçon','Planning a lesson'),tr(
            'Un cours réunit des leçons. Une leçon est une suite d’activités chronométrées. '
            'Une mission est un objectif oral, par exemple demander de l’aide. Le contexte regroupe les missions proches.\n\n'
            'Nouvelle leçon propose des activités et une révision à partir de vos choix. '
            'Dans Leçon, sélectionnez une activité, choisissez ses ressources et vérifiez les deux fiches dans Aperçu de l’activité. '
            'Dans Leçon, ouvrez Fiche élève pour choisir les expressions et points de langue communs à tous les participants. '
            'Publiez une édition locale pour les fiches et la séance.\n\n'
            'Dans l’explorateur, sélectionnez une ressource puis une activité proposée pour les ajouter ensemble. '
            'L’atelier permet de répéter une construction en privé sans modifier la leçon.',
            'A course groups lessons. A lesson is a timed agenda of activities. A mission is a speaking goal, '
            'such as asking for help. A context groups related goals.\n\n'
            'New lesson suggests activities and a language review. In Lesson, select an activity, choose its resources '
            'and check both handouts with Preview activity. Open Student handout to choose '
            'expressions and language points for all participants. Publish a local edition for handouts and meetings.\n\n'
            'In Explorer, highlight a resource and choose a suggested activity to add both together. '
            'Workshop lets you practise a connector privately without changing the lesson.'))

    def browse_expressions(self):
        from mission_expression_browser import ExpressionBrowser
        from mission_expressions import expressions
        browser = ExpressionBrowser(self,expressions(self.db),self.next_expression,
                                    self.lessons_box.currentText() if self.current else None)
        accepted = browser.exec_()
        chosen = browser.chosen
        current = browser.for_lesson and browser.for_lesson.isChecked()
        browser.deleteLater()
        if accepted and chosen and current:
            self.language_review([HandoutItem.phrase(chosen)])
        elif accepted and chosen:
            self.next_expression = chosen
            self.statusBar().showMessage(tr('Prochaine leçon · ','Next lesson · ')+self.next_expression.phrase)
            self.explorer.expressions.setText('Expressions ✓')

    def new_lesson(self):
        from mission_planner import Planner
        dialog = Planner(self)
        if dialog.exec_():
            cid,lid = dialog.created
            if dialog.proposal:
                self.explorer.checked.difference_update(dialog.used)
                self.next_expression = None
                self.explorer.expressions.setText('Expressions…')
            self.load_courses(cid,lid)
            self.tabs.setCurrentWidget(self.agenda)
        dialog.deleteLater()

    def refresh_templates(self):
        self.explorer.refresh_types()
        choices(self.template,[(item.id,item.label(current_language()))
                for item in self.explorer.catalog.items.values() if item.kind=='activity'
                and item.id not in (REVIEW,WELCOME,CLOSING)],
                self.template.currentData())

    def shift_lesson(self,direction):
        i = self.lessons_box.currentIndex()
        if i<0 or not 0<=i+direction<len(self.plan):
            return
        before = [lid for lid,title in self.plan]
        after = before[:]
        after.insert(i+direction,after.pop(i))
        self.lessons.reorder(self.course,before,after)
        self.load_plan(lesson=self.lesson)

    def make_agenda(self):
        view = QWidget()
        box = QVBoxLayout(view)
        review = self.handout_button = button(self,'',self.language_review)
        explain(review,'Ajouter ou modifier les points de langue, l’expression et les 5 à 10 minutes de discussion.',
                'Choose expressions, difficulties, nuances and grammar points for the participant handout and set discussion time.')
        guide = caption(tr('Brouillon · Ajustez les activités, puis publiez pour imprimer ou animer.',
                           'Draft · Edit the activities, then publish for handouts or a meeting.'))
        guide.setWordWrap(True)
        self.host = button(self,tr('Accueil et bilan…','Add host activities…'),self.add_host)
        row(box,guide,self.host,review).setStretch(0,1)
        self.total = QLabel()
        self.template = combo()
        self.template.setMinimumWidth(234)
        self.peek = tool('book',tr('Aperçu du modèle avant ajout','Preview the template before adding it'))
        self.peek.clicked.connect(guarded(self,self.preview_template))
        add = button(self,tr('Ajouter','Append'),self.append_step,'plus')
        publish = button(self,tr('Publier…','Publish…'),self.publish,'book',True)
        explain(add,'Insérer l’activité avant la conversation libre et le bilan.',
                'Insert the activity before free conversation and the closing.')
        explain(publish,'Figer une édition locale pour les fiches et la séance.',
                'Save a fixed local edition for handouts and meetings. The draft remains editable.')
        row(box,self.template,self.peek,add,None,self.total,publish)
        self.steps = table([tr('Début','Start'),tr('Activité','Activity'),'Min',tr('Liens','Links')],1)
        for n in (0,2,3):
            self.steps.setColumnWidth(n,62)
        self.steps.currentCellChanged.connect(self.show_items)
        self.steps.cellDoubleClicked.connect(guarded(self,self.edit_step))
        right = QWidget()
        details = QVBoxLayout(right)
        details.setContentsMargins(4,0,0,0)
        self.prompt = QTextBrowser()
        self.items = QListWidget()
        self.items.setWordWrap(True)
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.items.itemDoubleClicked.connect(guarded(self,self.review_pick))
        self.draft_note = button(self,tr('Note privée…','Private note…'),self.activity_note,'edit')
        explain(self.draft_note,'Voir, modifier ou effacer la note de préparation de cette activité.',
                'View, edit or delete the private planning note for this activity.')
        details.addWidget(self.prompt,1)
        self.find_links = button(self,tr('Voir les liens','Find links'),self.find_pick)
        self.view_source = button(self,tr('Voir la source','View source'),self.source_pick)
        explain(self.find_links,'Voir les liens de cette ressource sans modifier la leçon.',
                'See related resources here and choose one to add to this activity.')
        explain(self.view_source,'Lire le texte et sa provenance.','Read the selected resource and its source.')
        row(details,caption(tr('Ressources','Resources')),None,self.find_links,self.view_source)
        self.guide_text = caption()
        self.guide_text.setWordWrap(True)
        self.choose = button(self,tr('Choisir…','Choose…'),self.choose_resources,'plus')
        explain(self.choose,'Choisir les ressources de cette activité. Les suggestions sont facultatives.',
                'Choose resources for this activity. Follow the suggestions or adapt the directions.')
        row(details,self.guide_text,self.choose).setStretch(0,1)
        details.addWidget(self.items,1)
        check = button(self,tr('Texte et droits','Text and rights'),self.review_pick,'edit')
        self.resource_check = check
        check.setVisible(self.lessons.require_review)
        explain(check,'Vérifier le texte et la permission de le distribuer.',
                'Check the wording and permission to distribute this resource.')
        unlink = button(self,tr('Retirer','Unlink'),self.unlink,'minus')
        explain(unlink,'Retirer cette ressource de cette activité uniquement.',
                'Remove this resource from this activity only.')
        self.resource_actions = (self.find_links,self.view_source,check,unlink)
        self.items.currentItemChanged.connect(self.enable_resource_actions)
        self.enable_resource_actions(None)
        row(details,check,unlink,self.draft_note)
        split = QSplitter()
        self.activity_links = RelatedPane(self,self.steps,self.explorer.catalog)
        split.addWidget(self.activity_links)
        split.addWidget(right)
        split.setSizes([455,490])
        box.addWidget(split,1)
        up = button(self,tr('Monter','Up'),lambda:self.shift(-1))
        down = button(self,tr('Descendre','Down'),lambda:self.shift(1))
        up.setShortcut('Alt+Up')
        down.setShortcut('Alt+Down')
        self.preview = button(self,tr('Aperçu de l’activité','Preview activity'),self.preview_activity,'book')
        explain(self.preview,'Vérifier les fiches participant et animateur du brouillon sans publier.',
                'See the participant and animator pages for this draft activity before publishing.')
        row(box,up,down,button(self,tr('Modifier','Edit'),self.edit_step,'edit'),
            button(self,tr('Retirer','Remove'),self.remove_step,'minus'),
            button(self,tr('Transférer 5 min','Move 5 min'),self.transfer),None,self.preview)
        return view

    def language_review(self, additions=()):
        from mission_planner import ReviewEditor
        dialog = ReviewEditor(self,additions)
        saved = dialog.exec_()
        dialog.deleteLater()
        if saved:
            self.tabs.setCurrentWidget(self.agenda)
            self.statusBar().showMessage(tr('Fiche enregistrée dans le brouillon. Publiez pour actualiser les PDF.',
                                            'Handout saved to draft. Publish to update the PDFs.'))
        return saved

    def show_steps(self,index=0):
        self.explorer.catalog.refresh()
        self.steps.clearContents()
        self.steps.setRowCount(0)
        self.prompt.clear()
        self.items.clear()
        self.total.clear()
        self.host.setVisible(bool(self.current and not any(s.activity_id==WELCOME for s in self.current.steps)))
        self.explorer.update_selection()
        self.handout_ids = []
        if self.current:
            for pick in self.current.selections:
                r = self.explorer.catalog.items.get(pick.resource_id)
                if (pick.role=='prompt' and r and r.kind in REVIEW_KINDS
                        and self.current.steps[pick.position-1].activity_id==REVIEW):
                    self.handout_ids.append(r.id)
        self.handout_button.setText(tr('Fiche élève','Student handout')+f' ({len(self.handout_ids)})…')
        self.show_items()
        if not self.current:
            return
        elapsed = 0
        self.steps.setRowCount(len(self.current.steps))
        for i,step in enumerate(self.current.steps):
            try:
                activity = resolve(self.db,step.activity_id)
                title = activity.label(current_language())
                mission = next((self.explorer.catalog.items[p.resource_id] for p in self.current.selections
                                if p.position==i+1 and p.resource_id in self.explorer.catalog.items
                                and self.explorer.catalog.items[p.resource_id].kind=='mission'),None)
                if mission and activity.key=='round':
                    title = mission.key+' · '+mission.label(current_language())
            except ValueError:
                title = tr('Indisponible','Unavailable')
            picks = [p for p in self.current.selections if p.position==i+1]
            catalog = self.explorer.catalog
            guide = needs(catalog.items.get(step.activity_id))
            gaps = missing(guide,picks,catalog)
            count = str(len(picks))+('  !' if gaps else '')
            for col,value in enumerate([f'{elapsed:02d}',title,step.minutes,count]):
                item = QTableWidgetItem(str(value))
                item.setToolTip(str(value))
                if col==3 and gaps:
                    item.setToolTip(guidance(guide,picks,catalog))
                    item.setForeground(Qt.darkRed)
                self.steps.setItem(i,col,item)
            elapsed += step.minutes
        limit, = self.db.execute('SELECT minutes FROM lm_lesson WHERE id=?',(self.lesson,)).fetchone()
        self.overrun = elapsed>limit
        self.total.setStyleSheet('font:bold 16px Helvetica; color:'+('#A04020' if self.overrun else '#12655f'))
        self.total.setText(f'{elapsed} / {limit} min')
        if self.current.steps:
            self.steps.setCurrentCell(min(index,len(self.current.steps)-1),1)

    def show_items(self):
        self.items.clear()
        self.prompt.clear()
        i = self.steps.currentRow()
        active = bool(self.current and 0<=i<len(self.current.steps))
        catalog = self.explorer.catalog
        guide = needs(catalog.items.get(self.current.steps[i].activity_id)) if active else ()
        self.draft_note.setEnabled(active)
        for control,enabled in ((self.preview,active),(self.choose,bool(guide))):
            control.setEnabled(enabled)
            if hasattr(control,'command'):
                control.command.setEnabled(enabled)
        self.choose.setVisible(bool(guide))
        self.guide_text.clear()
        if not active:
            return
        s = self.current.steps[i]
        picks = [p for p in self.current.selections if p.position==i+1]
        self.guide_text.setText(guidance(guide,picks,catalog))
        self.guide_text.setStyleSheet('color:#96451e;font-weight:bold' if missing(guide,picks,catalog) else '')
        note = (tr('Note privée','Private note')+'\n'+s.notes+'\n\n') if s.notes else ''
        host = ''
        if s.activity_id in (WELCOME,CLOSING):
            cue = tr(*ACTIVITIES['welcome' if s.activity_id==WELCOME else 'closing'][3])
            host = tr('Animation','Host')+'  ·  '+cue+'\n\n'
        self.prompt.setPlainText(note+host+s.prompt+'\n\n'+s.prompt_en)
        for pick in picks:
            try:
                r = resolve(self.db,pick.resource_id)
                kind = r.kind if pick.role=='prompt' and r.kind in REVIEW_KINDS else pick.role
                label = r.label(current_language())
                if r.kind=='example':
                    label = r.fr
                elif r.kind=='use' and label!=r.fr:
                    label = r.fr+' · '+label
                elif pick.role=='partner':
                    label = tr(*live_cue(r.fr,r.en)) or r.fr
                mark = ('✓  ' if r.eligible else '○  ') if self.lessons.require_review else ''
                name = mark+kind_name(kind)+'  ·  '+label
            except ValueError:
                name = tr('Indisponible','Unavailable')+' · '+pick.resource_id
            item = QListWidgetItem(name,self.items)
            item.setToolTip(name)
            item.setData(Qt.UserRole,pick)
        self.items.setCurrentRow(0)

    def choose_resources(self):
        if self.current.steps[self.steps.currentRow()].activity_id==REVIEW:
            self.language_review()
            return
        dialog = ResourceGuide(self)
        dialog.exec_()
        dialog.deleteLater()

    def preview_template(self):
        if self.template.currentData():
            self.preview_activity(template=self.template.currentData())

    def preview_activity(self, *, template=None, parent=None):
        if not self.current:
            return
        self.lessons.check(self.current)
        if template:
            minutes,text = self.db.execute('SELECT minutes,steps_json FROM lm_activity WHERE resource_id=?',
                                           (template,)).fetchone()
            extra = self.lessons.free_questions(self.lesson,self.current.id,self.current.steps) if template==FREE else ''
            step = Step(template,minutes,*(classroom_text(line)+extra for line in json.loads(text)))
            picks = []
            position = before_closing(self.current.steps)+1
            label = tr('Modèle avant ajout','Template before adding')
        else:
            position = self.steps.currentRow()+1
            if not position:
                return
            step = self.current.steps[position-1]
            picks = [p for p in self.current.selections if p.position==position]
            label = tr('Aperçu privé du brouillon','Private draft preview')
        content = self.lessons.activity_content(step,picks,for_review=True)
        catalog = self.explorer.catalog
        catalog.refresh()
        info = guidance(needs(catalog.items.get(step.activity_id)),picks,catalog)
        dialog = ActivityPreview(parent or self,content,position,self.proof.english.isChecked(),label+'  ·  '+info)
        dialog.exec_()
        dialog.deleteLater()

    def save(self, steps, selections, i, *, cue=None):
        self.current = self.lessons.save_draft(self.current,steps,selections,cue=cue)
        if cue is not None:
            self.refresh_templates()
        self.show_steps(i)
        self.statusBar().showMessage(tr('Brouillon enregistré','Draft saved')+f'  ·  v{self.current.version}')

    def choose_activity(self,choice,*,preview=False):
        catalog = self.explorer.catalog
        if preview:
            self.lessons.check(self.current)
            steps,selections,position = choice.prepare(self.current)
            picks = [p for p in selections if p.position==position]
            origin,key = choice.template
            template = key if origin==PLANNER and not choice.existing else None
            packet = self.lessons.activity_content(steps[position-1],picks,for_review=True,
                                                  preview_template=template)
            info = guidance(GUIDES[choice.template],picks,catalog)
            dialog = ActivityPreview(self,packet,position,self.proof.english.isChecked(),info)
            dialog.exec_()
            dialog.deleteLater()
            return
        self.current,position = apply_choice(self.lessons,catalog,self.current,choice)
        self.refresh_templates()
        self.explorer.related_pane.dismiss()
        self.show_steps(position-1)
        self.tabs.setCurrentWidget(self.agenda)
        for i in range(self.items.count()):
            pick = self.items.item(i).data(Qt.UserRole)
            if pick.resource_id==choice.resource.id and pick.role==choice.need.role:
                self.items.setCurrentRow(i)
                break
        message = (tr('Déjà dans la leçon','Already in the lesson') if choice.linked else
                   tr('Ressource ajoutée','Resource attached') if choice.existing else
                   tr('Activité ajoutée avec la ressource','Activity added with resource'))
        self.statusBar().showMessage(message+' · '+tr(*choice.title)+' · '+self.total.text())

    def add_to_step(self,position,resources):
        picks = list(self.current.selections)
        for r,audience in resources:
            rid = r.id
            if not any((s.position,s.resource_id,s.role)==(position,rid,audience) for s in picks):
                picks.append(Selection(position,rid,audience,len(picks)))
        title = self.steps.item(position-1,1).text()
        if len(picks)>len(self.current.selections):
            self.save(self.current.steps,picks,position-1)
            self.statusBar().showMessage(tr('Ressource liée à ','Attached to ')+title)
        else:
            self.statusBar().showMessage(tr('Déjà lié à ','Already attached to ')+title)

    def append_step(self):
        rid = self.template.currentData()
        minutes,text = self.db.execute('SELECT minutes,steps_json FROM lm_activity WHERE resource_id=?',
                                       (rid,)).fetchone()
        steps = [*self.current.steps,Step(rid,minutes,*json.loads(text))]
        i = before_closing(self.current.steps)
        self.save(*move(steps,self.current.selections,len(steps),i+1),i)

    def add_host(self):
        free = QCheckBox(tr('Conversation libre · 30 min','Free conversation · 30 min'))
        free.setChecked(True)
        limit, = self.db.execute('SELECT minutes FROM lm_lesson WHERE id=?',(self.lesson,)).fetchone()
        info = QLabel(wordWrap=True)
        def describe():
            a,sizes,b,c = draft_times(limit,self.current.steps,free.isChecked())
            info.setText(tr('Accueil {} min · échange libre {} min · bilan {} min. Les activités actuelles seront ajustées à {} min au total.',
                            'Welcome {} min · free conversation {} min · closing {} min. Existing activities will be resized to {} min in total.').format(a,b,c,sum(sizes)))
        describe()
        free.toggled.connect(describe)
        if form(self,tr('Accueil et bilan','Host activities'),[('',info),('',free)]):
            self.current = self.lessons.add_host_steps(self.current,free.isChecked())
            self.refresh_templates()
            self.show_steps()
            return True
        return False

    def shift(self,delta):
        n = self.steps.currentRow()+1
        if n and 1<=n+delta<=len(self.current.steps):
            if any(self.current.steps[i-1].activity_id in (WELCOME,CLOSING) for i in (n,n+delta)):
                return
            self.save(*move(self.current.steps,self.current.selections,n,n+delta),n+delta-1)

    def remove_step(self):
        n = self.steps.currentRow()+1
        if n and self.current.steps[n-1].activity_id in (WELCOME,CLOSING):
            raise ValueError(tr('Gardez l’accueil et le bilan.','Keep the welcome and closing.'))
        if n and QMessageBox.question(self,'Missions',tr('Retirer cette activité et ses liens ?',
            'Remove this activity and its links?'))==QMessageBox.Yes:
            steps,picks = move(self.current.steps,self.current.selections,n,len(self.current.steps))
            self.save(steps[:-1],[p for p in picks if p.position<len(steps)],n-1)

    def review_pick(self):
        if not self.lessons.require_review:
            return self.source_pick()
        if self.items.currentItem():
            pick = self.items.currentItem().data(Qt.UserRole)
            check_resource(self,self.db,resolve(self.db,pick.resource_id))
            self.show_items()

    def enable_resource_actions(self,item):
        if hasattr(self,'activity_links'):
            self.activity_links.dismiss()
        for control in self.resource_actions:
            control.setEnabled(item is not None)

    def find_pick(self):
        pick = self.items.currentItem().data(Qt.UserRole)
        self.activity_links.show_links(pick.resource_id)

    def source_pick(self):
        self.explorer.source(self.items.currentItem().data(Qt.UserRole).resource_id)

    def unlink(self):
        if self.items.currentItem():
            pick = self.items.currentItem().data(Qt.UserRole)
            self.save(self.current.steps,[s for s in self.current.selections if s!=pick],pick.position-1)

    def edit_step(self):
        i = self.steps.currentRow()
        if i<0:
            return
        steps = list(self.current.steps)
        s = steps[i]
        pick = next((p for p in self.current.selections if p.position==i+1 and p.role=='partner'),None)
        original = ''
        if pick:
            r = resolve(self.db,pick.resource_id)
            original = live_cue(r.fr,r.en)[0]
        dialog = ActivityEditor(self,self.steps.item(i,1).text(),s,original)
        try:
            if dialog.exec_():
                steps[i] = replace(s,minutes=dialog.minutes.value(),prompt=dialog.prompt.toPlainText(),
                                   prompt_en=dialog.english.toPlainText(),notes=dialog.note.toPlainText())
                text = dialog.cue.toPlainText().strip()
                self.save(steps,self.current.selections,i,cue=(i+1,pick,text) if text!=original else None)
        finally:
            dialog.deleteLater()

    def activity_note(self):
        i = self.steps.currentRow()
        if i<0:
            return
        steps = list(self.current.steps)
        field = short_text(steps[i].notes)
        clear = button(self,tr('Effacer la note','Delete note'),field.clear)
        if form(self,tr('Note privée','Private note'),[('',field),('',clear)]):
            steps[i] = replace(steps[i],notes=field.toPlainText().strip())
            self.save(steps,self.current.selections,i)

    def step_choices(self,index):
        field = combo([(f'{n} · '+resolve(self.db,s.activity_id).label(current_language()),n)
                       for n,s in enumerate(self.current.steps,1)])
        field.setMinimumWidth(240)
        field.setCurrentIndex(max(0,min(index,field.count()-1)))
        return field

    def transfer(self):
        if len(self.current.steps)<2:
            return
        origin,target = self.step_choices(5),self.step_choices(3)
        for field,delta in ((origin,-5),(target,5)):
            for i,s in enumerate(self.current.steps):
                field.setItemText(i,f'{field.itemText(i)}   ·   {s.minutes} → {s.minutes+delta} min')
            field.setMinimumWidth(360)
        if form(self,tr('Transférer 5 minutes','Transfer 5 minutes'),
                [(tr('De','From'),origin),(tr('Vers','To'),target)]):
            a,b = origin.currentIndex(),target.currentIndex()
            steps = list(self.current.steps)
            if steps[a].minutes<=5 or a==b:
                raise ValueError(tr('Choisissez deux activités et laissez au moins une minute.',
                                    'Choose two activities and leave at least one minute.'))
            if ((steps[a].activity_id==REVIEW and steps[a].minutes<10) or
                    (steps[b].activity_id==REVIEW and steps[b].minutes>5)):
                raise ValueError(tr('Gardez 5 à 10 minutes pour les questions de langue.',
                                    'Keep 5 to 10 minutes for the language review.'))
            steps[a] = replace(steps[a],minutes=steps[a].minutes-5)
            steps[b] = replace(steps[b],minutes=steps[b].minutes+5)
            self.save(steps,self.current.selections,b)

    def publish(self):
        from mission_publication import Publication
        if not self.current.steps:
            raise ValueError(tr('Ajoutez une activité avant de publier.','Add an activity before publishing.'))
        if self.current.steps[0].activity_id!=WELCOME and not self.add_host():
            return
        if self.overrun and QMessageBox.question(self,'Missions',self.total.text()+' · '+
                tr('Accepter le dépassement ?','Accept overrun?'))!=QMessageBox.Yes:
            return
        draft = self.current
        packet = self.lessons.build(draft,allow_overrun=self.overrun,for_review=True)
        reviewed = ()
        if self.lessons.require_review:
            dialog = Publication(self,packet)
            try:
                if not dialog.exec_() or not dialog.master.isChecked():
                    return
                reviewed = dialog.originals
            finally:
                dialog.deleteLater()
        self.lessons.publish(draft,digest(packet),allow_overrun=self.overrun,reviewed=reviewed)
        self.load_lesson()
        with QSignalBlocker(self.proof.revision):
            self.proof.revision.setCurrentIndex(0)
        self.meetings.setCurrentIndex(self.meetings.findData(None))
        self.tabs.setCurrentWidget(self.proof)

    def make_journal(self):
        view = QWidget()
        box = QVBoxLayout(view)
        self.meetings = combo()
        self.meetings.setMinimumWidth(255)
        self.meetings.currentIndexChanged.connect(self.meeting_details)
        self.meet = button(self,tr('Démarrer','Start scheduled'),lambda:self.open_console(start=True))
        explain(self.meet,'Ouvrir la console et lancer le minuteur de la séance prévue.',
                'Open the console and start timing this scheduled meeting.')
        self.live = button(self,tr('Console','Meeting console'),self.open_console,'stats',True)
        self.live.setToolTip(tr('Console de séance','Meeting console') + '  ·  ' +
                             QKeySequence('Ctrl+7').toString(QKeySequence.NativeText))
        self.schedule = button(self,tr('Planifier…','Schedule…'),self.schedule_meeting)
        row(box,self.meetings,self.schedule).setStretch(0,1)
        self.meeting_hint = caption()
        self.meeting_hint.setWordWrap(True)
        row(box,self.meeting_hint,self.live,self.meet).setStretch(0,1)
        self.running = combo()
        self.running.setMinimumWidth(212)
        self.running.currentIndexChanged.connect(self.elapsed)
        self.seconds = spin(0,86400,0)
        self.seconds.setSuffix(' s')
        self.state = combo([(tr('Pause','Paused'),'paused'),(tr('Terminé','Done'),'done'),
                            (tr('Passé','Skipped'),'skipped')])
        self.record = button(self,tr('Enregistrer','Record'),lambda:self.save_time(False))
        self.end = button(self,tr('Clore','Close meeting'),lambda:self.save_time(True))
        row(box,self.running,caption(tr('Durée réelle','Actual time')),self.seconds,self.state,self.record,self.end)
        self.notes = QListWidget()
        self.notes.setWordWrap(True)
        self.notes.setAccessibleName(tr('Notes privées','Private notes'))
        self.notes.currentItemChanged.connect(self.select_note)
        self.notes.itemDoubleClicked.connect(guarded(self,self.edit_observation))
        self.edit_note = button(self,tr('Modifier…','Edit…'),self.edit_observation)
        self.delete_note = button(self,tr('Supprimer','Delete'),self.delete_observation)
        self.queue = QListWidget()
        self.queue.setWordWrap(True)
        self.queue.setAccessibleName(tr('À reprendre','Next time'))
        row(box,caption(tr('Notes privées','Private notes')),self.edit_note,self.delete_note,None,
            caption(tr('À reprendre','Next time')))
        split = QSplitter()
        split.addWidget(self.notes)
        split.addWidget(self.queue)
        box.addWidget(split,1)
        self.note = button(self,tr('Note anonyme','Anonymous note'),self.observe,'edit')
        self.promote = button(self,tr('Reformuler…','Rewrite for next time…'),self.promote_note,'next')
        self.take = button(self,tr('Ajouter la reprise au brouillon','Add follow-up to draft'),self.take_note,'plus')
        row(box,self.note,self.promote,None,self.take)
        return view

    def refresh_journal(self, mid=None):
        if mid is None and self.settings is not None and self.lesson:
            mid = self.settings.value('meeting/'+self.lesson)
        records = self.db.execute('''SELECT m.id,m.starts_at,m.state,r.number,r.id FROM lm_meeting m
            JOIN lm_revision r ON m.revision_id=r.id WHERE m.course_id=? AND r.lesson_id=?
            ORDER BY m.state='closed',m.starts_at DESC,m.rowid DESC''',(self.course,self.lesson))
        from zoneinfo import ZoneInfo
        zone = self.db.execute('SELECT zone FROM lm_course WHERE id=?',(self.course,)).fetchone()
        details = {}
        entries = []
        for i,t,state,v,rid in records:
            if rid not in details:
                details[rid] = schedules(self.db,rid)
            info = details[rid].get(i)
            stamp = (info.label(current_language()=='en') if info else
                     datetime.fromtimestamp(t,ZoneInfo(zone[0])).strftime('%Y-%m-%d %H:%M'))
            entries.append((i,f'#{v}   ·   '+stamp+('  ✓' if state=='closed' else '')))
        if self.proof.revision.count():
            entries.append((None,tr('Nouvelle séance…','New meeting…')))
        choices(self.meetings,entries,mid)
        self.meeting_details()
        self.queue.clear()
        for nid,prompt in self.lessons.queue(self.course):
            item = QListWidgetItem(prompt,self.queue)
            item.setData(Qt.UserRole,nid)
            item.setToolTip(prompt)
        self.queue.setCurrentRow(0)
        self.take.setEnabled(bool(self.queue.count() and self.current and self.current.steps))

    def meeting_details(self):
        mid = self.meetings.currentData()
        record = self.db.execute('SELECT revision_id,position,state FROM lm_meeting WHERE id=?',(mid,)).fetchone()
        for control in (self.record,self.end,self.seconds,self.state):
            control.setEnabled(bool(record and record[2]!='closed'))
        self.note.setEnabled(bool(mid))
        active = bool(record and record[2]!='closed')
        self.scheduled = bool(record and record[2]=='scheduled')
        self.has_open_meeting = active and not self.scheduled
        self.meet.setVisible(self.scheduled)
        self.meet.setEnabled(self.scheduled)
        self.live.setEnabled(bool(self.current))
        self.console_action.setEnabled(bool(self.current))
        if active:
            hint = tr('La console reprend la séance sélectionnée en pause.',
                      'Meeting console opens the selected meeting paused.')
        elif record:
            hint = tr('Séance close. La console affiche les activités et les temps enregistrés.',
                      'Meeting closed. Open the console to review activities and recorded times.')
        elif self.proof.revision.count():
            hint = tr('Consultez le déroulé dans la console. Planifiez la séance avant de démarrer.',
                      'Preview activities in the console. Choose Schedule to set up a meeting.')
        else:
            hint = tr('La console affiche le brouillon. Publiez la leçon pour planifier la séance.',
                      'Preview the draft in the console. Publish the lesson to schedule a meeting.')
        self.live.setToolTip(hint+'  ·  '+self.console_action.shortcut().toString(QKeySequence.NativeText))
        self.console_action.setToolTip(self.live.toolTip())
        self.live.setStatusTip(hint)
        self.schedule.setEnabled(bool(self.proof.revision.count()))
        self.schedule.setText(tr('Modifier la séance…','Edit meeting…') if self.scheduled else
                              tr('Planifier…','Schedule…'))
        if self.scheduled:
            explain(self.schedule,'Modifier cette séance. Pour en créer une autre, choisissez Nouvelle séance dans la liste.',
                    'Edit this meeting. To schedule another, choose New meeting from the list.')
        else:
            explain(self.schedule,'Choisir la date, l’heure, la durée et le lieu d’une nouvelle séance.',
                    'Set the date, time, duration and location for a new meeting.')
        self.meetings.setToolTip(self.meetings.currentText())
        if record:
            with QSignalBlocker(self.proof.revision):
                self.proof.revision.setCurrentIndex(self.proof.revision.findData(record[0]))
            if record[2]=='scheduled':
                hint = tr('Séance prévue · ','Scheduled · ')+hint
        self.meeting_hint.setText(hint)
        self.promote.setEnabled(False)
        if mid and self.settings is not None:
            self.settings.setValue('meeting/'+self.lesson,mid)
        self.notes.clear()
        self.select_note(None,None)
        self.running.clear()
        if record:
            rid,pos,_ = record
            packet = self.lessons.frozen(rid)
            choices(self.running,[(i,f'{i} · {s["title"]}  /  {s["minutes"]} min')
                                  for i,s in enumerate(packet['steps'],1)],pos)
            self.elapsed()
            for note in self.lessons.notes(mid):
                label = (self.running.itemText(self.running.findData(note.position)) if note.position
                         else tr('Activité non précisée','Activity unassigned'))
                item = QListWidgetItem(label+'\n'+note.text,self.notes)
                item.setData(Qt.UserRole,note)
                item.setToolTip(item.text())
            self.notes.setCurrentRow(0)

    def select_note(self, item, previous):
        self.promote.setEnabled(bool(item and item.data(Qt.UserRole).status=='private'))
        for b in (self.edit_note,self.delete_note):
            b.setEnabled(bool(item))

    def edit_observation(self):
        item = self.notes.currentItem()
        if not item:
            return
        note = item.data(Qt.UserRole)
        activity = combo([(self.running.itemText(i),self.running.itemData(i)) for i in range(self.running.count())])
        activity.setCurrentIndex(activity.findData(note.position) if note.position else -1)
        activity.setPlaceholderText(tr('Activité non précisée','Activity unassigned'))
        text = short_text(note.text)
        if form(self,tr('Modifier la note','Edit private note'),[
                (tr('Activité','Activity'),activity),(tr('Note privée','Private note'),text)]):
            self.lessons.change_note(note,text.toPlainText(),position=activity.currentData())
            self.refresh_journal(note.meeting)

    def delete_observation(self):
        if self.notes.currentItem():
            note = self.notes.currentItem().data(Qt.UserRole)
            if delete_note(self,self.lessons,note):
                self.refresh_journal(note.meeting)

    def promote_note(self):
        item = self.notes.currentItem()
        if not item:
            return
        note = item.data(Qt.UserRole)
        mid,nid = note.meeting,note.id
        original = short_text(note.text)
        original.setReadOnly(True)
        rewrite = short_text()
        rewrite.setPlaceholderText(tr('Nouvelle consigne sans noms ni détails personnels.',
                                      'Write a new prompt without names or personal details.'))
        confirm = QCheckBox(tr('J’ai retiré les détails privés.', 'I removed private details.'))
        links = QCheckBox(tr('Lier les ressources cochées à la note privée',
                             'Link checked resources to the private note'))
        links.setEnabled(bool(self.explorer.checked))
        dialog = QDialog(self)
        dialog.setWindowTitle(tr('Reformuler','Rewrite for next time'))
        box = QFormLayout(dialog)
        box.addRow(tr('Note privée','Private note'),original)
        box.addRow(tr('Nouvelle consigne','New prompt'),rewrite)
        box.addRow('',links)
        box.addRow('',confirm)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        queue = buttons.addButton(tr('À reprendre','Queue for next time'), QDialogButtonBox.AcceptRole)
        box.addRow(buttons)

        def validate():
            try:
                check_prompt(note.text,rewrite.toPlainText())
            except ValueError:
                queue.setEnabled(False)
            else:
                queue.setEnabled(confirm.isChecked())

        def submit():
            self.lessons.promote(mid,nid,rewrite.toPlainText(),self.explorer.checked if links.isChecked() else ())
            dialog.accept()

        buttons.rejected.connect(dialog.reject)
        buttons.accepted.connect(guarded(dialog,submit))
        rewrite.textChanged.connect(validate)
        confirm.toggled.connect(validate)
        validate()
        rewrite.setFocus()
        dialog.resize(600,dialog.sizeHint().height())
        if dialog.exec_():
            self.refresh_journal(mid)
        dialog.deleteLater()

    def elapsed(self):
        record = self.db.execute('SELECT seconds,status FROM lm_run WHERE meeting_id=? AND position=?',
                                 (self.meetings.currentData(),self.running.currentData())).fetchone()
        self.seconds.setValue(record[0] if record else 0)
        self.state.setCurrentIndex(max(0,self.state.findData(record[1])) if record else 0)

    def save_time(self,close):
        if close and QMessageBox.question(self,'Missions',tr('Clore cette séance ?','Close this meeting?')
                                          )!=QMessageBox.Yes:
            return
        mid = self.meetings.currentData()
        self.lessons.record(mid,self.running.currentData(),self.seconds.value(),self.state.currentData(),close=close)
        self.refresh_journal(mid)

    def schedule_meeting(self):
        from mission_schedule_dialog import ScheduleDialog
        mid = self.meetings.currentData() if self.scheduled else None
        dialog = ScheduleDialog(self,mid=mid)
        if not dialog.exec_():
            dialog.deleteLater()
            return False
        self.refresh_journal(dialog.mid)
        dialog.deleteLater()
        return True

    def open_console(self, *, start=False):
        from mission_console import MeetingConsole
        mid = self.meetings.currentData()
        if self.console:
            self.console.raise_()
            self.console.activateWindow()
            return
        preview = None
        if not self.has_open_meeting and not self.scheduled:
            if mid:
                rid, = self.db.execute('SELECT revision_id FROM lm_meeting WHERE id=?',(mid,)).fetchone()
                preview = self.lessons.frozen(rid)
            elif self.proof.revision.count():
                preview = self.lessons.frozen(self.proof.revision.currentData())
            elif self.current and self.current.steps:
                preview = self.lessons.build(self.current,allow_overrun=True,for_review=True)
            else:
                self.tabs.setCurrentWidget(self.agenda)
                self.statusBar().showMessage(tr('Ajoutez une activité pour ouvrir la console.',
                                                'Add an activity to preview this lesson in the console.'))
                return
        self.console = MeetingConsole(self.lessons, mid, self, start=start,preview=preview)
        self.console.setAttribute(Qt.WA_DeleteOnClose)
        self.console.finished.connect(self.console_closed)
        if self.settings is not None:
            self.settings.sync()
        self.console.open()

    def console_closed(self):
        mid = self.console.meeting.id
        self.console = None
        self.refresh_journal(mid)

    def observe(self):
        private,prompt = short_text(),short_text()
        queue = QCheckBox(tr('Proposer une nouvelle consigne à la prochaine séance',
                            'Queue a new prompt for next time'))
        prompt.setEnabled(False)
        queue.toggled.connect(prompt.setEnabled)
        links = QCheckBox(tr('Lier les ressources cochées dans Explorer','Link checked Explorer resources'))
        links.setEnabled(bool(self.explorer.checked))
        if form(self,tr('Note anonyme','Anonymous note'),[
                (tr('Activité','Activity'),QLabel(self.running.currentText())),
                (tr('Note privée','Private note'),private),('',links),('',queue),
                (tr('Reformulation','New prompt'),prompt)]):
            mid = self.meetings.currentData()
            self.lessons.observe(mid,private.toPlainText(),prompt.toPlainText() if queue.isChecked() else None,
                                 self.explorer.checked if links.isChecked() else (),position=self.running.currentData())
            self.refresh_journal(mid)

    def take_note(self):
        select = self.step_choices(0)
        if self.queue.currentItem() and form(self,'Missions',[(tr('Activité','Activity'),select)]):
            nid = self.queue.currentItem().data(Qt.UserRole)
            self.current = self.lessons.take(self.course,nid,self.current,select.currentData())
            self.show_steps(select.currentIndex())
            self.refresh_journal(self.meetings.currentData())
            self.tabs.setCurrentWidget(self.agenda)


def open_missions(app):
    if not app.missions:
        path = Path(app.relationships.path)
        settings = QSettings(str(path.with_suffix('.missions.ini')),QSettings.IniFormat)
        app.missions = Missions(app.db, settings, app.speak, app.silence)
    app.present(app.missions)
