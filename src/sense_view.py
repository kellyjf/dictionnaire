"""Selectable rich text for the dictionary's sense pane."""
from html import escape

from PyQt5.QtWidgets import QTextBrowser, QWidget, QHBoxLayout, QVBoxLayout, QPushButton


class SensePane(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.nav = QWidget()
        self.nav.setStyleSheet("""
            QWidget {background:#e7efed; border-radius:5px}
            QPushButton {background:transparent; color:#275354; padding:8px 10px;
                         font-size:13px; font-weight:bold; border-radius:4px}
            QPushButton:hover:enabled {background:#d0e4e0}
            QPushButton:focus {border:1px solid #14675f}
        """)
        bar = QHBoxLayout(self.nav)
        bar.setContentsMargins(4, 2, 4, 2)
        bar.setSpacing(1)
        self.browser = QTextBrowser()
        self.browser.setOpenLinks(False)
        self.browser.document().setDocumentMargin(20)
        self.browser.setStyleSheet('QTextBrowser {border-top:0; border-top-left-radius:0; border-top-right-radius:0}')
        self.buttons = {}
        for key, name in [('sense','Sens'), ('relations','Relations'), ('usage','Combinaisons'),
                          ('idioms','Expressions'), ('grammar','Grammaire')]:
            b = QPushButton(name)
            b.clicked.connect(lambda _, section=key: self.jump(section))
            self.buttons[key] = b
            bar.addWidget(b)
        bar.addStretch()
        layout.addWidget(self.nav)
        layout.addWidget(self.browser, 1)

    def jump(self, section):
        if section == 'sense':
            self.browser.verticalScrollBar().setValue(0)
        else:
            self.browser.scrollToAnchor(section)

    def show_sections(self, sections):
        for key, b in self.buttons.items():
            b.setVisible(bool(sections.get(key)))
        self.nav.setVisible(any(sections.values()))
        self.browser.setHtml(''.join(sections.values()))
        self.jump('sense')


def paragraph(body, style='', margin='0 0 7px 0'):
    return f'<p style="margin:{margin};{style}">{body}</p>'


def field(label, value):
    if not value:
        return ''
    return paragraph(f'<span style="color:#50687a;font-weight:bold">{escape(label)}</span> &nbsp;{escape(value)}')


def section(key, title, body):
    if not body:
        return ''
    return ('<hr color="#dce7e5">' +
            paragraph(f'<a name="{key}">{title}</a>', 'color:#12665e;font-size:13px;font-weight:bold',
                      '10px 0 9px 0') + body)


def example_box(text):
    return ('<table width="100%" cellspacing="0" cellpadding="0"><tr>'
            '<td width="4" bgcolor="#439c90"></td>'
            '<td bgcolor="#edf7f4" style="padding:10px 14px">'
            + paragraph(escape(text), 'font:italic 18px Georgia;color:#224c4b', '0') + '</td></tr></table>')


def render(db, entry, sense, aliases, done):
    lid, _, category, gender, _ = entry
    targets = []

    def strings(sql, key):
        return ' · '.join(r[0] for r in db.execute(sql + ' ORDER BY id', (key,)))

    ipa = strings('SELECT api FROM prononciations WHERE lexeme_id=?', lid)
    metadata = [category, gender, ipa]
    grammar = ''
    verb = db.execute('SELECT groupe,auxiliaire,participe_passe FROM details_lexemes '
                      'WHERE lexeme_id=?', (lid,)).fetchone()
    if verb:
        for label, value in zip(('Groupe', 'Auxiliaire', 'Participe passé'), verb):
            grammar += field(label, value)
    for form, genre, number in db.execute(
            'SELECT forme,genre,nombre FROM formes_flechies WHERE lexeme_id=? ORDER BY id', (lid,)):
        grammar += field(' '.join(filter(None, [genre, number])).capitalize(), form)

    intro = relations = usage = idioms = badge = ''
    if sense:
        sid, number, definition, example, register = sense
        badge = f'<b style="color:#14675f">SENS {number:02}</b> &nbsp; '
        metadata.append(register)
        extra = db.execute('SELECT niveau_cecr,transitivite,usage,region,pronominal FROM details_sens '
                           'WHERE sens_id=?', (sid,)).fetchone()
        if extra:
            level, transitivity, note, region, pronominal = extra
            if level:
                metadata.append('CECR estimé ' + level)
            metadata.append(region)
            grammar += field('Transitivité', transitivity)
            if pronominal is not None:
                grammar += field('Pronominal', 'oui' if pronominal else 'non')
        intro = paragraph(escape(definition), 'font: bold 22px Georgia;color:#20334a', '8px 0 6px 0')
        english = strings('SELECT anglais FROM traductions WHERE sens_id=?', sid)
        if english:
            intro += paragraph('<b style="font-size:12px">EN</b> &nbsp;' + escape(english),
                               'font-size:16px;color:#116860', '0 0 12px 0')
        intro += example_box(example)
        if extra and note:
            intro += field('Usage', note)
        for kind, term, nuance in db.execute(
                'SELECT type_relation,terme_cible,nuance FROM relations_lexicales WHERE sens_id=? ORDER BY id', (sid,)):
            targets.append(term)
            marker = ''
            if term.casefold() not in aliases:
                state = 'non disponible' if term.casefold() in done else 'à charger'
                marker = f' <span style="color:#657788;font-size:13px"> · {state}</span>'
            relations += paragraph(f'<span style="color:#50687a">{escape(kind.capitalize())}</span> &nbsp;'
                                   f'<a href="{len(targets)-1}" style="color:#14675f;font-weight:bold">'
                                   f'{escape(term)}</a>{marker}')
            if nuance:
                relations += paragraph(escape(nuance), 'color:#50687a', '0 0 10px 14px')
        usage = field('Collocations du sens', strings(
            'SELECT expression FROM collocations WHERE sens_id=?', sid))
        for pattern, sentence in db.execute(
                'SELECT construction,exemple FROM constructions WHERE sens_id=? ORDER BY id', (sid,)):
            usage += paragraph(escape(pattern), 'font-weight:bold')
            usage += paragraph(escape(sentence), 'font:italic 17px Georgia;color:#40576b', '0 0 12px 14px')

    intro = paragraph(badge + escape('   ·   '.join(filter(None, metadata))),
                      'color:#53697a;font-size:14px') + intro
    usage += field('Collocations générales', strings(
        'SELECT expression FROM collocations WHERE lexeme_id=?', lid))
    for phrase, gloss, sentence in db.execute(
            'SELECT expression,definition,exemple FROM expressions WHERE lexeme_id=? ORDER BY id', (lid,)):
        idioms += paragraph(escape(phrase), 'font:bold 18px Georgia;color:#20334a')
        idioms += paragraph(escape(gloss))
        idioms += paragraph(escape(sentence), 'font:italic 17px Georgia;color:#40576b', '0 0 15px 14px')
    return dict(sense=intro, relations=section('relations', 'RELATIONS', relations),
                usage=section('usage', 'COLLOCATIONS ET CONSTRUCTIONS', usage),
                idioms=section('idioms', 'EXPRESSIONS', idioms),
                grammar=section('grammar', 'GRAMMAIRE', grammar)), targets
