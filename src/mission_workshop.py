"""Private, offline rehearsal of the travel lesson's conditional constructions."""
from dataclasses import replace

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (QAction, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton, QSizePolicy,
    QVBoxLayout, QWidget)

from desktop_style import caption
from mission_binding import FORMS, Workshop, clause, load_uses
from mission_board import Board, ConnectorButton, form_name
from mission_views import button, combo, row, tr


def reason_text(item):
    return {
        'order': tr('Cet ordre ne figure pas dans la source.', 'This order is missing from the source.'),
        'order_ok': tr('Le connecteur suit sa condition dans ses déplacements.',
                       'The connector moves with its condition.'),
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
        'subject': tr('Les sujets diffèrent. Gardez un sujet explicite avec « si » ou « à condition que ».',
                      'Different subjects. Keep an explicit subject with si or à condition que.'),
        'typical': tr('Forme habituelle, à titre indicatif', 'Usual form, for guidance only'),
        'type': tr('Changez la construction.', 'Change the construction.'),
        'mood': tr('Changez le mode du verbe.', 'Change the verb’s mood.'),
        'condition_ok': tr('La condition convient au modèle.', 'The condition fits the pattern.'),
    }[item.reason]


def explain(check):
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
    return '  '.join(notes) or tr('La condition indique dans quel cas le résultat se réalisera.',
                                   'The condition says when the result will happen.')


def state_label(check):
    if check.replacement:
        return tr('À transformer', 'Change form')
    return {'compatible': tr('Possible', 'Ready'), 'advisory': tr('Conseil', 'Advice'),
            'needs_change': tr('Autre construction', 'Different frame'),
            'unknown': tr('À vérifier', 'Review')}[check.status]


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
        uses = load_uses(db)
        self.exercises = {key: Workshop(uses) for key in ('pouvoir', 'avoir')}
        self.exercises['avoir'].start('je partirai', 'j’ai assez d’argent')
        self.session = self.exercises['pouvoir']
        self.selected = self.hover = None
        self.proposal = None
        self.message = ''
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 10, 16, 10)
        box.setSpacing(7)
        if 'use-0088' not in self.session.uses:
            self.session.uses.clear()
            box.addWidget(QLabel(tr('Vérifiez la source Atlas de « si » (use-0088).',
                                    'Check the Atlas record for si (use-0088).')))
            return
        self.example = combo([('Pouvoir  ·  Je réserverai', 'pouvoir'), ('Avoir  ·  Je partirai', 'avoir')])
        self.example.setMinimumWidth(245)
        self.example.setAccessibleName(tr('Exercice', 'Exercise'))
        self.example.currentIndexChanged.connect(self.switch_exercise)
        self.edit = button(self, tr('Mes idées','My ideas'), self.edit_ideas, 'edit')
        self.swap = button(self, tr('Inverser','Swap order'), self.move_condition, 'pairs')
        self.undo = button(self, tr('Annuler','Undo'), self.undo_last, 'history')
        self.listen = button(self, tr('Écouter','Listen'), self.read, 'sound')
        self.listen.setEnabled(bool(speak))
        row(box, self.example, None, self.undo)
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
        for n, key in enumerate(self.session.uses, 1):
            choice = ConnectorButton(key)
            choice.inspect.connect(self.inspect)
            choice.clicked.connect(lambda _, k=key: self.choose(k))
            self.choices[key] = choice
            self.shortcut(choice, f'Alt+{n}')
            bar.addWidget(choice, 1)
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
        self.addAction(self.attempt)
        self.convert = QAction(tr('Voir la réponse', 'Show completion'), self)
        self.convert.setShortcut('Alt+C')
        self.convert.triggered.connect(self.reveal)
        self.addAction(self.convert)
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
        menu = QMenu(self.change)
        for choice in self.choices.values():
            menu.addAction(choice.command)
        self.change.setMenu(menu)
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
        self.setContextMenuPolicy(Qt.ActionsContextMenu)
        for first, keys, name in ((True,'Alt+Up',tr('Condition au début','Move condition first')),
                                  (False,'Alt+Down',tr('Condition à la fin','Move condition last'))):
            action = QAction(name, self)
            action.setShortcut(keys)
            action.triggered.connect(lambda _, front=first: self.move_condition(front))
            self.addAction(action)
        self.refresh()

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
        self.session.assisted = True
        current = self.session.current
        use = self.session.uses[self.selected]
        check = current.check(use)
        issue = check.slots['m' if role == 'result' else use.dependent]
        if issue.replacement and self.convert.isEnabled():
            change = issue.replacement
            word = FORMS[change.verb][change.form][0]
            pattern = change.surface.replace(word, '____', 1)
            prompt = (tr('Omettez le sujet de la condition', 'Omit the subject of the condition')
                      if change.form == 'infinitive' else
                      tr('Conjuguez « {} »', 'Conjugate {}').format(change.verb))
            self.message = '   ·   '.join((prompt, form_name(change.form), pattern))
        else:
            self.message = reason_text(issue)
        self.refresh()

    def shortcut(self, control, keys):
        action = QAction(control.text(), self)
        action.setShortcut(keys)
        action.triggered.connect(control.click)
        self.addAction(action)
        control.command = action
        control.keys = action.shortcut().toString(QKeySequence.NativeText)
        control.setToolTip(control.text()+'  ·  '+control.keys)

    def switch_exercise(self):
        self.session = self.exercises[self.example.currentData()]
        self.dismiss()

    def edit_ideas(self):
        d = QDialog(self)
        d.setWindowTitle(tr('Mes idées · brouillon privé', 'My ideas · private draft'))
        form = QFormLayout(d)
        main = QLineEdit(self.session.current.main.surface if self.result.isHidden() else self.result.text())
        condition = QLineEdit(self.session.current.condition.surface if self.answer.isHidden() else self.answer.text())
        form.addRow(tr('Résultat','Result'), main)
        form.addRow('Condition', condition)
        form.addRow(QLabel(tr('Les formulations libres restent sans note.', 'Free wording stays ungraded.')))
        controls = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        controls.accepted.connect(d.accept)
        controls.rejected.connect(d.reject)
        form.addRow(controls)
        d.resize(490, d.sizeHint().height())
        if d.exec_() and main.text().strip() and condition.text().strip():
            self.session.edit(clause('result', main.text()), clause('condition', condition.text()))
            self.dismiss()
        d.deleteLater()

    def inspect(self, key):
        if self.selected or key == self.hover:
            return
        self.hover = key or None
        self.refresh()

    def choose(self, key):
        if key not in self.session.uses:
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
        if first != self.session.current.first:
            target = self.session.uses[self.selected or self.session.current.use_id]
            if target.variant(not self.session.current.first) is None or not self.session.swap():
                self.message = tr('Ordre indisponible dans Atlas.', 'Order unavailable in Atlas.')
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
        draft = self.proposal or replace(session.current, use_id=key)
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
        draft = self.proposal or self.session.current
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
        lines = [tr('Dans cet exercice, on pose une condition au présent pour un résultat futur.',
                    'This exercise sets a present condition for a future result.'),
                 tr('Enregistrer ouvre la comparaison de la phrase entière. Choisissez Comparer pour '
                    'entendre votre voix puis le modèle. Si Transcrire est disponible, relisez le texte '
                    'avant de le vérifier. Fermer efface la prise.',
                    'Record opens whole-sentence practice. Compare plays your voice then the example. '
                    'If Transcribe is available, review its text before checking. Closing erases the take.'),
                 tr('La flèche va toujours de la condition au résultat. Le changement d’ordre ne change pas le mode.',
                    'The arrow always points from condition to result. Changing order keeps the verb form.')]
        for slot in check.slots.values():
            text = slot.slot + '   ·   ' + reason_text(slot)
            if slot.required:
                text += '   ·   ' + form_name(slot.required)
            lines.append(text)
        lines.append('Atlas   ·   ' + '   ·   '.join(check.slots[use.dependent].source_ids))
        lines.append(tr('Raccourcis', 'Shortcuts') + '\n' + '\n'.join(
            a.shortcut().toString(QKeySequence.NativeText) + '   ' + a.text() for a in self.actions()))
        QMessageBox.information(self, title, '\n\n'.join(lines))

    def refresh(self):
        session = self.session
        current = session.current
        key = self.selected or self.hover or current.use_id
        use = session.uses[key]
        draft = self.proposal or replace(current, use_id=key)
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
        self.original.setText(tr('Au départ','Original') + '    ·    ' + source.condition.surface +
                              '     →     ' + source.main.surface)
        spoken = self.proposal or current
        prefix = (tr('Aperçu','Preview') if self.proposal else
                  tr('Phrase actuelle','Current') if key != current.use_id else '')
        self.reading.setText((prefix + '   ·   ' if prefix else '') + spoken.sentence(session.uses[spoken.use_id]))
        for code, choice in self.choices.items():
            option = session.uses[code]
            result = current.check(option)
            name = option.connector.lower()
            state = (tr('Aperçu','Preview') if self.proposal and code == key else state_label(result))
            choice.setText(name + '\n' + state)
            choice.setAccessibleName(name + ' · ' + state)
            choice.setAccessibleDescription(explain(result))
            choice.command.setText(name)
            choice.setToolTip(name + '  ·  ' + choice.keys + '\n' + explain(result))
            tint, border = ('#d9eeeb','#178075') if code == key else ('#ffffff','#c9d8dc')
            choice.setStyleSheet('QPushButton {font-size:14px; background:'+tint+
                                 ';border:1px solid '+border+';color:#124e50}' +
                                 'QPushButton:focus {border:2px solid #22649b}')
        note = self.message or explain(check)
        if confirm_subject:
            note = tr('La même personne fait-elle les deux actions ? Sinon, choisissez « si » ou « à condition que ».',
                      'Does the same person do both actions? If not, choose si or à condition que.')
            if self.ungraded:
                note += tr(' Formulation sans note.', ' This wording stays ungraded.')
        elif self.selected and use.dependent == 'i' and check.replacement and not self.message:
            note = tr('Qui fait les deux actions ? Essayez l’infinitif sans répéter le sujet.',
                      'Who does both actions? Try the infinitive without repeating the subject.')
        elif self.selected and ready:
            note = tr('Voulez-vous toujours exprimer cette condition ? Acceptez pour la garder.',
                      'Does this still express your condition? Accept to keep this version.')
        elif key == current.use_id and ready and not self.message:
            note = tr('Déplacez la condition avec son connecteur, puis essayez un autre connecteur.',
                      'Move the condition with its connector, then try another connector.')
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
                            use.construction + '   ·   Atlas ' + review)
        self.help_level.setText(tr('Avec aide','With help') if session.assisted
                                else tr('Sans aide','Unaided'))
