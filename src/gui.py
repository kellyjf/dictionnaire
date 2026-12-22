"""French dictionary browser. Run with python src/gui.py."""
from html import escape
import sqlite3
import sys
import unicodedata

from PyQt5.QtCore import Qt, QProcess, QTimer
from PyQt5.QtGui import QKeySequence, QTextCursor
from PyQt5.QtWidgets import (
    QApplication, QAbstractItemView, QHeaderView, QHBoxLayout, QInputDialog,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
    QMessageBox, QPushButton, QShortcut, QSplitter, QTableWidget,
    QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from robert import Combinations
from cards import Editor, Grammar, button, cut, selected_card
from study import Study
from practice import Library, Practice, Preferences, Statistics
from load import DB, DEFAULT_MODEL, ROOT, initialize_schema


def fold(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.casefold())
                   if not unicodedata.combining(c))


class Dictionary(QMainWindow):
    def __init__(self, db, study_path=":memory:", grammar_path=None):
        super().__init__()
        self.db = db
        self.study = Study(study_path)
        self.fold = fold
        self.grammar = None
        self.concepts = {}
        if grammar_path and grammar_path.is_file():
            self.grammar = sqlite3.connect(grammar_path.resolve().as_uri()+'?mode=ro', uri=True)
            self.grammar.create_function('fold', 1, lambda text: fold(text or ''))
            self.concepts = dict(self.grammar.execute('SELECT id,name FROM concepts ORDER BY name'))
        self.history = []
        self.current = None
        self.loading = None
        self.setWindowTitle('Dictionnaire')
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
        self.tabs.addTab(split, 'Dictionnaire')
        left, right = QWidget(), QWidget()
        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([280, 880])
        split.setChildrenCollapsible(False)
        nav, main = QVBoxLayout(left), QVBoxLayout(right)
        nav.addWidget(QLabel('<h2>Dictionnaire</h2>'))
        self.search = QLineEdit(placeholderText='Rechercher un mot…')
        self.search.setClearButtonEnabled(True)
        nav.addWidget(self.search)
        self.list = QListWidget()
        nav.addWidget(self.list)
        self.refresh_button = QPushButton('Actualiser')
        self.combinations = QPushButton('Collocations · Le Robert')
        self.combinations.clicked.connect(self.show_combinations)
        nav.addWidget(self.combinations)
        nav.addWidget(self.refresh_button)
        bar = QHBoxLayout()
        main.addLayout(bar)
        self.back = QPushButton('← Retour')
        self.back.setEnabled(False)
        bar.addWidget(self.back)
        self.title = QLabel()
        self.title.setTextFormat(Qt.PlainText)
        self.title.setStyleSheet('font: bold 25px Georgia')
        self.title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bar.addWidget(self.title, 1)
        self.listen = QPushButton('Écouter')
        self.stop = QPushButton('Arrêter')
        bar.addWidget(self.listen)
        bar.addWidget(self.stop)
        self.offer = QPushButton()
        main.addWidget(self.offer)
        self.suggestion = button('Créer une carte à partir du sens sélectionné', self.from_sense)
        main.addWidget(self.suggestion)
        panes = QSplitter(Qt.Vertical)
        main.addWidget(panes)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(['N°', 'Définition', 'Exemple', 'Registre'])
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
        self.detail = QTextBrowser()
        self.detail.setOpenLinks(False)
        self.detail.document().setDocumentMargin(16)
        panes.addWidget(self.table)
        panes.addWidget(self.detail)
        panes.setSizes([330, 370])
        self.timer = QTimer(self, singleShot=True, interval=100)
        self.timer.timeout.connect(self.filter)
        self.search.textChanged.connect(lambda: self.timer.start())
        self.search.returnPressed.connect(self.enter)
        self.list.itemClicked.connect(self.choose)
        self.list.itemActivated.connect(self.choose)
        self.table.currentCellChanged.connect(self.describe)
        self.detail.anchorClicked.connect(lambda url: self.follow(self.targets[int(url.path())]))
        self.back.clicked.connect(self.previous)
        self.refresh_button.clicked.connect(self.refresh)
        self.offer.clicked.connect(self.request)
        self.listen.clicked.connect(lambda: self.speak(self.title.text()))
        self.stop.clicked.connect(self.silence)
        for widget in (self.detail, self.table, self.title, self.list, self.search):
            widget.setContextMenuPolicy(Qt.CustomContextMenu)
            widget.customContextMenuRequested.connect(lambda pos, w=widget: self.menu(w, pos))
        QShortcut(QKeySequence.Find, self, activated=self.focus_search)
        QShortcut(QKeySequence.Refresh, self, activated=self.refresh)
        QShortcut(QKeySequence('Esc'), self, activated=self.silence)
        self.robert = Combinations(self, '', fold)
        self.grammar_page = Grammar(self)
        self.library = Library(self)
        self.learning = Practice(self, 'learning')
        self.review = Practice(self, 'active')
        self.stats = Statistics(self.study)
        self.settings = Preferences(self.study)
        for page, title in [(self.robert,'Collocations'), (self.grammar_page,'Grammaire'),
                            (self.library,'Mes cartes'), (self.learning,'Apprentissage'),
                            (self.review,'Révision'), (self.stats,'Statistiques'), (self.settings,'Paramètres')]:
            self.tabs.addTab(page, title)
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

    def show_combinations(self):
        self.robert.search.setText(self.title.text())
        self.robert.filter()
        self.tabs.setCurrentWidget(self.robert)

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
        if page in (self.library, self.learning, self.review, self.stats):
            self.learning.last = self.review.last = None
            page.refresh()

    def jump(self, url):
        entity, ref = url.path().split('/')
        ref = int(ref)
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
        elif entity == 'robert':
            article = self.db.execute('SELECT lemme FROM articles_robert WHERE id=?', (ref,)).fetchone()
            if article:
                self.robert.search.setText(article[0])
                self.robert.filter()
                self.tabs.setCurrentWidget(self.robert)
                for i in range(self.robert.items.count()):
                    if self.robert.items.item(i).data(Qt.UserRole)[0] == ref:
                        self.robert.items.setCurrentRow(i)
                        return
        elif self.grammar:
            page = self.grammar_page
            self.tabs.setCurrentWidget(page)
            page.search.clear()
            page.timer.stop()
            page.concept.setCurrentIndex(0)
            page.mode.setCurrentIndex(['example','rule','concept'].index(entity))
            page.refresh()
            for i in range(page.results.count()):
                if page.results.item(i).data(Qt.UserRole) == ref:
                    page.results.setCurrentRow(i)
                    return
        self.statusBar().showMessage('Référence indisponible.')

    def edit_card(self, data, links=(), cid=None):
        dialog = Editor(self, data, links, cid)
        saved = dialog.exec_()
        dialog.deleteLater()
        if saved:
            self.statusBar().showMessage('Carte enregistrée dans Mes cartes.', 5000)
        return saved

    def sense_links(self, row):
        if self.current not in self.entries:
            return []
        lemma = self.entries[self.current][1]
        if 0 <= row < len(self.senses):
            sid, n, gloss, _, _ = self.senses[row]
            return [('sens',str(sid),f'{lemma} · {n} · {gloss}')]
        return [('lexeme',str(self.current),lemma)]

    def from_sense(self):
        row = self.table.currentRow()
        if row < 0:
            return
        sid, _, gloss, example, _ = self.senses[row]
        english = ' · '.join(t[0] for t in self.db.execute(
            'SELECT anglais FROM traductions WHERE sens_id=? ORDER BY id', (sid,)))
        lemma = self.title.text()
        self.edit_card(dict(kind='Vocabulaire', front=lemma+'\n'+example, sentence=example,
                            back=gloss, notes=english, source='Dictionnaire · '+lemma), self.sense_links(row))

    def capture(self, widget, field, selected, row):
        links = []
        data = dict(kind='Libre', front=field, sentence=field)
        if selected and isinstance(widget, QTextBrowser):
            data = selected_card(widget)
        elif selected and widget in (self.search,self.title):
            start = widget.selectionStart()
            front, back = cut(field, start, start+len(selected.encode('utf-16-le'))//2)
            data = dict(kind='Texte à trous', front=front, back=back, sentence=field)
        if widget is self.robert.text and hasattr(self.robert, 'source'):
            data['source'] = self.robert.source
            links = [('robert', str(self.robert.article), self.robert.source)]
        elif widget is getattr(self.grammar_page,'text',None) and self.grammar_page.results.currentItem():
            data['source'] = self.grammar_page.source
            links = self.grammar_page.links
        elif widget in (self.detail, self.table, self.title):
            data['source'] = 'Dictionnaire · '+self.title.text()
            links = self.sense_links(row if widget is self.table else self.table.currentRow())
        self.edit_card(data, links)

    def resize_rows(self):
        QTimer.singleShot(0, self.table.resizeRowsToContents)

    def focus_search(self):
        page = self.tabs.currentWidget()
        if not self.tabs.currentIndex() or hasattr(page, 'search'):
            field = getattr(page, 'search', self.search)
            field.setFocus()
            field.selectAll()

    def refresh(self):
        self.entries = {r[0]: r for r in self.db.execute(
            'SELECT id,lemme,categorie,genre,requete FROM lexemes ORDER BY lemme,id')}
        self.aliases = {}
        for lid, lemma, _, _, query in self.entries.values():
            for name in (lemma, query):
                self.aliases.setdefault(name.casefold(), set()).add(lid)
        for form, lid in self.db.execute('SELECT forme,lexeme_id FROM formes_flechies'):
            self.aliases.setdefault(form.casefold(), set()).add(lid)
        for query, lid in self.db.execute('SELECT requete,lexeme_id FROM variantes_requetes'):
            self.aliases.setdefault(query.casefold(), set()).add(lid)
        self.done = {r[0].casefold() for r in self.db.execute('SELECT word FROM entries')}
        self.known = {r[0].casefold(): r[0] for r in self.db.execute(
            'SELECT word FROM frequencies ORDER BY rank')}
        self.words = [(fold(w), w) for k, w in self.known.items()
                      if k not in self.done and k not in self.aliases]
        self.filter()
        if self.current is None:
            if self.entries:
                self.open_entry(next(iter(self.entries)))
            else:
                self.follow(self.words[0][1] if self.words else '')
        elif isinstance(self.current, int) and self.current in self.entries:
            self.open_entry(self.current, self.table.currentRow())
        else:
            self.follow(str(self.current))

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
                suffix = f' · {query}' if query != lemma else ''
                self.add(f'{lemma}  ·  {cat}{suffix}', lid)
        if key or not self.entries:
            candidates = [w for normalized, w in self.words if normalized.startswith(key)]
            candidates.sort(key=lambda w: fold(w) != key)
            for w in candidates[:50]:
                self.add(f'{w}  ·  à charger', w)
        if self.list.count():
            self.list.setCurrentRow(0)

    def add(self, label, target):
        item = QListWidgetItem(label, self.list)
        item.setData(Qt.UserRole, target)

    def enter(self):
        self.filter()
        term = self.search.text().strip()
        key = term.casefold()
        if key in self.aliases or key in self.known or key in self.done:
            self.follow(self.known.get(key, term))
        elif self.list.count():
            self.choose(self.list.item(0))
        else:
            self.statusBar().showMessage('Aucun résultat dans le dictionnaire ou la liste de fréquence.')

    def choose(self, item):
        target = item.data(Qt.UserRole)
        if isinstance(target, int):
            self.open_entry(target)
        else:
            self.follow(target)

    def remember(self, target):
        if self.current is not None and self.current != target:
            self.history.append((self.current, self.table.currentRow()))
        self.current = target
        self.back.setEnabled(bool(self.history))

    def previous(self):
        target, row = self.history.pop()
        self.current = None
        self.search.clear()
        if isinstance(target, int):
            self.open_entry(target, row)
        else:
            self.follow(target)

    def follow(self, term):
        key = term.casefold()
        ids = sorted(self.aliases.get(key, ()))
        if ids:
            self.search.setText(term)
            self.filter()
            if self.current == term:
                self.current = None
            self.open_entry(ids[0])
            return
        self.remember(term)
        self.title.setText(term)
        self.table.setRowCount(0)
        self.table.hide()
        self.suggestion.hide()
        self.offer.setVisible(bool(term) and key not in self.done)
        self.offer.setText(f'Charger « {term} » avec {DEFAULT_MODEL}…')
        self.detail.setPlainText('Aucun lexème trouvé lors de la recherche précédente.'
                                 if key in self.done else 'Ce mot ne figure pas encore dans la base locale.')

    def open_entry(self, lid, row=0):
        self.remember(lid)
        _, lemma, cat, genre, query = self.entries[lid]
        self.title.setText(lemma)
        self.offer.hide()
        self.table.show()
        self.table.blockSignals(True)
        self.senses = self.db.execute('SELECT id,numero,definition,exemple,registre FROM sens '
                                      'WHERE lexeme_id=? ORDER BY numero,id', (lid,)).fetchall()
        self.table.setRowCount(len(self.senses))
        self.suggestion.setVisible(bool(self.senses))
        for r, sense in enumerate(self.senses):
            for c, text in enumerate(sense[1:]):
                self.table.setItem(r, c, QTableWidgetItem(str(text)))
        self.table.resizeRowsToContents()
        if self.senses:
            self.table.setCurrentCell(max(0, min(row, len(self.senses)-1)), 1)
        self.table.blockSignals(False)
        self.describe()
        if not self.loading:
            self.statusBar().showMessage(f'{cat} · {genre or "—"} · {len(self.senses)} sens · requête « {query} »')

    def describe(self, *_):
        lid = self.current
        if lid not in self.entries:
            return
        _, _, cat, genre, _ = self.entries[lid]
        self.targets = []
        parts = []
        def line(label, value):
            if value:
                parts.append(f'<p><b style="color:#14675f">{label}</b> &nbsp;{escape(value)}</p>')
        def strings(sql, key):
            return ' · '.join(r[0] for r in self.db.execute(sql + ' ORDER BY id', (key,)))
        line(escape(cat), ' · '.join(filter(None, [genre, strings(
            'SELECT api FROM prononciations WHERE lexeme_id=?', lid)])) or '—')
        verb = self.db.execute('SELECT groupe,auxiliaire,participe_passe FROM details_lexemes '
                               'WHERE lexeme_id=?', (lid,)).fetchone()
        if verb:
            for label, value in zip(('Groupe', 'Auxiliaire', 'Participe passé'), verb):
                line(label, value)
        for form, gender, number in self.db.execute(
                'SELECT forme,genre,nombre FROM formes_flechies WHERE lexeme_id=? ORDER BY id', (lid,)):
            line(escape(' '.join(filter(None, [gender, number]))), form)
        line('Collocations générales', strings('SELECT expression FROM collocations WHERE lexeme_id=?', lid))
        row = self.table.currentRow()
        if 0 <= row < len(self.senses):
            sid, number, definition, example, register = self.senses[row]
            line(f'Sens {number}', definition)
            line('Anglais', strings('SELECT anglais FROM traductions WHERE sens_id=?', sid))
            line('Exemple', example)
            line('Registre', register)
            extra = self.db.execute('SELECT niveau_cecr,transitivite,usage,region,pronominal FROM details_sens '
                                    'WHERE sens_id=?', (sid,)).fetchone()
            if extra:
                if extra[4] is not None:
                    line('Pronominal', 'oui' if extra[4] else 'non')
                for label, value in zip(('CECR estimé', 'Transitivité', 'Usage', 'Région'), extra):
                    line(label, value)
            for kind, term, nuance in self.db.execute(
                    'SELECT type_relation,terme_cible,nuance FROM relations_lexicales WHERE sens_id=? ORDER BY id', (sid,)):
                self.targets.append(term)
                marker = '' if term.casefold() in self.aliases else ' <small>· non disponible</small>' if term.casefold() in self.done else ' <small>· à charger</small>'
                parts.append(f'<p><b>{kind.capitalize()}</b> &nbsp;<a href="{len(self.targets)-1}" '
                             f'style="color:#14675f">{escape(term)}</a>{marker}</p>')
                line('Nuance', nuance)
            line('Collocations', strings('SELECT expression FROM collocations WHERE sens_id=?', sid))
            for pattern, example in self.db.execute(
                    'SELECT construction,exemple FROM constructions WHERE sens_id=? ORDER BY id', (sid,)):
                line('Construction', pattern)
                line('Exemple', example)
        for phrase, gloss, example in self.db.execute(
                'SELECT expression,definition,exemple FROM expressions WHERE lexeme_id=? ORDER BY id', (lid,)):
            line('Expression', phrase)
            line('Définition', gloss)
            line('Exemple', example)
        self.detail.setHtml(''.join(parts))
        self.detail.verticalScrollBar().setValue(0)

    def menu(self, widget, pos):
        selected = ''
        if isinstance(widget, QTextBrowser):
            selected = widget.textCursor().selectedText().replace('\u2029', '\n')
            cursor = widget.cursorForPosition(pos)
            cursor.select(QTextCursor.BlockUnderCursor)
            field = cursor.selectedText().strip().split('\xa0', 1)[-1].split('· à charger')[0]
        elif widget in (self.table, self.list):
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
            menu.addAction('Écouter la sélection', lambda: self.speak(selected))
        row = widget.rowAt(pos.y()) if widget is self.table else -1
        if field or selected:
            menu.addAction('Créer une carte', lambda: self.capture(widget, field, selected, row))
        menu.addAction('Écouter le champ', lambda: self.speak(field))
        menu.addAction('Copier le texte', lambda: QApplication.clipboard().setText(selected or field))
        menu.exec_(widget.mapToGlobal(pos))
        menu.deleteLater()

    def silence(self):
        if self.voice.state() != QProcess.NotRunning:
            self.voice.kill()
            self.voice.waitForFinished(1000)

    def speak(self, text):
        self.silence()
        self.voice.start('/usr/bin/say', ['-v', 'Flo (French (France))', ' ' + text])

    def voice_error(self, error):
        if error == QProcess.FailedToStart:
            self.statusBar().showMessage('Lecture indisponible. La commande macOS say est requise.')

    def voice_finished(self, code, status):
        if code and status == QProcess.NormalExit:
            self.statusBar().showMessage('Lecture impossible. Vérifiez la voix française Flo.')

    def request(self):
        term = self.current
        if self.loading or not isinstance(term, str):
            return
        budget, ok = QInputDialog.getDouble(self, 'Chargement payant',
            f'Charger « {term} » via OpenAI ({DEFAULT_MODEL}) ?\nBudget maximal estimé en USD',
            0.02, 0.001, 100, 3)
        if not ok:
            return
        self.loading = term
        self.offer.setEnabled(False)
        self.statusBar().showMessage(f'Chargement de « {term} »…')
        self.loader.start(sys.executable, [str(ROOT / 'src/load.py'), '--budget', str(budget), '--', term])

    def load_error(self, error):
        if error == QProcess.FailedToStart:
            self.loading = None
            self.offer.setEnabled(True)
            QMessageBox.warning(self, 'Chargement', self.loader.errorString())

    def finished(self, code, status):
        output = bytes(self.loader.readAllStandardOutput()).decode(errors='replace')
        term, self.loading = self.loading, None
        self.offer.setEnabled(True)
        self.refresh()
        if code or status != QProcess.NormalExit or term.casefold() not in self.done:
            QMessageBox.warning(self, 'Chargement interrompu', output[-1000:] or 'Erreur de chargement')
        else:
            self.statusBar().showMessage(f'{term} · {output.strip()}')

    def closeEvent(self, event):
        if self.loading:
            event.ignore()
            self.statusBar().showMessage('Attendez la fin du chargement avant de fermer.')
            return
        self.silence()
        self.review.timer.stop()
        self.study.db.close()
        if self.grammar:
            self.grammar.close()
        event.accept()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    if not DB.exists():
        QMessageBox.warning(None, 'Dictionnaire', 'Initialisez la base avec python src/load.py --budget 0')
        sys.exit(1)
    db = sqlite3.connect(DB)
    initialize_schema(db)
    window = Dictionary(db, ROOT / 'data/apprentissage.db', ROOT / 'sources/grammar.db')
    window.show()
    result = app.exec_()
    db.close()
    sys.exit(result)
