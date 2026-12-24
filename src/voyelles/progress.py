"""Read-only views of scored vowel attempts."""
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (QComboBox, QHBoxLayout, QHeaderView, QLabel, QTableWidget,
                             QTableWidgetItem, QVBoxLayout, QWidget)

from .nasal import CUES

COLORS = ('#1764ac', '#cd5521', '#8751b8')


class Clouds(QWidget):
    def __init__(self, db, chart, families):
        super().__init__()
        self.db = db
        self.chart = chart
        chart.visible_groups = ()
        chart.show_personal = False
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.family = QComboBox()
        for family in families:
            self.family.addItem('   '.join(f'/{v}/' for v in family), family)
        self.source = QComboBox()
        self.source.addItems(['All references', 'Personal', 'Male', 'Female'])
        self.limit = QComboBox()
        for n in (50, 10, 100, 500):
            self.limit.addItem(f'Last {n} per vowel', n)
        for box in (self.family, self.source, self.limit):
            controls.addWidget(box)
            box.currentIndexChanged.connect(self.refresh)
        self.legend = QLabel()
        self.legend.setObjectName('feedback')
        layout.addWidget(self.legend)
        layout.addWidget(chart, 1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

    def refresh(self):
        source = self.source.currentText() if self.source.currentIndex() else ''
        self.chart.clouds = []
        labels = []
        for vowel, color in zip(self.family.currentData(), COLORS):
            query = """ FROM vowel_attempts WHERE skill='Speak' AND target=? AND f1 IS NOT NULL
                        AND f2 IS NOT NULL AND (?='' OR source=?)"""
            args = (vowel, source, source)
            total = self.db.execute('SELECT count(*)' + query, args).fetchone()[0]
            points = self.db.execute('SELECT f1,f2' + query + ' ORDER BY id DESC LIMIT ?',
                                     (*args, self.limit.currentData())).fetchall()
            labels.append(f'<b style="color:{color}">● /{vowel}/</b> &nbsp; {len(points)} of {total}')
            if points:
                self.chart.clouds.append((vowel, color, points))
        self.legend.setText(' &nbsp; &nbsp; &nbsp; '.join(labels))
        self.note.setText('Each dot is a scored speaking attempt, colored by the requested vowel. '
                          'Crosses mark median positions. Overlapping dots show similar F1/F2 readings.'
                          if self.chart.clouds else
                          'No readings for this selection. Try a guided drill or a speaking workout.')
        self.chart.update()


class Confusions(QWidget):
    def __init__(self, db, vowels):
        super().__init__()
        self.db = db
        self.vowels = list(vowels)
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.skill = QComboBox()
        for name, key in [('Speaking', 'Speak'), ('Listening', 'Listen'), ('Nasal listening', 'Nasal')]:
            self.skill.addItem(name, key)
        self.period = QComboBox()
        for name, days in [('All dates', 0), ('Last 7 days', 7), ('Last 30 days', 30)]:
            self.period.addItem(name, days)
        for box in (self.skill, self.period):
            controls.addWidget(box)
            box.currentIndexChanged.connect(self.refresh)
        self.summary = QLabel()
        self.summary.setObjectName('feedback')
        layout.addWidget(self.summary)
        self.table = QTableWidget()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        for header in (self.table.horizontalHeader(), self.table.verticalHeader()):
            header.setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table, 1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

    def refresh(self):
        skill = self.skill.currentData()
        nasal = skill == 'Nasal'
        vowels = list(CUES) if nasal else self.vowels
        if nasal:
            query = """SELECT target,heard,sum(attempts) FROM drill_counts
                       WHERE source='Nasal listening'"""
            args = ()
        else:
            query = 'SELECT target,heard,count(*) FROM vowel_attempts WHERE skill=?'
            args = (skill,)
        days = self.period.currentData()
        def counts(days):
            rows = self.db.execute(query + """ AND (?=0 OR day>=date('now','localtime',?))
                                    GROUP BY target,heard""", (*args, days, f'-{days-1} days'))
            return {(t, h): n for t, h, n in rows}
        data = counts(days)
        total = sum(data.values())
        available = sum(counts(0).values()) if days else total
        hits = sum(data.get((v, v), 0) for v in vowels)
        self.summary.setText(f'{total} of {available} attempts   ·   {hits} matched ({hits/total:.0%})'
                             if total else f'0 of {available} attempts   ·   No detailed results for this selection')
        table = self.table
        table.setRowCount(len(vowels))
        table.setColumnCount(len(vowels)+1)
        labels = [f'/{v}/' for v in vowels]
        table.setVerticalHeaderLabels(labels)
        table.setHorizontalHeaderLabels(labels + ['Match'])
        for row, target in enumerate(vowels):
            attempts = sum(data.get((target, h), 0) for h in vowels)
            for col, heard in enumerate(vowels):
                n = data.get((target, heard), 0)
                item = QTableWidgetItem(str(n) if n else '')
                item.setTextAlignment(Qt.AlignCenter)
                if n:
                    color = QColor('#179c82' if target == heard else '#e78443')
                    color.setAlpha(round(42 + 110*n/attempts))
                    item.setBackground(color)
                    item.setToolTip(f'/{target}/ → /{heard}/   {n} of {attempts} ({n/attempts:.0%})')
                table.setItem(row, col, item)
            match = QTableWidgetItem(f'{data.get((target,target),0)/attempts:.0%}' if attempts else '—')
            match.setTextAlignment(Qt.AlignCenter)
            table.setItem(row, len(vowels), match)
        result = 'closest measured vowel' if skill == 'Speak' else 'answer you chose'
        self.note.setText(f'Rows show the requested vowel. Columns show the {result}. '
                          'Green shows matches and orange shows confusions. Hover for counts and percentages.')
