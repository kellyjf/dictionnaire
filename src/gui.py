"""French dictionary browser. Run with dictionnaire or python src/gui.py."""
from interface_language import configure, current_language, ui
import argparse
from html import escape
import os
from urllib.parse import quote
from card_media import start_clip
from desktop_style import THEME, TOOLBAR, WordDelegate, caption, decorate, icon, tool
import dictionary_expressions
from expression_browser import ExpressionBrowser, ExpressionEditor, expression_panel, open_source
from speech import VOICE_KEY, command
from sense_view import (ExampleDelegate, GlossDelegate, SensePane, SenseTabs, RelationStrip,
                        pronominal_uses, render, valence)
from dictionary_links import Passage, Relationships, ReviewRequired, key as link_key
from relationship_dialogs import RuleDialog, SenseDialog, review_message, warn
import families
import phonetics
import sqlite3
import sys
import unicodedata

from PyQt5.QtCore import QEvent, Qt, QUrl, QSize, QProcess, QSettings, QTimer
from PyQt5.QtGui import QDesktopServices, QKeySequence, QTextCursor
from PyQt5.QtWidgets import (
    QApplication, QAbstractItemView, QGridLayout, QHeaderView, QHBoxLayout, QInputDialog,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
    QMessageBox, QPushButton, QShortcut, QSizePolicy, QSplitter, QTableWidget,
    QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from questions import Questions, import_history
from reference import Difficulties
import visual_catalog
import difficulty_entries
from nuance_view import Nuances
from grammar_bridge import browser
from grammar.common import reference_db
from pathlib import Path
from robert import Combinations, dictionary_combinations
from cards import Editor, Grammar, button, cut, selected_card
from study import Study, LISTENING
from practice import Library, Practice, Preferences, Statistics
from load import DB, DEFAULT_MODEL, ROOT, initialize_schema


def fold(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.casefold().replace('’', "'"))
                   if not unicodedata.combining(c))


def startup_options(argv):
    parser = argparse.ArgumentParser(description='Open Dictionnaire at a word, reference or study view.')
    parser.add_argument('--language', choices=['fr', 'en'], help='Override the interface language for this launch')
    parser.add_argument('--missions-copy', type=Path, metavar='PATH',
                        help='Try dictionary links on a migrated disposable library copy')
    target = parser.add_mutually_exclusive_group()
    target.add_argument('--definition', '--word', metavar='WORD', help='Look up a dictionary word')
    parser.add_argument('--sense', type=int, metavar='N', help='Select sense number N of --definition')
    target.add_argument('--sense-id', type=int, help='Open an exact dictionary sense by database ID')
    target.add_argument('--lexeme-id', type=int, help='Open a specific lexeme by database ID')
    target.add_argument('--article-id', type=int, help='Open a Robert article by database ID')
    for name, hint in [('nuance', 'group title, member or group ID'),
                       ('difficulty', 'heading or phrase'), ('collocation', 'headword'),
                       ('grammar', 'grammar search'), ('diagram', 'sentence'),
                       ('questions', 'question history search')]:
        target.add_argument('--' + name, nargs='?', const='', metavar='TEXT',
                            help=f'Open {name} window, optionally with {hint}')
    target.add_argument('--tab', choices=['cards', 'learn', 'review', 'stats', 'settings'])
    options = parser.parse_args(argv)
    if options.sense is not None and (not options.definition or options.sense < 1):
        parser.error('--sense requires --definition WORD and a positive sense number')
    return options


class WordHeader(QWidget):
    """When a word needs space, put pronunciation and actions on the next line."""

    def __init__(self, back, title, ipa, actions):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.title, self.ipa, self.actions = title, ipa, actions
        self.rows = QGridLayout(self)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(6)
        self.rows.setColumnStretch(2, 1)
        self.rows.addWidget(back, 0, 0)
        self.stacked = None
        self.arrange()

    def event(self, event):
        if event.type() in (QEvent.Resize, QEvent.LayoutRequest) and hasattr(self, 'stacked'):
            self.arrange()
        return super().event(event)

    def arrange(self):
        # Allow for the back button, label insets and three gaps.
        required = 74 + self.actions.sizeHint().width()
        required += sum(label.fontMetrics().horizontalAdvance(label.text()) for label in (self.title, self.ipa))
        stacked = required > self.width()
        if self.stacked == stacked:
            return
        self.stacked = stacked
        if stacked:
            self.rows.addWidget(self.title, 0, 1, 1, 3)
            self.rows.addWidget(self.ipa, 1, 0, 1, 3)
            self.rows.addWidget(self.actions, 1, 3)
        else:
            self.rows.addWidget(self.title, 0, 1)
            self.rows.addWidget(self.ipa, 0, 2)
            self.rows.addWidget(self.actions, 0, 3)


class Dictionary(QMainWindow):
    def __init__(self, db, study_path=":memory:", grammar_path=None, settings=None, language=None):
        super().__init__()
        self.db = db
        self.relationships = Relationships(db)
        self.trial = self.relationships.enabled and self.relationships.path != DB
        self.missions = None
        self.expression_browser = None
        self.study = Study(study_path)
        self.fold = fold
        self.grammar = None
        self.concepts = {}
        if grammar_path and grammar_path.is_file():
            self.grammar = sqlite3.connect(grammar_path.resolve().as_uri()+'?mode=ro', uri=True)
            self.grammar.create_function('fold', 1, lambda text: fold(text or ''))
            self.concepts = dict(self.grammar.execute('SELECT id,name FROM concepts ORDER BY name'))
        self.history = []
        self.recent_settings = settings
        if settings is None and study_path != ':memory:':
            self.recent_settings = QSettings('Dictionnaire', 'Dictionnaire')
        configure(self.recent_settings, language)
        self.recent = (self.recent_settings.value('recentWords', [], type=list)[:10]
                       if self.recent_settings is not None else [])
        self.refreshing = False
        self.current = None
        self.loading = None
        self.setWindowTitle(ui('Dictionnaire') + (ui(' · Copie de travail') if self.trial else ''))
        self.resize(1160, 800)
        self.setMinimumSize(800, 560)
        self.setStyleSheet("""
            QWidget {color:#20334a; background:#faf9f5; font-size:15px}
            QLineEdit,QListWidget,QTableWidget,QTextBrowser {
                background:white; border:1px solid #d9dedf; border-radius:6px;
                selection-background-color:#cce9e5; selection-color:#123e43}
            QLineEdit {padding:9px}
            QListWidget::item {padding:9px}
            QPushButton {background:#14675f;color:white;border-radius:5px;padding:8px 13px}
            QPushButton:disabled {background:#dfe5e4;color:#586975}
            QPushButton:hover:enabled {background:#0e514b}
            QHeaderView::section {background:#e9eeef;padding:6px;border:0;font-weight:bold}
            QMenu::item:selected {background:#cce9e5}
            QTabBar::tab {padding:11px 10px;color:#355164;background:#eef2ef}
            QTabBar::tab:selected {background:#14675f;color:white}
            QComboBox,QSpinBox,QPlainTextEdit {padding:5px;background:white;border:1px solid #c9d4d7}
            QSplitter::handle {background:#faf9f5}
        """)
        self.clip = None
        self.next_word = None
        self.pair_pause = QTimer(self, singleShot=True, interval=500)
        self.pair_pause.setTimerType(Qt.PreciseTimer)
        self.pair_pause.timeout.connect(lambda: self.speak(self.next_word))
        self.player = QProcess(self)
        self.player.finished.connect(self.clip_finished)
        self.player.errorOccurred.connect(self.clip_error)
        self.voice = QProcess(self)
        self.voice.errorOccurred.connect(self.voice_error)
        self.voice.finished.connect(self.voice_finished)
        self.loader = QProcess(self)
        self.loader.setProcessChannelMode(QProcess.MergedChannels)
        self.loader.finished.connect(self.finished)
        self.loader.errorOccurred.connect(self.load_error)

        split = QSplitter()
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self.tabs.setStyleSheet(THEME)
        self.tabs.tabBar().setExpanding(False)
        self.tabs.setIconSize(QSize(17, 17))
        self.tabs.addTab(split, ui('Dictionnaire'))
        left, right = QWidget(), QWidget()
        split.addWidget(left)
        split.addWidget(right)
        split.setHandleWidth(8)
        split.setSizes([285, 875])
        left.setMinimumWidth(214)
        split.setChildrenCollapsible(False)
        nav, main = QVBoxLayout(left), QVBoxLayout(right)
        self.entry_layout = main
        nav.setContentsMargins(14, 12, 2, 10)
        main.setContentsMargins(2, 12, 14, 10)
        nav.setSpacing(9)
        main.setSpacing(9)
        search_bar = QHBoxLayout()
        search_bar.setSpacing(5)
        nav.addLayout(search_bar)
        self.search = QLineEdit(placeholderText=ui('Rechercher un mot…'))
        self.search.setClearButtonEnabled(True)
        self.search.setToolTip(self.search.placeholderText())
        search_bar.addWidget(self.search, 1)
        self.recent_button = tool('history', ui('Mots récents'))
        self.recent_menu = QMenu(self.recent_button)
        self.recent_menu.aboutToShow.connect(self.populate_recent)
        self.recent_button.setMenu(self.recent_menu)
        self.recent_button.setEnabled(bool(self.recent))
        search_bar.addWidget(self.recent_button)
        self.refresh_button = tool('refresh', ui('Actualiser'), QKeySequence.Refresh)
        search_bar.addWidget(self.refresh_button)
        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setUniformItemSizes(True)
        self.list.setItemDelegate(WordDelegate(self.list))
        nav.addWidget(self.list)
        self.result_count = caption()
        self.result_count.setWordWrap(True)
        nav.addWidget(self.result_count)
        self.combinations = tool('pairs', ui('Collocations du mot · Le Robert'))
        self.combinations.clicked.connect(self.show_combinations)
        actions = QWidget()
        bar = QHBoxLayout(actions)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(6)
        self.back = tool('back', ui('← Retour'), 'Alt+Left')
        self.back.setEnabled(False)
        self.title = QLabel()
        self.title.setTextFormat(Qt.PlainText)
        self.title.setStyleSheet('font: bold 27px Georgia; padding:0 3px')
        self.title.setWordWrap(True)
        self.title.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.ipa = QLabel()
        self.ipa.setTextFormat(Qt.PlainText)
        self.ipa.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.ipa.setWordWrap(True)
        self.ipa.setStyleSheet('color:#14675f;font-size:20px;padding-left:8px')
        self.ipa.setToolTip(ui('Prononciation · Alphabet phonétique international'))
        bar.addWidget(self.combinations)
        self.visual_button = tool('image', ui('Dictionnaire visuel'))
        self.visual_button.hide()
        self.visual_menu = QMenu(self.visual_button)
        self.visual_view = None
        self.visual_button.clicked.connect(self.open_first_visual)
        bar.addWidget(self.visual_button)
        self.conjugation_view = None
        self.conjugate_button = decorate(QPushButton(ui('Conjuguer')), 'grammar', shortcut='Ctrl+J')
        self.conjugate_button.hide()
        self.conjugate_button.clicked.connect(self.show_conjugations)
        bar.addWidget(self.conjugate_button)
        self.listen = tool('sound', ui('Écouter le mot'))
        self.stop = tool('stop', ui('Arrêter'), 'Esc')
        bar.addWidget(self.listen)
        bar.addWidget(self.stop)
        self.offer = QPushButton()
        self.suggestion = button(ui('Créer une carte à partir du sens sélectionné'), self.from_sense)
        decorate(self.suggestion, 'plus', primary=True)
        self.suggestion.setText(ui('Carte'))
        bar.addWidget(self.suggestion)
        main.addWidget(WordHeader(self.back, self.title, self.ipa, actions))
        self.offer.setProperty('primary', True)
        main.addWidget(self.offer)
        self.related = QWidget()
        related = QHBoxLayout(self.related)
        related.setContentsMargins(0, 0, 0, 0)
        related.setSpacing(5)
        self.synonym_title = caption()
        self.synonym_title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        related.addWidget(self.synonym_title, 1)
        self.difficulty_badge = QPushButton()
        self.nuance_badge = QPushButton()
        self.link_button = decorate(QPushButton(ui('Lier les sens')), 'pairs', shortcut='Ctrl+Shift+L')
        for badge in (self.difficulty_badge, self.nuance_badge, self.link_button):
            related.addWidget(badge)
        self.related.setStyleSheet('QPushButton {font-size:13px; padding:3px 8px}')
        self.difficulty_badge.clicked.connect(self.open_difficulty_match)
        self.nuance_badge.clicked.connect(self.open_nuance_match)
        self.link_button.clicked.connect(self.choose_member)
        main.addWidget(self.related)
        self.synonyms = RelationStrip(self.follow_related)
        main.addWidget(self.synonyms)
        self.table = QTableWidget(0, 4)
        self.sense_tabs = SenseTabs(self.table)
        main.addWidget(self.sense_tabs)
        panes = QSplitter(Qt.Vertical)
        main.addWidget(panes)
        self.table.setHorizontalHeaderLabels([ui('N°'), ui('Définition'), ui('Exemple'), ui('Registre · CECR')])
        self.table.setItemDelegateForColumn(1, GlossDelegate(self.table))
        self.table.setItemDelegateForColumn(2, ExampleDelegate(self.table, lambda text: self.speak(text)))
        self.table.horizontalHeaderItem(3).setToolTip(ui('Registre et niveau CECR estimé'))
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        for i in range(4):
            header.setSectionResizeMode(i, QHeaderView.Stretch if i in (1, 2)
                                        else QHeaderView.ResizeToContents)
        header.sectionResized.connect(self.resize_rows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setShowGrid(False)
        self.table.setTextElideMode(Qt.ElideNone)
        self.table.setStyleSheet('QTableWidget::item {padding:5px;border-bottom:1px solid #eee}')
        self.sense_pane = SensePane()
        self.detail = self.sense_pane.browser
        panes.addWidget(self.table)
        panes.addWidget(self.sense_pane)
        panes.setHandleWidth(8)
        panes.setChildrenCollapsible(False)
        panes.setSizes([385, 315])
        self.timer = QTimer(self, singleShot=True, interval=100)
        self.timer.timeout.connect(self.filter)
        self.search.textChanged.connect(lambda: self.timer.start())
        self.search.returnPressed.connect(self.enter)
        self.list.itemClicked.connect(self.choose)
        self.list.itemActivated.connect(self.choose)
        self.table.currentCellChanged.connect(self.describe)
        self.sense_tabs.currentChanged.connect(self.describe)
        self.detail.anchorClicked.connect(self.detail_link)
        self.back.clicked.connect(self.previous)
        self.refresh_button.clicked.connect(self.refresh)
        self.offer.clicked.connect(self.request)
        self.listen.clicked.connect(lambda: self.speak(self.title.text()))
        self.stop.clicked.connect(self.silence)
        for widget in (self.detail, self.table, self.title, self.list, self.search):
            widget.setContextMenuPolicy(Qt.CustomContextMenu)
            widget.customContextMenuRequested.connect(lambda pos, w=widget: self.menu(w, pos))
        self.robert = Combinations(self, '', fold)
        self.grammar_page = Grammar(self)
        self.grammar_page.setStyleSheet(THEME)
        self.grammar_page.setWindowTitle(ui('Grammaire · Exemples et règles'))
        self.grammar_page.resize(1080,720)
        self.books = None
        self.rule_book = self.relationships if 'rules' in self.relationships.tables else (
            Relationships(self.grammar) if self.grammar else None)
        self.difficulties = (Difficulties(self, index=self.relationships.path)
                             if 'outline' in self.relationships.tables and self.relationships.path else Difficulties(self))
        self.nuances = Nuances(self)
        self.nuances.english.toggled.connect(self.refresh_nuance_panel)
        self.questions = Questions(self)
        if study_path != ':memory:':
            try:
                import_history(self.study.db)
            except (OSError, ValueError, KeyError) as exc:
                self.statusBar().showMessage(ui('Historique inaccessible · {}').format(exc))
        self.library = Library(self)
        self.learning = Practice(self, 'learning')
        self.review = Practice(self, 'active')
        self.stats = Statistics(self.study)
        self.settings = Preferences(self.study, self.speak, self.recent_settings)
        for page, title in [(self.library,ui('Mes cartes')), (self.learning,ui('Apprentissage')),
                            (self.review,ui('Révision')), (self.stats,ui('Statistiques')), (self.settings,ui('Paramètres'))]:
            self.tabs.addTab(page, title)
        self.setup_navigation()
        try:
            from suite_ui.applications import applications
        except ModuleNotFoundError as error:
            if error.name != 'suite_ui':
                raise
        else:
            from lesson_pack import export_dictionary
            applications(self, 'dictionnaire', french=current_language() == 'fr',
                         exporter=lambda dest: export_dictionary(self.db, dest))
        self.tabs.currentChanged.connect(self.tab_changed)
        for key, method in [('Space','flip'), ('Left','no'), ('Right','yes'), ('P','listen')]:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setAutoRepeat(False)
            shortcut.setEnabled(False)
            shortcut.activated.connect(lambda m=method: self.practice_action(m))
            self.tabs.currentChanged.connect(lambda _, s=shortcut: s.setEnabled(
                self.tabs.currentWidget() in (self.learning, self.review)))
        self.refresh()
        self.search.setFocus()
        self.search.selectAll()

    def setup_navigation(self):
        self.tools = self.addToolBar(ui('Bibliothèque'))
        self.tools.setMovable(False)
        self.tools.setIconSize(QSize(19, 19))
        self.tools.setStyleSheet(TOOLBAR)
        mark = QLabel()
        mark.setPixmap(icon('book').pixmap(26, 26))
        brand = QLabel(ui('Dictionnaire'))
        brand.setStyleSheet('color:#183c50; font:bold 21px Georgia; padding:0 5px')
        self.tools.addWidget(mark)
        self.tools.addWidget(brand)
        self.tools.addSeparator()
        navigate = self.menuBar().addMenu(ui('Navigation'))
        library = self.menuBar().addMenu(ui('Bibliothèque'))
        if self.trial and 'lm_revision' in self.relationships.tables:
            from mission_window import open_missions
            from mission_views import guarded
            action = library.addAction(icon('learn'), 'Missions', guarded(self, lambda: open_missions(self)))
            action.setShortcut('Ctrl+Shift+M')
            action.setToolTip('Missions  ·  '+action.shortcut().toString(QKeySequence.NativeText))
            self.tools.addAction(action)
        for i, name in enumerate(('search', 'cards', 'learn', 'history', 'stats', 'settings')):
            self.tabs.setTabIcon(i, icon(name))
            action = navigate.addAction(icon(name), self.tabs.tabText(i),
                                        lambda checked=False, n=i: self.tabs.setCurrentIndex(n))
            action.setShortcut(f'Ctrl+{i+1}')
            self.tabs.setTabToolTip(i, f'{action.text()}  ·  {action.shortcut().toString(QKeySequence.NativeText)}')
        navigate.addSeparator()
        for name, label, slot, key in (
                ('search', ui('Rechercher'), self.focus_search, QKeySequence.Find),
                ('back', ui('← Retour'), self.back.click, 'Alt+Left'),
                ('refresh', ui('Actualiser'), self.refresh, QKeySequence.Refresh),
                ('stop', ui('Arrêter'), self.silence, 'Esc')):
            action = navigate.addAction(icon(name), label, slot)
            action.setShortcut(QKeySequence(key))
            if name == 'back':
                self.back_action = action
                action.setEnabled(False)
        self.word_menu = self.menuBar().addMenu(ui('Mot'))
        self.conjugation_action = self.word_menu.addAction(
            icon('grammar'), ui('Conjuguer'), self.show_conjugations)
        self.conjugation_action.setShortcut('Ctrl+J')
        self.conjugation_action.setEnabled(False)
        self.add_expression_action = self.word_menu.addAction(
            icon('plus'), ui('Ajouter une expression') + '…', self.add_expression)
        self.add_expression_action.setShortcut('Ctrl+Alt+E')
        self.compare_action = self.word_menu.addAction(
            icon('grammar'), ui('Comparer avec une règle')+'…', lambda: self.open_difficulty_match(compare=True))
        self.compare_action.setShortcut('Alt+R')
        self.compare_action.setVisible(False)
        self.badge_actions = {}
        for badge, name, label, shortcut in (
                (self.difficulty_badge, 'usage', ui('Difficultés'), 'Alt+D'),
                (self.nuance_badge, 'nuances', 'Nuances', 'Alt+N'),
                (self.link_button, 'pairs', ui('Lier les sens'), 'Ctrl+Shift+L')):
            action = self.word_menu.addAction(icon(name), label, badge.click)
            action.setShortcut(shortcut)
            self.badge_actions[badge] = action
        self.word_menu.addSeparator()
        for name, control in (('sound', self.listen), ('pairs', self.combinations),
                              ('image', self.visual_button), ('plus', self.suggestion)):
            action = self.word_menu.addAction(icon(name), control.accessibleName(), control.click)
            if control is self.listen:
                self.example_action = self.word_menu.addAction(
                    icon('sound'), ui('Écouter l’exemple'), self.play_example)
                self.example_action.setShortcut('Ctrl+L')
            elif control is self.visual_button:
                self.visual_action = action
            elif control is self.suggestion:
                self.card_action = action
        for name, label, slot in (
                ('grammar', ui('Grammaire'), self.show_books),
                ('diagram', ui('Diagrammeur'), self.show_diagram),
                ('usage', ui('Difficultés'), self.show_difficulties),
                ('pairs', 'Collocations', lambda: self.present(self.robert)),
                ('quotes', 'Expressions', self.show_expressions),
                ('image', ui('Dictionnaire visuel'), lambda: self.open_visual(1)),
                ('nuances', 'Nuances', lambda: self.show_nuances()),
                ('chat', 'Questions', self.show_questions),
                ('backup', ui('Sauvegarder…'), self.show_backup)):
            if name in ('usage', 'chat', 'backup'):
                self.tools.addSeparator()
                library.addSeparator()
            action = library.addAction(icon(name), label, slot)
            action.setStatusTip(label)
            if name == 'quotes':
                action.setShortcut('Ctrl+Shift+E')
                action.setToolTip(ui('Parcourir les expressions') + '  ·  ' +
                                  action.shortcut().toString(QKeySequence.NativeText))
                self.expressions_action = action
            if name == 'image':
                action.setIconText(ui('Visuel'))
                action.setToolTip(label)
            self.tools.addAction(action)
            if name == 'backup':
                self.backup_tool = self.tools.widgetForAction(action)
        self.statusBar().setStyleSheet('QStatusBar, QLabel {background:#e7eef0; color:#415e70; font-size:13px}'
                                      'QStatusBar::item {border:0} QLabel {padding:3px 8px}')
        self.context = QLabel()
        self.context.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.hints = QLabel()
        self.statusBar().addWidget(self.context, 1)
        self.statusBar().addPermanentWidget(self.hints)
        self.update_hints()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'backup_tool'):
            self.tools.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if self.width() >= 1110 else Qt.ToolButtonIconOnly)
            self.backup_tool.setToolButtonStyle(Qt.ToolButtonIconOnly)
            self.entry_layout.setSpacing(4 if self.height() < 650 else 9)
            self.synonyms.arrange()

    def update_hints(self):
        find = QKeySequence(QKeySequence.Find).toString(QKeySequence.NativeText)
        page = self.tabs.currentWidget()
        self.example_action.setEnabled(self.tabs.currentIndex() == 0 and bool(self.current_example()))
        if page is self.library or self.tabs.currentIndex() == 0:
            text = f"{find}  {ui('Rechercher')}     Esc  {ui('Arrêter')}"
            if self.example_action.isEnabled():
                shortcut = self.example_action.shortcut().toString(QKeySequence.NativeText)
                text = f"{shortcut}  {self.example_action.text()}     " + text
        else:
            shortcut = QKeySequence("Ctrl+1").toString(QKeySequence.NativeText)
            text = f"{shortcut}–6  Navigation"
        self.hints.setText(text)
        self.word_menu.setEnabled(self.tabs.currentIndex() == 0)

    @staticmethod
    def present(window):
        if window.isMinimized():
            window.showNormal()
        else:
            window.show()
        window.raise_()
        window.activateWindow()

    def open_startup(self, options):
        for entity, ref in [('sens', options.sense_id), ('lexeme', options.lexeme_id),
                            ('robert', options.article_id)]:
            if ref is not None:
                self.jump(QUrl(f'entry:{entity}/{ref}'))
                return
        if options.definition is not None:
            word = options.definition.strip()
            if word.casefold() not in self.aliases and word.casefold() not in self.known:
                word = next((alias for alias in self.aliases if fold(alias) == fold(word)), word)
            self.reopen(word)
            if options.sense is not None:
                if self.current in self.entries:
                    for row, sense in enumerate(self.senses):
                        if sense[1] == options.sense:
                            self.table.setCurrentCell(row, 1)
                            return
                self.statusBar().showMessage(ui('Sens {} introuvable pour « {} ».').format(options.sense, word))
        elif options.nuance is not None:
            query = options.nuance.strip()
            if query.isdecimal():
                gid = int(query)
                if gid not in self.nuances.catalogue.groups:
                    self.statusBar().showMessage(ui('Groupe de nuances {} introuvable.').format(gid))
                    return
                self.show_nuances(gid)
            else:
                exact = next((g.id for g in self.nuances.catalogue.groups.values()
                              if g.title.casefold() == query.casefold()), None)
                self.show_nuances(exact)
                if query:
                    self.nuances.search.blockSignals(True)
                    self.nuances.search.setText(query)
                    self.nuances.search.blockSignals(False)
                    self.nuances.filter(exact)
                    self.nuances.search.selectAll()
        elif options.difficulty is not None:
            query = options.difficulty.strip()
            books = self.difficulties
            matches = difficulty_entries.matches(books.index, query) if query else []
            if len(matches) == 1:
                self.present(books)
                books.open_indexed(matches[0], matches[0].page)
            else:
                self.show_difficulties()
                books.search.setText(query)
                books.populate()
        elif options.collocation is not None:
            self.robert.search.setText(options.collocation.strip())
            self.robert.filter()
            self.present(self.robert)
        elif options.grammar is not None:
            if options.grammar:
                self.search_grammar(options.grammar)
            else:
                self.show_books()
        elif options.diagram is not None:
            self.show_diagram(sentence=options.diagram)
        elif options.questions is not None:
            self.questions.search.setText(options.questions)
            self.show_questions()
        elif options.tab:
            self.tabs.setCurrentWidget({'cards': self.library, 'learn': self.learning,
                                        'review': self.review, 'stats': self.stats,
                                        'settings': self.settings}[options.tab])

    def lookup_word(self, term):
        self.present(self)
        self.tabs.setCurrentIndex(0)
        self.follow(term)

    def show_expressions(self):
        if self.expression_browser is None:
            self.expression_browser = ExpressionBrowser(self)
        self.present(self.expression_browser)
        self.expression_browser.query.setFocus()
        self.expression_browser.query.selectAll()

    def add_expression(self):
        lid = self.current if self.current in self.entries else None
        self.edit_expression(lid=lid, phrase='' if lid else self.search.text().strip())

    def edit_expression(self, entry=None, *, lid=None, parent=None, phrase=''):
        editor = ExpressionEditor(parent or self, self, entry, lid, phrase)
        if editor.exec_():
            self.expressions_changed(editor.saved)
        editor.deleteLater()

    def expressions_changed(self, saved=None, *, restored=None):
        self.personal_expressions = dictionary_expressions.personal(self.db)
        entry = self.personal_expressions.get(saved)
        if restored is not None:
            entry = next((e for e in dictionary_expressions.entries(self.db, self.personal_expressions)
                          if not e.personal and e.id == restored), None)
        self.filter()
        if self.expression_browser:
            self.expression_browser.reload(entry)
        if entry:
            self.view_expression(entry, self.current if self.current in entry.words else None)
        elif self.current in self.entries:
            self.describe()
        elif self.current:
            self.follow(self.current)

    def view_expression(self, entry, lid=None):
        self.tabs.setCurrentIndex(0)
        if lid is None and entry.words:
            lid = entry.words[0]
        if lid is not None:
            if lid != self.current:
                self.search.setText(self.entries[lid][1])
                self.filter()
                self.open_entry(lid)
            else:
                self.describe()
            self.sense_pane.nav.setCurrentIndex(2)
            self.detail.moveCursor(QTextCursor.Start)
            self.detail.find(entry.phrase)
        else:
            self.search.setText(entry.phrase)
            self.follow(entry.phrase, expression=entry)

    def match_expression(self, text):
        key = fold(text.strip())
        if key:
            return next((e for e in self.personal_expressions.values() if fold(e.phrase) == key), None)

    def ensure_books(self):
        if not self.books:
            try:
                self.books = browser(self)
            except (ImportError,OSError,sqlite3.Error) as exc:
                self.statusBar().showMessage(ui('Lecteur de grammaire indisponible · {}').format(exc))
                self.present(self.grammar_page)
                return
        return self.books

    def show_books(self):
        if self.ensure_books():
            self.present(self.books)

    def show_diagram(self, checked=False, sentence=None):
        if not self.ensure_books():
            return
        books=self.books
        books.diagram_tabs.setCurrentIndex(0)
        self.present(books.d_phrase)
        if sentence and not books.p_worker:
            books.p_text.setPlainText(sentence)
            books.p_q.clear()
            books.analyze_sentence()

    def search_grammar(self, term):
        if self.ensure_books():
            books=self.books
            concept=books.concept_by_slug.get(term)
            books.q.setText(concept['name'] if concept else term)
            books._search_timer.stop()
            books.run_search()
            books.launch(books.d_search)

    def show_questions(self, checked=False, ref=None):
        if ref:
            self.questions.search.clear()
        self.questions.refresh(ref)
        self.present(self.questions)

    def update_relationships(self, word, term, lid=None):
        links = self.relationships
        is_verb = lid in self.entries and self.entries[lid][2] == 'verbe'
        self.conjugate_button.setVisible(is_verb)
        self.conjugation_action.setEnabled(is_verb)
        self.difficulty_matches = difficulty_entries.matches(self.difficulties.index, word) if word else ()
        self.compare_action.setVisible(bool(self.difficulty_matches and self.rule_book))
        catalogue = self.nuances.catalogue
        self.nuance_matches = catalogue.matching(word, term)
        terms = links.synonyms(lid) if lid is not None else []
        opposites = links.antonyms(lid) if lid is not None else []
        self.synonyms.load(terms, self.senses if lid is not None else (), opposites)
        counts = [f'<b style="color:{color}">{label} · {len(group)}</b>' for label,group,color in (
            (ui('Synonymes'),terms,'#14675f'), (ui('Antonymes'),opposites,'#93401f')) if group]
        self.synonym_title.setText(' &nbsp; '.join(counts))
        self.synonym_title.setToolTip(ui('Le point indique les mots du sens sélectionné.'))
        self.related.setVisible(bool(counts or self.difficulty_matches or self.nuance_matches))
        for badge, count in ((self.difficulty_badge, len(self.difficulty_matches)),
                             (self.nuance_badge, len(self.nuance_matches)),
                             (self.link_button, links.enabled and self.nuance_matches)):
            action = self.badge_actions[badge]
            action.setVisible(bool(count))
            badge.setVisible(bool(count))
            if badge is not self.link_button:
                badge.setText(f'{action.text()}  {count}' if count else '')
                badge.setToolTip(action.text() + '  ·  ' + action.shortcut().toString(QKeySequence.NativeText))

    def follow_related(self, term):
        ids = self.synonym_targets.get(link_key(term), ())
        if not ids:
            self.reopen(term)
            return
        self.search.setText(term)
        self.filter()
        if len(ids) == 1:
            self.open_entry(next(iter(ids)), term=term)
        else:
            self.synonyms.highlight(self.senses[self.table.currentRow()][0])
            self.statusBar().showMessage(ui('Plusieurs entrées. Choisissez le sens dans la liste.'))
            self.list.setFocus()

    def open_nuance_match(self, checked=False, *, edit=False):
        groups = self.nuance_matches
        if not groups:
            return
        if len(groups) == 1:
            gid = groups[0].id
        else:
            button = self.link_button if edit else self.nuance_badge
            menu = QMenu(self)
            for group in groups:
                menu.addAction(' · '.join(group.terms()).replace('&', '&&')).setData(group.id)
            action = menu.exec_(button.mapToGlobal(button.rect().bottomLeft()))
            menu.deleteLater()
            if not action:
                return
            gid = action.data()
        if edit:
            self.edit_sense_links(gid)
        else:
            self.show_nuances(gid)

    def choose_member(self):
        self.open_nuance_match(edit=True)

    def edit_sense_links(self, gid, parent=None):
        group = self.nuances.catalogue.groups.get(gid)
        if not group or not self.relationships.enabled:
            return
        dialog = SenseDialog(parent or self, self.relationships, gid, group.title, self.title.text())
        if dialog.exec_():
            self.refresh_nuance_panel()
            if self.nuances.group and self.nuances.group.id == gid:
                self.nuances.select(self.nuances.index.currentItem())
        dialog.deleteLater()

    def member_links(self, gid):
        if not self.relationships.enabled:
            return ''
        links = [f'<a href="linkgroup:{gid}">{ui("Lier les sens")}</a>']
        for row in self.relationships.group_senses(gid):
            if row.verified:
                href = f'linked:{gid}/{row.sense_id}/{quote(row.member_key, safe="")}'
                label = f'{escape(row.member)} · {ui("Sens")} {row.number}'
                if self.current in self.entries and self.table.currentRow() >= 0 and (
                        self.senses[self.table.currentRow()][0] == row.sense_id):
                    label = f'<b>• {label}</b>'
                links.append(f'<a href="{href}" title="{escape(row.definition)}">{label}</a>')
            else:
                links.append(f'{escape(row.member)} · {ui("À vérifier")}')
        return '<p>' + ' &nbsp; | &nbsp; '.join(links) + '</p>'

    def follow_member(self, url, parent=None):
        if url.scheme() == 'linkgroup':
            self.edit_sense_links(int(url.path()), parent)
            return
        gid, sid, member = url.path().split('/', 2)
        try:
            row = self.relationships.verified_sense(int(gid), member, int(sid))
        except ReviewRequired as error:
            warn(parent or self, error)
            return
        if self.current in self.entries and any(row[0] == int(sid) for row in self.senses):
            if self.table.currentRow() >= 0 and self.senses[self.table.currentRow()][0] != int(sid):
                self.save_location()
        self.search.setText(row.member.partition(' (')[0])
        self.filter()
        self.jump(QUrl('sens/' + sid))
        self.present(self)

    def open_difficulty_match(self, checked=False, *, compare=False):
        choices = [item for heading in self.difficulty_matches
                   for item in difficulty_entries.sections(self.difficulties.index, heading)]
        self.choose_passage(choices, self.difficulty_badge, compare)

    def choose_passage(self, choices, anchor, compare):
        if not choices:
            self.statusBar().showMessage(review_message())
            return
        item = choices[0]
        if len(choices)>1:
            menu = QMenu(anchor)
            for i,item in enumerate(choices):
                book = difficulty_entries.book_name(item.book)
                label = f'§ {item.section}  {item.preview}' if item.section else item.title
                menu.addAction(f'{book} · {label}  ·  PDF {item.page}'.replace('&', '&&')).setData(i)
            action = menu.exec_(anchor.mapToGlobal(anchor.rect().bottomLeft()))
            menu.deleteLater()
            if not action:
                return
            item = choices[action.data()]
        if compare:
            self.compare_passage(item, anchor.window())
        else:
            self.open_passage(item)

    def open_passage(self, item, page=None):
        books = self.difficulties
        if item not in difficulty_entries.sections(books.index,item):
            warn(self,ReviewRequired())
            return
        books.open_indexed(item, page or item.page)
        self.present(books)

    def difficulty_panel(self):
        self.passages = []
        self.rule_refs = []
        parts = []
        for heading in self.difficulty_matches:
            book = escape(difficulty_entries.book_name(heading.book))
            parts.append(f'<p style="margin:6px 0"><b>{book}</b> · {escape(heading.title)}</p>')
            parts.append(self.passage_links(heading))
        return ''.join(parts)

    def passage_links(self, heading):
        parts = []
        repo = self.relationships
        for item in difficulty_entries.sections(self.difficulties.index,heading):
            number = len(self.passages)
            self.passages.append(item)
            label = f'§ {item.section} · ' if item.section else ''
            parts.append(f'<p style="margin:5px 0"><a href="passage:{number}" title="{escape(item.preview)}">'
                         f'{label}PDF {item.page} ↗</a>')
            if item.end and item.end[0]>item.page:
                parts.append(f' – <a href="difficulty:{number}/{item.end[0]}">PDF {item.end[0]} ↗</a>')
            if self.rule_book:
                parts.append(f' &nbsp; <a href="compare:{number}" style="color:#30578c">'
                             f'{ui("Comparer avec une règle")}…</a>')
            for link in repo.rule_links(item) if repo.enabled else ():
                index = len(self.rule_refs)
                self.rule_refs.append(link)
                try:
                    repo.resolve_rule(link, self.difficulties.directory)
                    parts.append(f' &nbsp; <a href="linkedrule:{index}">{ui("Règle")} {link.rule_id} ↗</a> ')
                except ReviewRequired:
                    parts.append(f' &nbsp; {ui("Règle")} {link.rule_id} · {ui("À vérifier")} ')
                parts.append(f'<a href="reviewrule:{index}">{ui("Vérifier le lien")}…</a>')
            parts.append('</p>')
        return ''.join(parts)

    def compare_passage(self, item, parent, link=None):
        if not self.rule_book:
            return
        books = self.difficulties
        if item not in difficulty_entries.sections(books.index,item):
            warn(parent,ReviewRequired())
            return
        # The scan can still be compared when OCR is unusable or the library has no link tables.
        passage = Passage(item,'','')
        if self.relationships.enabled:
            try:
                current = self.relationships.passage(item.book,item.title,item.section,books.directory)
                if current.item == item:
                    passage = current
            except ReviewRequired:
                pass
        if not passage.digest and not difficulty_entries.source(books.directory,item.book).is_file():
            QMessageBox.warning(parent,'PDF',ui('PDF introuvable · {}').format(item.book))
            return
        dialog = RuleDialog(parent,self.rule_book,passage,books.directory,link)
        if dialog.exec_():
            pane = self.sense_pane
            if pane.sections and pane.sections[4]:
                pane.sections[4] = self.difficulty_panel
                if pane.nav.currentIndex()==4:
                    pane.display(4)
            if self.grammar and self.grammar_page.mode.currentIndex()==1:
                self.grammar_page.display(self.grammar_page.results.currentItem())
        dialog.deleteLater()

    def rule_action(self, url):
        number = int(url.path())
        try:
            if url.scheme() in ('linkedrule','reviewrule'):
                link = self.rule_refs[number]
                if url.scheme()=='linkedrule':
                    _,rule = self.relationships.resolve_rule(link,self.difficulties.directory)
                    self.jump(QUrl(f'rule/{rule.id}'))
                else:
                    passage = self.relationships.passage(link.book,link.heading,link.section,
                                                         self.difficulties.directory)
                    self.compare_passage(passage.item,self,link)
            elif url.scheme()=='passage':
                self.open_passage(self.passages[number])
            else:
                self.compare_passage(self.passages[number],self)
        except ReviewRequired as error:
            warn(self,error)

    def rule_sources(self, rid):
        if not self.relationships.enabled:
            return ''
        self.grammar_refs = self.relationships.rule_links(rule_id=rid)
        html = []
        for i, link in enumerate(self.grammar_refs):
            try:
                passage, _ = self.relationships.resolve_rule(link, self.difficulties.directory)
                label = escape(passage.item.title) + (f' § {link.section}' if link.section else '')
                book = escape(link.book.split(' - ')[0])
                html.append(f'<p><a href="source:{i}">{book} · {label} ↗</a></p>')
            except ReviewRequired:
                html.append(f'<p>{escape(link.heading)} · {review_message()}</p>')
        return ''.join(html)

    def follow_rule_source(self, url):
        if url.scheme() == 'source':
            link = self.grammar_refs[int(url.path())]
            try:
                passage, _ = self.relationships.resolve_rule(link, self.difficulties.directory)
                self.open_passage(passage.item)
            except ReviewRequired as error:
                warn(self.grammar_page, error)

    def refresh_nuance_panel(self):
        pane = self.sense_pane
        if pane.sections and pane.sections[-1] and pane.has_navigation():
            pane.sections[-1] = self.nuances.panel(self.title.text(), self.lookup_term if self.current in self.entries else "")
            if pane.nav.currentIndex() == len(pane.sections) - 1:
                pane.display(pane.nav.currentIndex())

    def show_nuances(self, gid=None):
        self.nuances.refresh(gid)
        self.present(self.nuances)

    def show_difficulties(self):
        if not self.difficulties.books:
            self.difficulties.reload()
        self.present(self.difficulties)

    def show_combinations(self):
        self.robert.search.setText(self.title.text())
        self.robert.filter()
        self.present(self.robert)

    def practice_action(self, method):
        page = self.tabs.currentWidget()
        if page in (self.learning, self.review):
            if method in ('yes','no'):
                page.grade(method == 'yes')
            else:
                getattr(page, method)()

    def tab_changed(self, index):
        self.silence()
        page = self.tabs.currentWidget()
        self.statusBar().clearMessage()
        self.update_hints()
        self.context.setVisible(index == 0)
        self.back_action.setEnabled(index == 0 and self.back.isEnabled())
        if page in (self.library, self.learning, self.review, self.stats):
            self.learning.last = self.review.last = None
            page.refresh()

    def jump(self, url):
        entity, ref = url.path().split('/')
        ref = int(ref)
        if entity == 'exemple':
            entity = 'sens'
        if entity in ('sens', 'lexeme'):
            link = self.db.execute('SELECT lexeme_id FROM sens WHERE id=?', (ref,)).fetchone()
            lid = ref if entity == 'lexeme' else link[0] if link else None
            if lid in self.entries:
                self.tabs.setCurrentIndex(0)
                self.open_entry(lid)
                if entity == 'sens':
                    for i, row in enumerate(self.senses):
                        if row[0] == ref:
                            self.table.setCurrentCell(i, 1)
                return
        elif entity == 'nuance':
            self.show_nuances(ref)
            return
        elif entity == 'question':
            self.show_questions(ref=ref)
            return
        elif entity == 'robert':
            article = self.db.execute('SELECT lemme FROM articles_robert WHERE id=?', (ref,)).fetchone()
            if article:
                self.robert.search.setText(article[0])
                self.robert.filter(ref)
                self.present(self.robert)
                return
        elif self.grammar:
            page = self.grammar_page
            self.present(page)
            page.search.clear()
            page.timer.stop()
            page.concept.setCurrentIndex(0)
            page.mode.setCurrentIndex(['example','rule','concept'].index(entity))
            page.refresh()
            for i in range(page.results.count()):
                if page.results.item(i).data(Qt.UserRole) == ref:
                    page.results.setCurrentRow(i)
                    return
        self.statusBar().showMessage(ui('Référence indisponible.'))

    def edit_card(self, data, links=(), cid=None):
        dialog = Editor(self, data, links, cid)
        saved = dialog.exec_()
        dialog.deleteLater()
        if saved:
            self.library.refresh()
            self.statusBar().showMessage(ui('Carte enregistrée dans Mes cartes.'), 5000)
        return saved

    def sense_links(self, row):
        if self.current not in self.entries:
            return []
        lemma = self.entries[self.current][1]
        if 0 <= row < len(self.senses):
            sid, n, gloss, _, _ = self.senses[row]
            return [('sens',str(sid),f'{lemma} · {n} · {gloss}')]
        return [('lexeme',str(self.current),lemma)]

    def flagged(self, link):
        return bool(self.study.db.execute('SELECT 1 FROM links WHERE entity=? AND ref=? LIMIT 1',
                                          link[:2]).fetchone())

    def flag_card(self, data, links):
        if not self.flagged(links[0]):
            if not data.get('front') or not data.get('back'):
                return self.edit_card(data,links)
            self.study.save(data,links)
            self.library.refresh()
        return True

    def from_sense(self, checked=False, row=None, flag=False):
        if row is None:
            row = self.table.currentRow()
        if row < 0:
            return
        sid, _, gloss, _, _ = self.senses[row]
        example = self.table.item(row, 2).text()
        english = ' · '.join(t[0] for t in self.db.execute(
            'SELECT anglais FROM traductions WHERE sens_id=? ORDER BY id', (sid,)))
        lemma = self.title.text()
        save = self.flag_card if flag else self.edit_card
        save(dict(kind='Vocabulaire', front=lemma+'\n'+example, sentence=example,
                            back=gloss, notes=english, source='Dictionnaire · '+lemma), self.sense_links(row))

        if self.flagged(self.sense_links(row)[0]):
            self.table.item(row,0).setText('★ '+str(self.senses[row][1]))

    def flag_example(self, row):
        sid, _, gloss, _, _ = self.senses[row]
        example = self.table.item(row, 2).text()
        lemma = self.title.text()
        data = dict(kind='Vocabulaire', sentence=example, front=example,
                    back=lemma+' · '+gloss, source='Dictionnaire · '+lemma)
        self.flag_card(data, [('exemple', str(sid), lemma+' · '+example)])
        self.table.item(row,2).setToolTip(ui('★ Dans mes cartes'))

    def capture(self, widget, field, selected, row):
        links = []
        data = dict(kind='Libre', front=field, sentence=field)
        if selected and isinstance(widget, QTextBrowser):
            data = selected_card(widget)
        elif selected and widget in (self.search,self.title):
            start = widget.selectionStart()
            front, back = cut(field, start, start+len(selected.encode('utf-16-le'))//2)
            data = dict(kind='Texte à trous', front=front, back=back, sentence=field)
        if widget in (self.robert.text, self.robert.table) and hasattr(self.robert, 'source'):
            data['source'] = self.robert.source
            links = [('robert', str(self.robert.article), self.robert.source)]
        elif widget is self.nuances.text:
            data['source'] = 'Nuances'
            links = self.nuances.links()
        elif self.conjugation_view and widget is self.conjugation_view.text:
            view = self.conjugation_view
            data['source'] = 'Conjugaison · ' + view.title.text()
            links = [('lexeme', str(view.lid), view.title.text())]
        elif widget is self.difficulties.text:
            data['source'] = self.difficulties.source
        elif self.books and widget in (self.books.topic_text,self.books.concept_view,
                                      self.books.p_answer,self.books.p_table,self.books.p_panel):
            data['source'] = 'Grammaire'
        elif widget is getattr(self.grammar_page,'text',None) and self.grammar_page.results.currentItem():
            data['source'] = self.grammar_page.source
            links = self.grammar_page.links
        elif widget in (self.detail, self.table, self.title):
            data['source'] = 'Dictionnaire · '+self.title.text()
            links = self.sense_links(row if widget is self.table else self.table.currentRow())
        self.edit_card(data, links)

    def resize_rows(self):
        QTimer.singleShot(0, self.fit_senses)

    def fit_senses(self):
        self.table.resizeRowsToContents()
        if self.table.currentItem():
            self.table.scrollToItem(self.table.currentItem())

    def focus_search(self):
        page = self.tabs.currentWidget()
        if page is not self.library:
            self.tabs.setCurrentIndex(0)
        field = self.library.search if page is self.library else self.search
        field.setFocus()
        field.selectAll()

    def refresh(self):
        self.nuances.catalogue.reload()
        self.sounds = None
        self.entries = {r[0]: r for r in self.db.execute(
            'SELECT id,lemme,categorie,genre,requete FROM lexemes ORDER BY lemme,id')}
        self.personal_expressions = dictionary_expressions.personal(self.db)
        if self.expression_browser:
            self.expression_browser.reload()
        self.aliases = {}
        for lid, lemma, _, _, query in self.entries.values():
            for name in (lemma, query):
                self.aliases.setdefault(name.casefold(), set()).add(lid)
        for form, lid in self.db.execute('SELECT forme,lexeme_id FROM formes_flechies'):
            self.aliases.setdefault(form.casefold(), set()).add(lid)
        for query, lid in self.db.execute('SELECT requete,lexeme_id FROM variantes_requetes'):
            self.aliases.setdefault(query.casefold(), set()).add(lid)
        self.pronominal = pronominal_uses(self.db)
        for lid, uses in self.pronominal.items():
            for use in uses.values():
                form = use.form.casefold()
                self.aliases.setdefault(form, set()).add(lid)
                self.aliases.setdefault(form.replace('’', "'"), set()).add(lid)
        self.synonym_targets = {}
        for alias, ids in self.aliases.items():
            name = link_key(alias)
            self.synonym_targets[name] = ids if name not in self.synonym_targets else self.synonym_targets[name] | ids
        self.done = {r[0].casefold() for r in self.db.execute('SELECT word FROM entries')}
        self.known = {r[0].casefold(): r[0] for r in self.db.execute(
            'SELECT word FROM frequencies ORDER BY rank')}
        self.visual_words = {visual_catalog.label(r[0]) for r in self.db.execute(
            'SELECT DISTINCT mot FROM mots_visuels')}
        self.words = [(fold(w), w) for k, w in self.known.items()
                      if k not in self.done and k not in self.aliases]
        self.visual_index = [(fold(w), w) for w in sorted(self.visual_words)
                             if w.casefold() not in self.aliases]
        self.filter()
        self.refreshing = True
        if self.current is None:
            if self.recent:
                self.reopen(self.recent[0])
            elif self.entries:
                self.open_entry(next(iter(self.entries)))
            else:
                self.follow(self.words[0][1] if self.words else '')
        elif isinstance(self.current, int) and self.current in self.entries:
            self.open_entry(self.current, self.table.currentRow(), filtered=self.sense_tabs.currentIndex() == 1)
        else:
            self.follow(str(self.current))
        self.refreshing = False

    def filter(self):
        self.timer.stop()
        self.list.clear()
        key = fold(self.search.text().strip())
        matches = set()
        if key:
            for name, ids in self.aliases.items():
                if fold(name).startswith(key):
                    matches.update(ids)
        for lid, lemma, cat, _, query in self.entries.values():
            if not key or lid in matches:
                if key.startswith(('se ', "s'")) and lid in self.pronominal:
                    form = next((use.form for use in self.pronominal[lid].values()
                                 if fold(use.form).startswith(key)), None)
                    if form:
                        self.add(f'{form}  ·  {cat} · {lemma}', lid, form)
                        continue
                suffix = f' · {query}' if query != lemma else ''
                self.add(f'{lemma}  ·  {cat}{suffix}', lid)
        if key:
            for entry in self.personal_expressions.values():
                if fold(entry.phrase).startswith(key) or fold(entry.example).startswith(key):
                    self.add(entry.phrase + '  ·  ' + ui('Mes expressions'), entry.phrase)
                    self.list.item(self.list.count()-1).setData(Qt.UserRole + 2, entry.id)
            for normalized, word in self.visual_index:
                if normalized.startswith(key):
                    self.add(word + '  ·  ' + ui('Visuel'), word)
        extra = 0
        if key or not self.entries:
            candidates = [w for normalized, w in self.words if normalized.startswith(key)]
            candidates.sort(key=lambda w: fold(w) != key)
            extra = max(0, len(candidates) - 50)
            for w in candidates[:50]:
                self.add(f'{w}  ·  ' + ui('à charger'), w)
        total = len(self.entries)
        if key:
            total += len(self.visual_index) + len(self.words) + len(self.personal_expressions)
        elif not self.entries:
            total = len(self.words)
        self.result_count.setText(ui('Résultats  {} / {}').format(self.list.count() + extra, total))
        if extra:
            self.result_count.setText(self.result_count.text() + ui('  ·  {} affichés').format(self.list.count()))
        if self.list.count():
            self.list.setCurrentRow(0)

    def add(self, label, target, form=None):
        item = QListWidgetItem(label, self.list)
        item.setData(Qt.UserRole, target)
        if form:
            item.setData(Qt.UserRole + 1, form)
        item.setToolTip(label)

    def enter(self):
        self.filter()
        term = self.search.text().strip()
        key = term.casefold()
        if key in self.aliases or key in self.known or key in self.done or self.match_expression(term):
            self.follow(self.known.get(key, term))
        elif (visual_catalog.matches(self.db,term) or self.nuances.panel(term)
              or difficulty_entries.matches(self.difficulties.index, term)):
            self.follow(term)
        elif self.list.count():
            self.choose(self.list.item(0))
        else:
            self.statusBar().showMessage(ui('Aucun résultat dans le dictionnaire ou la liste de fréquence.'))

    def choose(self, item):
        target = item.data(Qt.UserRole)
        if entry := self.personal_expressions.get(item.data(Qt.UserRole + 2)):
            self.follow(entry.phrase, expression=entry)
        elif isinstance(target, int):
            self.open_entry(target, term=item.data(Qt.UserRole + 1))
        else:
            self.follow(target)

    def populate_recent(self):
        self.recent_menu.clear()
        for word in self.recent:
            action = self.recent_menu.addAction(word.replace('&', '&&'))
            action.triggered.connect(lambda checked, term=word: self.reopen(term))

    def reopen(self, word):
        self.search.setText(word)
        self.follow(word)

    def remember(self, target, term=None):
        word = term or (self.entries[target][1] if isinstance(target, int) else target)
        if not self.refreshing and word:
            others = [w for w in self.recent if w.casefold() != word.casefold()]
            self.recent = [word] + others[:9]
            self.recent_button.setEnabled(True)
            if self.recent_settings is not None:
                self.recent_settings.setValue('recentWords', self.recent)
                self.recent_settings.sync()
        if self.current is not None and self.current != target:
            self.save_location()
        self.current = target
        self.back.setEnabled(bool(self.history))
        self.back_action.setEnabled(bool(self.history) and self.tabs.currentIndex() == 0)
        self.context.clear()
        if not self.loading:
            self.statusBar().clearMessage()

    def save_location(self):
        row = self.table.currentRow()
        sid = self.senses[row][0] if self.current in self.entries and row >= 0 else None
        lookup = self.lookup_term if self.current in self.entries else self.current
        self.history.append((self.current, sid, lookup, self.sense_tabs.currentIndex() == 1,
                             self.sense_pane.nav.currentIndex(),
                             self.detail.verticalScrollBar().value()))

    def previous(self):
        target, sid, lookup, filtered, section, scroll = self.history.pop()
        self.current = None
        self.search.setText(lookup)
        self.filter()
        if target in self.entries:
            self.open_entry(target, term=lookup, filtered=filtered)
            for row, sense in enumerate(self.senses):
                if sense[0] == sid:
                    self.table.setCurrentCell(row, 1)
                    break
        else:
            self.follow(lookup)
        if section >= 0 and self.sense_pane.has_navigation() and self.sense_pane.nav.isTabEnabled(section):
            self.sense_pane.nav.setCurrentIndex(section)
            self.detail.verticalScrollBar().setValue(scroll)

    def update_visual(self, *terms):
        self.visual_hits = visual_catalog.matches(self.db, *terms)
        self.visual_button.setVisible(bool(self.visual_hits))
        self.visual_action.setEnabled(bool(self.visual_hits))
        self.visual_action.setMenu(self.visual_menu if len(self.visual_hits) > 1 else None)
        self.visual_menu.clear()
        self.visual_button.setMenu(self.visual_menu if len(self.visual_hits)>1 else None)
        for page, category, heading, word in self.visual_hits:
            caption = category if category == heading else f'{category} · {heading} · {word}'
            self.visual_menu.addAction(f'{caption} · p. {page}',
                lambda checked=False, p=page, w=word: self.open_visual(p,w))

    def open_first_visual(self):
        if len(self.visual_hits)==1:
            page, _, _, word = self.visual_hits[0]
            self.open_visual(page,word)

    def open_visual(self, page, word=''):
        from visual_browser import VisualBrowser
        if self.visual_view is None:
            self.visual_view = VisualBrowser(self)
        self.visual_view.locate(page,word)
        self.present(self.visual_view)

    def follow(self, term, *, expression=None):
        key = term.casefold()
        ids = sorted(self.aliases.get(key, ()))
        if ids and not expression:
            self.search.setText(term)
            self.filter()
            if self.current == term:
                self.current = None
            self.open_entry(ids[0], term=term)
            return
        expression = expression or self.match_expression(term)
        if expression:
            term = expression.phrase
            self.search.setText(term)
        self.remember(term)
        self.title.setText(term)
        self.update_visual(term)
        self.update_relationships(term, term)
        self.ipa.clear()
        self.table.setRowCount(0)
        self.table.hide()
        self.sense_tabs.hide()
        self.update_hints()
        self.suggestion.hide()
        self.card_action.setEnabled(False)
        self.offer.setVisible(bool(term) and not expression and key not in self.done and not self.trial)
        self.offer.setText(ui('Charger « {} » avec {}…').format(term, DEFAULT_MODEL))
        self.show_reference_sections(term, expression)

    def show_reference_sections(self, term, expression):
        panel = self.nuances.panel(term)
        if panel or self.difficulty_matches or expression:
            sections = [''] * self.sense_pane.nav.count()
            sections[-1] = panel
            if expression:
                sections[2] = expression_panel([expression], self.entries)
            if self.difficulty_matches:
                sections[4] = self.difficulty_panel
            # Preserve the Nuances landing page for reference-only matches.
            self.sense_pane.show_sections(sections, True, preferred=2 if expression else len(sections)-1)
            return
        self.sense_pane.hide_navigation()
        self.detail.setPlainText(ui('Aucun lexème trouvé lors de la recherche précédente.')
                                 if term.casefold() in self.done else ui('Ce mot ne figure pas encore dans la base locale.'))

    def open_entry(self, lid, row=0, term=None, *, filtered=None):
        self.remember(lid, term)
        _, lemma, cat, genre, query = self.entries[lid]
        self.lookup_term = term or lemma
        self.title.setText(lemma)
        self.update_visual(lemma, self.lookup_term)
        self.ipa.setText('  ·  '.join(r[0] for r in self.db.execute(
            'SELECT api FROM prononciations WHERE lexeme_id=? ORDER BY id', (lid,))))
        self.offer.hide()
        self.table.show()
        self.table.blockSignals(True)
        rows = self.db.execute("""
            SELECT s.id,s.numero,s.definition,s.exemple,s.registre,d.niveau_cecr,
                   (SELECT group_concat(anglais, ' · ') FROM
                       (SELECT anglais FROM traductions WHERE sens_id=s.id ORDER BY id))
            FROM sens s LEFT JOIN details_sens d ON d.sens_id=s.id
            WHERE s.lexeme_id=? ORDER BY s.numero,s.id""", (lid,)).fetchall()
        self.senses = [row[:5] for row in rows]
        uses = self.pronominal.get(lid, {})
        if filtered is None and term and uses:
            for i, sense in enumerate(self.senses):
                if sense[0] in uses and fold(uses[sense[0]].form) == fold(term):
                    row, filtered = i, True
                    break
        self.update_relationships(lemma, self.lookup_term, lid)
        self.table.setRowCount(len(self.senses))
        self.suggestion.setVisible(bool(self.senses))
        self.card_action.setEnabled(bool(self.senses))
        for r, sense in enumerate(self.senses):
            level, english = rows[r][5:]
            register = ' · '.join(filter(None, (sense[4], level)))
            for c, text in enumerate((*sense[1:4], register)):
                if c == 0 and self.flagged(self.sense_links(r)[0]):
                    text = "★ "+str(text)
                self.table.setItem(r, c, QTableWidgetItem(str(text)))
                if c == 1 and english:
                    self.table.item(r,c).setData(Qt.UserRole, english)
                if c == 2 and self.flagged(('exemple',str(sense[0]))):
                    self.table.item(r,c).setToolTip(ui('★ Dans mes cartes'))
        if self.senses:
            self.table.setCurrentCell(max(0, min(row, len(self.senses)-1)), 1)
        self.sense_tabs.load(lemma, self.senses, uses, filtered)
        self.table.blockSignals(False)
        self.describe(reset=True)
        if not self.loading:
            parts = [cat, genre, ui('{} sens').format(len(self.senses))]
            if query != lemma:
                parts.append(ui('requête « {} »').format(query))
            self.context.setText('   ·   '.join(filter(None, parts)))

    def describe(self, *_, reset=False):
        lid = self.current
        if lid not in self.entries:
            return
        row = self.table.currentRow()
        sense = self.senses[row] if 0 <= row < len(self.senses) else None
        if sense and self.table.isRowHidden(row):
            # A direct link can cross tabs in either direction. The tab change
            # updates the example before calling describe again.
            self.sense_tabs.setCurrentIndex(1 - self.sense_tabs.currentIndex())
            return
        self.update_hints()
        self.synonyms.highlight(sense[0] if sense else None)
        form = self.table.item(row, 1).data(Qt.UserRole + 1) if sense else None
        expressions = dictionary_expressions.entries(self.db, self.personal_expressions, lid)
        sections, self.targets = render(self.db, self.entries[lid], sense, self.aliases, self.done, form or '',
            expression_section=expression_panel(expressions, self.entries, current_word=True))
        sections.append(self.difficulty_panel if self.difficulty_matches else '')
        _, lemma, category, _, _ = self.entries[lid]
        sections[1] = dictionary_combinations(self.db, lemma, sections[1])
        sections.append((lambda: valence(self.db, lid, sense[0] if sense else None))
                        if category in ('verbe', 'locution verbale') else '')
        sections.append((lambda: self.sound_page(lid, lemma)) if self.ipa.text() else '')
        accounts, related = families.lookup(lemma, category)
        sections.append((lambda: families.render(self.db, accounts, related, self.aliases))
                        if accounts or related else '')
        sections.append(self.nuances.panel(lemma, self.lookup_term))
        self.sense_pane.show_sections(sections, reset)

    def show_conjugations(self):
        lid = self.current
        if lid not in self.entries or self.entries[lid][2] != 'verbe':
            return
        from conjugation_view import Conjugations
        if self.conjugation_view is None:
            self.conjugation_view = Conjugations(self)
        row = self.table.currentRow()
        gloss = self.table.item(row, 1)
        word = (gloss and gloss.data(Qt.UserRole + 1)) or self.entries[lid][1]
        sid = self.senses[row][0] if row >= 0 else None
        group, transitivity = self.db.execute('''SELECT
            (SELECT groupe FROM details_lexemes WHERE lexeme_id=?),
            (SELECT transitivite FROM details_sens WHERE sens_id=?)''', (lid, sid)).fetchone()
        self.conjugation_view.lid = lid
        self.conjugation_view.open_verb(word, group or '', transitivity or '')
        self.present(self.conjugation_view)

    def current_example(self):
        item = self.table.item(self.table.currentRow(), 2)
        return item.text().strip() if item else ''

    def play_example(self):
        if sentence := self.current_example():
            self.speak(sentence)

    def sound_page(self, lid, lemma):
        if self.sounds is None:
            self.sounds = phonetics.Sounds(self.db)
        self.pairs = []
        return phonetics.render(self.sounds, lid, lemma, self.pairs)

    def sound_action(self, action, index):
        target, word, a, b = self.pairs[index]
        lemma = self.entries[self.current][1]
        if action in ('first', 'second'):
            self.speak(lemma if action == 'first' else word)
        elif action == 'listen':
            self.speak(lemma, then=word)
        elif action == 'quiz':
            dialog = phonetics.ListeningQuiz(self, (lemma, word))
            dialog.exec_()
            dialog.deleteLater()
        else:
            data = dict(kind=LISTENING, context='Phonétique',
                        front=f'Quel mot entendez-vous ?\n{lemma} ou {word} ?',
                        back=lemma + '\n' + word,
                        notes=f"{lemma} /{''.join(a)}/ · {word} /{''.join(b)}/",
                        source='Dictionnaire · Phonétique')
            self.edit_card(data, [('lexeme', str(self.current), lemma), ('lexeme', str(target), word)])

    def detail_link(self, url):
        if url.isRelative() and url.hasFragment():
            self.detail.scrollToAnchor(url.fragment())
        elif url.scheme() == 'expressions':
            if url.path() == 'add':
                self.add_expression()
            else:
                self.show_expressions()
        elif url.scheme() == 'edit-original':
            visible = dictionary_expressions.entries(self.db, self.personal_expressions, self.current)
            entry = next((e for e in visible if not e.personal and e.id == int(url.path())), None)
            if entry:
                self.edit_expression(entry)
        elif url.scheme() == 'edit-expression':
            if entry := self.personal_expressions.get(int(url.path())):
                self.edit_expression(entry)
        elif url.scheme() == 'robert':
            self.jump(QUrl('robert/' + url.path()))
        elif url.scheme() == 'example':
            self.speak(url.path(QUrl.FullyDecoded))
        elif url.scheme() == 'nuance':
            self.show_nuances(int(url.path()))
        elif url.scheme() in ('linkgroup', 'linked'):
            self.follow_member(url)
        elif url.scheme() in ('compare', 'linkedrule', 'reviewrule', 'passage'):
            self.rule_action(url)
        elif url.scheme()=='difficulty':
            number,page = map(int,url.path().split('/'))
            self.open_passage(self.passages[number],page)
        elif url.scheme() == 'lexeme':
            if self.sense_pane.nav.currentIndex() == 2 and (entry := self.match_expression(str(self.current))):
                self.view_expression(entry, int(url.path()))
            else:
                self.open_entry(int(url.path()))
        elif url.scheme() == 'word':
            self.search.setText(url.path())
            self.follow(url.path())
        elif url.scheme() == 'https' and url.host() == 'fr.wiktionary.org':
            QDesktopServices.openUrl(url)
        elif url.scheme() in ('http', 'https') and self.sense_pane.nav.currentIndex() == 2:
            open_source(url)
        elif url.scheme() == 'sense':
            for i, sense in enumerate(self.senses):
                if sense[0] == int(url.path()):
                    self.table.setCurrentCell(i, 1)
                    break
        elif url.scheme() in ('first', 'second', 'listen', 'quiz', 'soundcard'):
            self.sound_action(url.scheme(), int(url.path()))
        elif not url.scheme() and url.path().isdigit():
            self.follow(self.targets[int(url.path())])

    def menu(self, widget, pos):
        selected = ''
        if isinstance(widget, QTextBrowser):
            selected = widget.textCursor().selectedText().replace('\u2029', '\n').replace('\ufffc\xa0', '')
            cursor = widget.cursorForPosition(pos)
            table = cursor.currentTable()
            if table is not None:
                cell = table.cellAt(cursor)
                cursor = cell.firstCursorPosition()
                cursor.setPosition(cell.lastCursorPosition().position(), QTextCursor.KeepAnchor)
                field = cursor.selection().toPlainText().strip().removeprefix('\ufffc').strip()
            else:
                field = cursor.block().text().strip().split('\xa0', 1)[-1]
            field = field.split('· ' + ui('à charger'))[0].strip()
        elif widget in (self.table, self.list, self.robert.table):
            item = widget.itemAt(pos)
            if not item:
                return
            field = item.text()
            if widget is self.list:
                field = field.split('  ·')[0]
        else:
            field, selected = widget.text(), widget.selectedText()
        menu = widget.createStandardContextMenu() if widget is self.search else QMenu(self)
        if selected:
            menu.addAction(ui('Écouter la sélection'), lambda: self.speak(selected))
        row = widget.rowAt(pos.y()) if widget is self.table else -1
        if widget is self.table and row >= 0:
            menu.addAction(ui('★ Marquer ce sens comme carte'), lambda: self.from_sense(row=row,flag=True))
            if self.table.item(row, 2).text():
                menu.addAction(ui('★ Marquer cet exemple comme carte'), lambda: self.flag_example(row))
        if field or selected:
            menu.addAction(ui('Créer une carte'), lambda: self.capture(widget, field, selected, row))
        menu.addAction(ui('Écouter le champ'), lambda: self.speak(field))
        menu.addAction(ui('Copier le texte'), lambda: QApplication.clipboard().setText(selected or field))
        menu.exec_(widget.mapToGlobal(pos))
        menu.deleteLater()

    def play_clip(self, file):
        self.silence()
        try:
            self.clip = start_clip(self.player, file)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Audio', str(exc))

    def clip_error(self, error):
        if error == QProcess.FailedToStart:
            self.clip = None
            self.statusBar().showMessage(ui('Lecteur audio indisponible.'))

    def clip_finished(self, code, status):
        if self.clip and code and status == QProcess.NormalExit:
            self.statusBar().showMessage(ui('Enregistrement illisible. Vérifiez le format audio.'))
        self.clip = None
        if not code and status == QProcess.NormalExit and self.next_word:
            self.pair_pause.start()

    def silence(self):
        self.pair_pause.stop()
        self.next_word = None
        for process in (self.voice, self.player):
            if process.state() != QProcess.NotRunning:
                process.kill()
                process.waitForFinished(1000)

    def speak(self, text, key=None, *, then=None):
        self.silence()
        cmd = command(key or self.study.config.get(VOICE_KEY), text)
        if not cmd:
            self.statusBar().showMessage(ui('Lecture indisponible. Installez speech-dispatcher ou Piper.'))
            return
        self.next_word = then
        self.synthesizing = cmd[0] == sys.executable
        self.voice.start(*cmd)
        if self.synthesizing:
            self.voice.write(text.encode('utf-8'))
            self.voice.closeWriteChannel()

    def voice_error(self, error):
        if error == QProcess.FailedToStart:
            self.statusBar().showMessage(ui('Lecture indisponible. Vérifiez le moteur vocal.'))

    def voice_finished(self, code, status):
        if status != QProcess.NormalExit:
            return
        if code:
            self.statusBar().showMessage(ui('Lecture impossible. Vérifiez la voix et la sortie audio.'))
        elif self.synthesizing:
            audio = self.voice.readAllStandardOutput()
            self.player.start('aplay', ['-q'])
            self.player.write(audio)
            self.player.closeWriteChannel()
            # Piper only synthesized the word. Wait for aplay to finish.
        elif self.next_word:
            self.pair_pause.start()

    def request(self):
        term = self.current
        if self.trial or self.loading or not isinstance(term, str):
            return
        budget, ok = QInputDialog.getDouble(self, ui('Chargement payant'),
            ui('Charger « {} » via OpenAI ({}) ?\nBudget maximal estimé en USD').format(term, DEFAULT_MODEL),
            0.02, 0.001, 100, 3)
        if not ok:
            return
        self.loading = term
        self.offer.setEnabled(False)
        self.statusBar().showMessage(ui('Chargement de « {} »…').format(term))
        self.loader.start(sys.executable, [str(ROOT / 'src/load.py'), '--budget', str(budget), '--', term])

    def load_error(self, error):
        if error == QProcess.FailedToStart:
            self.loading = None
            self.offer.setEnabled(True)
            QMessageBox.warning(self, ui('Chargement'), self.loader.errorString())

    def finished(self, code, status):
        output = bytes(self.loader.readAllStandardOutput()).decode(errors='replace')
        term, self.loading = self.loading, None
        self.offer.setEnabled(True)
        self.refresh()
        if code or status != QProcess.NormalExit or term.casefold() not in self.done:
            QMessageBox.warning(self, ui('Chargement interrompu'), output[-1000:] or ui('Erreur de chargement'))
        else:
            self.statusBar().showMessage(f'{term} · {output.strip()}')

    def show_backup(self):
        from backup_dialog import BackupDialog
        try:
            dialog = BackupDialog(self)
        except (OSError, sqlite3.Error) as exc:
            QMessageBox.warning(self, ui('Sauvegarde'), str(exc))
            return
        dialog.exec_()
        dialog.deleteLater()

    def closeEvent(self, event):
        if (self.visual_view and self.visual_view.job) or self.difficulties.worker.state() or (self.books and self.books.p_worker):
            event.ignore()
            self.statusBar().showMessage(ui('Analyse ou indexation en cours…'))
            return
        if self.loading:
            event.ignore()
            self.statusBar().showMessage(ui('Attendez la fin du chargement avant de fermer.'))
            return
        if self.missions and not self.missions.close():
            event.ignore()
            return
        self.silence()
        if self.books:
            self.books.d_phrase.close()
            self.books.d_search.close()
        for window in (self.visual_view,self.conjugation_view,self.books,self.grammar_page,self.robert,self.difficulties,
                       self.nuances,self.questions,self.expression_browser):
            if window:
                window.close()
        self.review.timer.stop()
        self.study.db.close()
        if self.grammar:
            self.grammar.close()
        event.accept()


def configure_platform(platform, env):
    if platform.startswith('linux') and env.get('WAYLAND_DISPLAY'):
        env.setdefault('QT_QPA_PLATFORM', 'wayland;xcb')


def restart_on_language_change(window):
    if window.close():
        QApplication.exit(42)


def open_trial(path, language):
    from library_db import consolidated
    path = path.expanduser().resolve()
    if not path.is_file() or (DB.exists() and path.samefile(DB)) or not consolidated(path):
        raise ValueError('Choose a disposable consolidated library copy.')
    db = sqlite3.connect(path.as_uri() + '?mode=rw', uri=True)
    db.execute('PRAGMA foreign_keys=ON')
    if not Relationships(db).enabled:
        db.close()
        raise ValueError('Apply Missions migration 0002 to the copy first.')
    return db, Dictionary(db, grammar_path=path, language=language)


def main():
    if '-h' in sys.argv[1:] or '--help' in sys.argv[1:]:
        startup_options(sys.argv[1:])  # Help also works without a display.
    configure_platform(sys.platform, os.environ)
    app = QApplication(sys.argv)
    options = startup_options(app.arguments()[1:])
    if options.missions_copy:
        try:
            db, window = open_trial(options.missions_copy, options.language)
        except (ValueError, sqlite3.Error) as error:
            sys.exit(str(error))
    elif not DB.exists():
        QMessageBox.warning(None, ui('Dictionnaire'), ui('Initialisez la base avec python src/load.py --budget 0'))
        sys.exit(1)
    else:
        from library_db import consolidated, restore_files, component
        if consolidated():
            restore_files()
        db = sqlite3.connect(DB)
        initialize_schema(db)
        window = Dictionary(db, component('apprentissage.db'), Path(reference_db()), language=options.language)
        window.settings.language_changed.connect(lambda: restart_on_language_change(window))
    window.show()
    QTimer.singleShot(0, lambda: window.open_startup(options))
    result = app.exec_()
    db.close()
    if result == 42:
        window.recent_settings.sync()
        # A one-launch language override must not mask the saved preference.
        os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve())])
    return result


if __name__ == '__main__':
    sys.exit(main())
