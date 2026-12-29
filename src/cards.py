"""Card creation and grammar browsing. Sources are optional, cards are self-contained."""
from interface_language import ui
from desktop_style import THEME, caption, decorate
from dictionary_expressions import entries as expression_entries
from html import escape
import sqlite3
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QTextCursor
from PyQt5.QtWidgets import (
    QComboBox, QCompleter, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
    QPushButton, QScrollArea, QSplitter, QTextBrowser, QVBoxLayout, QWidget,
)

from study import LISTENING, TYPES
from card_media import Attachment, SLOTS


def button(label, action):
    b = QPushButton(label)
    b.setAutoDefault(False)
    b.clicked.connect(action)
    return b


def item(view, label, value):
    entry = QListWidgetItem(label, view)
    entry.setData(Qt.UserRole, value)
    return entry


def cut(text, start, end):
    """Slice using Qt UTF-16 offsets, including repeated words and non-BMP text."""
    raw = text.encode('utf-16-le')
    left, target, right = (part.decode('utf-16-le') for part in
                           (raw[:2*start], raw[2*start:2*end], raw[2*end:]))
    return left + '____' + right, target


def selected_card(widget):
    cursor = widget.textCursor()
    start = cursor.selectionStart()
    end = cursor.selectionEnd()
    cursor.setPosition(start)
    block = cursor.block()
    cursor.setPosition(end)
    endblock = cursor.block()
    cursor.setPosition(block.position())
    cursor.setPosition(endblock.position()+endblock.length()-1, QTextCursor.KeepAnchor)
    text = cursor.selectedText().replace('\u2029', '\n')
    front, back = cut(text, start-block.position(), end-block.position())
    def clean(value):
        return value.split('\xa0', 1)[-1].strip() if '\n' not in value else value
    # A selection starting at a dictionary speaker can include its inline image.
    return dict(kind=TYPES[0], front=clean(front), back=back.removeprefix('\ufffc\xa0'), sentence=clean(text))


class Editor(QDialog):
    def __init__(self, app, data, links=(), cid=None):
        super().__init__(app)
        self.setStyleSheet(THEME)
        self.app, self.cid = app, cid
        self.setWindowTitle(ui('Modifier la carte') if cid else ui('Créer une carte'))
        self.resize(760, 690)
        layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll)
        content = QWidget()
        scroll.setWidget(content)
        form = QFormLayout(content)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.setVerticalSpacing(8)
        self.finished.connect(app.silence)
        self.kind = QComboBox()
        for kind in TYPES:
            self.kind.addItem(ui(kind), kind)
        self.kind.setCurrentIndex(max(0, self.kind.findData(data.get('kind', 'Dialogue'))))
        form.addRow('Format', self.kind)
        listening_hint = QLabel(ui('Une réponse par ligne. Un mot sera tiré au hasard à chaque révision. '
                                'Pour utiliser un enregistrement, gardez une seule réponse.'))
        listening_hint.setWordWrap(True)
        listening_hint.setVisible(self.kind.currentData() == LISTENING)
        self.kind.currentIndexChanged.connect(lambda: listening_hint.setVisible(self.kind.currentData() == LISTENING))
        form.addRow(listening_hint)
        self.fields = {}
        for key, label, hint, height in [
            ('context', 'Situation', ui('Ex. Au téléphone · reporter un rendez-vous'), 0),
            ('sentence', ui('Texte complet'), ui('Collez une phrase ou un dialogue puis sélectionnez la cible.'), 100),
            ('front', 'Question', ui('Situation, réplique ou phrase à trous'), 84),
            ('back', ui('Réponse'), ui('Réponse attendue'), 76),
            ('notes', 'Notes', ui('Construction, nuance ou explication personnelle'), 66),
            ('source', 'Source', ui('Livre, page, conversation…'), 0)]:
            field = QPlainTextEdit() if height else QLineEdit()
            if height:
                field.setFixedHeight(height)
                field.setPlainText(data.get(key, ''))
            else:
                field.setText(data.get(key, ''))
            if key == 'context':
                names = [r[0] for r in app.study.db.execute(
                    "SELECT DISTINCT context FROM cards WHERE context!='' ORDER BY context")]
                choices = QCompleter(names, field)
                choices.setCaseSensitivity(Qt.CaseInsensitive)
                field.setCompleter(choices)
            field.setPlaceholderText(hint)
            self.fields[key] = field
            form.addRow(label, field)
            if key == 'sentence':
                form.addRow('', button(ui('Masquer la sélection → question et réponse'), self.mask))
        form.addRow(caption(ui('Médias et liens')))
        self.files = app.study.media(cid)
        for slot, label in SLOTS.items():
            form.addRow(ui(label), Attachment(self, slot))
        self.links = QListWidget()
        self.links.setMaximumHeight(86)
        for link in links:
            self.add_link(tuple(link))
        form.addRow(ui('Liens'), self.links)
        row = QHBoxLayout()
        self.choices = QComboBox()
        self.choices.setEditable(True)
        self.choices.setInsertPolicy(QComboBox.NoInsert)
        self.choices.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.choices.setMinimumContentsLength(12)
        self.choices.addItem(ui('Chercher une notion ou un sens…'), None)
        for concept, name in app.concepts.items():
            self.choices.addItem(name, ('concept', str(concept), name))
        for sid, lemma, cat, gloss in app.db.execute('''SELECT s.id,l.lemme,l.categorie,s.definition
                FROM sens s JOIN lexemes l ON s.lexeme_id=l.id ORDER BY l.lemme,s.id'''):
            label = f'{lemma} ({cat}) · {gloss}'
            self.choices.addItem(label, ('sens', str(sid), label))
        self.choices.completer().setFilterMode(Qt.MatchContains)
        row.addWidget(self.choices, 1)
        row.addWidget(button(ui('Ajouter'), self.link_choice))
        row.addWidget(button(ui('Retirer'), lambda: self.links.takeItem(self.links.currentRow())))
        form.addRow('', row)
        controls = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        controls.button(QDialogButtonBox.Save).setProperty('primary', True)
        controls.button(QDialogButtonBox.Save).setText(ui('Enregistrer'))
        controls.button(QDialogButtonBox.Cancel).setText(ui('Annuler'))
        controls.accepted.connect(self.commit)
        controls.rejected.connect(self.reject)
        layout.addWidget(controls)

    def mask(self):
        text = self.fields['sentence']
        cur = text.textCursor()
        if not cur.selectedText().strip():
            QMessageBox.information(self, ui('Texte à trous'), ui('Sélectionnez la réponse dans le texte complet.'))
            return
        question, answer = cut(text.toPlainText(), cur.selectionStart(), cur.selectionEnd())
        self.fields['front'].setPlainText(question)
        self.fields['back'].setPlainText(answer)
        self.kind.setCurrentIndex(0)

    def link_choice(self):
        link = self.choices.currentData()
        if link and self.choices.currentText() == self.choices.itemText(self.choices.currentIndex()):
            self.add_link(link)

    def add_link(self, link):
        if not any(self.links.item(i).data(Qt.UserRole)[:2] == link[:2] for i in range(self.links.count())):
            item(self.links, link[2], link)

    def commit(self):
        data = {k: w.toPlainText() if isinstance(w, QPlainTextEdit) else w.text()
                for k, w in self.fields.items()}
        data['kind'] = self.kind.currentData()
        if data['kind'] == LISTENING and ('front' in self.files or 'back' in self.files):
            if len(data['back'].strip().splitlines()) != 1:
                QMessageBox.warning(self, ui('Écoute'), ui('Avec un enregistrement, indiquez un seul mot en réponse.'))
                return
        links = [self.links.item(i).data(Qt.UserRole) for i in range(self.links.count())]
        try:
            self.cid = self.app.study.save(data, links, self.cid, self.files)
        except (ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self, ui('Carte'), str(error))
            return
        self.accept()


class Grammar(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app, self.db = app, app.grammar
        layout = QVBoxLayout(self)
        if not self.db:
            layout.addWidget(QLabel(ui('Placez grammar.db dans sources/ puis relancez le dictionnaire.')))
            return
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.concept = QComboBox()
        self.concept.setMaximumWidth(310)
        self.concept.addItem(ui('Toutes les notions'), None)
        for cid, name in app.concepts.items():
            self.concept.addItem(name, cid)
        self.mode = QComboBox()
        self.mode.addItems([ui('Exemples'), ui('Règles · brouillons'), ui('Notions')])
        self.search = QLineEdit(placeholderText=ui('Rechercher dans la grammaire…'))
        self.search.setClearButtonEnabled(True)
        bar.addWidget(self.mode)
        bar.addWidget(self.concept)
        bar.addWidget(self.search, 1)
        split = QSplitter()
        self.results = QListWidget()
        self.text = QTextBrowser()
        self.text.setOpenLinks(False)
        self.text.anchorClicked.connect(app.follow_rule_source)
        self.text.document().setDocumentMargin(22)
        self.text.setContextMenuPolicy(Qt.CustomContextMenu)
        self.text.customContextMenuRequested.connect(lambda pos: app.menu(self.text, pos))
        split.addWidget(self.results)
        split.addWidget(self.text)
        split.setSizes([380, 680])
        layout.addWidget(split, 1)
        row = QHBoxLayout()
        self.info = caption()
        row.addWidget(self.info, 1)
        self.create = decorate(button(ui('Créer une carte'), self.suggest), 'plus', primary=True)
        self.flag = button(ui('☆ Marquer comme carte'), lambda: self.suggest(flag=True))
        row.addWidget(self.flag)
        row.addWidget(self.create)
        layout.addLayout(row)
        self.results.currentItemChanged.connect(self.display)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.concept.currentIndexChanged.connect(self.refresh)
        self.timer = QTimer(self, singleShot=True, interval=200)
        self.timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda: self.timer.start())
        self.search.returnPressed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.timer.stop()
        self.results.clear()
        self.text.clear()
        cid = self.concept.currentData()
        mode = self.mode.currentIndex()
        sql = [
            """SELECT id,text FROM examples e WHERE is_correct=1 AND
               (?1 IS NULL OR id IN (SELECT example_id FROM concept_examples WHERE concept_id=?1)
               OR topic_id IN (SELECT topic_id FROM topic_concepts WHERE concept_id=?1))
               AND instr(fold(text),?2)>0 ORDER BY source_id IS NOT NULL,id""",
            """SELECT id,statement FROM rules WHERE (?1 IS NULL OR id IN
               (SELECT rule_id FROM rule_concepts WHERE concept_id=?1))
               AND instr(fold(statement||' '||coalesce(explanation,'')),?2)>0 ORDER BY id""",
            """SELECT id,name FROM concepts WHERE (?1 IS NULL OR id=?1)
               AND (instr(fold(name||' '||coalesce(description,'')),?2)>0 OR id IN
               (SELECT concept_id FROM concept_labels WHERE instr(fold(label),?2)>0)) ORDER BY name"""
        ][mode]
        rows = self.db.execute(sql, (cid, self.app.fold(self.search.text().strip()))).fetchall()
        for rid, value in rows:
            item(self.results, value[:90], rid)
        self.flag.setVisible(bool(rows) and self.mode.currentIndex()==0)
        self.create.setEnabled(bool(rows))
        total = self.db.execute(["SELECT count(*) FROM examples WHERE is_correct=1",
                                 "SELECT count(*) FROM rules", "SELECT count(*) FROM concepts"][mode]).fetchone()[0]
        self.info.setText(ui('Résultats  {} / {}').format(len(rows), total) + '    ·    ' +
                          ui('Sélectionnez un passage pour le masquer.'))
        if rows:
            self.results.setCurrentRow(0)
        else:
            self.text.setPlainText(ui('Aucun résultat pour ces critères.'))

    def display(self, current):
        if not current:
            return
        rid = current.data(Qt.UserRole)
        mode = self.mode.currentIndex()
        entity = ['example', 'rule', 'concept'][mode]
        self.target = None
        self.source = f'Grammaire · {entity} {rid}'
        if mode == 0:
            self.body, title, topic, printed = self.db.execute('''SELECT e.text,s.short_title,t.title,t.printed_page
                FROM examples e LEFT JOIN sources s ON e.source_id=s.id LEFT JOIN topics t ON e.topic_id=t.id
                WHERE e.id=?''', (rid,)).fetchone()
            page = f'p. {printed}' if printed else None
            self.source = ' · '.join(filter(None, (title, topic, page, self.source)))
            self.target = self.db.execute('SELECT start_char,end_char FROM example_spans WHERE example_id=? '
                                          'AND role="target" ORDER BY id LIMIT 1', (rid,)).fetchone()
            ids = [r[0] for r in self.db.execute('SELECT concept_id FROM concept_examples WHERE example_id=?', (rid,))]
        elif mode == 1:
            statement, explanation, status = self.db.execute(
                'SELECT statement,explanation,status FROM rules WHERE id=?', (rid,)).fetchone()
            self.body = explanation or statement
            state = {'draft': 'Brouillon', 'reviewed': 'Vérifiée', 'rejected': 'Rejetée'}
            self.source = f'{ui("Grammaire")} · {ui("Règle")} {rid} · {ui(state.get(status, status))}'
            ids = [r[0] for r in self.db.execute('SELECT concept_id FROM rule_concepts WHERE rule_id=?', (rid,))]
        else:
            self.body = self.db.execute('SELECT description FROM concepts WHERE id=?', (rid,)).fetchone()[0] or ''
            definitions = [r[0] for r in self.db.execute(
                'SELECT text FROM concept_definitions WHERE concept_id=?', (rid,))]
            self.body = '\n\n'.join(dict.fromkeys(filter(None, [self.body, *definitions])))
            ids = [rid]
        self.links = [(entity, str(rid), self.source)] if mode != 2 else []
        self.links += [('concept', str(i), self.app.concepts[i]) for i in ids if i in self.app.concepts]
        self.heading = ' · '.join(self.app.concepts[i] for i in ids if i in self.app.concepts)
        body = escape(self.body)
        if self.target:
            a, b = self.target
            body = escape(self.body[:a]) + '<span style="background:#ffe6a9">' + escape(self.body[a:b]) + '</span>' + escape(self.body[b:])
        sources = self.app.rule_sources(rid) if mode == 1 else ''
        self.text.setHtml(f'<h3>{escape(self.heading)}</h3><p style="font-size:21px">{body.replace(chr(10),"<br>")}</p>'
                          f'<p style="color:#586975">{escape(self.source)}</p>' + sources)

        if mode == 0:
            self.marked(self.app.flagged(self.links[0]))

    def marked(self, saved):
        self.flag.setEnabled(not saved)
        self.flag.setText(ui('★ Dans mes cartes') if saved else ui('☆ Marquer comme carte'))

    def suggest(self, checked=False, flag=False):
        if self.text.textCursor().hasSelection():
            data = selected_card(self.text)
        elif self.target:
            a, b = self.target
            data = dict(kind=TYPES[0], sentence=self.body, front=self.body[:a]+'____'+self.body[b:], back=self.body[a:b])
        else:
            data = dict(kind='Grammaire', sentence=self.body, front=self.heading, back=self.body)
        data['source'] = self.source
        if flag:
            data['front'] = data['front'] or 'Expliquez cet exemple · '+self.body
            self.marked(self.app.flag_card(data,self.links))
        else:
            self.app.edit_card(data,self.links)


class Suggestions(QDialog):
    """Offer dictionary material for editing without creating a deck implicitly."""
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.setStyleSheet(THEME)
        self.resize(860, 570)
        self.setWindowTitle(ui('Expressions et constructions'))
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.category = QComboBox()
        self.category.addItems(['Expressions', 'Constructions', ui('Vocabulaire en contexte')])
        self.search = QLineEdit(placeholderText=ui('Lemme, expression ou exemple…'))
        self.search.setClearButtonEnabled(True)
        bar.addWidget(self.category)
        bar.addWidget(self.search, 1)
        layout.addLayout(bar)
        self.results = QListWidget()
        layout.addWidget(self.results, 1)
        self.pick = button(ui('Préparer une carte'), self.prepare)
        footer = QHBoxLayout()
        self.count = caption()
        footer.addWidget(self.count, 1)
        footer.addWidget(decorate(self.pick, 'plus', primary=True))
        layout.addLayout(footer)
        self.timer = QTimer(self, interval=150, singleShot=True)
        self.timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda: self.timer.start())
        self.category.currentIndexChanged.connect(self.refresh)
        self.results.itemDoubleClicked.connect(self.prepare)
        self.refresh()
        self.search.setFocus()

    def rows(self):
        mode = self.category.currentIndex()
        if mode == 0:
            rows = []
            for e in expression_entries(self.app.db, self.app.personal_expressions):
                names = ', '.join(self.app.entries[i][1] for i in e.words)
                rows.append((names, e.words, e.phrase, e.example, e.definition, e.source))
            yield from sorted(rows, key=lambda row: row[0])
            return
        sql = [
            """SELECT l.lemme,s.id,c.construction,c.exemple,s.definition FROM constructions c
               JOIN sens s ON c.sens_id=s.id JOIN lexemes l ON s.lexeme_id=l.id ORDER BY l.lemme,c.id""",
            """SELECT l.lemme,s.id,l.categorie,s.exemple,s.definition FROM sens s JOIN lexemes l
               ON l.id=s.lexeme_id LEFT JOIN frequencies f ON f.word=l.lemme
               ORDER BY s.numero,coalesce(f.rank,999999),l.lemme"""
        ][mode - 1]
        for lemma, sid, pattern, example, gloss in self.app.db.execute(sql):
            yield lemma, (sid,), pattern, example, gloss, ''

    def refresh(self):
        self.timer.stop()
        self.results.clear()
        key = self.app.fold(self.search.text().strip())
        total = 0
        for row in self.rows():
            total += 1
            lemma, _, pattern, example, _, _ = row
            label = (lemma + ' · ' if lemma else '') + pattern + '\n' + example
            if not key or key in self.app.fold(label):
                item(self.results, label, row)
        self.count.setText(ui('Résultats  {} / {}').format(self.results.count(), total))
        self.pick.setEnabled(bool(self.results.count()))
        if self.results.count():
            self.results.setCurrentRow(0)

    def prepare(self, *_):
        mode = self.category.currentIndex()
        lemma, refs, pattern, example, gloss, source = self.results.currentItem().data(Qt.UserRole)
        entity = 'lexeme' if mode == 0 else 'sens'
        links = [(entity, str(ref), f'{lemma} · {pattern}') for ref in refs]
        kind = ['Expression','Construction','Vocabulaire'][mode]
        data = dict(kind=kind, sentence=example, front=example or pattern, back=gloss,
                    source=source or 'Dictionnaire · '+(lemma or pattern), notes=pattern if mode != 2 else lemma)
        if self.app.edit_card(data, links):
            self.accept()
