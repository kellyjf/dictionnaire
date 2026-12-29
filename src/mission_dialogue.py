"""Private speaker window. Only the active prompt and the learner's turns are displayed."""
from pathlib import Path

from PyQt5.QtCore import Qt, QSignalBlocker
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (QAction, QCheckBox, QDialog, QFileDialog, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSizePolicy, QSplitter,
    QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)

from desktop_style import THEME, caption, tool
from mission_conversation import Conversation, SUFFIX, OUTCOMES, RATINGS
from mission_scenes import FINISH, FREE, STARTS
from mission_views import button, combo, row, tr


def message(style):
    label = QLabel(wordWrap=True, textFormat=Qt.PlainText)
    label.setStyleSheet(style)
    label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    return label


def fill(widget, items, index):
    with QSignalBlocker(widget):
        widget.clear()
        widget.addItems(items)
        widget.setCurrentIndex(index)


def help_label(level):
    return (tr('Sans aide', 'Unaided'), tr('Débuts proposés', 'Openings shown'),
            tr('Fins proposées', 'Endings shown'))[level]


def outcome_labels():
    return (tr('Sans avis', 'Unjudged'), tr('Objectif confirmé', 'Goal confirmed'),
            tr('Non résolu', 'Unresolved'))


def rating_labels():
    return (tr('Sans avis', 'Unjudged'), tr('Forme utilisée', 'Used the target'),
            tr('À réessayer', 'Try again'))


def title(scene):
    return (scene.key + '  ·  ' if scene.key != 'hotel' else '') + tr(*scene.title)


class Dialogue(QDialog):
    def __init__(self, script, start='15.1', speak=None, parent=None):
        super().__init__(parent)
        self.session = Conversation(script, start)
        self.speak = speak
        self.setWindowTitle(tr('Missions · Conversation privée', 'Missions · Private conversation'))
        self.setStyleSheet(THEME)
        self.resize(925,605)
        self.setMinimumSize(740,510)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(15,12,15,10)
        outer.setSpacing(9)
        self.scene = combo()
        self.scene.setMinimumWidth(210)
        self.scene.setAccessibleName(tr('Situation de départ', 'Starting situation'))
        fill(self.scene, [title(script.scene(k)) for k in STARTS], STARTS.index(start))
        self.scene.currentIndexChanged.connect(self.switch)
        self.restart = button(self,tr('Recommencer','Restart'), self.begin, 'refresh')
        self.restore = button(self,tr('Rétablir le parcours','Restore path'), self.recover, 'history')
        self.open_file = tool('external', tr('Ouvrir une conversation privée','Open private conversation'))
        self.save_file = tool('backup', tr('Enregistrer sur cet appareil','Save on this device'))
        self.help = tool('usage', tr('Aide et raccourcis','Help and shortcuts'))
        self.open_file.clicked.connect(self.load)
        self.save_file.clicked.connect(self.save)
        self.help.clicked.connect(self.show_help)
        row(outer,self.scene,None,self.restart,self.restore,self.open_file,self.save_file,self.help)
        self.goal = message('background:#dcefeb;color:#154f4a;font-size:16px;padding:12px;border-radius:8px')
        outer.addWidget(self.goal)

        split = QSplitter()
        outer.addWidget(split,1)
        side = QWidget()
        left = QVBoxLayout(side)
        left.setContentsMargins(0,4,6,0)
        self.count = caption()
        left.addWidget(self.count)
        self.turns = QListWidget()
        self.turns.setWordWrap(True)
        self.turns.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.turns.setAccessibleName(tr('Mes réponses','My answers'))
        self.turns.itemActivated.connect(lambda _: self.revise())
        left.addWidget(self.turns)
        self.change = button(self,tr('Modifier la réponse','Change answer'),self.revise,'edit')
        left.addWidget(self.change)
        self.turns.currentRowChanged.connect(lambda n: self.change.setEnabled(n >= 0))
        split.addWidget(side)
        self.pages = QStackedWidget()
        split.addWidget(self.pages)
        split.setSizes([245,590])
        split.setChildrenCollapsible(False)
        self.play = self.page()
        self.review = self.reflection()
        self.pages.addWidget(self.play)
        self.pages.addWidget(self.review)

        self.back = button(self, tr('Retour à Missions', 'Back to Missions'), self.reject, 'back')
        self.results = button(self, '', self.show_results,'stats')
        self.privacy = caption(tr('Session privée · Aucun envoi ni enregistrement audio.',
                                  'Private session · Nothing sent or recorded as audio.'))
        self.privacy.setWordWrap(True)
        self.privacy.setAlignment(Qt.AlignCenter)
        row(outer, self.back, self.privacy, self.results).setStretch(1,1)
        # Keep Return in the editable response and avoid a dialog-wide default action.
        for control in self.findChildren(QPushButton):
            control.setAutoDefault(False)
        for control, keys in ((self.next,'Ctrl+Return'), (self.change,'Ctrl+E'),
                              (self.restore,'Ctrl+Z'), (self.open_file,'Ctrl+O'),
                              (self.save_file,'Ctrl+S'), (self.help,'F1'),
                              (self.cues,'Ctrl+J'), (self.hear,'Ctrl+L'), (self.back,'Ctrl+W')):
            action = QAction(control.toolTip() or control.text(), self)
            action.setShortcut(keys)
            action.triggered.connect(control.click)
            self.addAction(action)
            control.setToolTip(action.text() + '  ·  ' + action.shortcut().toString(QKeySequence.NativeText))
        self.render()

    def page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(8,4,0,0)
        self.speaker = caption()
        self.hear = tool('sound',tr('Écouter la réplique','Listen to this turn'))
        self.hear.clicked.connect(lambda: self.speak(self.session.node.prompt))
        row(box,self.speaker,None,self.hear)
        self.prompt = message('font-size:21px;color:#18394e;background:white;'
                               'padding:13px;border-radius:8px;font-weight:600')
        box.addWidget(self.prompt)
        self.intent = combo()
        self.intent.setAccessibleName(tr('Mon intention','My intention'))
        self.intent.currentIndexChanged.connect(lambda i: self.pick(intent=i))
        row(box,caption(tr('Intention','Intention')),self.intent).setStretch(1,1)
        self.cues = QCheckBox(tr('Voir les débuts de phrase','Show openings'))
        self.cues.toggled.connect(self.toggle)
        self.aid = caption()
        row(box,self.cues,None,self.aid)
        self.editor = QStackedWidget()
        box.addWidget(self.editor)
        own = QWidget()
        own_box = QVBoxLayout(own)
        own_box.setContentsMargins(0,0,0,0)
        self.words = QLineEdit()
        self.words.setMaxLength(500)
        self.words.setPlaceholderText(tr('Réponse écrite facultative…','Optional written answer…'))
        self.words.setAccessibleName(tr('Mes mots en français','My own words in French'))
        self.words.textChanged.connect(self.type_words)
        self.words.returnPressed.connect(self.advance)
        self.own_note = message('color:#496075;font-size:14px')
        own_box.addWidget(self.own_note)
        own_box.addWidget(self.words)
        self.editor.addWidget(own)
        guided = QWidget()
        guide = QVBoxLayout(guided)
        guide.setContentsMargins(0,0,0,0)
        self.frame = combo()
        self.ending = combo()
        self.frame.setPlaceholderText(tr('Choisir le début…','Choose an opening…'))
        self.ending.setPlaceholderText(tr('Choisir la fin…','Choose an ending…'))
        self.frame.setAccessibleName(tr('Début de phrase','Opening'))
        self.ending.setAccessibleName(tr('Fin de phrase','Ending'))
        self.frame.currentIndexChanged.connect(lambda i: self.pick(frame=i))
        self.ending.currentIndexChanged.connect(self.complete)
        guide.addWidget(self.frame)
        guide.addWidget(self.ending)
        self.editor.addWidget(guided)
        self.sample = message('color:#1e4970;background:#e2eef9;padding:9px;font-size:16px;border-radius:7px')
        box.addWidget(self.sample)
        box.addStretch()
        self.listen = tool('sound', tr('Écouter ma réponse','Listen to my answer'))
        self.listen.clicked.connect(self.read)
        self.next = button(self,tr('Continuer','Continue'), self.advance, 'next', True)
        row(box,self.listen,None,self.next)
        return page

    def reflection(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(10,4,0,0)
        self.debrief = message('color:#193d51;font-size:19px;font-weight:600')
        box.addWidget(self.debrief)
        self.partnership = message('font-size:15px;color:#274458')
        box.addWidget(self.partnership)
        self.outcome = combo()
        self.outcome.setAccessibleName(tr('Avis du partenaire','Partner confirmation'))
        self.rating = combo()
        self.rating.setAccessibleName(tr('Mon bilan','Self-report'))
        box.addWidget(self.outcome)
        self.target = message('font-size:15px;color:#274458')
        box.addWidget(self.target)
        box.addWidget(self.rating)
        self.outcome.currentIndexChanged.connect(self.assess)
        self.rating.currentIndexChanged.connect(self.assess)
        self.evidence = message('color:#165650;background:#dcefeb;padding:10px;border-radius:7px')
        box.addWidget(self.evidence)
        box.addStretch()
        self.record = button(self,tr('Garder ce bilan','Keep this result'),self.keep,'stats',True)
        row(box,None,self.record)
        return page

    def switch(self, index):
        self.session.select(STARTS[index])
        self.render()

    def begin(self):
        self.session.restart()
        self.render()

    def revise(self):
        index = self.turns.currentRow()
        if index >= 0:
            self.session.revise(index)
            self.render()
            self.intent.setFocus()

    def recover(self):
        self.session.restore()
        self.render()

    def render(self):
        session = self.session
        run = session.run
        with QSignalBlocker(self.scene):
            self.scene.setCurrentIndex(STARTS.index(session.start))
        scene = session.script.scene(session.mission)
        self.goal.setText(title(scene) + '    ·    ' + tr(*scene.goal))
        self.restore.setEnabled(session.can_restore)
        self.turns.clear()
        for i,(node,draft) in enumerate(session.turns(),1):
            text = draft.answer(node) or tr('Réponse orale','Spoken answer')
            item = QListWidgetItem(f'{i}   {text}\n     ' + help_label(draft.aid))
            item.setToolTip(text)
            self.turns.addItem(item)
        self.count.setText(tr('Mes réponses','My answers') + f'   ·   {len(run.answers)}')
        self.turns.setCurrentRow(len(run.answers)-1)
        self.change.setEnabled(bool(run.answers))
        self.results.setText(tr('Bilans','Results') + f'  ·  {len(session.results)}')
        self.results.setEnabled(bool(session.results))
        done = run.node == FINISH
        self.pages.setCurrentWidget(self.review if done else self.play)
        self.hear.setEnabled(not done and bool(self.speak))
        self.next.setEnabled(not done)
        self.cues.setEnabled(not done)
        if done:
            self.show_review()
            return
        node = session.node
        who = (tr('Échange libre','Free exchange') if node.key == FREE else
               tr('Réception','Receptionist') if node.mission == 'hotel' else tr('Votre ami','Your friend'))
        self.speaker.setText(who + '   ·   ' + tr('Tour','Turn') + f' {len(run.answers)+1}')
        self.prompt.setText(node.prompt)
        fill(self.intent, [tr(*choice.label) for choice in node.choices],run.draft.intent)
        self.intent.setEnabled(len(node.choices)>1)
        self.refresh_choices()

    def refresh_choices(self):
        d = self.session.run.draft
        frames = self.session.node.choices[d.intent].frames
        with QSignalBlocker(self.cues):
            self.cues.setChecked(d.guided)
        self.cues.setEnabled(bool(frames))
        self.cues.setVisible(bool(frames))
        self.aid.setText(help_label(d.aid))
        self.editor.setCurrentIndex(int(d.guided))
        self.own_note.setText(tr('Dites-le avec vos mots. Vous pouvez laisser le champ vide.',
                                 'Say it yourself. Leave the field blank for a spoken answer.')
                              if frames else tr('Poursuivez librement ou recommencez. Aucun modèle ici.',
                                                'Speak freely or restart. There is no model for this turn.'))
        with QSignalBlocker(self.words):
            self.words.setText(d.text)
        fill(self.frame, [f.stem for f in frames] if d.guided else [], d.frame if d.guided else -1)
        endings = frames[d.frame].endings if d.guided and d.frame>=0 else ()
        fill(self.ending,endings,d.ending if endings else -1)
        self.ending.setEnabled(bool(endings))
        self.update_answer()

    def pick(self, **selection):
        if not self.session.change(**selection):
            answer = QMessageBox.question(self, tr('Changer de formulation','Change wording'),
                tr('Ce choix efface une partie de votre phrase. Continuer ?',
                   'This choice clears an incompatible part of your answer. Continue?'),
                QMessageBox.Yes|QMessageBox.No, QMessageBox.No)
            if answer == QMessageBox.Yes:
                self.session.change(**selection, discard=True)
        self.refresh_choices()

    def toggle(self, checked):
        self.session.compose(guided=checked)
        self.refresh_choices()
        (self.frame if checked else self.words).setFocus()

    def complete(self, index):
        self.session.compose(ending=index)
        self.update_answer()

    def type_words(self, text):
        self.session.compose(text=text)
        self.update_answer()

    def update_answer(self):
        d = self.session.run.draft
        words = d.answer(self.session.node)
        self.sample.setText(words or '')
        self.sample.setVisible(d.guided and bool(words))
        self.listen.setEnabled(bool(words and self.speak))
        self.next.setEnabled(words is not None)
        self.next.setText(tr('Continuer','Continue') if words or d.guided else
                          tr('Je l’ai dit','I said it'))

    def read(self):
        self.speak(self.session.run.draft.answer(self.session.node))

    def advance(self):
        if self.next.isEnabled() and self.session.run.node != FINISH:
            self.session.advance()
            self.render()
            if self.session.run.node == FINISH:
                self.outcome.setFocus()
            elif self.intent.isEnabled():
                self.intent.setFocus()
            else:
                self.words.setFocus()

    def show_review(self):
        run = self.session.run
        key = self.session.mission
        self.debrief.setText(tr('Faites le point ensemble','Check with your partner'))
        prompt, target = {
            '15.1': (tr('Votre partenaire peut-il redire le projet et la première étape ?',
                        'Can your partner repeat your plan and your first step?'),
                     tr('Avez-vous formulé une intention ?', 'Did you express an intention?')),
            '15.4': (tr('Votre partenaire peut-il expliquer votre hésitation et ce qui vous ferait changer d’avis ?',
                        'Can your partner explain your hesitation and what would change your mind?'),
                     tr('Avez-vous employé « si » ou « à condition que » ?',
                        'Did you use si or à condition que?')),
            'hotel': (tr('Votre partenaire confirme-t-il que vous avez trouvé une solution ?',
                         'Does your partner agree you found a solution?'),
                      tr('Avez-vous formulé une demande polie ?', 'Did you make a polite request?')),
        }[key]
        self.partnership.setText(prompt)
        self.target.setText(target)
        fill(self.outcome, outcome_labels(), OUTCOMES.index(run.outcome))
        fill(self.rating, rating_labels(), RATINGS.index(run.rating))
        self.evidence.setText(help_label(run.aid)+'   ·   '+
            tr('Le bilan reste dans cette session.', 'This result stays in this session.'))
        self.record.setEnabled(not run.recorded)

    def assess(self):
        self.session.assess(OUTCOMES[self.outcome.currentIndex()],RATINGS[self.rating.currentIndex()])
        self.record.setEnabled(True)

    def keep(self):
        self.session.record()
        self.record.setEnabled(False)
        self.results.setText(tr('Bilans','Results') + f'  ·  {len(self.session.results)}')
        self.results.setEnabled(True)

    def show_results(self):
        d = QDialog(self)
        d.setWindowTitle(tr('Bilans de la session','Session results'))
        box = QVBoxLayout(d)
        view = QTextBrowser()
        lines = []
        for result in self.session.results:
            lines.append('   ·   '.join((title(self.session.script.scene(result.mission)),
                help_label(result.aid), outcome_labels()[OUTCOMES.index(result.outcome)],
                rating_labels()[RATINGS.index(result.rating)])))
        view.setPlainText('\n\n'.join(lines))
        box.addWidget(view)
        box.addWidget(button(d,tr('Fermer','Close'),d.accept))
        d.resize(650,340)
        d.exec_()
        d.deleteLater()

    def show_help(self):
        text = tr('Choisissez votre intention. Parlez librement ou affichez les débuts de phrase. '
                  'Masquer les choix ne retire pas l’aide déjà utilisée. Modifiez une réponse puis '
                  'rétablissez le parcours pour retrouver la première version. '
                  'Retour à Missions ou Échap permet de quitter à tout moment.',
                  'Choose your intention. Speak freely or show openings. Hiding the choices keeps '
                  'the help already used. Change an answer and use Restore path to recover your original. '
                  'Choose Back to Missions or press Esc to leave at any time.')
        keys = [a.shortcut().toString(QKeySequence.NativeText)+'   '+a.text() for a in self.actions()]
        QMessageBox.information(self,self.windowTitle(), text+'\n\n'+'\n'.join(keys))

    def save(self):
        name,_ = QFileDialog.getSaveFileName(self, tr('Enregistrer mes réponses et bilans sur cet appareil privé',
            'Save my answers and results on this personal device'), 'Missions'+SUFFIX, '*'+SUFFIX)
        if not name:
            return False
        if not name.endswith(SUFFIX):
            name += SUFFIX
            if Path(name).exists() and QMessageBox.question(self, 'Missions',
                    tr('Remplacer ce fichier ?', 'Replace this file?'),
                    QMessageBox.Yes|QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return False
        try:
            self.session.save(name)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self,'Missions',str(exc))
            return False
        return True

    def leave(self):
        if not self.session.dirty:
            return True
        decision = QMessageBox.question(self, tr('Conversation privée','Private conversation'),
            tr('Enregistrer vos réponses et bilans sur votre appareil personnel ? Sur un appareil '
               'partagé, choisissez Ignorer pour effacer la session.',
               'Save your answers and results on your personal device? On a shared device, '
               'choose Discard to clear this session.'),
            QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel, QMessageBox.Cancel)
        return decision == QMessageBox.Discard or (decision == QMessageBox.Save and self.save())

    def load(self):
        name,_ = QFileDialog.getOpenFileName(self, tr('Ouvrir une conversation','Open conversation'),
                                             '', '*'+SUFFIX)
        if not name:
            return
        try:
            session = Conversation.load(self.session.script,name)
        except (ValueError, OSError):
            QMessageBox.warning(self,'Missions',tr('Fichier illisible ou exercice modifié.',
                                                   'Unreadable file or changed exercise.'))
            return
        if self.leave():
            self.session = session
            self.render()

    def done(self, code):
        if self.leave():
            self.session = Conversation(self.session.script)
            self.render()
            super().done(code)
