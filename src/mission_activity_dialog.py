"""Edit, prepare and preview a single draft activity."""
from PyQt5.QtCore import Qt, QRect, QSignalBlocker
from PyQt5.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QGridLayout, QInputDialog,
                             QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
                             QShortcut, QSizePolicy, QSpinBox, QSplitter, QTextBrowser, QVBoxLayout, QWidget)

from desktop_style import caption, tool
from interface_language import current_language
from mission_activity import attached, missing, needs, suggestions
from mission_catalog import content, fold, resolve
from mission_handouts import activity_preview
from mission_pdf_viewer import HandoutViewer
from mission_pilot import live_cue
from mission_planning import REVIEW
from mission_views import button, combo, explain, kind_name, review_status, row, tr


class ActivityEditor(QDialog):
    def __init__(self, parent, title, step, cue):
        super().__init__(parent)
        self.setWindowTitle(tr('Modifier l’activité','Edit activity'))
        box = QVBoxLayout(self)
        heading = QLabel(title)
        heading.setTextFormat(Qt.PlainText)
        heading.setToolTip(title)
        heading.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        heading.setStyleSheet('font-size:18px;font-weight:bold;color:#116d65')
        self.minutes = QSpinBox()
        limits = (5,10) if step.activity_id==REVIEW else (1,360)
        self.minutes.setRange(*limits)
        self.minutes.setValue(step.minutes)
        self.minutes.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Fixed)
        label = QLabel('Minutes')
        label.setBuddy(self.minutes)
        row(box,heading,label,self.minutes).setStretch(0,1)

        self.split = QSplitter(Qt.Vertical)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(8)
        self.split.setStyleSheet('QSplitter::handle {background:#d2e1e4; margin:3px 0}'
                                 'QSplitter::handle:hover {background:#11796f}')
        box.addWidget(self.split,1)
        self.prompt,self.english = self.pair(
            (tr('Consigne commune','Shared prompt'),step.prompt),
            (tr('Consigne en anglais','English instructions'),step.prompt_en))
        self.cue,self.note = self.pair(
            (tr('Animateur uniquement','Animator only'),cue),
            (tr('Note privée','Private note'),step.notes))
        explain(self.split.handle(1),'Glisser pour répartir la hauteur entre les deux rangées.',
                'Drag to divide the space between the two rows.')
        self.english.setPlaceholderText(tr('Gardez les exemples en français. Laissez vide pour reprendre la consigne commune.',
                                           'Keep examples in French. Leave blank to use the shared prompt.'))
        self.cue.setPlaceholderText(tr('Que révéler et à quel moment ?', 'What to reveal and when.'))
        self.note.setPlaceholderText(tr('Pour vous, hors des deux fiches.', 'For you only. Omitted from both packets.'))
        explain(self.cue,'Dossier d’animation et console uniquement.','Only in the animator packet and console.')
        explain(self.note,'La note reste dans le brouillon.','This planning note stays in the draft.')
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel|QDialogButtonBox.Save)
        self.save = buttons.button(QDialogButtonBox.Save)
        self.save.setProperty('primary',True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.prompt.textChanged.connect(self.validate)
        self.validate()
        self.prompt.setFocus()

        # Start just tall enough for the existing text. Extra height goes to the directions.
        width = min(1016,parent.width()-32)
        column = QRect(0,0,width//2-40,10000)

        def height(fields,lines):
            metrics = fields[0].fontMetrics()
            text_height = max(metrics.boundingRect(column,Qt.TextWordWrap,f.toPlainText()).height()
                              for f in fields)
            return max(lines*metrics.lineSpacing(),text_height)+metrics.lineSpacing()+24

        minimum = [self.split.widget(i).minimumSizeHint().height() for i in range(2)]
        controls = self.minimumSizeHint().height()-sum(minimum)
        space = parent.height()-48-controls
        shared = height((self.prompt,self.english),4)
        private = max(minimum[1],min(height((self.cue,self.note),2),max(space//2,space-shared)))
        self.resize(width,controls+min(space,shared+private))
        self.split.setSizes([shared,private])
        self.split.setStretchFactor(0,1)
        self.split.setStretchFactor(1,0)

    def pair(self,*fields):
        section = QWidget()
        grid = QGridLayout(section)
        grid.setContentsMargins(0,0,0,0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(4)
        editors = []
        for column,(name,text) in enumerate(fields):
            editor = QPlainTextEdit(text or '')
            editor.setTabChangesFocus(True)
            editor.setAccessibleName(name)
            label = QLabel(name)
            label.setBuddy(editor)
            label.setStyleSheet('font-weight:bold;color:#385668')
            grid.addWidget(label,0,column)
            grid.addWidget(editor,1,column)
            grid.setColumnStretch(column,1)
            editors.append(editor)
        self.split.addWidget(section)
        return editors

    def validate(self):
        self.save.setEnabled(bool(self.prompt.toPlainText().strip()))


def guidance(guide, picks, catalog):
    gaps = missing(guide,picks,catalog)
    if gaps:
        return tr('À choisir','Still needed')+' · '+', '.join(tr(*g.title) for g in gaps)
    if not guide:
        return tr('Aucune ressource nécessaire.','No extra resources needed.')
    if not any(g.required for g in guide):
        return tr('Facultatif','Optional')+' · '+tr(*guide[0].title)
    return tr('Ressources nécessaires jointes.','Required resources attached.')


class ResourceGuide(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.catalog = window.explorer.catalog
        self.position = window.steps.currentRow()+1
        self.activity = resolve(window.db,window.current.steps[self.position-1].activity_id)
        self.guide = needs(self.activity)
        self.setWindowTitle(tr('Choisir les ressources','Choose resources'))
        self.resize(740,495)
        box = QVBoxLayout(self)
        title = QLabel(self.activity.label(current_language()))
        title.setTextFormat(Qt.PlainText)
        title.setStyleSheet('font-size:18px;font-weight:bold;color:#116d65')
        self.progress = caption()
        self.progress.setWordWrap(True)
        box.addWidget(title)
        box.addWidget(self.progress)
        split = QSplitter()
        split.setChildrenCollapsible(False)
        self.checklist = QListWidget()
        self.checklist.setAccessibleName(tr('Ressources à choisir','Activity resource checklist'))
        self.checklist.setWordWrap(True)
        self.checklist.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        split.addWidget(self.checklist)
        right = QWidget()
        details = QVBoxLayout(right)
        details.setContentsMargins(6,0,0,0)
        self.help = QLabel(wordWrap=True)
        details.addWidget(self.help)
        self.search = QLineEdit(placeholderText=tr('Filtrer les choix…','Filter choices…'))
        self.search.setClearButtonEnabled(True)
        self.count = caption()
        row(details,self.search,self.count)
        self.options = QListWidget()
        self.options.setAccessibleName(tr('Ressources proposées','Suggested resources'))
        self.options.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        details.addWidget(self.options,3)
        self.detail = QTextBrowser()
        details.addWidget(self.detail,2)
        self.audience = caption()
        self.audience.setWordWrap(True)
        self.cue = button(self,tr('Écrire une consigne…','Write a cue…'),self.write_cue)
        explain(self.cue,'Préparer une consigne privée pour cette activité.',
                'Write a private cue for the animator to use during this activity.')
        self.add = button(self,tr('Ajouter à l’activité','Add to activity'),self.attach,'plus',True)
        explain(self.add,'Enregistrer uniquement la ressource choisie dans le brouillon.',
                'Save only this resource to the selected draft activity.')
        row(details,self.audience,None,self.cue,self.add)
        split.addWidget(right)
        split.setSizes([205,500])
        box.addWidget(split,1)
        self.receipt = caption(tr('Chaque ajout enregistre le brouillon.','Each addition saves the draft.'))
        self.receipt.setWordWrap(True)
        preview = button(self,tr('Aperçu de l’activité','Preview activity'),
                         lambda:window.preview_activity(parent=self),'book')
        self.done = button(self,tr('Fermer','Done'),self.accept)
        row(box,self.receipt,preview,self.done).setStretch(0,1)
        self.checklist.currentRowChanged.connect(self.choose)
        self.options.currentItemChanged.connect(self.describe)
        self.search.textChanged.connect(self.filter)
        for control in (preview,self.cue,self.add,self.done):
            control.setAutoDefault(False)
        self.refresh()

    def refresh(self):
        self.catalog.refresh()
        self.picks = [p for p in self.window.current.selections if p.position==self.position]
        self.progress.setText(guidance(self.guide,self.picks,self.catalog))
        with QSignalBlocker(self.checklist):
            self.checklist.clear()
            pending = []
            for i,need in enumerate(self.guide):
                count = len(attached(need,self.picks,self.catalog))
                if not count:
                    pending.append(i)
                label = tr('Nécessaire','Required') if need.required else tr('Facultatif','Optional')
                if count:
                    label = '✓ '+tr('Joint','Attached')+f'  ·  {count}'
                item = QListWidgetItem(tr(*need.title)+'\n'+label,self.checklist)
                item.setToolTip(tr(*need.help))
            index = next((i for i in pending if self.guide[i].required),pending[0] if pending else 0)
        self.checklist.setCurrentRow(index)

    def choose(self,index):
        if index<0:
            return
        self.need = self.guide[index]
        self.help.setText(tr(*self.need.help))
        self.cue.setVisible(self.need.role=='partner')
        self.audience.setText(tr('Pour tous','Shared with everyone') if self.need.role=='prompt' else
                              tr('Animateur uniquement','Animator only'))
        preferred = set()
        if self.need.kind=='mission':
            preferred = {r[0] for r in self.window.db.execute('''SELECT m.resource_id FROM lm_mission m
                JOIN lm_lesson l ON m.context_id=l.theme_id WHERE l.id=?''',(self.window.lesson,))}
            if not self.need.required:
                earlier = {p.resource_id for p in self.window.current.selections
                           if p.position<self.position and p.role=='prompt' and
                           (r:=self.catalog.items.get(p.resource_id)) and r.kind=='mission'}
                preferred = earlier or preferred
        self.results = suggestions(self.need,self.picks,self.catalog,current_language(),preferred=preferred)
        self.chosen = attached(self.need,self.picks,self.catalog)
        self.cue.setText((tr('Modifier la consigne…','Edit cue…') if self.chosen else
                          tr('Écrire une consigne…','Write a cue…')))
        with QSignalBlocker(self.search):
            self.search.clear()
        self.filter()

    def filter(self):
        query = fold(self.search.text())
        self.options.clear()
        for r in self.results:
            if query not in fold(' '.join((r.key,r.fr,r.en))):
                continue
            fr,en = live_cue(r.fr,r.en) if self.need.role=='partner' else (r.fr,r.en)
            label = (en if current_language()=='en' and en and r.kind in ('mission','partner','key') else fr)
            if r.kind=='mission':
                label = r.key+'  ·  '+label
            item = QListWidgetItem(('✓  ' if r.id in self.chosen else '')+label,self.options)
            item.setData(Qt.UserRole,r)
            item.setToolTip(label)
        self.count.setText(f'{self.options.count()} / {len(self.results)}')
        self.options.setCurrentRow(0)
        if not self.options.count():
            self.describe(None)

    def describe(self,item):
        self.add.setEnabled(False)
        if not item:
            self.detail.setPlainText(tr('Aucun choix disponible. Vérifiez le filtre ou adaptez la consigne.',
                                        'No choices available. Check the filter or adapt the directions.'))
            return
        r = item.data(Qt.UserRole)
        try:
            fr,en = content(self.window.db,r)
        except ValueError as error:
            self.detail.setPlainText(str(error))
            return
        if self.need.role=='partner':
            fr,en = live_cue(fr,en)
        status = ' · '.join(review_status(r)) if self.window.lessons.require_review else ''
        self.detail.setPlainText('\n'.join(filter(None,[fr,en,status])))
        self.add.setEnabled(r.id not in self.chosen)

    def attach(self):
        resource = self.options.currentItem().data(Qt.UserRole)
        if resolve(self.window.db,resource.id)!=resource:
            raise ValueError(tr('Ressource modifiée. Rouvrez la liste.','Resource changed. Reopen the guide.'))
        self.window.add_to_step(self.position,[(resource,self.need.role)])
        self.receipt.setText(tr('Ajout enregistré','Added to draft')+' · '+tr(*self.need.title))
        self.refresh()

    def write_cue(self):
        previous = next((p for p in self.picks if p.resource_id in self.chosen and p.role=='partner'),None)
        original = ''
        if previous:
            r = resolve(self.window.db,previous.resource_id)
            original = live_cue(r.fr,r.en)[0]
        text,ok = QInputDialog.getMultiLineText(self,tr('Animateur uniquement','Animator only'),
            tr('Que révéler et à quel moment ?', 'What should the animator reveal, and when?'),original)
        if not ok or not text.strip() or text.strip()==original:
            return
        draft = self.window.current
        self.window.save(draft.steps,draft.selections,self.position-1,
                         cue=(self.position,previous,text.strip()))
        self.receipt.setText(tr('Consigne enregistrée','Live cue saved to draft'))
        self.refresh()


class ActivityPreview(QDialog):
    """A read-only view. Switching audience never changes the export controls."""
    def __init__(self, parent, step, position, english, message):
        super().__init__(parent)
        self.setWindowTitle(tr('Aperçu de l’activité','Preview activity'))
        self.resize(650,min(700,max(460,parent.height()-36)))
        self.step = step
        self.position = position
        box = QVBoxLayout(self)
        self.role = combo([(kind_name(k),k) for k in ('participant','animator')])
        self.role.setMinimumContentsLength(12)
        self.role.setAccessibleName(tr('Destinataire','Audience'))
        self.english = QCheckBox(tr('Consignes en anglais','English instructions'))
        self.english.setChecked(english)
        self.done = button(self,tr('Fermer','Close'),self.accept)
        row(box,self.role,self.english,None,self.done)
        info = caption(message)
        info.setWordWrap(True)
        box.addWidget(info)
        self.viewer = HandoutViewer()
        self.viewer.setAccessibleName(tr('Aperçu privé de la fiche','Private handout preview'))
        box.addWidget(self.viewer,1)
        self.previous = tool('back',tr('Page précédente','Previous page'))
        self.next = tool('next',tr('Page suivante','Next page'))
        self.page = caption()
        smaller = tool('minus',tr('Réduire','Zoom out'))
        larger = tool('plus',tr('Agrandir','Zoom in'))
        smaller.clicked.connect(lambda:self.viewer.set_zoom(self.viewer.zoom/1.2))
        larger.clicked.connect(lambda:self.viewer.set_zoom(self.viewer.zoom*1.2))
        fit = button(self,tr('Page entière','Fit page'),lambda:self.viewer.set_zoom(1),'fit')
        self.hint = caption()
        self.hint.setWordWrap(True)
        row(box,self.previous,self.page,self.next,self.hint,smaller,larger,fit).setStretch(3,1)
        self.role.currentIndexChanged.connect(self.refresh)
        self.english.toggled.connect(self.refresh)
        self.viewer.turn.connect(self.turn)
        for control,delta,keys in ((self.previous,-1,('Left','PgUp')),(self.next,1,('Right','PgDown'))):
            control.clicked.connect(lambda checked=False,d=delta:self.turn(d))
            for key in keys:
                QShortcut(key,self,activated=control.click)
        self.refresh()

    def refresh(self):
        role = self.role.currentData()
        self.hint.setText(tr('Dossier privé de l’animateur','Private animator packet') if role=='animator' else
                          tr('Fiche commune à tous les participants','Shared participant handout'))
        self.data,self.pages = activity_preview(self.step,self.position,role,self.english.isChecked())
        self.show_page(0)

    def turn(self,delta):
        self.show_page(max(0,min(self.viewer.page+delta,self.pages-1)))

    def show_page(self,index):
        self.viewer.display(self.data,index)
        self.page.setText(f'{index+1} / {self.pages}')
        self.previous.setEnabled(index>0)
        self.next.setEnabled(index+1<self.pages)
