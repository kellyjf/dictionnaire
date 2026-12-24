"""Offline, context-sensitive help. PDFs open in the desktop's own reader."""
from html import escape
from pathlib import Path
import re
import sys

from PyQt5.QtCore import Qt, QUrl, QProcess
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                             QMessageBox, QPushButton, QShortcut, QTextBrowser, QVBoxLayout)

from .manual import PAGE, TOPICS
from .version import version_label

MANUALS = {
    'voyelles_user_manual.pdf': 'User manual',
    'voyelles_installation.pdf': 'Installation guide',
    'voyelles_reference.pdf': 'Practice reference',
}


def manual_path(filename, package=Path(__file__).resolve().parent):
    # The distribution keeps docs beside voyelles. Builds in the checkout go to exports.
    folder = package.parent
    roots = [folder / 'docs']
    if folder.name == 'src':
        roots.append(folder.parent / 'exports')
    return next((root / filename for root in roots if (root / filename).is_file()), None)


def rich(text):
    return re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', escape(text))


class HelpWindow(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('Voyelles Help')
        self.resize(800, 602)
        self.setObjectName('help')
        self.setStyleSheet("""
            QDialog#help { background: #f2f6f8; }
            QLineEdit, QListWidget, QTextBrowser {
                background: white; color: #20374b; border: 1px solid #d2dfe5;
                border-radius: 9px; padding: 7px; font-size: 14px;
            }
            QListWidget::item { padding: 6px 3px; }
            QListWidget::item:selected { background: #d9f1ec; color: #00665e; border-radius: 5px; }
            QPushButton#manual { color: #00665e; font-weight: bold; }
            QLabel#small { color: #476779; font-size: 12px; }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 15, 16, 12)
        layout.setSpacing(12)
        files = QHBoxLayout()
        files.addWidget(QLabel('<b>PDF guides</b>'))
        self.files = {}
        for name, label in MANUALS.items():
            button = QPushButton(label)
            button.setObjectName('manual')
            button.setToolTip('Open ' + label.lower() + ' in your PDF reader')
            button.setAutoDefault(False)
            button.clicked.connect(lambda _, f=name: self.open_manual(f))
            self.files[name] = button
            files.addWidget(button)
        layout.addLayout(files)
        body = QHBoxLayout()
        body.setSpacing(12)
        layout.addLayout(body, 1)
        sidebar = QVBoxLayout()
        body.addLayout(sidebar)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Search help')
        self.search.setAccessibleName('Search help')
        self.search.setClearButtonEnabled(True)
        sidebar.addWidget(self.search)
        self.topics = QListWidget()
        self.topics.setAccessibleName('Help topics')
        self.topics.setMinimumWidth(225)
        sidebar.addWidget(self.topics)
        self.count = QLabel()
        self.count.setObjectName('small')
        sidebar.addWidget(self.count)
        self.article = QTextBrowser()
        self.article.setOpenLinks(False)
        self.article.anchorClicked.connect(lambda link: self.go(link.toString()))
        self.article.document().setDocumentMargin(12)
        self.article.document().setDefaultStyleSheet("""
            body { font-size: 15px; color: #20374b; }
            h1 { font-size: 24px; margin-bottom: 6px; }
            h3 { color: #00665e; font-size: 16px; margin-top: 16px; margin-bottom: 4px; }
            p { margin-top: 4px; margin-bottom: 8px; line-height: 128%; }
            a { color: #00665e; }
        """)
        body.addWidget(self.article, 1)
        bottom = QHBoxLayout()
        layout.addLayout(bottom)
        owner = parent.parentWidget() if isinstance(parent, QDialog) else parent
        self.revision = QLabel(getattr(owner, 'revision', None) or version_label())
        self.revision.setTextFormat(Qt.PlainText)
        self.revision.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.revision.setObjectName('small')
        bottom.addWidget(self.revision, 1)
        close = QPushButton('Close')
        close.setAutoDefault(False)
        close.clicked.connect(self.close)
        bottom.addWidget(close)
        for key in PAGE:
            self.topics.addItem(TOPICS[key].title)
        self.topics.currentRowChanged.connect(self.show_topic)
        self.search.textChanged.connect(self.filter_topics)
        QShortcut('Ctrl+F', self, activated=self.search.setFocus)
        self.filter_topics('')

    def open_manual(self, name, build=True):
        path = manual_path(name)
        src = Path(__file__).resolve().parent.parent
        script = src / 'build_voyelles_guide.py'
        if not path and src.name == 'src' and script.is_file() and build:
            # Generated PDFs are ignored by Git. A new checkout can make them without the pack.
            self.builder = QProcess(self)
            self.builder.setWorkingDirectory(str(src.parent))
            self.builder.finished.connect(lambda *_: self.build_finished(name))
            self.builder.errorOccurred.connect(
                lambda error: self.build_finished(name) if error == QProcess.FailedToStart else None)
            for button in self.files.values():
                button.setEnabled(False)
            self.files[name].setText('Preparing PDF…')
            self.builder.start(sys.executable, ['-B', str(script), '--manuals-only'])
        elif not path:
            if not build:
                QMessageBox.warning(self, 'PDF unavailable', 'The PDF could not be prepared. Check the '
                                    'project dependencies and write access to exports. Help is still available here.')
                return
            QMessageBox.information(self, 'PDF not found', f'{name} is missing. Keep the docs folder '
                                    'beside voyelles when extracting the full ZIP. You can still read Help here.')
        elif not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            QMessageBox.warning(self, 'PDF reader unavailable', f'Open this file in a PDF reader.\n\n{path}')

    def build_finished(self, name):
        for button in self.files.values():
            button.setEnabled(True)
        self.files[name].setText(MANUALS[name])
        if self.isVisible():
            self.open_manual(name, build=False)

    def go(self, key):
        self.search.clear()
        self.topics.setCurrentRow(list(PAGE).index(key))
        self.article.verticalScrollBar().setValue(0)

    def filter_topics(self, query):
        matches = []
        words = query.casefold().split()
        for i, key in enumerate(PAGE):
            t = TOPICS[key]
            text = ' '.join([t.title, t.route, t.intro, t.tip] +
                            [s for section in t.sections for s in section]).casefold()
            match = all(word in text for word in words)
            self.topics.item(i).setHidden(not match)
            if match:
                matches.append(i)
        self.count.setText(f'{len(matches)} of {len(PAGE)} topics')
        if self.topics.currentRow() not in matches:
            self.topics.setCurrentRow(matches[0] if matches else -1)

    def show_topic(self, row):
        if row < 0:
            self.article.setPlainText('No topics found. Try a shorter search or clear the search box.')
            return
        key = list(PAGE)[row]
        topic = TOPICS[key]
        blocks = ''.join(f'<h3>{escape(title)}</h3><p>{rich(text)}</p>' for title, text in topic.sections)
        if key == 'keys':
            blocks = ''.join(f'<p><b>{title}</b> &nbsp; {rich(text)}</p>' for title, text in topic.sections)
        links = ' &nbsp; · &nbsp; '.join(f'<a href="{k}">{escape(TOPICS[k].title)}</a>' for k in topic.related)
        self.article.setHtml(f'<body><p style="color:#486677">{escape(topic.route)}</p>'
                             f'<h1>{escape(topic.title)}</h1><p>{rich(topic.intro)}</p>{blocks}'
                             f'<p style="color:#265c66"><b>Tip</b> &nbsp;{rich(topic.tip)}</p>'
                             f'<h3>Related topics</h3><p>{links}</p></body>')


def show_help(window, key):
    reader = window.findChild(HelpWindow, 'help', Qt.FindDirectChildrenOnly)
    if reader is None:
        reader = HelpWindow(window)
        if isinstance(window, QDialog):
            window.finished.connect(reader.close)
    reader.go(key)
    reader.show()
    reader.raise_()
    reader.activateWindow()


def bind_help(window, topic):
    """Resolve the topic at keypress time when the practice mode can change."""
    shortcut = QShortcut('F1', window)
    shortcut.activated.connect(lambda: show_help(window, topic() if callable(topic) else topic))
    return shortcut
