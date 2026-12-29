"""Teacher controls and an independent participant window for a live meeting."""
from html import escape
import sqlite3

from PyQt5.QtCore import Qt, QSignalBlocker, QTimer, pyqtSignal
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (QAction, QApplication, QDialog, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QShortcut, QSplitter,
    QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)

from desktop_style import caption
from mission_lessons import Conflict
from mission_meeting import Meeting
from mission_pilot import classroom_text, live_cue
from mission_views import button, delete_note, guarded, row, tr


def duration(seconds):
    minutes, remainder = divmod(seconds, 60)
    return f'{minutes:02}:{remainder:02}'


class Presenter(QWidget):
    """No database, session, teacher widgets or private text in this window."""
    note_requested = pyqtSignal()
    toggle_requested = pyqtSignal()
    dismissed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle(tr('Missions · Participants', 'Missions · Participants'))
        self.setStyleSheet('QWidget {background:#153448; color:white} '
                           'QTextBrowser {border:none; font-size:27px}')
        self.resize(880, 540)
        box = QVBoxLayout(self)
        box.setContentsMargins(36, 28, 36, 24)
        self.title = QLabel(textFormat=Qt.PlainText, wordWrap=True)
        self.title.setStyleSheet('font-size:26px; font-weight:bold; color:#a7e2d9')
        self.time = QLabel()
        self.time.setStyleSheet('font-size:34px; font-weight:bold')
        row(box, self.title, self.time).setStretch(0, 1)
        self.words = QTextBrowser()
        box.addWidget(self.words)
        QShortcut('Esc', self, activated=self.close)
        QShortcut('Ctrl+P', self, activated=self.close)
        QShortcut('Space', self, activated=self.toggle_requested.emit)
        QShortcut('N', self, activated=self.note_requested.emit)

    def display(self, step, position):
        self.title.setText(f'{position}   ·   ' + step['title'])
        self.words.setPlainText('\n\n'.join([step['prompt'], *(x['fr'] for x in step['items'])]))

    def closeEvent(self, event):
        self.words.clear()
        self.title.clear()
        self.dismissed.emit()
        super().closeEvent(event)


class AgendaPreview:
    """Browse an agenda without creating a meeting or writing to its timing record."""
    running = False

    def __init__(self, db, mid, packet):
        self.id = mid
        self.packet = packet
        self.steps = packet['steps']
        self.position = 1
        self.runs = {pos:(seconds,status) for pos,seconds,status in db.execute(
            'SELECT position,seconds,status FROM lm_run WHERE meeting_id=?',(mid,))}

    @property
    def step(self):
        return self.steps[self.position-1]


class MeetingConsole(QDialog):
    def __init__(self, lessons, mid, parent, *, start=False, preview=None):
        super().__init__(parent)
        self.book = lessons
        self.preview = preview is not None
        self.meeting = (AgendaPreview(lessons.db,mid,preview) if self.preview else
                        Meeting(lessons, mid, start=start))
        self.setWindowTitle(tr('Missions · Console de séance', 'Missions · Meeting console'))
        self.resize(960, 620)
        self.projector = Presenter()
        self.projector.note_requested.connect(self.open_note)
        self.projector.toggle_requested.connect(self.toggle_clock)
        self.projector.dismissed.connect(self.projection_ended)
        self.finished.connect(self.projector.deleteLater)
        self.focus_before_note = None
        self.editing_note = None
        self.setMinimumSize(720, 480)
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 12, 14, 10)
        box.setSpacing(10)
        self.menu = QMenu(self)
        self.actions_button = QPushButton(tr('Commandes', 'Controls'))
        self.actions_button.setMenu(self.menu)
        self.actions_button.setAutoDefault(False)
        self.heading = caption()
        self.previous = self.control(tr('Retour', 'Back'), self.back, 'Alt+Left', 'back')
        self.skip = self.control(tr('Passer', 'Skip'), self.skip_step, 'Alt+Down')
        self.next = self.control(tr('Suivante', 'Next activity'), self.advance, 'Alt+Right', 'next', True)
        row(box, self.actions_button, self.heading, None, self.previous, self.skip, self.next)
        self.sheet = QListWidget()
        self.sheet.setAccessibleName(tr('Déroulé', 'Run sheet'))
        self.sheet.setMinimumWidth(148)
        self.sheet.setWordWrap(True)
        self.sheet.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.sheet.setStyleSheet('font-size:14px')
        self.sheet.setTextElideMode(Qt.ElideRight)
        self.sheet.currentRowChanged.connect(self.select_step)
        split = QSplitter()
        split.setChildrenCollapsible(False)
        split.addWidget(self.sheet)
        panel = QWidget()
        body = QVBoxLayout(panel)
        body.setContentsMargins(10, 0, 0, 0)
        self.title = QLabel(wordWrap=True, textFormat=Qt.PlainText)
        self.title.setStyleSheet('color:#14675f; font-size:20px; font-weight:bold')
        body.addWidget(self.title)
        line = QHBoxLayout()
        self.timer_card = QLabel(alignment=Qt.AlignCenter)
        self.timer_card.setFixedWidth(150)
        self.directions = QTextBrowser()
        self.directions.setAccessibleName(tr('Consigne et animation', 'Instructions and teacher cue'))
        self.directions.setStyleSheet('font-size:17px; padding:6px')
        line.addWidget(self.timer_card)
        line.addWidget(self.directions, 1)
        body.addLayout(line, 1)
        self.toggle = self.control('', self.toggle_clock, 'Space')
        self.repeat = self.control(tr('Répéter', 'Repeat'), self.repeat_step, 'Alt+R')
        self.project = self.control(tr('Projeter', 'Present'), self.toggle_projector, 'Ctrl+P', 'external')
        self.note = self.control(tr('Note', 'Note'), self.open_note, 'N', 'edit')
        row(body, self.toggle, self.repeat, None, self.project, self.note)
        self.lower = QStackedWidget()
        self.up_next = QLabel(wordWrap=True, textFormat=Qt.PlainText)
        self.up_next.setStyleSheet('background:#dcebf8; color:#183c57; padding:12px; border-radius:7px')
        self.lower.addWidget(self.up_next)
        editor = QWidget()
        edit_box = QVBoxLayout(editor)
        edit_box.setContentsMargins(0, 0, 0, 0)
        self.entry = QPlainTextEdit()
        self.entry.setPlaceholderText(tr('Observation privée, sans nom…', 'Private observation, no names…'))
        self.entry.setAccessibleName(self.entry.placeholderText())
        self.entry.setTabChangesFocus(True)
        edit_box.addWidget(self.entry)
        self.save = self.control(tr('Enregistrer', 'Save note'), self.save_note, 'Ctrl+Return', 'plus', True)
        self.cancel = button(self, tr('Annuler', 'Cancel'), self.cancel_note)
        self.cancel.setAutoDefault(False)
        row(edit_box, caption(tr('Note privée', 'Private note')), None, self.cancel, self.save)
        self.lower.addWidget(editor)
        self.lower.setFixedHeight(120)
        body.addWidget(self.lower)
        self.saved_panel = QWidget()
        saved_box = QVBoxLayout(self.saved_panel)
        saved_box.setContentsMargins(0,0,0,0)
        self.saved_notes = QListWidget()
        self.saved_notes.setFixedHeight(74)
        self.saved_notes.setWordWrap(True)
        self.saved_notes.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.saved_notes.setAccessibleName(tr('Notes de cette activité','Notes for this activity'))
        self.saved_notes.itemDoubleClicked.connect(guarded(self,self.edit_saved))
        self.edit_note = button(self,tr('Modifier','Edit'),self.edit_saved)
        self.delete_note = button(self,tr('Supprimer','Delete'),self.delete_saved)
        row(saved_box,self.saved_notes,self.edit_note,self.delete_note).setStretch(0,1)
        body.addWidget(self.saved_panel)
        split.addWidget(panel)
        split.setSizes([235, 555])
        box.addWidget(split, 1)
        self.message = caption()
        self.message.setWordWrap(True)
        self.end = self.control(tr('Clore', 'End meeting'), self.end_meeting, 'Ctrl+Shift+Return')
        self.leave = self.control(tr('Quitter en pause', 'Pause and leave'), self.close, 'Ctrl+W')
        help_action = self.menu.addAction(tr('Aide', 'Help'), self.help)
        help_action.setShortcut('F1')
        self.addAction(help_action)
        row(box, self.message, self.end, self.leave).setStretch(0, 1)
        self.tick = QTimer(self, interval=200, timerType=Qt.PreciseTimer)
        self.tick.timeout.connect(self.update_time)
        self.set_editing(False)
        self.refresh()
        if self.preview:
            self.rename(self.leave,tr('Fermer','Close'))
            self.sheet.setFocus()
        else:
            self.tick.start()
            self.toggle.setFocus()

    def control(self, text, call, keys, icon=None, primary=False):
        b = button(self, text, call, icon, primary)
        b.setAutoDefault(False)
        action = QAction(b.icon(), text, self)
        action.setShortcut(keys)
        action.setAutoRepeat(False)
        action.triggered.connect(b.click)
        self.addAction(action)
        self.menu.addAction(action)
        b.command = action
        self.rename(b, text)
        return b

    @staticmethod
    def rename(b, text):
        b.setText(text)
        b.setAccessibleName(text)
        b.command.setText(text)
        b.setToolTip(text + '   ·   ' + b.command.shortcut().toString(QKeySequence.NativeText))

    def help(self):
        shortcuts = [a.shortcut().toString(QKeySequence.NativeText) + '   ' + a.text()
                     for a in self.menu.actions() if a.isVisible()]
        if self.preview:
            QMessageBox.information(self,self.windowTitle(),self.message.text()+'\n\n'+'\n'.join(shortcuts))
            return
        QMessageBox.information(self, self.windowTitle(), tr(
            'Espace lance ou suspend le minuteur. N ouvre une note privée. '
            'Le temps continue pendant la saisie. Échap masque la projection. '
            'Partagez uniquement la fenêtre Participants.',
            'Space starts or pauses the timer. N opens a private note. Timing continues while typing. '
            'Esc hides the presentation. Share only the Participants window.') + '\n\n' + '\n'.join(shortcuts))

    def refresh(self):
        m = self.meeting
        self.refresh_notes()
        self.heading.setText(tr('Activité', 'Activity') + f' {m.position} / {len(m.steps)}   ·   #{m.packet["number"]}')
        self.title.setText(m.step['title'])
        self.set_editing(self.editing)
        self.rename(self.next, tr('Terminer', 'Finish') if not self.preview and m.position==len(m.steps)
                    else tr('Suivante', 'Next activity'))
        labels = {'done': '✓', 'skipped': '–', 'paused': 'Ⅱ', 'running': '▶'}
        with QSignalBlocker(self.sheet):
            self.sheet.clear()
            for n, step in enumerate(m.steps, 1):
                recorded = m.runs.get(n)
                mark = labels.get(recorded[1], '') if recorded else ''
                count = self.note_counts.get(n,0)
                self.sheet.addItem(f'{n}   {mark} {step["title"]}'+(f'   ✎ {count}' if count else ''))
                self.sheet.item(n-1).setToolTip(step['title'] + f'   ·   {step["minutes"]} min')
            self.sheet.setCurrentRow(m.position-1)
        instructions = [escape(classroom_text(m.step['prompt'])).replace('\n','<br>')]
        for x in m.step['items']:
            if x['role']=='partner':
                cue = tr(*live_cue(x['fr'],x['en'])) or x['fr']
                instructions.append('<b>'+tr('À révéler en séance','Introduce during the activity')+
                                    '</b><br>'+escape(cue))
            if x['role']=='facilitator':
                instructions.append('<span style="font-size:14px;color:#51697a">'+
                                    escape(classroom_text(x['fr']))+'</span>')
        self.directions.setHtml('<br><br>'.join(instructions))
        if m.position < len(m.steps):
            following = m.steps[m.position]
            preview = ' '.join(classroom_text(following['prompt']).split())
            if len(preview) > 110:
                preview = preview[:110].rsplit(' ', 1)[0]+'…'
            self.up_next.setText(tr('Ensuite','Up next') + '   ·   ' + following['title'] +
                                 f'   /   {following["minutes"]} min\n\n' + preview)
        elif self.preview:
            self.up_next.setText(tr('Dernière activité.', 'Last activity.'))
        else:
            self.up_next.setText(tr('Dernière activité. Terminez ou répétez.', 'Last activity. Finish or repeat.'))
        if self.preview:
            self.timer_card.setStyleSheet('background:#173449; color:white; border-radius:9px')
            summary = tr('Prévu','Planned')+f'\n{m.step["minutes"]} min'
            if m.id:
                actual = duration(m.runs[m.position][0]) if m.position in m.runs else '—'
                summary += '\n\n'+tr('Réel','Actual')+'\n'+actual
            self.timer_card.setText(summary)
            if m.id:
                message = tr('Séance close · Les temps enregistrés sont verrouillés.',
                             'Meeting closed · Recorded times are locked.')
            elif self.parent().proof.revision.count():
                message = tr('Aperçu · Choisissez Planifier dans le journal pour préparer une séance.',
                             'Preview · Choose Schedule in the journal to set up a meeting.')
            else:
                message = tr('Aperçu privé du brouillon · Publiez la leçon avant de planifier une séance.',
                             'Private draft preview · Publish the lesson before scheduling a meeting.')
            self.message.setText(message)
            return
        if m.scheduled:
            self.rename(self.toggle,tr('Démarrer','Start'))
            self.message.setText(tr('Séance prévue. Espace pour démarrer.', 'Scheduled. Press Space to start.'))
        elif m.running:
            self.rename(self.toggle,tr('Pause','Pause'))
            self.message.setText(tr('Espace · Pause     N · Note privée     F1 · Aide',
                                    'Space · Pause    N · Private note    F1 · Help'))
        else:
            self.rename(self.toggle,tr('Reprendre','Resume'))
            self.message.setText(tr('En pause. Espace pour reprendre.', 'Paused. Press Space to resume.'))
        self.last_time = None
        if self.projector.isVisible():
            self.present_step()
        self.update_time()

    def update_time(self):
        m = self.meeting
        if self.editing and self.projector.isVisible() and not self.separate_display():
            self.projector.close()
        try:
            if m.checkpoint() and self.projector.isVisible():
                self.present_step()
        except (sqlite3.Error, ValueError) as error:
            self.save_error(error)
            return
        spent, left = m.times()
        if self.last_time == (spent, left):
            return
        self.last_time = (spent, left)
        self.projector.time.setText(duration(left))
        color = '#173449' if left else '#943617'
        state = (tr('Temps écoulé','Time is up') if not left else
                 tr('Restant','Remaining') if m.running else tr('En pause','Paused'))
        self.timer_card.setStyleSheet(f'background:{color}; color:white; border-radius:9px')
        self.timer_card.setText(f'<span style="font-size:37px;font-weight:bold">{duration(left)}</span>'
                                + '<br>' + state + '<br><br>' + tr('Réel', 'Actual') + '  ' + duration(spent)
                                + f'<br>{m.step["minutes"]} min')
        if not left:
            self.message.setText(tr('Temps écoulé. Passez à la suite ou répétez.',
                                    'Time is up. Advance or repeat this activity.'))

    def save_error(self, error):
        self.tick.stop()
        self.projector.close()
        self.message.setText(tr('Minuteur non enregistré. Réessayez avec Pause.',
                                'Timer not saved. Retry with Pause.') + '  ' + str(error))

    def change(self, call, *args):
        try:
            call(*args)
        except (ValueError, sqlite3.Error) as error:
            with QSignalBlocker(self.sheet):
                self.sheet.setCurrentRow(self.meeting.position-1)
            self.save_error(error)
            return False
        if not self.meeting.closed:
            self.refresh()
            self.tick.start()
        return True

    def toggle_clock(self):
        self.change(self.meeting.pause if self.meeting.running else self.meeting.resume)

    def repeat_step(self):
        self.change(self.meeting.repeat)

    def select_step(self, index):
        if index >= 0 and index+1 != self.meeting.position:
            if self.preview:
                self.meeting.position = index+1
                self.refresh()
            else:
                self.change(self.meeting.go, index+1)

    def back(self):
        self.select_step(self.meeting.position-2)

    def skip_step(self):
        self.change(self.meeting.go, self.meeting.position+1, 'skipped')

    def advance(self):
        if self.preview:
            if self.meeting.position < len(self.meeting.steps):
                self.select_step(self.meeting.position)
        elif self.meeting.position == len(self.meeting.steps):
            self.end_meeting()
        else:
            self.change(self.meeting.go, self.meeting.position+1, 'done')

    def other_screen(self):
        return next((s for s in QApplication.screens()
                     if not s.geometry().intersects(self.screen().geometry())), None)

    def separate_display(self):
        return (self.projector.screen() != self.screen() and
                not self.projector.geometry().intersects(self.screen().geometry()))

    def present_step(self):
        try:
            step = self.meeting.presentation()
        except (ValueError, sqlite3.Error):
            self.projector.close()
            self.message.setText(tr('Projection masquée. Vérifiez les textes et les sources.',
                                    'Presentation hidden. Check the prompts and their sources.'))
            return False
        self.projector.display(step, self.meeting.position)
        return True

    def toggle_projector(self):
        if self.projector.isVisible():
            self.projector.close()
            return
        if self.editing or not self.present_step():
            return
        screen = self.other_screen()
        if screen:
            self.projector.winId()
            self.projector.windowHandle().setScreen(screen)
            self.projector.setGeometry(screen.availableGeometry())
        else:
            self.projector.setGeometry(self.geometry())
        self.projector.show()
        self.rename(self.project, tr('Masquer', 'Hide'))
        if screen:
            self.activateWindow()

    def projection_ended(self):
        self.rename(self.project, tr('Projeter','Present'))

    @property
    def editing(self):
        return self.lower.currentIndex() == 1

    def set_editing(self, editing):
        self.lower.setCurrentIndex(int(editing))
        for b in (self.note, self.toggle, self.project):
            b.command.setEnabled(not editing)
        self.save.command.setEnabled(editing)
        self.end.command.setEnabled(not editing)
        self.end.setEnabled(not editing)
        self.note.setEnabled(not editing)
        self.project.setEnabled(not editing or self.projector.isVisible())
        self.saved_panel.setVisible(not editing and bool(self.saved_notes.count()))
        self.sheet.setEnabled(not editing)
        for b in (self.previous,self.next,self.skip):
            enabled = not editing and (b!=self.previous or self.meeting.position>1) and (
                b!=self.skip or self.meeting.position<len(self.meeting.steps))
            if self.preview and b==self.next and self.meeting.position==len(self.meeting.steps):
                enabled = False
            b.setEnabled(enabled)
            b.command.setEnabled(enabled)
        if self.preview:
            for b in (self.toggle,self.repeat,self.project,self.note,self.skip,self.end):
                b.hide()
                b.setEnabled(False)
                b.command.setVisible(False)
                b.command.setEnabled(False)

    def refresh_notes(self):
        self.saved_notes.clear()
        self.note_counts = {}
        for note in self.book.notes(self.meeting.id):
            self.note_counts[note.position] = self.note_counts.get(note.position,0)+1
            if note.position==self.meeting.position:
                item = QListWidgetItem(note.text,self.saved_notes)
                item.setData(Qt.UserRole,note)
                item.setToolTip(note.text)
        self.saved_notes.setCurrentRow(0)
        self.saved_panel.setVisible(not self.editing and bool(self.saved_notes.count()))

    def edit_saved(self):
        if self.saved_notes.currentItem():
            self.open_note()
            self.editing_note = self.saved_notes.currentItem().data(Qt.UserRole)
            self.entry.setPlainText(self.editing_note.text)

    def delete_saved(self):
        item = self.saved_notes.currentItem()
        if item and delete_note(self,self.book,item.data(Qt.UserRole)):
            self.refresh()

    def open_note(self):
        if not self.editing:
            self.focus_before_note = self.focusWidget()
            self.note_position = self.meeting.position
        if self.projector.isVisible() and not self.separate_display():
            self.projector.close()
        self.set_editing(True)
        self.activateWindow()
        self.entry.setFocus()

    def stop_editing(self):
        self.entry.clear()
        self.editing_note = None
        self.set_editing(False)
        (self.focus_before_note or (self.sheet if self.preview else self.toggle)).setFocus()

    def cancel_note(self):
        if self.entry.toPlainText().strip() and QMessageBox.question(
                self, 'Missions', tr('Abandonner cette note ?', 'Discard this note?'),
                QMessageBox.Discard|QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Discard:
            return False
        self.stop_editing()
        return True

    def save_note(self):
        text = self.entry.toPlainText().strip()
        if not self.editing or not text:
            self.entry.setFocus()
            return
        if self.editing_note:
            self.book.change_note(self.editing_note,text)
        else:
            self.book.observe(self.meeting.id,text,position=self.note_position)
        self.stop_editing()
        self.refresh()
        self.message.setText(tr('Note privée enregistrée · activité ', 'Private note saved · activity ')+str(self.note_position))

    def end_meeting(self):
        if self.editing or QMessageBox.question(self, 'Missions',
                tr('Clore définitivement la séance ?', 'End this meeting permanently?'),
                QMessageBox.Yes|QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        if self.change(self.meeting.finish):
            self.accept()

    def keyPressEvent(self, event):
        if self.editing and event.key() == Qt.Key_Escape:
            self.cancel_note()
            return
        super().keyPressEvent(event)

    def done(self, result):
        if self.editing and not self.cancel_note():
            return
        if self.meeting.running:
            try:
                self.meeting.pause()
            except Conflict:
                self.message.setText(tr('Séance modifiée ailleurs.', 'Meeting changed elsewhere.'))
            except sqlite3.Error as error:
                self.save_error(error)
                return
        self.tick.stop()
        self.projector.close()
        super().done(result)
