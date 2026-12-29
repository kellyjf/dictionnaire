"""Schedule a class in the course time zone and preview what participants will see."""
from datetime import datetime
from zoneinfo import ZoneInfo

from PyQt5.QtCore import QDate, QLocale, QPoint, Qt, QTime
from PyQt5.QtWidgets import (QCalendarWidget, QDialog, QDialogButtonBox, QFormLayout,
                             QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QShortcut,
                             QSpinBox, QWidget, QWidgetAction)

from interface_language import current_language
from mission_schedule import Schedule, reschedule, schedules
from mission_views import combo, guarded, tr


class DatePicker(QWidget):
    """Accept a typed or pasted ISO date and offer the same date in a calendar."""
    def __init__(self,day):
        super().__init__()
        self.text = QLineEdit(day.toString(Qt.ISODate))
        self.text.setPlaceholderText(tr('AAAA-MM-JJ','YYYY-MM-DD'))
        self.text.setAccessibleName('Date')
        self.text.setToolTip(tr('Saisir une date ou ouvrir le calendrier (Alt+↓).',
                                'Type a date or open the calendar (Alt+↓).'))
        self.setFocusProxy(self.text)
        self.button = QPushButton(tr('Calendrier ▾','Calendar ▾'))
        self.button.setAutoDefault(False)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.addWidget(self.text,1)
        layout.addWidget(self.button)
        self.popup = QMenu(self)
        self.calendar = QCalendarWidget()
        self.calendar.setLocale(QLocale(current_language()))
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        action = QWidgetAction(self.popup)
        action.setDefaultWidget(self.calendar)
        self.popup.addAction(action)
        self.button.clicked.connect(self.show_calendar)
        QShortcut('Alt+Down',self,activated=self.show_calendar,context=Qt.WidgetWithChildrenShortcut)
        self.calendar.clicked.connect(self.setDate)
        self.calendar.activated.connect(self.setDate)

    def date(self):
        text = self.text.text().strip()
        if '/' in text:
            return QDate.fromString(text,tr('d/M/yyyy','M/d/yyyy'))
        return QDate.fromString(text,'yyyy-M-d')

    def setDate(self,day):
        self.text.setText(day.toString(Qt.ISODate))
        self.popup.close()
        self.text.setFocus()

    def show_calendar(self):
        day = self.date()
        if day.isValid():
            self.calendar.setSelectedDate(day)
        self.calendar.showSelectedDate()
        self.popup.popup(self.mapToGlobal(QPoint(0,self.height())))
        self.calendar.setFocus()


class ScheduleDialog(QDialog):
    def __init__(self,window,*,mid=None):
        super().__init__(window)
        self.window = window
        self.setWindowTitle(tr('Modifier la séance','Edit meeting') if mid else
                            tr('Planifier une séance','Schedule meeting'))
        self.resize(535,340)
        self.zone, = window.db.execute('SELECT zone FROM lm_course WHERE id=?',(window.course,)).fetchone()
        versions = window.proof.revision
        self.revision = combo([(versions.itemText(i),versions.itemData(i)) for i in range(versions.count())])
        if mid:
            rid, = window.db.execute('SELECT revision_id FROM lm_meeting WHERE id=?',(mid,)).fetchone()
            self.revision.setCurrentIndex(self.revision.findData(rid))
        else:
            self.revision.setCurrentIndex(versions.currentIndex())
        self.previous = schedules(window.db,self.revision.currentData()).get(mid)
        self.mid = mid
        self.revision.setEnabled(not self.previous)
        now = (datetime.fromtimestamp(self.previous.starts_at,ZoneInfo(self.zone)) if self.previous
               else datetime.now(ZoneInfo(self.zone)))
        self.day = DatePicker(QDate(now.year,now.month,now.day))
        self.original_time = QTime(now.hour,now.minute) if self.previous else QTime(10,0)
        pattern = tr('HH:mm','h:mm AP')
        times = (QTime(i//4,i%4*15) for i in range(96))
        self.time = combo([(t.toString(pattern),t) for t in times])
        self.time.setMaxVisibleItems(10)
        # Preserve an older exact start while editing other fields. All new choices are quarter hours.
        self.time.setPlaceholderText(tr('Conserver ','Keep ')+self.original_time.toString(pattern))
        self.time.setCurrentIndex(self.time.findData(self.original_time))
        self.duration = QSpinBox()
        self.duration.setRange(1,1440)
        self.duration.setSuffix(' min')
        self.location = QLineEdit(self.previous.location if self.previous and not self.previous.pending else '')
        self.location.setMaxLength(130)
        self.location.setPlaceholderText(tr('À confirmer','To be confirmed'))
        self.info = QLabel(wordWrap=True)
        form = QFormLayout(self)
        form.addRow(tr('Édition','Edition'),self.revision)
        form.addRow('Date',self.day)
        form.addRow(tr('Heure','Time')+' · '+self.zone,self.time)
        form.addRow(tr('Durée','Duration'),self.duration)
        form.addRow(tr('Lieu','Location'),self.location)
        form.addRow(self.info)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.save = buttons.addButton(tr('Enregistrer','Save'),QDialogButtonBox.AcceptRole)
        buttons.accepted.connect(guarded(self,self.submit))
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.revision.currentIndexChanged.connect(self.load_duration)
        self.day.text.textChanged.connect(self.validate)
        self.time.currentIndexChanged.connect(self.validate)
        self.location.textChanged.connect(self.validate)
        self.duration.valueChanged.connect(self.validate)
        self.load_duration()
        self.day.text.selectAll()
        self.day.text.setFocus()

    def load_duration(self):
        self.planned = self.window.lessons.frozen(self.revision.currentData())['minutes']
        self.duration.setValue(self.previous.minutes if self.previous else self.planned)
        self.validate()

    def validate(self):
        self.save.setEnabled(False)
        if not self.day.date().isValid():
            self.info.setText(tr('Entrez une date valide (AAAA-MM-JJ) ou utilisez le calendrier.',
                                 'Enter a valid date (YYYY-MM-DD) or choose one from the calendar.'))
            return
        time = self.time.currentData() or self.original_time
        when = datetime.combine(self.day.date().toPyDate(),time.toPyTime())
        try:
            self.details = Schedule.from_local(when,self.duration.value(),self.location.text(),self.zone)
        except ValueError:
            self.info.setText(tr('Cette heure locale n’existe pas. Choisissez une autre heure.',
                                 'That local time does not exist. Choose a different time.'))
            return
        info = tr('Activités · {} min     Séance · {} min','Agenda · {} min     Meeting · {} min').format(
            self.planned,self.duration.value())
        self.info.setText(info+'\n'+(tr('Vous pourrez préciser le lieu avant d’imprimer.',
                                        'You can save now and add the location before printing.')
                                     if self.details.pending else tr('Ces informations figurent sur les fiches.',
                                                                     'Meeting details appear on all handouts.')))
        self.save.setEnabled(True)

    def submit(self):
        self.validate()
        if not self.save.isEnabled():
            return
        rid = self.revision.currentData()
        if self.previous:
            reschedule(self.window.lessons,rid,self.mid,self.previous,self.details)
        else:
            self.mid = self.window.lessons.start(self.window.course,rid,details=self.details,scheduled=True)
        self.accept()
