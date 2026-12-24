"""Personal library, active recall and scheduling controls."""
from interface_language import preferred, ui
from datetime import datetime
from html import escape
import time
import subprocess
from library_db import ROOT
import os
import credentials
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QSpinBox, QSplitter, QTextBrowser,
    QVBoxLayout, QWidget, QScrollArea, QGroupBox, QSizePolicy)
from desktop_style import caption, decorate, icon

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
    view.document().setDefaultStyleSheet('a {color:#156d68}')
    view.setContextMenuPolicy(Qt.CustomContextMenu)
    view.customContextMenuRequested.connect(lambda pos: app.menu(view, pos))
    return view


def render(card, links, answer):
    html = f"""<p style="color:#14675f">{rich(ui(card['kind']))} &nbsp; {rich(card['context'])}</p>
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
        self.search = QLineEdit(placeholderText=ui('Situation, phrase, notion, source…'))
        self.search.setClearButtonEnabled(True)
        self.kind = QComboBox()
        self.kind.addItem(ui('Tous les formats'))
        for kind in TYPES:
            self.kind.addItem(ui(kind), kind)
        self.phase = QComboBox()
        self.phase.addItem(ui('Tous les états'))
        for phase in (*PHASES.values(), 'Suspendue'):
            self.phase.addItem(ui(phase), phase)
        create = decorate(button(ui('Nouvelle carte'), self.new), 'plus')
        for w in (self.search, self.kind, self.phase, button('Suggestions', self.suggest), create):
            bar.addWidget(w)
        split = QSplitter()
        split.setHandleWidth(10)
        split.setChildrenCollapsible(False)
        self.cards = QListWidget()
        self.cards.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.detail = browser(app)
        self.detail.setOpenLinks(False)
        self.detail.anchorClicked.connect(app.jump)
        split.addWidget(self.cards)
        preview = QWidget()
        preview_layout = QVBoxLayout(preview)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.addWidget(self.detail, 1)
        split.addWidget(preview)
        split.setSizes([400, 660])
        layout.addWidget(split, 1)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.count = caption()
        self.count.setWordWrap(True)
        buttons.addWidget(self.count, 1)
        self.starter = button(ui('Ajouter 10 dialogues'), self.demo)
        buttons.addWidget(self.starter)
        self.clips = {}
        audio = QHBoxLayout()
        audio.addStretch()
        preview_layout.addLayout(audio)
        for slot, label in [('front',ui('▶ Question')), ('back',ui('▶ Réponse'))]:
            play = button(label, lambda checked=False, s=slot: app.play_clip(self.files[s]))
            self.clips[slot] = play
            audio.addWidget(play)
        self.change = decorate(button(ui('Modifier'), self.edit), 'edit', compact=True)
        self.pause = button(ui('Suspendre'), self.toggle)
        self.known = button(ui('Déjà acquise'), self.skip)
        self.start = button(ui('Apprendre ce filtre'), self.learn)
        self.start.setProperty('primary', True)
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
        total = 0
        for c in self.store.db.execute("""SELECT c.*,group_concat(l.label,' ') labels FROM cards c
                LEFT JOIN links l ON l.card=c.id GROUP BY c.id ORDER BY c.id"""):
            total += 1
            status = 'Suspendue' if c['suspended'] else PHASES[c['phase']]
            if self.phase.currentIndex() and status != self.phase.currentData():
                continue
            if self.kind.currentIndex() and c['kind'] != self.kind.currentData():
                continue
            if key not in self.app.fold(' '.join(v for v in c if isinstance(v, str))):
                continue
            if previous == c['id']:
                current = self.cards.count()
            if status == 'Nouvelle':
                self.available.append(c['id'])
            item(self.cards, f"{ui(status)} · {ui(c['kind'])}\n{(c['front'] or c['context'] or 'Carte multimédia')[:75]}", c['id'])
        count = self.cards.count()
        self.count.setText(ui('Cartes  {} / {}   ·   {} nouvelles').format(count, total, len(self.available)))
        self.starter.setVisible(not self.store.db.execute(
            "SELECT 1 FROM cards WHERE source LIKE 'Dialogues · %'").fetchone())
        active = self.store.next_card('learning') is not None
        self.start.setText(ui('Reprendre le lot') if active else ui('Apprendre ce filtre'))
        self.start.setEnabled(active or bool(self.available))
        if self.cards.count():
            self.cards.setCurrentRow(current)
        else:
            self.show_card(None)
            if self.store.db.execute('SELECT 1 FROM cards LIMIT 1').fetchone():
                self.detail.setPlainText(ui('Aucune carte pour ces filtres.'))
            else:
                self.detail.setHtml(
                    ui('<h2>Votre première carte</h2><p style="color:#14675f">Organiser une sortie</p>'
                    '<p style="font-size:21px">— Tu as pensé à réserver ?<br>— Oui, j’____ ai pensé ce matin.</p>'
                    '<p><b>y</b> · penser à quelque chose → y penser</p><hr>'
                    '<p><b>Ajouter 10 dialogues</b> pour commencer avec des situations courantes.</p>'
                    '<p><b>Suggestions</b> pour choisir une expression ou une construction du dictionnaire.</p>'
                    '<p><b>Nouvelle carte</b> pour coller un passage de votre lecture et masquer la réponse.</p>'))

    def show_card(self, current):
        self.files = self.store.media(current.data(Qt.UserRole)) if current else {}
        for slot, play in self.clips.items():
            play.setVisible(slot in self.files)
        for b in (self.change, self.pause, self.known):
            b.setVisible(bool(current))
            b.setEnabled(bool(current))
        if current:
            self.cid = current.data(Qt.UserRole)
            card = self.store.get(self.cid)
            self.pause.setText(ui('Reprendre') if card['suspended'] else ui('Suspendre'))
            self.known.setEnabled(card['phase'] != 'active' and not card['suspended'])
            due = ui('<p>Prochaine révision · {}</p>').format(stamp(card['due'])) if card['due'] else ''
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
        outer = QHBoxLayout(self)
        page = QWidget()
        page.setMaximumWidth(850)
        outer.addWidget(page)
        layout = QVBoxLayout(page)
        layout.setSpacing(14)
        layout.addStretch(1)
        heading = QHBoxLayout()
        layout.addLayout(heading)
        self.info = QLabel()
        self.info.setStyleSheet('color:#30566a; font-weight:bold')
        heading.addWidget(self.info, 1)
        self.context = QComboBox()
        self.context.setMaximumWidth(330)
        if mode == 'active':
            heading.addWidget(self.context)
            self.context.currentIndexChanged.connect(self.refresh)
        self.text = browser(app)
        self.text.setOpenLinks(False)
        self.text.anchorClicked.connect(app.jump)
        self.text.setMinimumHeight(190)
        self.text.setStyleSheet('QTextBrowser {border-radius:12px; border-top:3px solid #258177}')
        self.text.document().setDocumentMargin(32)
        layout.addWidget(self.text, 10)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.undo = button(ui('Annuler la note'), self.revert)
        self.play = button(ui('Écouter · P'), self.listen)
        self.start = button(ui('Commencer un lot'), self.begin)
        self.reveal = button(ui('Voir la réponse · Espace'), self.flip)
        self.no = button(ui('← À revoir'), lambda: self.grade(False))
        self.yes = button(ui('Acquis →'), lambda: self.grade(True))
        self.no.setStyleSheet('QPushButton {color:#96462c; border-color:#dea890}')
        self.library = decorate(button(ui('Mes cartes'), lambda: app.tabs.setCurrentWidget(app.library)), 'cards')
        self.play.setIcon(icon('sound'))
        for b in (self.start, self.reveal, self.yes):
            b.setProperty('primary', True)
        for b in (self.undo, self.play, self.library, self.start, self.reveal, self.no, self.yes):
            b.setFocusPolicy(Qt.NoFocus)
            if b is self.library:
                bar.addStretch()
            bar.addWidget(b)
        layout.addStretch(1)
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
            self.context.addItem(ui('Toutes les situations'), None)
            for name, in self.store.db.execute("SELECT DISTINCT context FROM cards WHERE phase='active' AND suspended=0 ORDER BY context"):
                self.context.addItem(name or ui('Sans situation'), name)
            self.context.setCurrentIndex(max(0, self.context.findData(context)))
            self.context.blockSignals(False)
            context = self.context.currentData()
        self.card = self.store.next_card(self.mode, context=context)
        self.shown = False
        self.undo.setVisible(self.last is not None)
        self.library.setVisible(not self.card)
        self.text.setMaximumHeight(400 if self.card else 215)
        self.play.setVisible(bool(self.card))
        self.reveal.setVisible(bool(self.card))
        self.no.hide()
        self.yes.hide()
        self.start.hide()
        self.text.setFocus()
        if not self.card:
            if self.mode == 'learning':
                n = self.store.db.execute("SELECT count(*) FROM cards WHERE phase='new' AND suspended=0").fetchone()[0]
                self.info.setText(ui('Nouvelles cartes : {}').format(n))
                self.start.setVisible(n > 0)
                message = (ui('Prochain lot : {} cartes. Pour choisir une situation, filtrez Mes cartes.')
                           .format(min(n, self.store.config['batch'])) if n else
                           ui("Aucun lot en attente. Créez des cartes à partir d’un passage de votre lecture ou d’un dialogue."))
                heading = ui('Apprentissage')
            else:
                due = self.store.db.execute("SELECT min(due) FROM cards WHERE phase='active' AND suspended=0 "
                                            "AND (?1 IS NULL OR context=?1)", (context,)).fetchone()[0]
                self.info.setText(ui('Révisions à jour'))
                message = ui('Prochaine révision · ')+stamp(due) if due else ui('Aucune carte active.')
                heading = ui('Révision')
            self.text.setHtml(f'<h2 style="color:#116d65">{heading}</h2><p style="font-size:20px">{message}</p>')
            return
        c = self.card
        if self.mode == 'learning':
            n = self.store.db.execute("SELECT count(*) FROM cards WHERE batch=? AND phase='learning' AND suspended=0",
                                      (c['batch'],)).fetchone()[0]
            count = ui('1 carte restante') if n == 1 else ui('{} cartes restantes').format(n)
            self.info.setText(ui('Lot {} · {}   |   Série : {} / {}').format(c['batch'], count, c['streak'], self.store.config['streak']))
        else:
            n = self.store.db.execute("SELECT count(*) FROM cards WHERE phase='active' AND suspended=0 AND due<=? AND (?2 IS NULL OR context=?2)",
                                      (time.time(), context)).fetchone()[0]
            self.info.setText(ui('{} à réviser   |   Intervalle : {} h').format(n, f"{c['hours']:.1f}"))
        self.files = self.store.media(c['id'])
        if c['kind'] == LISTENING and not ('front' in self.files or 'back' in self.files):
            # Draw once per presentation so replay and reveal use the same word.
            choices = [w.strip() for w in c['back'].splitlines() if w.strip()]
            if choices:
                self.card = c = dict(c, back=random.choice(choices))
        display(self.text, render(c, [], False), self.files)
        self.play.setVisible(bool(c['front'] or 'front' in self.files))
        self.play.setText(ui('▶ Question · P') if 'front' in self.files else ui('Écouter · P'))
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
            self.play.setText(ui('▶ Réponse · P') if 'back' in self.files else ui('Écouter · P'))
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


def git_revision():
    """Capture this checkout at launch, even if a later pull changes HEAD."""
    if (ROOT / '.git').exists():
        try:
            return subprocess.check_output(
                ['git', 'log', '-1', '--format=%h  ·  %ci', 'HEAD'],
                cwd=ROOT, text=True, stderr=subprocess.DEVNULL, timeout=2).strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return ui('Révision indisponible')


class Preferences(QWidget):
    language_changed = pyqtSignal()

    def __init__(self, store, speak, settings=None):
        super().__init__()
        self.store = store
        self.inputs = {}
        outer = QVBoxLayout(self)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        outer.addWidget(self.scroll)
        content = QWidget()
        self.scroll.setWidget(content)
        columns = QHBoxLayout(content)
        columns.setContentsMargins(4, 4, 4, 4)
        columns.setSpacing(16)
        left, right = QVBoxLayout(), QVBoxLayout()
        for column in (left, right):
            columns.addLayout(column, 1)
            column.setSpacing(16)

        def group(column, title):
            box = QGroupBox(title)
            box.setStyleSheet("""
                QGroupBox {background:white; border:1px solid #d6e1e5; border-radius:9px;
                           padding:24px 7px 7px; color:#116d65; font-weight:bold}
                QGroupBox::title {subcontrol-origin:margin; left:18px; top:12px}
                QLabel, QCheckBox {background:white}
            """)
            column.addWidget(box)
            form = QFormLayout(box)
            form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            form.setRowWrapPolicy(QFormLayout.WrapLongRows)
            form.setVerticalSpacing(9)
            return form

        schedule = group(left, ui('Apprentissage et révision'))
        general = group(right, 'Interface')
        audio = group(right, ui('Voix et écoute'))
        access = group(right, 'OpenAI')
        left.addStretch()
        right.addStretch()
        self.revision = caption(git_revision())
        self.revision.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.revision.setToolTip(ui('Révision Git au démarrage'))
        self.local_settings = settings
        self.language = QComboBox()
        self.language.addItem('Français', 'fr')
        self.language.addItem('English', 'en')
        self.language.setCurrentIndex(self.language.findData(preferred(settings)))
        general.addRow(ui('Langue de l’interface'), self.language)
        general.addRow(caption(ui('Redémarrage automatique si la langue change.')))
        for key, title in [('batch',ui('Cartes par lot')), ('streak',ui('Réussites consécutives')),
                           ('initial',ui('Intervalle initial (h)')), ('minimum','Minimum (h)'),
                           ('maximum','Maximum (h)'), ('increase',ui('Hausse (%)')), ('decrease',ui('Baisse (%)')),
                           ('shuffle',ui('Mélanger à chaque tour')), ('audio',ui('Lire la question automatiquement')),
                           ('answer_audio',ui('Lire la réponse automatiquement'))]:
            if key in ('shuffle','audio','answer_audio'):
                control = QCheckBox(title)
                control.setChecked(bool(store.config[key]))
            else:
                control = QSpinBox()
                control.setRange(1, 99 if key == 'decrease' else 100000)
                control.setValue(store.config[key])
                control.setMaximumWidth(130)
            self.inputs[key] = control
            if isinstance(control, QCheckBox):
                (schedule if key == 'shuffle' else audio).addRow(control)
            else:
                schedule.addRow(title, control)
        self.voice = QComboBox()
        for key, label in voices().items():
            self.voice.addItem(label, key)
        self.voice.setCurrentIndex(max(0, self.voice.findData(store.config.get(VOICE_KEY))))
        preview = button(ui('Essayer la voix'), lambda: speak(
            'Bonjour ! Est-ce que tu as pensé à réserver ? Oui, j’y ai pensé ce matin.',
            self.voice.currentData()))
        preview.setEnabled(self.voice.count() > 0)
        self.voice.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.voice.setMinimumWidth(120)
        audio.addRow(preview, self.voice)
        self.key_field = QLineEdit()
        self.key_field.setEchoMode(QLineEdit.Password)
        self.key_field.setClearButtonEnabled(True)
        self.key_field.setPlaceholderText(ui('Vide pour utiliser OPENAI_API_KEY'))
        self.key_field.setToolTip(ui('Effacez la clé puis enregistrez pour revenir à la variable d’environnement.'))
        access.addRow(ui('Clé API OpenAI'), self.key_field)
        self.key_status = QLabel()
        self.key_status.setWordWrap(True)
        access.addRow(self.key_status)
        self.key_changed = False
        self.key_field.textChanged.connect(self.key_edited)
        self.message = QLabel()
        footer = QHBoxLayout()
        outer.addLayout(footer)
        footer.addWidget(caption('Git'))
        footer.addWidget(self.revision)
        footer.addStretch()
        self.message.setWordWrap(True)
        footer.addWidget(self.message)
        self.save_button = button(ui('Enregistrer'), self.apply)
        self.save_button.setProperty('primary', True)
        footer.addWidget(self.save_button)

    def key_edited(self):
        self.key_changed = True
        self.message.clear()
        self.key_status.setText(ui('Enregistrer dans le trousseau de cet ordinateur.') if self.key_field.text().strip()
                                else ui('Enregistrer pour utiliser OPENAI_API_KEY.'))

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
            self.key_status.setText(ui('Trousseau inaccessible. OPENAI_API_KEY sera utilisée si disponible.'))
            return
        self.key_field.setEnabled(True)
        self.key_field.blockSignals(True)
        self.key_field.setText(value)
        self.key_field.blockSignals(False)
        self.key_changed = False
        if value:
            self.key_status.setText(ui('Clé enregistrée dans le trousseau de cet ordinateur.'))
        elif os.getenv('OPENAI_API_KEY', '').strip():
            self.key_status.setText(ui('Clé fournie par OPENAI_API_KEY.'))
        else:
            self.key_status.setText(ui('Aucune clé configurée. Les fonctions hors ligne restent disponibles.'))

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
                self.message.setText(ui('Clé non enregistrée.'))
                self.key_status.setText(str(error))
                return
            self.refresh_key()
        if self.local_settings is not None and self.language.currentData() != preferred(self.local_settings):
            self.local_settings.setValue('interfaceLanguage', self.language.currentData())
            self.local_settings.sync()
            self.message.setText(ui('Langue enregistrée. Relancez le dictionnaire.'))
            self.language_changed.emit()
            return
        self.message.setText(ui('Enregistré · Les échéances actuelles sont conservées.'))


class Statistics(QTextBrowser):
    def __init__(self, study):
        super().__init__()
        self.store = study
        self.document().setDocumentMargin(24)

    def refresh(self):
        db, now = self.store.db, time.time()
        counts = dict(db.execute("""SELECT CASE WHEN suspended THEN 'paused' ELSE phase END,
                                      count(*) FROM cards GROUP BY 1"""))
        def cells(values):
            width = 100 // len(values)
            return ('<table width="99%" cellspacing="5" cellpadding="13"><tr>' +
                    ''.join(f'<td bgcolor="#edf5f5" width="{width}%">{label}<br>'
                            f'<b style="font-size:24px;color:#116d65">{value}</b></td>'
                            for label, value in values) + '</tr></table>')

        parts = [ui('<h1>Progression</h1>')]
        values = []
        for phase, label in list(PHASES.items())+[('paused','Suspendue')]:
            values.append((ui(label), counts.get(phase, 0)))
        parts.append(cells(values))
        values = []
        parts.append(ui('<h2>Échéances cumulées</h2>'))
        for hours, label in [(0,ui('Maintenant')),(24,ui('Dans 24 h')),(168,ui('Dans 7 jours'))]:
            n = db.execute("SELECT count(*) FROM cards WHERE phase='active' AND suspended=0 AND due<=?",
                           (now+hours*3600,)).fetchone()[0]
            values.append((label, n))
        parts.append(cells(values))
        parts.append('<table width="99%" cellpadding="7"><tr><td width="50%" valign="top">')
        parts.append(ui('<h2>Réussite en révision</h2>'))
        for days in (7,30):
            n, rate = db.execute("SELECT count(*),avg(positive) FROM reviews WHERE mode='active' AND at>=?",
                                 (now-days*86400,)).fetchone()
            result = ui('{} · {} réponses').format(f'{rate:.0%}', n) if n else ui('Aucune réponse')
            parts.append(ui('<p>{} derniers jours · {}</p>').format(days, result))
        graduated = db.execute("SELECT count(*) FROM reviews WHERE mode='learning' AND hours IS NOT NULL AND at>=?",
                               (now-7*86400,)).fetchone()[0]
        parts.append(ui('<p>Cartes passées en révision en 7 jours · <b>{}</b></p>').format(graduated))
        parts.append('</td><td width="50%" valign="top">')
        parts.append(ui('<h2>Intervalles des cartes actives</h2>'))
        for label, low, high in [(ui('Moins de 24 h'),0,24), (ui('1 à 6 jours'),24,168),
                                 (ui('7 à 29 jours'),168,720), (ui('30 jours et plus'),720,float('inf'))]:
            n = db.execute("SELECT count(*) FROM cards WHERE phase='active' AND suspended=0 "
                           "AND hours>=? AND hours<?", (low,high)).fetchone()[0]
            parts.append(f'<p>{ui(label)} · <b>{n}</b></p>')
        parts.append('</td></tr></table>')
        self.setHtml(''.join(parts))
