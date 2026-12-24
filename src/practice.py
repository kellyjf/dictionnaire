"""Personal library, active recall and scheduling controls."""
from datetime import datetime
from html import escape
import time
import os
import credentials
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QSpinBox, QSplitter, QTextBrowser,
    QVBoxLayout, QWidget)

from card_media import display
from cards import button, item, Suggestions
from speech import VOICE_KEY, voices
from study import TYPES, LISTENING
import random
from dialogues import add_dialogues

PHASES = {'new': 'Nouvelle', 'learning': 'En cours', 'active': 'Active'}


def stamp(epoch):
    return datetime.fromtimestamp(epoch).strftime('%d/%m/%Y · %H:%M')


def rich(text):
    return escape(text).replace('\n', '<br>')


def browser(app):
    view = QTextBrowser()
    view.document().setDocumentMargin(24)
    view.setContextMenuPolicy(Qt.CustomContextMenu)
    view.customContextMenuRequested.connect(lambda pos: app.menu(view, pos))
    return view


def render(card, links, answer):
    html = f"""<p style="color:#14675f">{rich(card['kind'])} &nbsp; {rich(card['context'])}</p>
        <p style="font-size:24px">{rich(card['front'])}</p>"""
    if answer:
        html += f"""<hr><p style="font-size:23px;color:#14675f"><b>{rich(card['back'])}</b></p>"""
        if card['sentence'] not in (card['front'], card['back']):
            html += f"<p style='font-size:18px'>{rich(card['sentence'])}</p>"
        html += f"<p>{rich(card['notes'])}</p>"
        for entity, ref, label in links:
            if entity in ('sens', 'concept', 'rule', 'example', 'lexeme', 'robert', 'question', 'exemple', 'nuance'):
                html += f'<p><a href="{entity}/{int(ref)}">{rich(label)}</a></p>'
        html += f"<p style='color:#647883'>{rich(card['source'])}</p>"
    return html


class Library(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app, self.store = app, app.study
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.search = QLineEdit(placeholderText='Situation, phrase, notion, source…')
        self.search.setClearButtonEnabled(True)
        self.kind = QComboBox()
        self.kind.addItems(['Tous les formats', *TYPES])
        self.phase = QComboBox()
        self.phase.addItems(['Tous les états', *PHASES.values(), 'Suspendue'])
        for w in (self.search, self.kind, self.phase, button('Suggestions', self.suggest), button('+ Nouvelle carte', self.new)):
            bar.addWidget(w)
        split = QSplitter()
        self.cards = QListWidget()
        self.detail = browser(app)
        self.detail.setOpenLinks(False)
        self.detail.anchorClicked.connect(app.jump)
        split.addWidget(self.cards)
        split.addWidget(self.detail)
        split.setSizes([400, 660])
        layout.addWidget(split, 1)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.count = QLabel()
        buttons.addWidget(self.count, 1)
        self.starter = button('Ajouter 10 dialogues', self.demo)
        buttons.addWidget(self.starter)
        self.clips = {}
        for slot, label in [('front','▶ Question'), ('back','▶ Réponse')]:
            play = button(label, lambda checked=False, s=slot: app.play_clip(self.files[s]))
            self.clips[slot] = play
            buttons.addWidget(play)
        self.change = button('Modifier', self.edit)
        self.pause = button('Suspendre', self.toggle)
        self.known = button('Déjà acquise', self.skip)
        self.start = button('Apprendre ce filtre', self.learn)
        for b in (self.change, self.pause, self.known, self.start):
            buttons.addWidget(b)
        self.search.textChanged.connect(self.refresh)
        self.kind.currentIndexChanged.connect(self.refresh)
        self.phase.currentIndexChanged.connect(self.refresh)
        self.cards.currentItemChanged.connect(self.show_card)
        self.cards.itemDoubleClicked.connect(self.edit)

    def refresh(self, *_):
        old = self.cards.currentItem()
        previous = old.data(Qt.UserRole) if old else None
        self.cards.clear()
        self.detail.clear()
        self.available = []
        current = 0
        key = self.app.fold(self.search.text().strip())
        for c in self.store.db.execute("""SELECT c.*,group_concat(l.label,' ') labels FROM cards c
                LEFT JOIN links l ON l.card=c.id GROUP BY c.id ORDER BY c.id"""):
            status = 'Suspendue' if c['suspended'] else PHASES[c['phase']]
            if self.phase.currentIndex() and status != self.phase.currentText():
                continue
            if self.kind.currentIndex() and c['kind'] != self.kind.currentText():
                continue
            if key not in self.app.fold(' '.join(v for v in c if isinstance(v, str))):
                continue
            if previous == c['id']:
                current = self.cards.count()
            if status == 'Nouvelle':
                self.available.append(c['id'])
            item(self.cards, f"{status} · {c['kind']}\n{(c['front'] or c['context'] or 'Carte multimédia')[:75]}", c['id'])
        count = self.cards.count()
        self.count.setText(f'Cartes : {count} · Nouvelles : {len(self.available)}')
        self.starter.setVisible(not self.store.db.execute(
            "SELECT 1 FROM cards WHERE source LIKE 'Dialogues · %'").fetchone())
        active = self.store.next_card('learning') is not None
        self.start.setText('Reprendre le lot' if active else 'Apprendre ce filtre')
        self.start.setEnabled(active or bool(self.available))
        if self.cards.count():
            self.cards.setCurrentRow(current)
        else:
            self.show_card(None)
            if self.store.db.execute('SELECT 1 FROM cards LIMIT 1').fetchone():
                self.detail.setPlainText('Aucune carte pour ces filtres.')
            else:
                self.detail.setHtml(
                    '<h2>Votre première carte</h2><p style="color:#14675f">Organiser une sortie</p>'
                    '<p style="font-size:21px">— Tu as pensé à réserver ?<br>— Oui, j’____ ai pensé ce matin.</p>'
                    '<p><b>y</b> · penser à quelque chose → y penser</p><hr>'
                    '<p><b>Ajouter 10 dialogues</b> pour commencer avec des situations courantes.</p>'
                    '<p><b>Suggestions</b> pour choisir une expression ou une construction du dictionnaire.</p>'
                    '<p><b>Nouvelle carte</b> pour coller un passage de votre lecture et masquer la réponse.</p>')

    def show_card(self, current):
        self.files = self.store.media(current.data(Qt.UserRole)) if current else {}
        for slot, play in self.clips.items():
            play.setVisible(slot in self.files)
        for b in (self.change, self.pause, self.known):
            b.setEnabled(bool(current))
        if current:
            self.cid = current.data(Qt.UserRole)
            card = self.store.get(self.cid)
            self.pause.setText('Reprendre' if card['suspended'] else 'Suspendre')
            self.known.setEnabled(card['phase'] != 'active' and not card['suspended'])
            due = f"<p>Prochaine révision · {stamp(card['due'])}</p>" if card['due'] else ''
            display(self.detail, render(card, self.store.links(self.cid), True)+due, self.files)

    def demo(self):
        add_dialogues(self.store, self.app.db, self.app.concepts)
        self.phase.setCurrentIndex(0)
        self.kind.setCurrentIndex(0)
        self.search.setText('Dialogues ·')
        self.refresh()

    def suggest(self):
        dialog = Suggestions(self.app)
        if dialog.exec_():
            self.refresh()
        dialog.deleteLater()

    def new(self):
        if self.app.edit_card({}):
            self.refresh()
            self.cards.setCurrentRow(self.cards.count()-1)

    def edit(self, *_):
        if self.app.edit_card(dict(self.store.get(self.cid)), self.store.links(self.cid), self.cid):
            self.refresh()

    def toggle(self):
        with self.store.db:
            self.store.db.execute('UPDATE cards SET suspended=1-suspended WHERE id=?', (self.cid,))
        self.refresh()

    def skip(self):
        self.store.known(self.cid)
        self.refresh()

    def learn(self):
        self.store.start(self.available)
        self.app.tabs.setCurrentWidget(self.app.learning)


class Practice(QWidget):
    def __init__(self, app, mode):
        super().__init__()
        self.app, self.mode, self.store = app, mode, app.study
        self.last = self.card = None
        self.shown = False
        layout = QVBoxLayout(self)
        self.info = QLabel()
        self.info.setStyleSheet('padding:12px;font-weight:bold')
        layout.addWidget(self.info)
        self.context = QComboBox()
        if mode == 'active':
            layout.addWidget(self.context)
            self.context.currentIndexChanged.connect(self.refresh)
        self.text = browser(app)
        self.text.setOpenLinks(False)
        self.text.anchorClicked.connect(app.jump)
        layout.addWidget(self.text, 1)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.undo = button('Annuler la note', self.revert)
        self.play = button('Écouter · P', self.listen)
        self.start = button('Commencer un lot', self.begin)
        self.reveal = button('Voir la réponse · Espace', self.flip)
        self.no = button('← À revoir', lambda: self.grade(False))
        self.yes = button('Acquis →', lambda: self.grade(True))
        self.no.setStyleSheet('QPushButton {background:#a24c32}')
        for b in (self.undo, self.play, self.start, self.reveal, self.no, self.yes):
            b.setFocusPolicy(Qt.NoFocus)
            bar.addWidget(b)
        self.timer = QTimer(self, interval=15000)
        self.timer.timeout.connect(self.poll)
        if mode == 'active':
            self.timer.start()

    def poll(self):
        if self.isVisible() and not self.card:
            self.refresh()

    def begin(self):
        self.store.start()
        self.last = None
        self.refresh()

    def refresh(self):
        self.app.silence()
        context = self.context.currentData()
        if self.mode == 'active':
            self.context.blockSignals(True)
            self.context.clear()
            self.context.addItem('Toutes les situations', None)
            for name, in self.store.db.execute("SELECT DISTINCT context FROM cards WHERE phase='active' AND suspended=0 ORDER BY context"):
                self.context.addItem(name or 'Sans situation', name)
            self.context.setCurrentIndex(max(0, self.context.findData(context)))
            self.context.blockSignals(False)
            context = self.context.currentData()
        self.card = self.store.next_card(self.mode, context=context)
        self.shown = False
        self.undo.setEnabled(self.last is not None)
        self.play.setVisible(bool(self.card))
        self.reveal.setVisible(bool(self.card))
        self.no.hide()
        self.yes.hide()
        self.start.hide()
        self.text.setFocus()
        if not self.card:
            if self.mode == 'learning':
                n = self.store.db.execute("SELECT count(*) FROM cards WHERE phase='new' AND suspended=0").fetchone()[0]
                self.info.setText(f'Nouvelles cartes : {n}')
                self.start.setVisible(n > 0)
                self.text.setPlainText(f"Prochain lot : {min(n,self.store.config['batch'])} cartes. "
                                       "Pour choisir une situation, filtrez Mes cartes." if n else
                                       "Aucun lot en attente. Créez des cartes à partir d’un passage de votre lecture ou d’un dialogue.")
            else:
                due = self.store.db.execute("SELECT min(due) FROM cards WHERE phase='active' AND suspended=0 "
                                            "AND (?1 IS NULL OR context=?1)", (context,)).fetchone()[0]
                self.info.setText('Révisions à jour')
                self.text.setPlainText('Prochaine révision · '+stamp(due) if due else 'Aucune carte active.')
            return
        c = self.card
        if self.mode == 'learning':
            n = self.store.db.execute("SELECT count(*) FROM cards WHERE batch=? AND phase='learning' AND suspended=0",
                                      (c['batch'],)).fetchone()[0]
            count = '1 carte restante' if n == 1 else f'{n} cartes restantes'
            self.info.setText(f"Lot {c['batch']} · {count}   |   Série : {c['streak']} / {self.store.config['streak']}")
        else:
            n = self.store.db.execute("SELECT count(*) FROM cards WHERE phase='active' AND suspended=0 AND due<=? AND (?2 IS NULL OR context=?2)",
                                      (time.time(), context)).fetchone()[0]
            self.info.setText(f"{n} à réviser   |   Intervalle : {c['hours']:.1f} h")
        self.files = self.store.media(c['id'])
        if c['kind'] == LISTENING and not ('front' in self.files or 'back' in self.files):
            # Draw once per presentation so replay and reveal use the same word.
            choices = [w.strip() for w in c['back'].splitlines() if w.strip()]
            if choices:
                self.card = c = dict(c, back=random.choice(choices))
        display(self.text, render(c, [], False), self.files)
        self.play.setVisible(bool(c['front'] or 'front' in self.files))
        self.play.setText('▶ Question · P' if 'front' in self.files else 'Écouter · P')
        self.started = time.monotonic()
        if self.store.config['audio'] or c['kind'] == LISTENING:
            self.listen()

    def flip(self):
        if self.card and not self.shown:
            self.shown = True
            self.seconds = time.monotonic()-self.started
            self.app.silence()
            display(self.text, render(self.card, self.store.links(self.card['id']), True), self.files)
            self.play.show()
            self.play.setText('▶ Réponse · P' if 'back' in self.files else 'Écouter · P')
            if self.store.config['answer_audio']:
                self.listen()
            self.yes.show()
            self.no.show()
            self.reveal.hide()

    def listen(self):
        if self.card:
            slot = 'back' if self.shown else 'front'
            if slot in self.files:
                self.app.play_clip(self.files[slot])
                return
            if self.card['kind'] == LISTENING:
                self.app.speak(self.card['back'].split('\n')[0])
                return
            if not self.card[slot]:
                return
            self.app.speak((self.card['sentence'] or self.card['back']) if self.shown else
                           self.card['front'].replace('____', ' … '))

    def grade(self, positive):
        if self.shown:
            try:
                self.last = self.store.rate(self.card['id'], positive, self.seconds)
            except ValueError:
                self.last = None
            self.refresh()

    def revert(self):
        if self.last:
            self.store.undo(self.last)
            self.last = None
            self.refresh()


class Preferences(QWidget):
    def __init__(self, store, speak):
        super().__init__()
        self.store = store
        self.inputs = {}
        layout = QFormLayout(self)
        layout.setContentsMargins(36, 24, 36, 24)
        layout.addRow(QLabel('<h2>Apprentissage et révision</h2>'))
        for key, title in [('batch','Cartes par lot'), ('streak','Réussites consécutives'),
                           ('initial','Intervalle initial (h)'), ('minimum','Minimum (h)'),
                           ('maximum','Maximum (h)'), ('increase','Hausse (%)'), ('decrease','Baisse (%)'),
                           ('shuffle','Mélanger à chaque tour'), ('audio','Lire la question automatiquement'),
                           ('answer_audio','Lire la réponse automatiquement')]:
            if key in ('shuffle','audio','answer_audio'):
                control = QCheckBox()
                control.setChecked(bool(store.config[key]))
            else:
                control = QSpinBox()
                control.setRange(1, 99 if key == 'decrease' else 100000)
                control.setValue(store.config[key])
            self.inputs[key] = control
            layout.addRow(title, control)
        self.voice = QComboBox()
        for key, label in voices().items():
            self.voice.addItem(label, key)
        self.voice.setCurrentIndex(max(0, self.voice.findData(store.config.get(VOICE_KEY))))
        preview = button('Essayer la voix', lambda: speak(
            'Bonjour ! Est-ce que tu as pensé à réserver ? Oui, j’y ai pensé ce matin.',
            self.voice.currentData()))
        preview.setEnabled(self.voice.count() > 0)
        layout.addRow(preview, self.voice)
        self.key_field = QLineEdit()
        self.key_field.setEchoMode(QLineEdit.Password)
        self.key_field.setClearButtonEnabled(True)
        self.key_field.setPlaceholderText('Vide pour utiliser OPENAI_API_KEY')
        self.key_field.setToolTip('Effacez la clé puis enregistrez pour revenir à la variable d’environnement.')
        layout.addRow('Clé API OpenAI', self.key_field)
        self.key_status = QLabel()
        self.key_status.setWordWrap(True)
        layout.addRow(self.key_status)
        self.key_changed = False
        self.key_field.textChanged.connect(self.key_edited)
        self.message = QLabel()
        layout.addRow(button('Enregistrer', self.apply), self.message)

    def key_edited(self):
        self.key_changed = True
        self.message.clear()
        self.key_status.setText('Enregistrer dans le trousseau de cet ordinateur.' if self.key_field.text().strip()
                                else 'Enregistrer pour utiliser OPENAI_API_KEY.')

    def showEvent(self, event):
        super().showEvent(event)
        if not self.key_changed:
            self.refresh_key()

    def refresh_key(self):
        try:
            value = credentials.saved_key()
        except credentials.CredentialError:
            self.key_field.clear()
            self.key_field.setEnabled(False)
            self.key_changed = False
            self.key_status.setText('Trousseau inaccessible. OPENAI_API_KEY sera utilisée si disponible.')
            return
        self.key_field.setEnabled(True)
        self.key_field.blockSignals(True)
        self.key_field.setText(value)
        self.key_field.blockSignals(False)
        self.key_changed = False
        if value:
            self.key_status.setText('Clé enregistrée dans le trousseau de cet ordinateur.')
        elif os.getenv('OPENAI_API_KEY', '').strip():
            self.key_status.setText('Clé fournie par OPENAI_API_KEY.')
        else:
            self.key_status.setText('Aucune clé configurée. Les fonctions hors ligne restent disponibles.')

    def apply(self):
        try:
            values = {k: int(w.isChecked()) if isinstance(w,QCheckBox) else w.value()
                      for k,w in self.inputs.items()}
            if self.voice.currentData():
                values[VOICE_KEY] = self.voice.currentData()
            self.store.configure(values)
        except ValueError as error:
            self.message.setText(str(error))
            return
        if self.key_changed:
            try:
                credentials.save_key(self.key_field.text())
            except credentials.CredentialError as error:
                self.message.setText('Clé non enregistrée.')
                self.key_status.setText(str(error))
                return
            self.refresh_key()
        self.message.setText('Enregistré · Les échéances actuelles sont conservées.')


class Statistics(QTextBrowser):
    def __init__(self, study):
        super().__init__()
        self.store = study
        self.document().setDocumentMargin(30)

    def refresh(self):
        db, now = self.store.db, time.time()
        counts = dict(db.execute("""SELECT CASE WHEN suspended THEN 'paused' ELSE phase END,
                                      count(*) FROM cards GROUP BY 1"""))
        parts = ['<h1>Progression</h1>']
        for phase, label in list(PHASES.items())+[('paused','Suspendue')]:
            parts.append(f'<p>{label} · <b>{counts.get(phase,0)}</b></p>')
        parts.append('<h2>Échéances cumulées</h2>')
        for hours, label in [(0,'Maintenant'),(24,'Dans 24 h'),(168,'Dans 7 jours')]:
            n = db.execute("SELECT count(*) FROM cards WHERE phase='active' AND suspended=0 AND due<=?",
                           (now+hours*3600,)).fetchone()[0]
            parts.append(f'<p>{label} · <b>{n}</b></p>')
        parts.append('<h2>Réussite en révision</h2>')
        for days in (7,30):
            n, rate = db.execute("SELECT count(*),avg(positive) FROM reviews WHERE mode='active' AND at>=?",
                                 (now-days*86400,)).fetchone()
            result = f'{rate:.0%} · {n} réponses' if n else 'Aucune réponse'
            parts.append(f'<p>{days} derniers jours · {result}</p>')
        graduated = db.execute("SELECT count(*) FROM reviews WHERE mode='learning' AND hours IS NOT NULL AND at>=?",
                               (now-7*86400,)).fetchone()[0]
        parts.append(f'<p>Cartes passées en révision en 7 jours · <b>{graduated}</b></p>')
        parts.append('<h2>Intervalles des cartes actives</h2>')
        for label, low, high in [('Moins de 24 h',0,24), ('1 à 6 jours',24,168),
                                 ('7 à 29 jours',168,720), ('30 jours et plus',720,float('inf'))]:
            n = db.execute("SELECT count(*) FROM cards WHERE phase='active' AND suspended=0 "
                           "AND hours>=? AND hours<?", (low,high)).fetchone()[0]
            parts.append(f'<p>{label} · <b>{n}</b></p>')
        self.setHtml(''.join(parts))
