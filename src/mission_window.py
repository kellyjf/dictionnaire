"""Offline editor for the first Missions course, agenda and meeting journal."""
from datetime import datetime
from dataclasses import replace
import json
from pathlib import Path

from PyQt5.QtCore import Qt, QSettings, QSignalBlocker
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QSpinBox, QSplitter,
    QTabWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)

from desktop_style import THEME, TOOLBAR, caption, icon
from mission_catalog import content, resolve, review_items
from mission_lessons import Lessons, Selection, Step, check_prompt, move
from mission_pilot import install_pilot
from mission_workshop import ConnectorWorkshop
from mission_views import (Explorer, Proof, button, check_resource, combo, guarded, kind_name,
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
        self.lessons = Lessons(db)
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
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self.courses,self.lessons_box = combo(),combo()
        self.courses.setMinimumWidth(138)
        self.lessons_box.setMinimumWidth(195)
        self.courses.currentIndexChanged.connect(self.load_plan)
        self.lessons_box.currentIndexChanged.connect(self.load_lesson)
        self.workshop = ConnectorWorkshop(db, speak, silence)
        self.explorer = Explorer(self,self.ids)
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
        bar = self.addToolBar('Missions')
        bar.setStyleSheet(TOOLBAR)
        bar.setMovable(False)
        bar.addWidget(self.courses)
        bar.addWidget(self.lessons_box)
        menu.addSeparator()
        self.console_action = menu.addAction(tr('Console de séance', 'Meeting console'),
                                             guarded(self, self.open_console))
        self.console_action.setShortcut('Ctrl+7')
        for name,label,callback,shortcut in (
                ('plus',tr('Nouvelle leçon','New lesson'),self.new_lesson,'Ctrl+N'),
                ('chat',tr('Conversations','Conversations'),self.open_dialogue,'Ctrl+6'),
                ('back',tr('Leçon plus tôt','Move lesson earlier'),lambda:self.shift_lesson(-1),'Ctrl+Shift+Up'),
                ('next',tr('Leçon plus tard','Move lesson later'),lambda:self.shift_lesson(1),'Ctrl+Shift+Down'),
                ('refresh',tr('Recharger','Reload'),self.reload,'Ctrl+R'),
                ('history',tr('Retour de recherche','Search history'),self.explorer.previous,'Alt+Left'),
                ('edit',tr('Modifier l’activité','Edit activity'),self.edit_step,'Ctrl+E'),
                ('book',tr('Voir les fiches','Show handouts'),lambda:self.tabs.setCurrentWidget(self.proof),'Ctrl+P')):
            action = menu.addAction(icon(name),label,guarded(self,callback))
            action.setShortcut(shortcut)
            action.setToolTip(label+'  ·  '+QKeySequence(shortcut).toString(QKeySequence.NativeText))
            bar.addAction(action)
            if name in ('plus','chat'):
                bar.widgetForAction(action).setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.statusBar().setStyleSheet('QStatusBar {background:#e7eff1; padding:4px; color:#415365}')
        self.tabs.currentChanged.connect(self.on_tab)
        self.load_courses(settings.value('lastCourse') if settings else None,
                          settings.value('lastLesson') if settings else None)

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
        choices(self.courses,self.db.execute('SELECT id,title FROM lm_course ORDER BY rowid DESC'),course)
        self.load_plan(lesson=lesson)

    def load_plan(self, *args, lesson=None):
        self.plan = self.lessons.plan(self.course)
        choices(self.lessons_box,self.plan,lesson)
        self.load_lesson()

    def load_lesson(self):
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
        self.meet.setEnabled(bool(revisions))
        self.show_steps()
        self.refresh_journal()
        self.on_tab()

    def on_tab(self):
        self.explorer.fill(self.explorer.selected())
        if self.tabs.currentWidget() == self.workshop:
            self.statusBar().showMessage(tr(
                'Atelier privé   ·   ⌥/Alt + ↑ ↓  Déplacer la condition   ·   F1  Aide',
                'Private workshop   ·   ⌥/Alt + ↑ ↓  Move condition   ·   F1  Help'))
            return
        if self.tabs.currentWidget()==self.proof:
            self.proof.refresh()
        self.statusBar().showMessage(
            (tr('Cours hors ligne','Offline course')+'   ·   '+self.lessons_box.currentText()) if self.current
            else tr('Choisissez Nouvelle leçon pour créer un cours.', 'Choose New lesson to start a course.'))

    def new_lesson(self):
        title = QLineEdit('L’année prochaine')
        course = QLineEdit(self.courses.currentText() or 'Conversation')
        zone = QLineEdit('America/Denver')
        new = QCheckBox(tr('Créer un autre cours','Create another course'))
        new.setChecked(not self.course)
        new.setEnabled(bool(self.course))
        for field in (course,zone):
            field.setEnabled(new.isChecked())
            new.toggled.connect(field.setEnabled)
        sample = QCheckBox(tr('Voyage · 8 activités','Travel · 8 activities'))
        sample.setChecked(True)
        duration = spin(90)
        if form(self,tr('Nouvelle leçon','New lesson'),[
                (tr('Titre','Title'),title),('Minutes',duration),('',sample),('',new),
                (tr('Cours','Course'),course),('Zone IANA',zone)]):
            cid,lid = self.lessons.create(title.text(),None if new.isChecked() else self.course,
                                          zone.text(),sample.isChecked(),duration.value(),course.text())
            self.load_courses(cid,lid)
            self.tabs.setCurrentWidget(self.agenda)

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
        self.total = QLabel()
        self.template = combo([(item.label('fr'),item.id) for item in self.explorer.catalog.items.values()
                               if item.kind=='activity'])
        self.template.setMinimumWidth(234)
        row(box,self.template,button(self,tr('Ajouter','Append'),self.append_step,'plus'),None,self.total,
            button(self,tr('Droits…','Clearance…'),self.review_lesson),
            button(self,tr('Publier…','Publish…'),self.publish,'book',True))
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
        details.addWidget(self.prompt,1)
        details.addWidget(caption(tr('Ressources · double-clic pour vérifier','Resources · double-click to review')))
        details.addWidget(self.items,1)
        row(details,button(self,tr('Vérifier','Review'),self.review_pick,'edit'),
            button(self,tr('Retirer','Unlink'),self.unlink,'minus'),None)
        split = QSplitter()
        split.addWidget(self.steps)
        split.addWidget(right)
        split.setSizes([455,490])
        box.addWidget(split,1)
        up = button(self,tr('Monter','Up'),lambda:self.shift(-1))
        down = button(self,tr('Descendre','Down'),lambda:self.shift(1))
        up.setShortcut('Alt+Up')
        down.setShortcut('Alt+Down')
        row(box,up,down,button(self,tr('Modifier','Edit'),self.edit_step,'edit'),
            button(self,tr('Retirer','Remove'),self.remove_step,'minus'),None,
            button(self,tr('Transférer 5 min','Move 5 min'),self.transfer),
            button(self,'Explorer',lambda:self.tabs.setCurrentWidget(self.explorer),'search'))
        return view

    def show_steps(self,index=0):
        self.steps.clearContents()
        self.steps.setRowCount(0)
        self.prompt.clear()
        self.items.clear()
        self.total.clear()
        self.explorer.update_selection()
        if not self.current:
            return
        elapsed = 0
        self.steps.setRowCount(len(self.current.steps))
        for i,step in enumerate(self.current.steps):
            try:
                title = resolve(self.db,step.activity_id).fr
            except ValueError:
                title = tr('Indisponible','Unavailable')
            count = sum(s.position==i+1 for s in self.current.selections)
            for col,value in enumerate([f'{elapsed:02d}',title,step.minutes,count]):
                item = QTableWidgetItem(str(value))
                item.setToolTip(str(value))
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
        if i<0 or not self.current or i>=len(self.current.steps):
            return
        s = self.current.steps[i]
        self.prompt.setPlainText(s.prompt+'\n\n'+s.prompt_en)
        for pick in self.current.selections:
            if pick.position!=i+1:
                continue
            try:
                r = resolve(self.db,pick.resource_id)
                name = ('✓  ' if r.eligible else '○  ')+kind_name(pick.role)+'  ·  '+r.fr
            except ValueError:
                name = tr('Indisponible','Unavailable')+' · '+pick.resource_id
            item = QListWidgetItem(name,self.items)
            item.setToolTip(name)
            item.setData(Qt.UserRole,pick)
        self.items.setCurrentRow(0)

    def save(self, steps, selections, i):
        self.current = self.lessons.save_draft(self.current,steps,selections)
        self.show_steps(i)
        self.statusBar().showMessage(tr('Brouillon enregistré','Draft saved')+f'  ·  v{self.current.version}')

    def add_checked(self):
        field = self.step_choices(self.steps.currentRow())
        role = combo([(kind_name(r),r) for r in ('prompt','partner','key','reference')])
        if not form(self,tr('Ajouter à la leçon','Add to lesson'),[
                (tr('Activité','Activity'),field),(tr('Rôle','Role'),role)]):
            return
        position = field.currentData()
        picks = list(self.current.selections)
        for rid in sorted(self.explorer.checked):
            r = resolve(self.db,rid)
            audience = r.kind if r.kind in ('key','partner') else role.currentData()
            if not any((s.position,s.resource_id,s.role)==(position,rid,audience) for s in picks):
                picks.append(Selection(position,rid,audience,len(picks)))
        self.save(self.current.steps,picks,position-1)
        self.explorer.checked.clear()
        self.tabs.setCurrentWidget(self.agenda)

    def append_step(self):
        rid = self.template.currentData()
        minutes,text = self.db.execute('SELECT minutes,steps_json FROM lm_activity WHERE resource_id=?',
                                       (rid,)).fetchone()
        self.save([*self.current.steps,Step(rid,minutes,*json.loads(text))],self.current.selections,
                  len(self.current.steps))

    def shift(self,delta):
        n = self.steps.currentRow()+1
        if n and 1<=n+delta<=len(self.current.steps):
            self.save(*move(self.current.steps,self.current.selections,n,n+delta),n+delta-1)

    def remove_step(self):
        n = self.steps.currentRow()+1
        if n and QMessageBox.question(self,'Missions',tr('Retirer cette activité et ses liens ?',
            'Remove this activity and its links?'))==QMessageBox.Yes:
            steps,picks = move(self.current.steps,self.current.selections,n,len(self.current.steps))
            self.save(steps[:-1],[p for p in picks if p.position<len(steps)],n-1)

    def review_pick(self):
        if self.items.currentItem():
            pick = self.items.currentItem().data(Qt.UserRole)
            check_resource(self,self.db,resolve(self.db,pick.resource_id))
            self.show_items()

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
        minutes = spin(s.minutes)
        prompt,en,note = map(short_text,(s.prompt,s.prompt_en,s.notes))
        if form(self,tr('Modifier l’activité','Edit activity'),[('Minutes',minutes),
                (tr('Consigne commune','Shared prompt'),prompt),(tr('Anglais','English'),en),
                (tr('Note privée','Private note'),note)]):
            steps[i] = Step(s.activity_id,minutes.value(),prompt.toPlainText(),en.toPlainText(),note.toPlainText())
            self.save(steps,self.current.selections,i)

    def step_choices(self,index):
        field = combo([(f'{n} · '+resolve(self.db,s.activity_id).fr,n)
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
            steps[a] = replace(steps[a],minutes=steps[a].minutes-5)
            steps[b] = replace(steps[b],minutes=steps[b].minutes+5)
            self.save(steps,self.current.selections,b)

    def review_lesson(self):
        resources = {}
        for i,s in enumerate(self.current.steps,1):
            resources.setdefault(s.activity_id,[]).append(str(i))
        for pick in self.current.selections:
            resources.setdefault(pick.resource_id,[]).append(f'{pick.position} · {kind_name(pick.role)}')
        if not resources:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(tr('Vérification avant publication','Pre-publication review'))
        dialog.resize(740,490)
        box = QVBoxLayout(dialog)
        info = caption(tr('Vérifiez chaque texte et son droit de diffusion séparément.',
                          'Check each text and its distribution rights independently.'))
        box.addWidget(info)
        review = table([tr('Étape','Step'),tr('Texte','Text'),tr('Approuvé','Approved'),
                        tr('Droits','Rights')],1)
        review.setColumnWidth(0,135)
        review.setRowCount(len(resources))
        details = QTextBrowser()
        details.setMaximumHeight(135)
        originals, previews = [],[]
        for i,(rid,uses) in enumerate(resources.items()):
            r = resolve(self.db,rid)
            originals.append(r)
            previews.append('\n'.join(filter(None,[r.key,r.source_state,*content(self.db,r)])))
            for j,label in enumerate([', '.join(uses),r.fr,'','']):
                item = QTableWidgetItem(label)
                if j>1:
                    flag = r.state=='approved' if j==2 else r.cleared
                    item.setCheckState(Qt.Checked if flag else Qt.Unchecked)
                review.setItem(i,j,item)
        review.currentCellChanged.connect(lambda i,*args: details.setPlainText(previews[i]))
        review.setCurrentCell(0,1)
        box.addWidget(review,1)
        box.addWidget(details)
        buttons = QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        box.addWidget(buttons)
        if dialog.exec_():
            decisions = []
            for i,r in enumerate(originals):
                flags = tuple(review.item(i,j).checkState()==Qt.Checked for j in (2,3))
                if flags!=(r.state=='approved',bool(r.cleared)):
                    decisions.append((r,*flags))
            review_items(self.db,decisions)
            self.show_items()
        dialog.deleteLater()

    def publish(self):
        if self.overrun and QMessageBox.question(self,'Missions',self.total.text()+' · '+
                tr('Accepter le dépassement ?','Accept overrun?'))!=QMessageBox.Yes:
            return
        try:
            packet = self.lessons.build(self.current,allow_overrun=self.overrun)
        except ValueError as error:
            step = str(error).split(' · ')[0]
            if step.isdecimal():
                self.steps.setCurrentCell(int(step)-1,1)
                raise ValueError(tr('Ouvrez Droits pour vérifier les textes de cette activité.',
                                    'Open Clearance to check the texts for this step.')+
                                 '\n'+str(error)) from error
            raise
        preview = QTextBrowser()
        preview.setMinimumHeight(265)
        lines = []
        for i,s in enumerate(packet['steps'],1):
            lines.extend([f'{i}  ·  {s["title"]}   /   {s["minutes"]} min',s['prompt'],s['support']])
            lines.extend(kind_name(x['role'])+'   /   '+x['fr']+'   '+x['en'] for x in s['items'])
            lines.append('')
        preview.setPlainText('\n'.join(lines))
        checked = QCheckBox(tr('J’ai vérifié les consignes, les rôles et les droits de diffusion.',
                               'I reviewed the instructions, roles and distribution rights.'))
        if form(self,tr('Publier localement','Publish locally'),[('',preview),('',checked)]):
            if not checked.isChecked():
                raise ValueError(tr('Confirmez la vérification.','Confirm the review.'))
            self.lessons.publish(self.current,digest(packet),allow_overrun=self.overrun)
            self.load_lesson()
            self.tabs.setCurrentWidget(self.proof)

    def make_journal(self):
        view = QWidget()
        box = QVBoxLayout(view)
        self.meetings = combo()
        self.meetings.setMinimumWidth(255)
        self.meetings.currentIndexChanged.connect(self.meeting_details)
        self.meet = button(self,tr('Nouvelle séance','Start meeting'),self.start_meeting,'plus')
        self.live = button(self,tr('Console','Meeting console'),self.open_console,'stats',True)
        self.live.setToolTip(tr('Console de séance','Meeting console') + '  ·  ' +
                             QKeySequence('Ctrl+7').toString(QKeySequence.NativeText))
        row(box,self.meetings,None,self.live,self.meet)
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
        self.queue = QListWidget()
        self.queue.setWordWrap(True)
        self.queue.setAccessibleName(tr('À reprendre','Next time'))
        row(box,caption(tr('Notes privées','Private notes')),None,caption(tr('À reprendre','Next time')))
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
        records = self.db.execute('''SELECT m.id,m.starts_at,m.state,r.number FROM lm_meeting m
            JOIN lm_revision r ON m.revision_id=r.id WHERE m.course_id=? AND r.lesson_id=?
            ORDER BY m.starts_at DESC,m.rowid DESC''',(self.course,self.lesson))
        choices(self.meetings,[(i,datetime.fromtimestamp(t).strftime('%Y-%m-%d %H:%M')+
                               f'   ·   #{v}   '+('✓' if s=='closed' else '')) for i,t,s,v in records],mid)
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
        self.live.setEnabled(active)
        self.console_action.setEnabled(active)
        self.promote.setEnabled(False)
        if mid and self.settings is not None:
            self.settings.setValue('meeting/'+self.lesson,mid)
        self.notes.clear()
        self.running.clear()
        if record:
            rid,pos,_ = record
            packet = self.lessons.frozen(rid)
            choices(self.running,[(i,f'{i} · {s["title"]}  /  {s["minutes"]} min')
                                  for i,s in enumerate(packet['steps'],1)],pos)
            self.elapsed()
            for nid,text,state in self.db.execute(
                    'SELECT id,private_text,status FROM lm_note WHERE meeting_id=? ORDER BY rowid DESC',(mid,)):
                item = QListWidgetItem(text,self.notes)
                item.setData(Qt.UserRole,nid)
                item.setData(Qt.UserRole+1,state)
            self.notes.setCurrentRow(0)

    def select_note(self, item, previous):
        self.promote.setEnabled(bool(item and item.data(Qt.UserRole+1)=='private'))

    def promote_note(self):
        item = self.notes.currentItem()
        if not item:
            return
        mid, nid = self.meetings.currentData(), item.data(Qt.UserRole)
        original = short_text(item.text())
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
                check_prompt(item.text(),rewrite.toPlainText())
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

    def start_meeting(self):
        versions = combo([(self.proof.revision.itemText(i),self.proof.revision.itemData(i))
                          for i in range(self.proof.revision.count())])
        versions.setCurrentIndex(self.proof.revision.currentIndex())
        if form(self,'Missions',[(tr('Séance','Meeting'),versions)]):
            self.refresh_journal(self.lessons.start(self.course,versions.currentData()))
            self.open_console(start=True)

    def open_console(self, *, start=False):
        from mission_console import MeetingConsole
        mid = self.meetings.currentData()
        if self.console or not mid:
            return
        self.console = MeetingConsole(self.lessons, mid, self, start=start)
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
                (tr('Note privée','Private note'),private),('',links),('',queue),
                (tr('Reformulation','New prompt'),prompt)]):
            mid = self.meetings.currentData()
            self.lessons.observe(mid,private.toPlainText(),prompt.toPlainText() if queue.isChecked() else None,
                                 self.explorer.checked if links.isChecked() else ())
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
