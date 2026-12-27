"""Teacher review dialogs for local dictionary links."""
import sqlite3

from PyQt5.QtCore import QEvent, Qt, QSize, QStringListModel, QTimer
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (QAbstractItemView, QAction, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                             QHBoxLayout, QLabel, QLineEdit,
                             QMessageBox, QPushButton, QSizePolicy, QSplitter, QStyle, QStyleOptionComboBox,
                             QStylePainter, QTextBrowser,
                             QStyledItemDelegate, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from desktop_style import THEME, caption, decorate
from dictionary_links import ReviewRequired, key
from difficulty_entries import source
from grammar.contents import BookContents
from grammar.preview import GrammarPreview
from interface_language import ui


def review_message():
    return ui('Source modifiée ou ambiguë. Vérifiez le lien.')


def warn(parent, error):
    QMessageBox.warning(parent, ui('Liens'), review_message() if isinstance(error, ReviewRequired) else str(error))


class DefinitionDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        width = max(1, self.parent().columnWidth(index.column()) - 12)
        rect = option.fontMetrics.boundingRect(0, 0, width, 10000, Qt.TextWordWrap, index.data() or '')
        return QSize(width, rect.height() + 14)


class SenseDialog(QDialog):
    def __init__(self, parent, links, gid, title, word=''):
        super().__init__(parent)
        self.setStyleSheet(THEME)
        self.links, self.gid = links, gid
        self.setWindowTitle(ui('Lier les sens') + ' · ' + title)
        self.resize(735, 485)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(ui('Cochez un ou plusieurs sens par membre du groupe.')))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([ui('Mot'), ui('Sens'), ui('Définition')])
        self.tree.setColumnWidth(0, 145)
        self.tree.setColumnWidth(1, 130)
        self.tree.setItemDelegateForColumn(2, DefinitionDelegate(self.tree))
        self.tree.setTextElideMode(Qt.ElideNone)
        self.tree.header().sectionResized.connect(lambda: QTimer.singleShot(0, self.tree.doItemsLayout))
        self.tree.setWordWrap(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setStyleSheet('QTreeWidget::item {padding:6px 1px}')
        layout.addWidget(self.tree, 1)
        self.context = QLabel()
        self.context.setWordWrap(True)
        self.context.setTextFormat(Qt.PlainText)
        self.context.setStyleSheet('background:#e1f1ee; padding:7px; color:#184f4a')
        self.context.hide()
        layout.addWidget(self.context)
        self.tree.currentItemChanged.connect(self.show_context)
        self.rows = []
        groups = {}
        first = None
        review = False
        for row in links.group_senses(gid, candidates=True):
            if row.member_key not in groups:
                groups[row.member_key] = QTreeWidgetItem(self.tree, [row.member])
                groups[row.member_key].setData(0, Qt.UserRole, row.contrast)
            node = QTreeWidgetItem(groups[row.member_key], ['', f'{row.number} · {row.category}', row.definition])
            node.setToolTip(2, row.definition)
            node.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
            initial = Qt.Checked if row.verified else Qt.Unchecked
            if row.saved and not row.verified:
                review = True
                initial = Qt.PartiallyChecked
                node.setText(0, ui('À vérifier'))
                node.setToolTip(0, review_message())
            node.setCheckState(0, initial)
            if not row.evidence:
                node.setText(0, ui('Indisponible'))
                node.setToolTip(0, ui('Décochez pour retirer le lien.'))
            self.rows.append((node, row, initial))
            if first is None and key(row.member) == key(word):
                first = node
        self.tree.expandAll()
        if first:
            self.tree.setCurrentItem(first)
            QTimer.singleShot(0, lambda: self.tree.scrollToItem(first, QAbstractItemView.PositionAtCenter))
        notice = caption()
        notice.setWordWrap(True)
        notice.setText(ui('Case partielle · cochez pour reconfirmer ou décochez pour retirer le lien.')
                       if review else ui('Seuls les membres trouvés dans le dictionnaire sont affichés.'))
        if not self.rows:
            notice.setText(ui('Aucun sens correspondant.'))
        layout.addWidget(notice)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.Save).setEnabled(bool(self.rows))
        layout.addWidget(buttons)

    def show_context(self, item):
        if item:
            group = item.parent() or item
            text = '  '.join(filter(None, group.data(0, Qt.UserRole) or ()))
            self.context.setText(group.text(0) + '  ·  ' + text)
            self.context.setVisible(bool(text))

    def save(self):
        choices = [(row, node.checkState(0) == Qt.Checked) for node, row, initial in self.rows
                   if node.checkState(0) != initial]
        try:
            if choices:
                self.links.save_senses(self.gid, choices)
        except (ReviewRequired, sqlite3.Error) as error:
            warn(self, error)
            return
        self.accept()


class SourcePicker(QComboBox):
    """Keep the citation visible and elide the topic when the panes are narrow."""

    def paintEvent(self, event):
        options = QStyleOptionComboBox()
        self.initStyleOption(options)
        area = self.style().subControlRect(QStyle.CC_ComboBox, options, QStyle.SC_ComboBoxEditField, self)
        options.currentText = self.fontMetrics().elidedText(options.currentText, Qt.ElideRight, area.width() - 6)
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.CC_ComboBox, options)
        painter.drawControl(QStyle.CE_ComboBoxLabel, options)


class RuleDialog(QDialog):
    def __init__(self, parent, links, passage, directory, existing=None):
        super().__init__(parent)
        self.links, self.passage, self.directory = links, passage, directory
        self.existing = existing
        self.setStyleSheet(THEME + """
            QPushButton[compact="true"] {padding:5px 4px; min-width:17px}
            QSpinBox {font-size:13px; padding:6px 21px 6px 5px}
        """)
        self.setWindowTitle(ui('Comparer avec une règle'))
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        self.resize(min(1320, max(760, parent.width()-30)), min(870, max(510, parent.height()-50)))
        layout = QVBoxLayout(self)
        columns = QSplitter()
        columns.setChildrenCollapsible(False)
        layout.addWidget(columns, 1)
        panel = QWidget()
        left = QVBoxLayout(panel)
        left.setContentsMargins(0, 0, 4, 0)
        columns.addWidget(panel)
        item = passage.item
        heading = item.title + (f'  § {item.section}' if item.section else '')
        title = QLabel(f'{heading}   ·   PDF {item.page}')
        title.setTextFormat(Qt.PlainText)
        title.setStyleSheet('font:bold 18px Georgia; color:#155e59')
        title.setWordWrap(True)
        header = QWidget()
        heading_layout = QVBoxLayout(header)
        heading_layout.setContentsMargins(0, 0, 0, 0)
        heading_layout.addWidget(title)
        book = caption()
        book.setText(item.book)
        book.setWordWrap(True)
        heading_layout.addWidget(book)
        left.addWidget(header)
        self.viewer = None
        path = source(directory,item.book)
        if path.is_file():
            from reference import PageView
            viewer = PageView(compact=True, focus_entry=True)
            try:
                viewer.open(path,item.page,mark=item.mark)
                if viewer.number.value()==item.page:
                    self.viewer = viewer
                    left.addWidget(viewer, 1)
                else:
                    viewer.deleteLater()
            except (ValueError,RuntimeError,OSError):
                viewer.deleteLater()
        if self.viewer is None:
            self.excerpt = QTextBrowser()
            self.excerpt.setPlainText(passage.text or ui('PDF introuvable · {}').format(item.book))
            left.addWidget(self.excerpt, 1)
        panel = QWidget()
        right = QVBoxLayout(panel)
        right.setContentsMargins(4,0,0,0)
        columns.addWidget(panel)
        columns.setSizes([400, 600])
        bar = QHBoxLayout()
        self.scope = QComboBox()
        self.scope.addItem(ui('Règles'), 'rules')
        self.scope.setToolTip(ui('Chercher ou feuilleter les livres de grammaire'))
        self.total_passages = links.passage_count() if not existing else 0
        if self.total_passages:
            self.scope.addItem(ui('Passages'), 'passages')
        self.outlines = links.book_outlines()
        if self.outlines:
            self.scope.addItem(ui('Sommaire'), 'contents')
        self.scope.setVisible(self.scope.count() > 1)
        bar.addWidget(self.scope)
        self.query = QLineEdit(placeholderText=ui('Numéro de règle ou texte…'))
        self.query.setToolTip(ui('↑ et ↓ pour parcourir les résultats'))
        self.query.setClearButtonEnabled(True)
        bar.addWidget(self.query, 1)
        self.count = caption()
        bar.addWidget(self.count)
        self.book = SourcePicker()
        self.book.setAccessibleName(ui('Livre de grammaire'))
        self.book.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        for code, rows in self.outlines.items():
            self.book.addItem(rows[0][2].book, code)
        bar.addWidget(self.book, 1)
        self.book.hide()
        right.addLayout(bar)
        self.results = SourcePicker()
        self.results.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.results.setAccessibleName(ui('Résultats de la recherche'))
        self.model = QStringListModel(self)
        self.results.setModel(self.model)
        right.addWidget(self.results)
        header.setMinimumHeight(self.scope.sizeHint().height() + self.results.sizeHint().height() + right.spacing())
        self.contents = BookContents()
        self.contents.hide()
        right.addWidget(self.contents, 1)
        self.chapter = QWidget()
        row = QHBoxLayout(self.chapter)
        row.setContentsMargins(0, 0, 0, 0)
        self.show_contents = decorate(QPushButton(ui('Sommaire')), 'back', shortcut='Ctrl+T')
        self.show_contents.setAutoDefault(False)
        row.addWidget(self.show_contents)
        self.section_title = caption()
        self.section_title.setTextFormat(Qt.PlainText)
        self.section_title.setWordWrap(True)
        row.addWidget(self.section_title, 1)
        self.chapter.hide()
        right.addWidget(self.chapter)
        self.preview = GrammarPreview(links)
        right.addWidget(self.preview, 1)
        if self.outlines:
            contents_action = QAction(ui('Sommaire'), self)
            contents_action.setShortcut(QKeySequence('Ctrl+T'))
            contents_action.triggered.connect(self.toggle_contents)
            self.addAction(contents_action)
            self.preview.page_menu.addAction(contents_action)
            self.scope.setToolTip(self.scope.toolTip() + ' · ' + self.show_contents.toolTip())
        self.status = caption()
        footer = QHBoxLayout()
        layout.addLayout(footer)
        self.editable = links.enabled and bool(passage.digest)
        self.confirm = QCheckBox(ui('J’ai comparé ce passage et cette règle.'))
        self.confirm.setVisible(self.editable)
        footer.addWidget(self.confirm)
        if not self.editable:
            footer.addWidget(caption(ui('Comparaison seule · Vérifiez la section dans le PDF.') if links.enabled
                                     else ui('Comparaison seule · Enregistrez les liens sur une copie Missions migrée.')))
        footer.addStretch()
        footer.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel if self.editable else QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        if self.viewer:
            back = buttons.addButton(ui('Revenir au passage'),QDialogButtonBox.ActionRole)
            back.clicked.connect(lambda: self.viewer.open(path,item.page,mark=item.mark))
        self.remove_button = None
        if existing and self.editable:
            self.remove_button = buttons.addButton(ui('Retirer le lien'), QDialogButtonBox.DestructiveRole)
            self.remove_button.clicked.connect(self.remove)
        self.approve = QPushButton(ui('Approuver le lien'), self)
        if self.editable:
            buttons.addButton(self.approve, QDialogButtonBox.AcceptRole)
        self.approve.setAutoDefault(False)
        self.approve.setVisible(self.editable)
        decorate(self.approve, 'pairs', primary=True)
        self.approve.clicked.connect(self.save)
        self.confirm.toggled.connect(self.update_approval)
        layout.addWidget(buttons)
        self.rules = [(r, key(r.statement + ' ' + r.explanation)) for r in links.rules()]
        self.locations = links.rule_passages()
        self.timer = QTimer(self, singleShot=True, interval=180)
        self.timer.timeout.connect(self.filter)
        self.preview.pageChanged.connect(self.update_approval)
        self.preview.pageChanged.connect(self.update_chapter)
        if self.viewer:
            self.viewer.changed = lambda path, page: self.update_approval()
        self.results.currentIndexChanged.connect(self.select)
        self.book.currentIndexChanged.connect(self.load_book)
        self.contents.selected.connect(self.read_section)
        self.show_contents.clicked.connect(self.show_outline)
        self.scope.currentIndexChanged.connect(self.change_scope)
        self.query.installEventFilter(self)
        self.query.setText(str(existing.rule_id) if existing else item.title)
        self.query.textChanged.connect(self.search)
        self.filter()
        self.query.setReadOnly(bool(existing))
        self.query.setClearButtonEnabled(not existing)
        self.query.selectAll()
        self.query.setFocus()

    def toggle_contents(self):
        if self.scope.currentData() != 'contents':
            self.scope.setCurrentIndex(self.scope.findData('contents'))
        elif self.contents.isHidden():
            self.show_outline()
        else:
            self.scope.setCurrentIndex(self.scope.findData(self.last_search[0]))

    def change_scope(self):
        self.timer.stop()
        browsing = self.scope.currentData() == 'contents'
        for widget in (self.query, self.count, self.results):
            widget.setVisible(not browsing)
        self.book.setVisible(browsing)
        if self.remove_button:
            self.remove_button.setEnabled(not browsing)
        if browsing:
            self.rule = None
            self.update_approval()
            self.status.setText(ui('Sommaire · Lecture seule'))
            target = self.preview.target
            if target and target.code in self.outlines:
                self.book.blockSignals(True)
                self.book.setCurrentIndex(self.book.findData(target.code))
                self.book.blockSignals(False)
            self.load_book()
        else:
            self.contents.hide()
            self.chapter.hide()
            self.preview.show()
            if self.last_search == (self.scope.currentData(), self.query.text()):
                self.select(self.results.currentIndex())
            else:
                self.filter()
            self.query.setFocus()

    def load_book(self):
        code = self.book.currentData()
        target = self.preview.target
        current = target.topic_id if target and target.code == code else None
        self.show_outline()
        self.contents.load(self.outlines[code], current)

    def show_outline(self):
        self.preview.hide()
        self.chapter.hide()
        self.contents.show()
        self.contents.tree.setFocus()

    def read_section(self, target):
        self.contents.hide()
        self.section_title.setText(target.topic)
        self.chapter.show()
        self.preview.show()
        self.preview.open(target, contents=target == self.contents.printed_page)
        self.preview.scroll.setFocus()

    def update_chapter(self):
        if not self.chapter.isHidden() and self.preview.target:
            title = self.preview.target.topic
            self.section_title.setText(title if self.preview.at_target() else ui('Départ · {}').format(title))

    def eventFilter(self, watched, event):
        if watched is self.query and event.type() == QEvent.KeyPress:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.filter()
                return True
            if event.key() in (Qt.Key_Up, Qt.Key_Down):
                if self.timer.isActive():
                    self.filter()
                delta = 1 if event.key() == Qt.Key_Down else -1
                index = self.results.currentIndex() + delta
                if 0 <= index < self.results.count():
                    self.results.setCurrentIndex(index)
                return True
        return super().eventFilter(watched, event)

    def search(self, text):
        if self.scope.currentData() == 'passages':
            self.timer.start()
        else:
            self.filter()

    def filter(self):
        self.timer.stop()
        self.last_search = self.scope.currentData(), self.query.text()
        term = key(self.query.text())
        if self.scope.currentData() == 'passages':
            self.query.setPlaceholderText(ui('Chercher dans tous les ouvrages…'))
            self.hits = [(None, loc) for loc in self.links.search_passages(term)]
            matched, total = len(self.hits), self.total_passages
        else:
            self.query.setPlaceholderText(ui('Numéro de règle ou texte…'))
            if term.isdecimal():
                rules = [r for r, _ in self.rules if str(r.id) == term]
            else:
                # Favor mentions near the start of a rule over incidental examples.
                matches = [(text.find(term), r) for r, text in self.rules if term in text]
                rules = [r for _, r in sorted(matches, key=lambda pair: pair[0])]
            matched, total = len(rules), len(self.rules)
            self.hits = [(r, loc) for r in rules for loc in self.locations.get(r.id, [None])]
        self.count.setText(f'{matched} / {total}')
        self.count.setToolTip(ui('Résultats  {} / {}').format(matched, total))
        self.results.blockSignals(True)
        self.model.setStringList([self.label(rule, loc) for rule, loc in self.hits])
        self.results.setEnabled(bool(self.hits))
        self.results.setCurrentIndex(0 if self.hits else -1)
        self.results.blockSignals(False)
        self.select(self.results.currentIndex())

    @staticmethod
    def label(rule, loc):
        if not loc:
            return f'{rule.id} · {rule.statement}'
        page = f'p. {loc.printed}' if loc.printed else f'PDF {loc.page}'
        prefix = f'{rule.id}  ·  ' if rule else ''
        return f'{prefix}{loc.book}  ·  {page}  ·  {loc.topic}'

    def select(self, index):
        self.rule, loc = self.hits[index] if index >= 0 else (None, None)
        self.results.setToolTip(self.results.currentText())
        self.confirm.setChecked(False)
        if self.rule:
            rule = self.rule
            status = {'draft': 'Brouillon', 'reviewed': 'Vérifiée', 'rejected': 'Rejetée'}
            norms = {'disputed': 'Usage contesté', 'tolerated': 'Usage toléré',
                     'nonstandard': 'Usage non standard', 'archaic': 'Archaïque'}
            self.status.setText('   ·   '.join(filter(None, (
                str(rule.id), ui(status.get(rule.status, rule.status)), ui(norms.get(rule.norm, ''))))))
        else:
            self.status.setText(ui('Passage · Lecture seule') if loc else '')
        if loc:
            self.preview.open(loc)
        elif self.rule:
            self.preview.clear(ui('Aucune page associée à cette règle.') if self.links.has_pages
                               else self.rule.explanation or self.rule.statement)
        else:
            hint = ui('Aucun résultat pour ces critères.')
            if self.total_passages and self.scope.currentData() == 'rules':
                hint = ui('Aucune règle. Choisissez Passages pour chercher dans tous les livres.')
            self.preview.clear(hint)
        self.update_approval()

    def update_approval(self):
        allowed = self.editable and self.rule is not None and self.rule.status != 'rejected'
        if self.links.has_pages:
            allowed = allowed and self.preview.at_target()
        if self.viewer:
            allowed = allowed and self.viewer.number.value() == self.passage.item.page
        if not allowed:
            self.confirm.setChecked(False)
        self.confirm.setEnabled(allowed)
        self.approve.setEnabled(allowed and self.confirm.isChecked())

    def save(self):
        if not self.approve.isEnabled():
            return
        try:
            self.links.approve_rule(self.passage, self.rule, self.directory)
        except (ReviewRequired, sqlite3.Error) as error:
            warn(self, error)
            return
        self.accept()

    def remove(self):
        try:
            self.links.unlink_rule(self.existing)
        except sqlite3.Error as error:
            warn(self, error)
            return
        self.accept()
