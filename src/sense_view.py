"""Selectable rich text for the dictionary's sense pane."""
from interface_language import ui
from html import escape
from itertools import zip_longest

from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QTextDocument
from PyQt5.QtWidgets import QStyledItemDelegate, QStyleOptionViewItem, QStyle
from PyQt5.QtWidgets import (QTextBrowser, QWidget, QTabBar, QVBoxLayout, QComboBox,
                             QPushButton, QScrollArea, QFrame)


class RelationStrip(QScrollArea):
    """Keep the targets in a stable order and reserve the width of the bold form."""
    def __init__(self, follow):
        super().__init__()
        self.follow = follow
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setWidget(QWidget())
        self.buttons = []
        self.antonyms = []
        self.setStyleSheet("""
            QPushButton {background:#e9f3f1; color:#14675f; border:1px solid transparent;
                         font-size:14px; border-radius:12px; padding:2px 6px; min-height:18px}
            QPushButton:checked {font-weight:bold; background:#ccece4; color:#075c54}
            QPushButton[opposite="true"] {background:#fbeee7; color:#93401f}
            QPushButton[opposite="true"]:checked {font-weight:bold; background:#f8d8c8; color:#883416}
            QPushButton:hover, QPushButton:focus {border-color:#328780}
            QPushButton[opposite="true"]:hover, QPushButton[opposite="true"]:focus {border-color:#a34720}
        """)
        self.hide()

    def load(self, synonyms, senses, antonyms=()):
        for _, button in self.buttons + self.antonyms:
            button.hide()
            button.deleteLater()
        self.buttons.clear()
        self.antonyms.clear()
        numbers = {row[0]: str(row[1]) for row in senses}
        self.add_terms(synonyms, numbers, False)
        self.add_terms(antonyms, numbers, True)
        self.setVisible(bool(self.buttons or self.antonyms))
        self.verticalScrollBar().setValue(0)
        self.arrange()

    def add_terms(self, terms, numbers, opposite):
        group = self.antonyms if opposite else self.buttons
        label = ui('Antonymes') if opposite else ui('Synonymes')
        for term in terms:
            button = QPushButton('• ' + term.label, self.widget())
            button.setProperty('opposite', opposite)
            button.setAccessibleName(label + ' · ' + term.label)
            button.setCheckable(True)
            button.setChecked(True)
            button.setToolTip(label + ' · ' + ui('Sens') + ' ' + ', '.join(numbers[s] for s in term.senses))
            button.clicked.connect(lambda _, word=term.label: self.follow(word))
            button.ensurePolished()
            button.setFixedSize(button.sizeHint().width()+6, 26)
            button.show()
            group.append((term, button))

    def highlight(self, sid):
        for term, button in self.buttons + self.antonyms:
            active = sid in term.senses
            button.setChecked(active)
            button.setText(('• ' if active else '') + term.label)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        width = max(1, self.width()-15)
        x = y = 0
        for _, button in self.buttons + self.antonyms:
            if x and x + button.width() > width:
                x, y = 0, y + 30
            button.move(x, y)
            x += button.width() + 5
        self.widget().resize(width, y+26)
        self.setFixedHeight(min(86, y+26))


class GlossDelegate(QStyledItemDelegate):
    """Keep the French gloss as the spoken field, with English appended visually."""

    def document(self, option, index):
        doc = QTextDocument()
        doc.setDefaultFont(option.font)
        doc.setDocumentMargin(0)
        html = escape(index.data())
        english = index.data(Qt.UserRole)
        if english:
            html += '<br><i style="color:#386fa2">' + escape(english) + '</i>'
        doc.setHtml(html)
        doc.setTextWidth(max(1, self.parent().columnWidth(index.column()) - 12))
        return doc

    def sizeHint(self, option, index):
        return QSize(self.parent().columnWidth(index.column()),
                     int(self.document(option, index).size().height()) + 13)

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ''
        opt.widget.style().drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        doc = self.document(opt, index)
        painter.save()
        painter.setClipRect(opt.rect)
        painter.translate(opt.rect.left() + 6, opt.rect.top() + (opt.rect.height() - doc.size().height()) / 2)
        doc.drawContents(painter)
        painter.restore()


class SensePane(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.nav = QTabBar()
        self.nav.setObjectName('sections')
        self.nav.setElideMode(Qt.ElideNone)
        self.nav.setExpanding(False)
        self.nav.setDrawBase(False)
        self.nav.setStyleSheet('QTabBar::tab:disabled {color:#788787;background:#f5f7f6}')
        for name in ('Relations', ui('Combinaisons'), 'Expressions', ui('Grammaire'), ui('Difficultés'),
                     ui('Valence'), ui('Phonétique'), ui('Famille'), 'Nuances'):
            self.nav.addTab(name)
        self.section_menu = QComboBox()
        self.section_menu.setAccessibleName(ui('Détails du sens'))
        self.section_menu.activated.connect(
            lambda i: self.nav.setCurrentIndex(self.section_menu.itemData(i)))
        self.section_menu.hide()
        self.nav.hide()
        self.browser = QTextBrowser()
        self.browser.setOpenLinks(False)
        self.browser.document().setDefaultStyleSheet("a {color:#14675f}")
        self.browser.document().setDocumentMargin(10)
        self.sections = []
        self.nav.currentChanged.connect(self.display)
        layout.addWidget(self.nav)
        layout.addWidget(self.section_menu)
        layout.addWidget(self.browser, 1)

    def has_navigation(self):
        return not (self.nav.isHidden() and self.section_menu.isHidden())

    def hide_navigation(self):
        self.nav.hide()
        self.section_menu.hide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.has_navigation():
            self.fit_navigation()

    def fit_navigation(self):
        compact = self.nav.sizeHint().width() > self.width()
        self.nav.setVisible(not compact)
        self.section_menu.setVisible(compact)

    def display(self, index):
        if index >= 0:
            self.section_menu.setCurrentIndex(self.section_menu.findData(index))
            if callable(self.sections[index]):
                self.sections[index] = self.sections[index]()
            self.browser.setHtml(self.sections[index])
            self.browser.verticalScrollBar().setValue(0)

    def show_sections(self, sections, reset=False, preferred=None):
        self.sections = sections
        index = self.nav.currentIndex()
        self.nav.blockSignals(True)
        for i in range(4, len(sections)):
            self.nav.setTabVisible(i, bool(sections[i]))
        for i, body in enumerate(sections):
            self.nav.setTabEnabled(i, bool(body))
        if preferred is not None and sections[preferred]:
            index = preferred
        elif reset or index < 0 or not sections[index]:
            index = next((i for i, body in enumerate(sections) if body), 0)
        # Qt 5 can retain zero-width rectangles when a previously hidden tab returns.
        self.nav.setExpanding(True)
        self.nav.setExpanding(False)
        self.nav.setCurrentIndex(index)
        self.nav.blockSignals(False)
        self.section_menu.clear()
        for i, body in enumerate(sections):
            if body:
                self.section_menu.addItem(self.nav.tabText(i), i)
        if any(sections):
            self.fit_navigation()
        else:
            self.hide_navigation()
        self.display(index)


def paragraph(body, style='', margin='0 0 7px 0'):
    return f'<p style="margin:{margin};{style}">{body}</p>'


def field(label, value):
    if not value:
        return ''
    return paragraph(f'<span style="color:#50687a;font-weight:bold">{escape(label)}</span> &nbsp;{escape(value)}')


def table(headers, widths, rows, grouped=False):
    """Use a rich-text table so individual phrases remain selectable for cards."""
    if not rows:
        return ''
    html = ['<table width="99%" cellspacing="1" cellpadding="7" bgcolor="#dce7e5">']
    if grouped:
        html.append('<tr><th rowspan="2" width="23%">{}</th>'
                    '<th rowspan="2" width="23%" style="color:#93401f">{}</th>'
                    '<th colspan="2">{}</th></tr>'.format(ui('Synonymes'), ui('Antonymes'), ui('Autres relations')))
    html.append('<tr>')
    for label, width in zip(headers, widths):
        html.append(f'<th width="{width}%">{label}</th>')
    html.append('</tr>')
    for i, row in enumerate(rows):
        color = '#f3f8f7' if i % 2 else '#ffffff'
        html.append('<tr>')
        for cell in row:
            html.append(f'<td valign="top" bgcolor="{color}">{cell or ""}</td>')
        html.append('</tr>')
    html.append('</table>')
    return '<style>th {background-color:#e4efed;color:#244e50}</style>' + ''.join(html)


def render(db, entry, sense, aliases, done):
    lid = entry[0]
    targets = []

    grammar = ''
    verb = db.execute('SELECT groupe,auxiliaire,participe_passe FROM details_lexemes '
                      'WHERE lexeme_id=?', (lid,)).fetchone()
    if verb:
        for label, value in zip((ui('Groupe'), ui('Auxiliaire'), ui('Participe passé')), verb):
            grammar += field(label, value)
    for form, genre, number in db.execute(
            'SELECT forme,genre,nombre FROM formes_flechies WHERE lexeme_id=? ORDER BY id', (lid,)):
        grammar += field(' '.join(filter(None, [genre, number])).capitalize(), form)

    synonyms, antonyms, others = [], [], []
    combinations = []
    have_luna = db.execute("SELECT 1 FROM sqlite_master WHERE name='exemples_collocations_luna'").fetchone()

    def collocation(label, cid, phrase, definition=''):
        sentence = ''
        if have_luna:
            row = db.execute("""SELECT exemple FROM exemples_collocations_luna
                WHERE id=? AND lemme=? AND categorie=? AND genre=? AND definition=? AND expression=?""",
                (cid, entry[1], entry[2], entry[3] or '', definition, phrase)).fetchone()
            if row and row[0]:
                label += '<br><small style="color:#635490">GPT-6 Luna</small>'
                sentence = f'<span style="color:#635490">{escape(row[0])}</span>'
        combinations.append((label, escape(phrase), sentence))

    example = None
    if sense:
        sid, _, _, example, _ = sense
        extra = db.execute('SELECT transitivite,usage,region,pronominal FROM details_sens '
                           'WHERE sens_id=?', (sid,)).fetchone()
        if extra:
            transitivity, note, region, pronominal = extra
            grammar += field('Usage', note) + field(ui('Région'), region)
            grammar += field(ui('Transitivité'), transitivity)
            if pronominal is not None:
                grammar += field('Pronominal', 'oui' if pronominal else 'non')
        for kind, term, nuance in db.execute(
                'SELECT type_relation,terme_cible,nuance FROM relations_lexicales WHERE sens_id=? ORDER BY id', (sid,)):
            targets.append(term)
            marker = ''
            if term.casefold() not in aliases:
                state = 'non disponible' if term.casefold() in done else 'à charger'
                marker = f' <span style="color:#657788;font-size:13px"> · {state}</span>'
            color = '#93401f' if kind=='antonyme' else '#14675f'
            link = (f'<a href="{len(targets)-1}" style="color:{color};font-weight:bold">'
                    f'{escape(term)}</a>{marker}')
            if nuance:
                link += paragraph(escape(nuance), 'color:#50687a', '4px 0 0 0')
            if kind == 'synonyme':
                synonyms.append(link)
            elif kind == 'antonyme':
                antonyms.append(link)
            else:
                others.append((escape(kind), link))
        for cid, phrase in db.execute(
                'SELECT id,expression FROM collocations WHERE sens_id=? ORDER BY id', (sid,)):
            collocation('Collocation', cid, phrase, sense[2])
        for pattern, sentence in db.execute(
                'SELECT construction,exemple FROM constructions WHERE sens_id=? ORDER BY id', (sid,)):
            combinations.append(('Construction', escape(pattern), escape(sentence or '')))

    for cid, phrase in db.execute(
            'SELECT id,expression FROM collocations WHERE lexeme_id=? ORDER BY id', (lid,)):
        collocation(ui('Générale'), cid, phrase)
    if example:
        combinations.append(('Exemple du sens', '', escape(example)))
    expressions = [(escape(phrase), escape(gloss), escape(sentence or ''))
                   for phrase, gloss, sentence in db.execute(
                       'SELECT expression,definition,exemple FROM expressions WHERE lexeme_id=? ORDER BY id', (lid,))]
    relations = [(syn, ant, *(other or ('', '')))
                 for syn, ant, other in zip_longest(synonyms, antonyms, others)]
    return [
        table(('Type', ui('Mot')), (21, 33), relations, grouped=True),
        table(('Type', ui('Combinaison'), ui('Exemple')), (21, 34, 45), combinations),
        table(('Expression', ui('Définition'), ui('Exemple')), (27, 34, 39), expressions),
        grammar,
    ], targets

def valence(db, lid, current):
    rows = []
    for sid, number, gloss, transitivity, pronominal, pattern, example in db.execute("""
            SELECT s.id,s.numero,s.definition,d.transitivite,d.pronominal,c.construction,c.exemple
            FROM sens s LEFT JOIN details_sens d ON d.sens_id=s.id
            LEFT JOIN constructions c ON c.sens_id=s.id
            WHERE s.lexeme_id=? ORDER BY s.numero,s.id,c.id""", (lid,)):
        label = f'<a href="sense:{sid}">{number} · {escape(gloss)}</a>'
        if sid == current:
            label = '<b style="background-color:#cce9e5">▶ ' + label + '</b>'
        kind = [transitivity, 'Pronominal' if pronominal else None]
        rows.append((label, escape(' · '.join(filter(None, kind)) or '—'),
                     '<b>' + escape(pattern or ui('Non renseignée')) + '</b>', escape(example or '')))
    return table((ui('Sens'), ui('Emploi'), 'Construction', ui('Exemple')), (25, 18, 24, 33), rows)
