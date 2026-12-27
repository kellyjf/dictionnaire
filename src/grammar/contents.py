"""The current grammar book's outline, shown in the space used by its page."""
from PyQt5.QtCore import QEvent, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QFontMetrics
from PyQt5.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLineEdit,
                             QPushButton, QStyledItemDelegate, QTreeWidget, QTreeWidgetItem,
                             QVBoxLayout, QWidget)

from desktop_style import caption, decorate
from interface_language import ui
from .common import fold


class HeadingDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        # Tree indentation takes a different amount of space at every level.
        tree = self.parent()
        width = tree.columnWidth(0) - tree.indentation() - 14
        parent = index.parent()
        while parent.isValid():
            width -= tree.indentation()
            parent = parent.parent()
        metrics = QFontMetrics(index.data(Qt.FontRole) or option.font)
        rect = metrics.boundingRect(0, 0, max(1, width), 10000, Qt.TextWordWrap, index.data())
        return QSize(width, rect.height() + 14)


class BookContents(QWidget):
    selected = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.search = QLineEdit(placeholderText=ui('Filtrer les titres…'))
        self.search.setClearButtonEnabled(True)
        self.count = caption()
        self.printed = decorate(QPushButton(ui('Sommaire imprimé')), 'book')
        self.printed.setAutoDefault(False)
        self.printed.clicked.connect(lambda: self.selected.emit(self.printed_page))
        bar.addWidget(self.search, 1)
        bar.addWidget(self.count)
        bar.addWidget(self.printed)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderHidden(True)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree.setIndentation(17)
        self.tree.setWordWrap(True)
        self.tree.setTextElideMode(Qt.ElideNone)
        self.tree.setItemDelegateForColumn(0, HeadingDelegate(self.tree))
        self.tree.header().sectionResized.connect(self.tree.scheduleDelayedItemsLayout)
        self.tree.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tree.setStyleSheet("""
            QTreeWidget::item {padding:6px 4px; border-bottom:1px solid #edf2f3}
            QTreeWidget::item:hover {background:#f0f7f7}
            QTreeWidget::item:selected {background:#d5edeb; color:#143a40}
        """)
        self.tree.setAccessibleName(ui('Sommaire'))
        self.tree.itemClicked.connect(self.open_item)
        self.tree.installEventFilter(self)
        self.search.installEventFilter(self)
        self.search.textChanged.connect(self.filter)
        layout.addWidget(self.tree, 1)

    def load(self, rows, current=None):
        self.search.clear()
        self.tree.clear()
        self.items = {}
        self.printed_page = None
        for parent, number, target in rows:
            label = f'{number}  {target.topic}' if number and number != target.topic else target.topic
            page = f'p. {target.printed}' if target.printed else f'PDF {target.page}'
            node = QTreeWidgetItem(self.items.get(parent, self.tree), [label, page])
            node.setData(0, Qt.UserRole, target)
            node.setData(0, Qt.UserRole + 1, fold(label))
            node.setToolTip(0, label)
            node.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            if parent is None:
                font = node.font(0)
                font.setBold(True)
                node.setFont(0, font)
            self.items[target.topic_id] = node
            if fold(target.topic) in ('sommaire', 'table des matieres'):
                self.printed_page = target
        self.printed.setVisible(self.printed_page is not None)
        self.filter()
        if current in self.items:
            node = self.items[current]
            self.tree.setCurrentItem(node)
            self.tree.scrollToItem(node, QAbstractItemView.PositionAtCenter)
        else:
            self.tree.setCurrentItem(self.tree.topLevelItem(0))
            self.tree.scrollToTop()

    def filter(self):
        term = fold(self.search.text())
        matches = 0
        self.tree.setUpdatesEnabled(False)
        # Descendants are visited first so a match always keeps its ancestors visible.
        for node in reversed(self.items.values()):
            match = term in node.data(0, Qt.UserRole + 1)
            matches += match
            children = any(not node.child(i).isHidden() for i in range(node.childCount()))
            node.setHidden(not match and not children)
            node.setExpanded(bool(term and children))
        self.tree.setUpdatesEnabled(True)
        self.count.setText(f'{matches} / {len(self.items)}')
        self.count.setToolTip(ui('Sections  {} / {}').format(matches, len(self.items)))

    def open_item(self, node):
        if node and not node.isHidden():
            self.selected.emit(node.data(0, Qt.UserRole))

    def eventFilter(self, watched, event):
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Enter, Qt.Key_Return):
            if watched is self.search:
                term = fold(self.search.text())
                node = next((n for n in self.items.values() if term in n.data(0, Qt.UserRole + 1)), None)
                self.tree.setCurrentItem(node)
            self.open_item(self.tree.currentItem())
            return True
        return super().eventFilter(watched, event)
