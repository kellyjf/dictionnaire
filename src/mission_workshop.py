"""Build clauses and rehearse a communicative objective in private."""
from dataclasses import replace

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (QAction, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton, QSizePolicy,
    QStackedLayout, QVBoxLayout, QWidget)

from desktop_style import caption, icon
from mission_binding import Workshop, clause, load_groups
from mission_clause_builder import ClauseBuilder, populate
from mission_board import Board, ConnectorButton, form_name
from mission_views import button, combo, row, tr


def reason_text(item):
    if item.reason == 'shared_subject':
        return tr('Même sujet pour les deux actions. Utilisez « {} » + infinitif ou changez de sujet pour le subjonctif.',
                  'Both actions have the same subject. Use « {} » + infinitive, or change one subject for the subjunctive.'
                  ).format(item.alternative)
    return {
        'order': tr('Cet ordre ne figure pas dans la source.', 'This order is missing from the source.'),
        'order_ok': tr('Cet ordre est possible.',
                       'This order is possible.'),
        'frame': tr('Ce modèle demande une autre construction.', 'This pattern needs a different construction.'),
        'fits': tr('La proposition convient.', 'The clause fits.'),
        'finite': tr('Exprimez ce fait avec un sujet et un verbe à l’indicatif.',
                     'State this fact with a subject and an indicative verb.'),
        'comparison': tr('Vérifiez le moment de la comparaison.', 'Check the time of the comparison.'),
        'imperfect': tr('Pour cette comparaison imaginaire, employez l’imparfait.',
                        'Use the imperfect in this imagined comparison.'),
        'source': tr('Emploi à vérifier dans Atlas.', 'Check this use in Atlas.'),
        'empty': tr('Complétez les deux idées.', 'Supply both ideas.'),
        'role': tr('Vérifiez le rôle de cette idée.', 'Check the role of this idea.'),
        'future': tr('Pour cet exercice, mettez le résultat au futur.',
                     'Use a future result in this exercise.'),
        'result_ok': tr('Le résultat est au futur.', 'The result is in the future.'),
        'present': tr('Pour cet exercice, mettez la condition au présent.',
                      'Use the present for the condition in this exercise.'),
        'no_rule': tr('Règle absente ou ambiguë. Faites vérifier ce choix.',
                      'Missing or ambiguous rule. Ask for review.'),
        'review': tr('Formulation libre. Gardez votre texte et demandez un avis.',
                     'Free wording. Keep your text and ask for review.'),
        'who': tr('Qui fait les deux actions ?', 'Who performs each action?'),
        'subject': tr('Les sujets diffèrent. Gardez une proposition avec un sujet explicite.',
                      'Different subjects. Choose a clause with an explicit subject.'),
        'typical': tr('Forme habituelle, à titre indicatif', 'Usual form, for guidance only'),
        'type': tr('Changez la construction.', 'Change the construction.'),
        'mood': tr('Changez le mode du verbe.', 'Change the verb’s mood.'),
        'condition_ok': tr('La condition convient au modèle.', 'The condition fits the pattern.'),
    }[item.reason]


def explain(check):
    if check.alternative:
        return reason_text(next(s for s in check.slots.values() if s.alternative))
    notes = []
    for item in check.slots.values():
        if item.status == 'compatible':
            continue
        note = reason_text(item)
        if item.reason in ('type', 'mood'):
            note = tr('Ce connecteur demande la forme « {} ». Essayez de changer le verbe.',
                      'This connector takes the {}. Try changing the verb.').format(
                          form_name(item.required).lower())
        elif item.reason == 'typical':
            note += '  ·  ' + form_name(item.required)
        notes.append(note)
    return '  '.join(dict.fromkeys(notes)) or tr('La forme convient. Vérifiez le sens.',
                                                'The form fits. Check the intended meaning.')


def state_label(check):
    if check.alternative:
        return tr('Même sujet','Same subject')+' → '+check.alternative
    if check.slots['c'].reason == 'frame':
        return tr('Autre modèle','Other pattern')
    if check.slots['c'].reason == 'order':
        return tr('Inverser','Swap order')
    if any(s.reason == 'subject' for s in check.slots.values()):
        return tr('Sujets différents','Different subjects')
    if any(s.reason in ('present','future','imperfect') for s in check.slots.values()):
        return tr('Changer le temps','Change tense')
    if check.replacement:
        return tr('Changer la forme', 'Change form')
    return {'compatible': tr('Forme correcte', 'Fits'), 'advisory': tr('Conseil', 'Advice'),
            'needs_change': tr('À corriger', 'Correct form'),
            'unknown': tr('Sans note', 'Ungraded')}[check.status]


def wording(pair):
    return tr(pair[0],pair[1]) or pair[0] or ''


def order_tip(use):
    first, last = use.variant(True) is not None, use.variant(False) is not None
    if not first and not last:
        return wording(use.frame)
    if first and last:
        return tr('Deux ordres possibles.', 'Both orders are possible.')
    role = use.objective.dependent if first else use.objective.main
    return tr('Commencez par « {} ».','Put the {} first.').format(tr(*role).lower())


def label(style):
    field = QLabel(wordWrap=True, textFormat=Qt.PlainText)
    field.setStyleSheet(style)
    field.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    return field


class ConnectorWorkshop(QWidget):
    def __init__(self, db, speak=None, silence=None):
        super().__init__()
        self.speak = speak
        self.silence = silence
        self.recorder = None
        self.require_review = False
        self.groups = load_groups(db)
        self.family_for = {key: family for family,uses in self.groups.items() for key in uses}
        self.exercises = {}
        self.session = Workshop(next(iter(self.groups.values()), {}))
        self.selected = self.hover = self.proposal = None
        self.message = ''
        self.pages = QStackedLayout(self)
        self.practice = QWidget()
        self.pages.addWidget(self.practice)
        box = QVBoxLayout(self.practice)
        box.setContentsMargins(14, 8, 14, 8)
        box.setSpacing(6)
        if not self.groups:
            box.addWidget(QLabel(tr('Aucun connecteur disponible. Vérifiez la copie Atlas.',
                                    'No available connectors. Check the Atlas copy.')))
            return
        self.builder = ClauseBuilder(self)
        self.pages.addWidget(self.builder)
        self.back = button(self,tr('Propositions','Build clauses'),self.show_builder,'back')
        self.objective = label('font-weight:600;color:#153a4b;font-size:16px')
        self.example = combo()
        self.example.setMinimumWidth(245)
        self.example.setAccessibleName(tr('Exercice', 'Exercise'))
        self.example.currentIndexChanged.connect(self.switch_exercise)
        self.edit = button(self, tr('Mes idées','My ideas'), self.edit_ideas, 'edit')
        self.swap = button(self, tr('Inverser','Swap order'), self.move_condition, 'pairs')
        self.undo = button(self, tr('Annuler','Undo'), self.undo_last, 'history')
        self.listen = button(self, tr('Écouter','Listen'), self.read, 'sound')
        self.listen.setEnabled(bool(speak))
        header = row(box, self.back, self.objective, self.example, self.undo)
        header.setStretch(1,2)
        header.setStretch(2,3)
        self.original = label('color:#536779; font-size:14px')
        box.addWidget(self.original)
        self.board = Board()
        self.board.inspect.connect(self.inspect)
        self.board.choose.connect(self.choose)
        self.board.swap.connect(self.move_condition)
        box.addWidget(self.board, 2)

        self.reading = label('font-size:21px; font-weight:600; color:#153a4b; padding:3px')
        self.reading.setAlignment(Qt.AlignCenter)
        self.reading.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(self.reading)
        self.choices = {}
        bar = QHBoxLayout()
        box.addLayout(bar)
        self.shortcuts = []
        for n in range(1,4):
            choice = ConnectorButton('')
            choice.inspect.connect(self.inspect)
            choice.clicked.connect(lambda _, b=choice: self.choose(b.key))
            self.shortcuts.append(choice)
            self.shortcut(choice, f'Alt+{n}')
            bar.addWidget(choice, 1)
        self.all_choices = QPushButton()
        self.all_choices.setMinimumHeight(46)
        self.all_choices.setToolTip(tr('Comparer toutes les formulations de cet objectif.',
                                       'Compare all formulations for this objective.'))
        bar.addWidget(self.all_choices)
        self.feedback = label('background:white; border-radius:7px; color:#184858; padding:9px; font-size:15px')
        box.addWidget(self.feedback)
        self.answer = self.board.condition.editor
        self.result = self.board.result.editor
        for editor in (self.answer, self.result):
            editor.returnPressed.connect(self.check_answer)
        self.answer.setToolTip(tr('Tapez ou dictez le verbe, la condition ou la phrase. Entrée pour vérifier.',
                                  'Type or dictate the verb, condition or sentence. Press Return to check.'))
        self.result.setToolTip(tr('Modifiez le résultat. Entrée pour vérifier.',
                                  'Edit the result. Press Return to check.'))
        self.attempt = QAction(tr('Modifier la phrase', 'Edit the phrase'), self)
        self.attempt.setShortcut('Alt+T')
        self.attempt.triggered.connect(self.try_form)
        self.practice.addAction(self.attempt)
        self.convert = QAction(tr('Voir la réponse', 'Show completion'), self)
        self.convert.setShortcut('Alt+C')
        self.convert.triggered.connect(self.reveal)
        self.practice.addAction(self.convert)
        self.hints = self.hint_button('condition')
        self.result_hints = self.hint_button('result')
        self.verify = button(self, tr('Vérifier','Check'), self.check_answer, primary=True)
        self.verify_result = button(self, tr('Vérifier','Check'), self.check_answer, primary=True)
        self.compare = button(self, tr('Comparer','Compare'), self.read_forms, 'sound')
        self.why = button(self, tr('Pourquoi ?','Why?'), self.details, 'usage')
        self.cancel = button(self, tr('Abandonner','Cancel'), self.dismiss)
        self.apply = button(self, tr('Accepter','Accept'), self.accept, primary=True)
        self.change = QPushButton(tr('Changer', 'Change'))
        self.change.setToolTip(tr('Choisir le connecteur', 'Choose a connector'))
        self.menu = QMenu(self.change)
        self.menu.setToolTipsVisible(True)
        self.menu.setStyleSheet('QMenu::item {padding:6px 24px 6px 32px} QMenu::item:selected {background:#d5edeb}'
                                'QMenu::item:disabled {color:#627280}')
        self.change.setMenu(self.menu)
        self.all_choices.setMenu(self.menu)
        self.board.marker.add_controls(self.change, self.cancel, self.why)
        self.record = button(self, tr('Enregistrer…', 'Record…'), self.record_sentence, 'microphone')
        self.record.setCursor(Qt.PointingHandCursor)
        self.board.result.header.addWidget(self.record)
        self.board.result.add_controls(self.swap, self.listen, self.result_hints, self.verify_result)
        self.board.condition.add_controls(self.edit, self.hints, self.verify, self.compare, self.apply)
        self.source = caption()
        self.help_level = caption()
        row(box, self.source, None, self.help_level)
        for control, keys in ((self.swap, 'Ctrl+Shift+S'), (self.undo, 'Ctrl+Z'), (self.listen, 'Ctrl+L'),
                              (self.record, 'Alt+R'), (self.cancel, 'Esc'), (self.why, 'F1'),
                              (self.apply, 'Ctrl+Return')):
            self.shortcut(control, keys)
        self.record.setToolTip(tr('Enregistrer et comparer la phrase entière', 'Record and compare the whole sentence')
                               + '  ·  ' + self.record.keys)
        self.why.setText('')
        self.listen.setText('')
        self.practice.setContextMenuPolicy(Qt.ActionsContextMenu)
        for first, keys, name in ((True,'Alt+Up',tr('Condition au début','Move condition first')),
                                  (False,'Alt+Down',tr('Condition à la fin','Move condition last'))):
            action = QAction(name, self)
            action.setShortcut(keys)
            action.triggered.connect(lambda _, front=first: self.move_condition(front))
            self.practice.addAction(action)
        self.activate(self.session.family, 0)

    def show_builder(self):
        if not self.groups:
            return
        self.pages.setCurrentWidget(self.builder)
        self.builder.goal.setFocus()

    def build(self):
        builder = self.builder
        self.activate(builder.family, builder.pair.currentIndex())
        session = self.session
        dep, main = builder.left.text.text().strip(), builder.right.text.text().strip()
        if (dep,main) != (session.original.condition.surface,session.original.main.surface):
            session.edit(clause('result',main,session.family),clause('condition',dep,session.family))
            self.dismiss()
        self.try_form()

    def activate(self, family, index):
        uses = self.groups[family]
        if (family,index) not in self.exercises:
            session = Workshop(uses)
            session.start(*reversed(session.objective.pairs()[index]))
            self.exercises[family,index] = session
        self.session = self.exercises[family,index]
        goal = self.session.objective
        self.objective.setText('2   '+tr(*goal.title))
        populate(self.example, [(p[0]+'  ·  '+p[1],i) for i,p in enumerate(goal.pairs())], index)
        self.choices = {}
        for i,choice in enumerate(self.shortcuts):
            choice.setVisible(i<len(uses))
            choice.command.setEnabled(i<len(uses))
            if i<len(uses):
                choice.key = list(uses)[i]
                self.choices[choice.key] = choice
        self.menu.clear()
        self.options = {}
        for key in uses:
            if key in self.choices:
                action = self.choices[key].command
                self.menu.addAction(action)
            else:
                action = self.menu.addAction('')
                action.triggered.connect(lambda _, k=key:self.choose(k))
            self.options[key] = action
        self.all_choices.setText(tr('Tous','All')+f' ({len(uses)})  ')
        self.pages.setCurrentWidget(self.practice)
        self.dismiss()

    def open_connector(self, key):
        family = self.family_for[key]
        builder = self.builder
        builder.goal.setCurrentIndex(builder.goal.findData(family))
        self.build()
        self.choose(key)

    def dictate(self, idea):
        if self.recorder:
            return
        try:
            from mission_recording import HELPER, SentenceRecorder
        except ImportError:
            HELPER = None
        if not HELPER or not HELPER.is_file():
            idea.text.setFocus()
            self.builder.note.setText(tr('Utilisez la dictée du système dans le champ sélectionné.',
                                         'Use system dictation in the selected field.'))
            return
        self.recorder = SentenceRecorder(idea.heading.text(),idea.models.item(0).text(),
                                         self.speak,self.silence,self,single_clause=True)
        self.recorder.setAttribute(Qt.WA_DeleteOnClose)
        def closed():
            if self.recorder.submitted:
                idea.text.setText(self.recorder.submitted)
                idea.text.setFocus()
            self.recorder = None
        self.recorder.finished.connect(closed)
        self.recorder.open()

    def hint_button(self, role):
        button = QPushButton(tr('Aide', 'Hints'))
        button.setToolTip(tr('Demander un indice ou une réponse', 'Ask for a hint or a completion'))
        menu = QMenu(button)
        menu.addAction(tr('Un indice', 'Give me a hint'), lambda: self.hint(role))
        if role == 'condition':
            menu.addAction(self.convert)
        button.setMenu(menu)
        return button

    def hint(self, role):
        if not self.selected:
            return
        self.session.assisted = True
        current = self.session.current
        use = self.session.uses[self.selected]
        check = current.check(use)
        issue = check.slots[use.main_slot if role == 'result' else use.idea_slot]
        if issue.replacement and self.convert.isEnabled():
            change = issue.replacement
            word = change.answer
            pattern = change.surface.replace(word, '____', 1)
            prompt = (tr('Omettez le sujet', 'Omit the subject')
                      if change.form == 'infinitive' else
                      tr('Conjuguez « {} »', 'Conjugate {}').format(change.verb))
            self.message = '   ·   '.join((prompt, form_name(change.tense if change.tense == 'imperfect' else change.form), pattern))
        else:
            self.message = reason_text(issue)
        self.refresh()

    def shortcut(self, control, keys):
        action = QAction(control.text(), self)
        action.setShortcut(keys)
        action.triggered.connect(control.click)
        self.practice.addAction(action)
        control.command = action
        control.keys = action.shortcut().toString(QKeySequence.NativeText)
        control.setToolTip(control.text()+'  ·  '+control.keys)

    def switch_exercise(self):
        index = self.example.currentData()
        self.builder.pair.setCurrentIndex(index)
        self.builder.pick_pair()
        self.activate(self.session.family,index)

    def edit_ideas(self):
        d = QDialog(self)
        d.setWindowTitle(tr('Mes idées · brouillon privé', 'My ideas · private draft'))
        form = QFormLayout(d)
        main = QLineEdit(self.session.current.main.surface if self.result.isHidden() else self.result.text())
        condition = QLineEdit(self.session.current.condition.surface if self.answer.isHidden() else self.answer.text())
        form.addRow(tr(*self.session.objective.main), main)
        form.addRow(tr(*self.session.objective.dependent), condition)
        form.addRow(QLabel(tr('Les formulations libres restent sans note.', 'Free wording stays ungraded.')))
        controls = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        controls.accepted.connect(d.accept)
        controls.rejected.connect(d.reject)
        form.addRow(controls)
        d.resize(490, d.sizeHint().height())
        if d.exec_() and main.text().strip() and condition.text().strip():
            self.session.edit(clause('result', main.text(),self.session.family),
                              clause('condition', condition.text(),self.session.family))
            self.builder.set_pair(condition.text(),main.text())
            self.dismiss()
        d.deleteLater()

    def inspect(self, key):
        if key and (check := self.session.current.check(self.session.uses[key])).alternative:
            self.feedback.setText(explain(check))
            return
        if not key and not self.hover:
            self.refresh()
            return
        if self.selected or key == self.hover:
            return
        self.hover = key or None
        self.refresh()

    def choose(self, key):
        if key not in self.session.uses:
            return
        use = self.session.uses[key]
        check = self.session.current.check(use)
        if check.alternative:
            self.feedback.setText(explain(check))
            return
        if use.variant(True) is None and use.variant(False) is None:
            lines = (wording(use.nuance), wording(use.frame), use.example,
                     tr('Ce modèle ne relie pas directement ces deux propositions.',
                        'This pattern cannot join these two clauses directly.'), use.id)
            QMessageBox.information(self,use.connector,'\n\n'.join(filter(None,lines)))
            return
        self.clear_preview()
        if key != self.session.current.use_id:
            self.selected = key
        self.refresh()
        self.try_form()

    def clear_preview(self):
        self.selected = self.hover = self.proposal = None
        self.message = ''
        self.answer.hide()
        self.result.hide()

    def dismiss(self):
        self.clear_preview()
        self.refresh()

    def move_condition(self, first=None):
        draft = self.proposal or self.session.preview(self.selected or self.session.current.use_id)
        if first != draft.first:
            self.hover = None
            target = self.session.uses[draft.use_id]
            if target.variant(not draft.first) is None or not self.session.swap():
                self.message = tr('Ordre fixe pour ce modèle. ', 'This pattern has a fixed order. ')+order_tip(target)
            elif self.proposal:
                self.proposal = replace(self.proposal, first=self.session.current.first)
        self.refresh()

    def undo_last(self):
        self.session.undo()
        self.dismiss()

    def try_form(self):
        for editor in (self.answer, self.result):
            if not editor.isHidden():
                editor.setFocus()
                editor.selectAll()
                break

    def check_answer(self):
        if not self.selected or not self.attempt.isEnabled():
            return
        candidate = self.session.try_phrases(self.selected,
            main=None if self.result.isHidden() else self.result.text(),
            condition=None if self.answer.isHidden() else self.answer.text())
        if candidate:
            self.proposal = candidate
            self.message = ''
        else:
            self.message = tr('Forme non reconnue. Réessayez ou gardez vos mots dans « Mes idées ».',
                              'Unrecognized form. Try again or keep your wording in My ideas.')
            self.try_form()
        self.refresh()

    def reveal(self):
        if self.selected and self.convert.isEnabled():
            self.proposal = self.session.preview(self.selected, reveal=True)
            self.message = ''
            self.refresh()

    def accept(self):
        if not self.selected or not self.apply.isEnabled():
            return
        # For an infinitive the button explicitly answers the shared-subject question.
        if self.session.accept(self.proposal or self.session.preview(self.selected),
                               same_subject=self.session.uses[self.selected].dependent == 'i',
                               ungraded=self.ungraded):
            self.dismiss()

    def record_sentence(self):
        if self.recorder:
            return
        try:
            from mission_recording import SentenceRecorder
        except ImportError:
            QMessageBox.warning(self, 'Audio', tr('Qt Multimedia est indisponible.',
                                                  'Qt Multimedia is unavailable.'))
            return
        session = self.session
        key = self.selected or session.current.use_id
        use = session.uses[key]
        draft = self.proposal or session.preview(key)
        check = draft.check(use)
        prompt = example = draft.sentence(use)
        if check.replacement:
            prompt = replace(draft, condition=clause('condition', '…')).sentence(use)
            example = replace(draft, condition=check.replacement).sentence(use)
        elif check.status != 'compatible':
            return
        self.recorder = SentenceRecorder(prompt, example, self.speak, self.silence, self)
        self.recorder.setAttribute(Qt.WA_DeleteOnClose)
        self.recorder.finished.connect(self.recording_closed)
        self.recorder.open()

    def recording_closed(self):
        if self.recorder.revealed:
            self.session.assisted = True
        if self.recorder.submitted and not self.answer.isHidden():
            self.answer.setText(self.recorder.submitted)
            self.answer.setFocus()
            self.answer.setCursorPosition(0)
            self.message = tr('Relisez le texte puis choisissez Vérifier.',
                              'Review the text, then choose Check.')
        self.recorder = None
        self.refresh()

    def read(self):
        draft = self.spoken
        if self.speak:
            self.speak(draft.sentence(self.session.uses[draft.use_id]))

    def read_forms(self):
        before, after = (self.proposal or self.session.current).contrast(self.session.original)
        self.speak(before, then=after)

    def details(self):
        use = self.session.uses[self.selected or self.hover or self.session.current.use_id]
        check = self.session.current.check(use)
        self.session.assisted = True
        self.refresh()
        title = tr('Pourquoi ce choix ?', 'Why this choice?')
        lines = [tr(*use.objective.title)+'   ·   '+wording(use.nuance),order_tip(use),
                 tr('Enregistrer ouvre la comparaison de la phrase entière. Choisissez Comparer pour '
                    'entendre votre voix puis le modèle. Si Transcrire est disponible, relisez le texte '
                    'avant de le vérifier. Fermer efface la prise.',
                    'Record opens whole-sentence practice. Compare plays your voice then the example. '
                    'If Transcribe is available, review its text before checking. Closing erases the take.'),
                 tr('La flèche indique la relation logique, quel que soit l’ordre de lecture.',
                    'The arrow shows the logical relationship in either reading order.')]
        for slot in check.slots.values():
            text = slot.slot + '   ·   ' + reason_text(slot)
            if slot.required:
                text += '   ·   ' + form_name(slot.required)
            lines.append(text)
        lines.append('Atlas   ·   ' + '   ·   '.join(check.slots[use.dependent].source_ids))
        lines.append(tr('Raccourcis', 'Shortcuts') + '\n' + '\n'.join(
            a.shortcut().toString(QKeySequence.NativeText) + '   ' + a.text() for a in self.practice.actions()))
        QMessageBox.information(self, title, '\n\n'.join(lines))

    def refresh(self):
        session = self.session
        current = session.current
        key = self.selected or self.hover or current.use_id
        use = session.uses[key]
        draft = self.proposal or session.preview(key)
        check = draft.check(use)
        if not self.hover and not self.selected and check.status == 'needs_change':
            self.selected = key
        ready = check.status in ('compatible', 'advisory')
        self.ungraded = check.status == 'unknown' and check.slots['c'].status == 'compatible'
        can_accept = bool(self.selected and (ready or self.ungraded))
        confirm_subject = can_accept and use.dependent == 'i'
        self.board.display(draft, use, check, editable=bool(self.selected))
        for block in (self.board.marker, self.board.condition, self.board.result):
            block.error.setToolTip(explain(check))
            block.editor.setAccessibleDescription(explain(check))
        source = session.original
        pair = (source.condition.surface,source.main.surface)
        self.original.setText(tr('Au départ','Original') + '    ·    ' +
                              '     →     '.join(pair if use.objective.toward_main else pair[::-1]))
        spoken = draft if self.selected and ready else current
        self.spoken = spoken
        prefix = tr('Essai','Try')+'   ·   ' if spoken != current else ''
        sentence = spoken.sentence(session.uses[spoken.use_id])
        if spoken.check(session.uses[spoken.use_id]).status == 'needs_change':
            sentence = tr('Corrigez la proposition marquée ×.', 'Correct the clause marked ×.')
        self.reading.setText(prefix+sentence)
        for code, action in self.options.items():
            option = session.uses[code]
            result = current.check(option)
            name = option.connector.lower()
            state = state_label(result)
            fit = result.status
            if result.slots['c'].reason == 'order' and session.preview(code).check(option).status == 'needs_change':
                result = session.preview(code).check(option)
                state = state_label(result)+' + '+tr('ordre','order')
            elif result.slots['c'].reason == 'order':
                fit = 'advisory'
            ink, tint, symbol = {
                'compatible': ('#106138','#e1f4e9','check'),
                'needs_change': ('#a12b31','#fce4e4','cross'),
                'advisory': ('#885415','#fff1d6','usage'),
                'blocked': ('#59636e','#e4e8eb','usage'),
                'unknown': ('#506073','#e7edf3','book')
            }[fit]
            blocked = bool(result.alternative)
            tip = explain(result) if blocked else '\n'.join(filter(None,(
                wording(option.nuance),order_tip(option),explain(result))))
            action.setEnabled(not blocked)
            action.setText(name+'   ·   '+state)
            action.setIcon(icon(symbol,ink))
            action.setToolTip(tip)
            if code not in self.choices:
                continue
            choice = self.choices[code]
            choice.setEnabled(not blocked)
            label = '→ '+result.alternative+' + inf.' if blocked else state
            choice.setText(name + '\n' + label)
            choice.setAccessibleName(name + ' · ' + state)
            choice.setAccessibleDescription(tip)
            choice.setToolTip(name + ('' if blocked else '  ·  ' + choice.keys) + '\n' + tip)
            border = '2px solid '+ink if code == key else '1px solid '+tint
            choice.setStyleSheet('QPushButton {font-size:14px; min-height:36px; padding:4px; background:'+tint+
                                 ';border:'+border+';color:'+ink+'}' +
                                 'QPushButton:focus {border:2px solid #22649b}')
        note = self.message or explain(check)
        if check.alternative:
            note = explain(check)
        elif confirm_subject:
            note = tr('La même personne fait-elle les deux actions ? Sinon, gardez un sujet explicite.',
                      'Does the same person do both actions? Otherwise keep an explicit subject.')
            if self.ungraded:
                note += tr(' Formulation sans note.', ' This wording stays ungraded.')
        elif self.selected and use.dependent == 'i' and check.replacement and not self.message:
            note = tr('Qui fait les deux actions ? Essayez l’infinitif sans répéter le sujet.',
                      'Who does both actions? Try the infinitive without repeating the subject.')
        elif ready and not self.message:
            prompt = (tr('Est-ce bien le sens voulu ?', 'Is this the meaning you intended?')
                      if self.selected else order_tip(use))
            note = '  ·  '.join(filter(None,(wording(use.nuance),prompt)))
        if draft.first != current.first:
            note = order_tip(use)+' '+note
        self.feedback.setText(note)
        if check.status == 'advisory':
            self.feedback.setText(explain(check))
        pair = spoken.contrast(session.original)
        self.compare.setVisible(bool(self.speak and pair and
                                     (self.proposal or not self.selected)))
        if pair:
            self.compare.setText(' → '.join(pair))
            self.compare.setAccessibleName(tr('Écouter les deux formes','Listen to both forms') +
                                           ' · ' + self.compare.text())
            self.compare.setToolTip(self.compare.accessibleName())
        self.undo.setEnabled(bool(session.history))
        editing_condition = not self.answer.isHidden()
        editing_result = not self.result.isHidden()
        self.edit.setVisible(not self.selected or editing_condition or editing_result)
        self.edit.setText('' if editing_condition or pair else self.edit.accessibleName())
        self.attempt.setEnabled(editing_condition or editing_result)
        self.hints.setVisible(editing_condition)
        self.verify.setVisible(editing_condition)
        self.result_hints.setVisible(editing_result)
        self.verify_result.setVisible(editing_result)
        self.convert.setVisible(bool(editing_condition and check.replacement))
        self.convert.setEnabled(editing_condition and bool(check.replacement))
        self.record.setVisible(check.status == 'compatible' or bool(check.replacement))
        self.swap.setVisible(not editing_result)
        self.listen.setVisible(not editing_result)
        self.listen.setEnabled(bool(self.speak and spoken.check(session.uses[spoken.use_id]).status
                                    not in ('blocked','needs_change')))
        self.change.setVisible(not self.selected)
        if self.ungraded:
            accept = (tr('Oui, garder sans note', 'Yes, keep ungraded') if confirm_subject
                      else tr('Garder sans note','Keep ungraded'))
        else:
            accept = tr('Oui, accepter', 'Yes, accept') if confirm_subject else tr('Accepter','Accept')
        self.apply.setText(accept)
        self.apply.setAccessibleName(self.apply.text())
        self.apply.setAccessibleDescription(note)
        self.apply.command.setText(self.apply.text())
        self.apply.setToolTip(self.apply.text()+'  ·  '+self.apply.keys)
        self.apply.setVisible(can_accept)
        self.apply.setEnabled(can_accept)
        self.cancel.setVisible(bool(self.selected))
        for control in (self.undo, self.cancel, self.apply, self.listen, self.swap, self.why, self.record):
            control.command.setEnabled(control.isEnabled() and not control.isHidden())
        review = tr('approuvé','approved') if use.review == 'approved' else tr('à vérifier','pending')
        self.source.setText(tr('Aperçu privé','Private preview') + '   ·   ' + use.id + '   ·   ' +
                            use.construction + '   ·   Atlas' + (' '+review if self.require_review else ''))
        self.help_level.setText(tr('Avec aide','With help') if session.assisted
                                else tr('Sans aide','Unaided'))
