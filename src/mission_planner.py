"""Bilingual lesson builder and language review editor for the disposable trial."""
from html import escape

from PyQt5.QtCore import Qt, QSignalBlocker
from PyQt5.QtWidgets import (QCheckBox, QDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QSpinBox, QSplitter, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from desktop_style import caption
from interface_language import current_language
from mission_catalog import resolve
from mission_expression_browser import choose_expression
from mission_expressions import expressions, search_key
from mission_planning import (ACTIVITIES, REVIEW, HandoutItem, Proposal, Review, discussion_points, hosted_times,
                              goals, handout_resources, update_review)
from mission_topics import REVIEW_KINDS, TOPICS
from mission_views import button, combo, explain, kind_name, row, tr


def minutes(value,low=1,high=360):
    field = QSpinBox()
    field.setRange(low,high)
    field.setValue(value)
    field.setSuffix(' min')
    return field


class PointPicker(QDialog):
    """Pick one or more classroom notes independently of the suggested set."""
    def __init__(self,parent,contexts,checked):
        super().__init__(parent)
        self.setWindowTitle(tr('Choisir des points de langue','Choose language points'))
        self.resize(670,470)
        box = QVBoxLayout(self)
        self.kind = combo([(tr('Tous les types','All types'),None)]+
                          [(kind_name(k),k) for k in REVIEW_KINDS[:3]])
        self.kind.setMinimumWidth(155)
        self.query = QLineEdit(placeholderText=tr('Contexte ou mot…','Context or word…'))
        self.query.setClearButtonEnabled(True)
        self.count = caption()
        row(box,self.kind,self.query,self.count)
        self.options = QListWidget()
        self.options.setWordWrap(True)
        self.options.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.options.setAlternatingRowColors(True)
        box.addWidget(self.options,1)
        for c in contexts:
            for point in discussion_points(c):
                label = c.label(current_language())+'   ·   '+kind_name(point.kind)
                item = QListWidgetItem(label+'\n'+tr(point.fr,point.en),self.options)
                item.setData(Qt.UserRole,point)
                item.setData(Qt.UserRole+1,search_key(' '.join((c.fr,c.en,point.fr,point.en))))
                item.setCheckState(Qt.Checked if point.id in checked else Qt.Unchecked)
                item.setToolTip(point.fr+'\n'+point.en)
        self.kind.currentIndexChanged.connect(self.filter)
        self.query.textChanged.connect(self.filter)
        self.options.itemChanged.connect(self.filter)
        self.total = caption()
        row(box,self.total,None,button(self,tr('Annuler','Cancel'),self.reject),
            button(self,tr('Appliquer','Apply choices'),self.accept,primary=True))
        self.filter()

    def filter(self):
        kind = self.kind.currentData()
        terms = search_key(self.query.text()).split()
        shown = 0
        self.choices = {}
        for i in range(self.options.count()):
            item = self.options.item(i)
            point = item.data(Qt.UserRole)
            match = (not kind or point.kind==kind) and all(t in item.data(Qt.UserRole+1) for t in terms)
            item.setHidden(not match)
            shown += match
            self.choices[point.id] = (point,item.checkState()==Qt.Checked)
        self.count.setText(f'{shown} / {self.options.count()}')
        self.total.setText(tr('{} cochés','{} checked').format(sum(flag for _,flag in self.choices.values())))


class ReviewPanel(QWidget):
    def __init__(self, db, changed, selected=None):
        super().__init__()
        self.entries = expressions(db)
        self.preselected = selected
        self.contexts = list(dict.fromkeys(g.context for g in goals(db) if g.context.key in TOPICS))
        self.changed = changed
        self.context = None
        self.review = None
        self.manual = False
        box = QVBoxLayout(self)
        box.setContentsMargins(0,0,0,0)
        self.focus = combo()
        self.focus.setPlaceholderText(tr('Contexte à choisir','Choose a context'))
        self.focus.setMinimumWidth(125)
        self.duration = minutes(10,5,10)
        explain(self.duration,'Réserver 5 à 10 minutes de discussion, questions comprises.',
                'Reserve 5 to 10 minutes for discussion and questions.')
        self.focus_label = caption(tr('Révision','Review'))
        row(box,self.focus_label,self.focus,self.duration).setStretch(1,1)
        self.browse = button(self,'Expressions…',self.choose,'plus')
        self.points = button(self,tr('Points de langue…','Language points…'),self.choose_points,'plus')
        explain(self.browse,'Ajouter une expression du dictionnaire à la fiche commune.',
                'Add a dictionary phrase to the participant handout.')
        explain(self.points,'Choisir les difficultés, nuances et règles de grammaire à imprimer.',
                'Choose the difficulties, nuances and grammar rules to print.')
        row(box,self.browse,self.points)
        self.summary = caption()
        self.summary.setWordWrap(True)
        box.addWidget(self.summary)
        self.items = QListWidget()
        self.items.setWordWrap(True)
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.items.setAccessibleName(tr('À imprimer sur la fiche commune','Print on the participant handout'))
        self.items.setStyleSheet('QListWidget::item {padding:5px 3px}')
        box.addWidget(self.items,1)
        self.focus.currentIndexChanged.connect(self.change_context)
        self.duration.valueChanged.connect(self.refresh)
        self.items.itemChanged.connect(self.edited)

    def set_contexts(self, contexts):
        with QSignalBlocker(self.focus):
            self.focus.clear()
            for c in contexts:
                if c.key in TOPICS:
                    self.focus.addItem(c.label(current_language()), c)
            if self.focus.count():
                self.focus.setCurrentIndex(0)
            for i in range(self.focus.count()):
                if self.focus.itemData(i)==self.context:
                    self.focus.setCurrentIndex(i)
        self.suggest()

    def change_context(self):
        # Directly changing the focus can add suggestions without losing hand-picked notes.
        context = self.focus.currentData()
        if self.manual and context and context!=self.context:
            lookup = TOPICS[context.key].lookup
            entry = next((e for e in self.entries if e.phrase==lookup),None)
            self.extend(Review(context,self.duration.value(),entry).notes())
        self.suggest()

    def suggest(self):
        context = self.focus.currentData()
        if context and context!=self.context and not self.manual:
            lookup = TOPICS[context.key].lookup
            entry = self.preselected or next((e for e in self.entries if e.phrase==lookup),None)
            self.populate(Review(context,self.duration.value(),entry).notes())
        self.context = context
        self.refresh()

    def populate(self,notes):
        with QSignalBlocker(self.items):
            self.items.clear()
            for note in notes:
                self.append(note)

    def append(self,note):
        for i in range(self.items.count()):
            item = self.items.item(i)
            if item.data(Qt.UserRole).id==note.id:
                item.setCheckState(Qt.Checked)
                return item
        label = kind_name(note.kind)+'  ·  '+tr(note.fr,note.en or note.fr)
        item = QListWidgetItem(label,self.items)
        item.setData(Qt.UserRole,note)
        item.setCheckState(Qt.Checked)
        item.setToolTip('\n'.join(filter(None,(note.fr,note.en))))
        return item

    def extend(self,notes):
        with QSignalBlocker(self.items):
            for note in notes:
                self.items.setCurrentItem(self.append(note))
        self.edited()

    def choose(self):
        chosen = choose_expression(self,self.entries,None)
        if chosen:
            self.extend([HandoutItem.phrase(chosen)])

    def choose_points(self):
        contexts = sorted(self.contexts,key=lambda c:c!=self.context)
        picker = PointPicker(self,contexts,{n.id for n in self.checked()})
        if picker.exec_():
            with QSignalBlocker(self.items):
                for i in range(self.items.count()):
                    item = self.items.item(i)
                    choice = picker.choices.get(item.data(Qt.UserRole).id)
                    if choice:
                        item.setCheckState(Qt.Checked if choice[1] else Qt.Unchecked)
            self.extend(point for point,checked in picker.choices.values() if checked)
        picker.deleteLater()

    def checked(self):
        return tuple(self.items.item(i).data(Qt.UserRole) for i in range(self.items.count())
                     if self.items.item(i).checkState()==Qt.Checked)

    def edited(self):
        self.manual = True
        self.refresh()

    def refresh(self):
        self.focus.setEnabled(bool(self.context))
        self.focus_label.setText(tr('Ajouter','Add set') if self.manual else tr('Révision','Review'))
        self.focus.setToolTip(self.focus.currentText()+' · '+(
            tr('Ajouter les suggestions sans retirer vos choix.',
               'Add the suggested set for another context and keep your choices.') if self.manual else
            tr('Choisir le contexte de la révision.','Choose the discussion context.')))
        notes = self.checked()
        self.review = Review(self.context,self.duration.value(),selected=notes) if self.context and notes else None
        self.items.setVisible(bool(self.context))
        self.points.setEnabled(bool(self.context))
        self.browse.setEnabled(bool(self.context))
        if not self.context:
            text = tr('Cochez une mission pour préparer la fiche commune. Prévoyez 5 à 10 minutes pour les questions.',
                      'Check a mission to prepare the participant handout. Allow 5–10 minutes for questions.')
        else:
            text = tr('Sur la fiche commune · {} cochés','On the participant handout · {} checked').format(len(notes))
        self.summary.setText(text)
        self.changed()


class Planner(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setWindowTitle(tr('Nouvelle leçon','New lesson'))
        self.resize(900,610)
        self.created = self.proposal = None
        box = QVBoxLayout(self)
        self.mode = combo([(tr('À partir de missions','Build from missions'),'plan'),
                           (tr('Exemple · voyage','Travel sample'),'sample'),
                           (tr('Plan manuel','Manual agenda'),'empty')])
        self.mode.setMinimumWidth(195)
        self.title = QLineEdit()
        self.duration = minutes(90)
        row(box,self.mode,QLabel(tr('Titre','Title')),self.title,self.duration)
        self.new = QCheckBox(tr('Nouveau cours','New course'))
        self.new.setChecked(not window.course)
        self.new.setEnabled(bool(window.course))
        self.course = QLineEdit(window.courses.currentText() or 'Conversation')
        self.zone = QLineEdit('America/Denver')
        row(box,self.new,self.course,caption('Zone IANA'),self.zone)
        for field in (self.course,self.zone):
            field.setEnabled(self.new.isChecked())
            self.new.toggled.connect(field.setEnabled)
        self.guide = caption()
        self.guide.setWordWrap(True)
        box.addWidget(self.guide)
        self.split = QSplitter()
        self.tree = QTreeWidget()
        self.tree.setHeaderLabel(tr('Contexte et missions','Contexts and missions'))
        self.tree.setAlternatingRowColors(True)
        self.tree.setIndentation(16)
        self.tree.setStyleSheet('QTreeWidget::item {padding:4px}')
        self.split.addWidget(self.tree)
        self.panel = ReviewPanel(window.db,self.preview,window.next_expression)
        self.split.addWidget(self.panel)
        self.split.setSizes([410,440])
        box.addWidget(self.split,3)
        self.agenda = QTextBrowser()
        self.agenda.setMinimumHeight(74)
        box.addWidget(self.agenda,1)
        self.count = caption()
        self.free = QCheckBox(tr('Conversation libre · 30 min','Free conversation · 30 min'))
        self.free.setChecked(True)
        explain(self.free,'Durée réduite si le temps manque.','Shortened if the other activities need more time.')
        self.free.toggled.connect(self.preview)
        self.create = button(self,tr('Créer le brouillon','Create draft'),self.save,'plus',True)
        self.create.setDefault(True)
        row(box,self.free,self.count,None,button(self,tr('Annuler','Cancel'),self.reject),self.create)
        self.parents = {}
        self.goal_items = []
        for g in goals(window.db):
            c,m = g.context,g.mission
            if c.id not in self.parents:
                group = QTreeWidgetItem(self.tree,[c.label(current_language())])
                group.setFlags(group.flags() | Qt.ItemIsTristate | Qt.ItemIsUserCheckable)
                group.setCheckState(0,Qt.Unchecked)
                group.setToolTip(0,tr('Cocher toutes les missions de ce contexte.',
                                      'Check to include every mission in this context.'))
                self.parents[c.id] = group
            parent = self.parents[c.id]
            item = QTreeWidgetItem(parent,[m.key+'   '+m.label(current_language())])
            item.setToolTip(0,tr(g.fr,g.en or g.fr))
            checked = bool({c.id,m.id} & window.explorer.checked)
            item.setCheckState(0,Qt.Checked if checked else Qt.Unchecked)
            if checked:
                parent.setExpanded(True)
            self.goal_items.append((item,g))
        if self.parents and not any(group.isExpanded() for group in self.parents.values()):
            next(iter(self.parents.values())).setExpanded(True)
        self.tree.itemChanged.connect(self.selection)
        selected = next((item for item,_ in self.goal_items if item.checkState(0)==Qt.Checked),None)
        if selected:
            self.tree.setCurrentItem(selected)
        self.mode.currentIndexChanged.connect(self.selection)
        self.duration.valueChanged.connect(self.preview)
        self.selection()

    def selection(self):
        self.chosen = tuple(g for item,g in self.goal_items if item.checkState(0)==Qt.Checked)
        contexts = list(dict.fromkeys(g.context for g in self.chosen))
        self.used = {r.id for g in self.chosen for r in (g.mission,g.context)}
        planning = self.mode.currentData()=='plan'
        self.split.setVisible(planning)
        if planning:
            self.guide.setText(tr('Cochez une mission (objectif oral) ou un contexte entier. La leçon regroupe les activités proposées ci-dessous.',
                                  'Check a mission (a speaking goal) or a whole context. Your lesson combines the activities suggested below.'))
            self.title.setPlaceholderText((self.chosen[0].mission.label(current_language()) if len(self.chosen)==1
                                          else ' + '.join(c.label(current_language()) for c in contexts))
                                          or tr('Choisissez une mission','Choose a mission'))
        else:
            sample = self.mode.currentData()=='sample'
            self.guide.setText(tr('Les huit activités de voyage avec accueil et bilan.','The eight travel activities with a welcome and closing.') if sample else
                               tr('Ajoutez les activités dans Leçon.','Add activities on the Lesson tab.'))
            self.title.setPlaceholderText(tr('L’année prochaine','Next year') if sample else tr('Ma leçon','My lesson'))
        self.panel.set_contexts(contexts)

    def preview(self):
        from mission_pilot import ACTIVITIES as SAMPLE
        mode = self.mode.currentData()
        total = self.duration.value()
        self.proposal = None
        self.create.setEnabled(mode!='plan')
        self.count.clear()
        if mode!='plan':
            parts = SAMPLE if mode=='sample' else ()
            try:
                fixed = {i for i,s in enumerate(parts) if s[0]=='retell'}
                first,sizes,free,last = hosted_times(total,[s[1] for s in parts],self.free.isChecked(),fixed=fixed)
            except ValueError as e:
                self.create.setEnabled(False)
                self.agenda.setPlainText(tr('Durée minimale · ','Minimum duration · ')+str(e))
                return
            rows = [(first,tr(*ACTIVITIES['welcome'][0]))]
            rows.extend((n,tr(s[2],s[3])) for n,s in zip(sizes,parts))
            if free:
                rows.append((free,tr(*ACTIVITIES['free'][0])))
            rows.append((last,tr(*ACTIVITIES['closing'][0])))
        else:
            if not self.panel.review:
                if self.panel.context:
                    self.agenda.setPlainText(tr('Cochez au moins un élément à imprimer.','Check at least one item for the student handout.'))
                    return
                self.agenda.setPlainText(tr('Choisissez un objectif pour voir le déroulement de la leçon.',
                    'Choose a goal to preview the activities and timing.'))
                return
            proposal = Proposal(self.chosen,total,self.panel.review,self.free.isChecked())
            if total<proposal.minimum:
                self.agenda.setPlainText(tr('Prévoyez au moins {} min ou choisissez moins de missions.',
                    'Allow at least {} min or choose fewer missions.').format(proposal.minimum))
                return
            self.proposal = proposal
            self.create.setEnabled(True)
            rows = [(n,g.mission.key+' '+g.mission.label(current_language()) if g else tr(*ACTIVITIES[code][0]))
                    for code,n,g in proposal.agenda()]
        self.count.setText(tr('{} activités · {} / {} min','{} activities · {} / {} min').format(
            len(rows),sum(n for n,_ in rows),total))
        self.agenda.setHtml(' &nbsp; → &nbsp; '.join(
            f'<b style="color:#116d65">{n} min</b> {escape(title)}' for n,title in rows))

    def save(self):
        self.created = self.window.lessons.create(
            self.title.text().strip() or self.title.placeholderText(),
            None if self.new.isChecked() else self.window.course,self.zone.text(),
            self.mode.currentData()=='sample',self.duration.value(),self.course.text(),proposal=self.proposal,
            free=self.free.isChecked())
        self.accept()


class ReviewEditor(QDialog):
    def __init__(self, window, additions=()):
        super().__init__(window)
        self.window = window
        self.setWindowTitle(tr('Fiche de l’élève','Student handout'))
        self.resize(620,500)
        box = QVBoxLayout(self)
        self.draft = draft = window.current
        title = QLabel(window.lessons_box.currentText())
        title.setTextFormat(Qt.PlainText)
        title.setWordWrap(True)
        title.setStyleSheet('color:#116d65;font-size:18px;font-weight:bold')
        box.addWidget(title)
        guide = caption(tr('Cochez les éléments à imprimer pour tous les participants. Enregistrez puis publiez une nouvelle édition.',
                           'Check what to print for all participants. Save, then choose Publish to update the handout.'))
        guide.setWordWrap(True)
        box.addWidget(guide)
        self.limit, = window.db.execute('SELECT minutes FROM lm_lesson WHERE id=?',(window.lesson,)).fetchone()
        self.base = sum(s.minutes for s in draft.steps)
        position = next((i for i,s in enumerate(draft.steps,1) if s.activity_id==REVIEW),None)
        selected = {s.resource_id for s in draft.selections}
        contexts = list(dict.fromkeys(g.context for g in goals(window.db) if g.mission.id in selected))
        self.panel = ReviewPanel(window.db,self.preview)
        box.addWidget(self.panel)
        self.count = caption()
        self.apply = button(self,tr('Enregistrer dans la leçon','Save to lesson'),self.save,'plus',True)
        row(box,self.count,None,button(self,tr('Annuler','Cancel'),self.reject),self.apply)
        contexts.extend(c for c in self.panel.contexts if c not in contexts)
        if position:
            old = draft.steps[position-1]
            self.base -= old.minutes
            self.panel.duration.setValue(old.minutes)
            saved = handout_resources(window.db,draft)
            focus = next((c for c in contexts if any(r.kind!='expression' and r.key.startswith(c.key+'-') for r in saved)),None)
            if focus:
                contexts.remove(focus)
                contexts.insert(0,focus)
            self.panel.populate(HandoutItem.saved(r) for r in saved)
            self.panel.manual = True
        self.panel.set_contexts(contexts)
        if additions:
            self.panel.extend(additions)

    def preview(self):
        total = self.base+self.panel.duration.value()
        self.count.setText(f'{total} / {self.limit} min'+(tr(' · dépassement',' · over time') if total>self.limit else ''))
        self.apply.setEnabled(bool(self.panel.review))

    def save(self):
        w = self.window
        w.current,i = update_review(w.lessons,self.draft,self.panel.review)
        w.refresh_templates()
        w.show_steps(i)
        self.accept()
