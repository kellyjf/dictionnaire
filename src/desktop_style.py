"""Shared controls for the dictionary, reference readers and study pages."""
from functools import lru_cache
from pathlib import Path

from PyQt5.QtCore import QSize, Qt
from PyQt5.QtGui import QColor, QFontMetrics, QIcon, QKeySequence, QPixmap
from PyQt5.QtWidgets import (QLabel, QPushButton, QStyle,
                             QStyledItemDelegate, QStyleOptionViewItem)


# Keep the palette local to each workspace so independent readers retain their own styles.
THEME = """
QWidget {background:#f4f6f7; color:#213649}
QTabWidget::pane {border:0; border-top:1px solid #d5dfe3}
QTabWidget::tab-bar {alignment:left}
QTabBar::tab {background:#f4f6f7; padding:9px 8px; color:#496075;
              border-bottom:3px solid transparent; font-size:14px}
QTabBar::tab:hover:enabled {background:#e5efef}
QTabBar::tab:selected {background:#f4f6f7; color:#075e59; border-bottom:3px solid #11796f}
QTabBar#sections::tab {font-size:13px; padding:7px 9px}
QLineEdit, QListWidget, QTableWidget, QTextBrowser, QPlainTextEdit, QSpinBox, QComboBox, QTreeWidget {
    background:white; border:1px solid #ced9de; border-radius:7px;
    selection-background-color:#d5edeb; selection-color:#143a40; alternate-background-color:#f6f9fa}
QLineEdit, QSpinBox, QComboBox {padding:6px 8px; min-height:19px}
QSpinBox QLineEdit {padding:0; border:none}
QSpinBox {padding-right:22px}
QSpinBox::up-button, QSpinBox::down-button {width:21px; border:0; subcontrol-origin:border}
QSpinBox::up-button {subcontrol-position:top right}
QSpinBox::down-button {subcontrol-position:bottom right}
QSpinBox::up-arrow, QSpinBox::down-arrow {width:10px; height:6px}
QSpinBox::up-arrow {image:url("@icons/up.svg")}
QSpinBox::down-arrow {image:url("@icons/down.svg")}
QComboBox::drop-down {border:0; width:20px}
QComboBox::down-arrow {image:url("@icons/down.svg"); width:10px; height:6px}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {border:1px solid #138279}
QListWidget::item {padding:8px 10px; border-bottom:1px solid #eef2f3}
QListWidget::item:hover:!selected {background:#f0f7f7}
QListWidget::item:selected {background:#d5edeb; color:#143a40}
QPushButton {background:white; color:#205660; border:1px solid #c6d6d9;
             border-radius:6px; min-height:19px; padding:6px 11px}
QPushButton[compact="true"] {padding:6px; min-width:19px}
QPushButton[compact="true"]::menu-indicator {width:0px}
QPushButton:hover:enabled {background:#e2f2ef; border-color:#69a79f}
QPushButton:pressed:enabled {background:#cbe8e4}
QPushButton[primary="true"] {color:white; background:#116d65; border-color:#116d65; font-weight:bold}
QPushButton[primary="true"]:hover:enabled {background:#0a544f}
QPushButton:focus {border-color:#2488b6}
QPushButton:disabled, QPushButton[primary="true"]:disabled {color:#778690; background:#edf1f2; border-color:#dbe3e5}
QHeaderView::section {background:#e8eff2; color:#40596b; font-size:13px; border:0;
                     padding:7px 6px; font-weight:bold}
QHeaderView::section:checked {color:#14675f}
QSplitter::handle {background:#f4f6f7}
QSplitter::handle:hover {background:#b4d5d1}
QScrollArea {border:0}
QScrollBar:vertical {background:#f4f6f7; width:12px; margin:0}
QScrollBar:horizontal {background:#f4f6f7; height:12px; margin:0}
QScrollBar::handle {background:#b5c5ce; border-radius:4px; margin:2px; min-height:24px; min-width:24px}
QScrollBar::handle:hover {background:#77939f}
QScrollBar::add-line, QScrollBar::sub-line {height:0; width:0; border:0}
QScrollBar::add-page, QScrollBar::sub-page {background:transparent}
QLabel[caption="true"] {color:#51697a; font-size:13px}
QMenu {background:white; color:#20334a}
QMenu::item:selected {background:#d5edeb}
""".replace('@icons', Path(__file__).with_name('icons').as_posix())

TOOLBAR = """
QToolBar {background:white; border:0; border-bottom:1px solid #d5dfe3; padding:5px 9px; spacing:2px}
QToolBar::separator {background:#dde6e8; width:1px; margin:6px 5px}
QToolButton {border:0; background:white; color:#2a485c; padding:6px 5px; border-radius:5px; font-size:13px}
QToolButton:hover, QToolButton:checked {background:#e4f2f0}
QToolButton:pressed {background:#cbe8e4}
"""

# Small monochrome outlines in a 24-unit view box. Render at 2x for Retina displays.
_PATHS = {
    'book': 'M12 6Q7 3 2 5V19Q7 17 12 20Q17 17 22 19V5Q17 3 12 6V20',
    'grammar': 'M19 21H6a2 2 0 0 1 0-4h13V3H6a2 2 0 0 0-2 2v14M17 17v4M8 7h7M8 11h4',
    'diagram': 'M9 3h6v5H9zM12 8v4M5 16v-4h14v4M2 16h6v5H2zM16 16h6v5h-6z',
    'usage': 'M12 2a10 10 0 1 1-.01 0ZM9 9a3 3 0 1 1 5 2l-2 2v1M12 17v.4',
    'pairs': 'M9 15l6-6M8 11l-3 3a4 4 0 0 0 6 6l3-3M10 7l3-3a4 4 0 0 1 6 6l-3 3',
    'image': 'M3 4h18v16H3zM3 17l5-5 3 3 5-6 5 6M8 8a1 1 0 1 0 .01 0Z',
    'nuances': 'M8 5a7 7 0 1 1-.01 0ZM16 5a7 7 0 1 1-.01 0Z',
    'chat': 'M6 4h12a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H9l-5 3v-4q-1 0-1-2V7a3 3 0 0 1 3-3zM8 9h8M8 13h5',
    'quotes': 'M4 6h6v7l-4 5H4l3-6H4zM14 6h6v7l-4 5h-2l3-6h-3z',
    'backup': 'M3 8h18V3H3zM5 8v13h14V8M10 12h4',
    'history': 'M3 10a9 9 0 1 1 1 7M3 5v5h5M12 7v5l3 2',
    'refresh': 'M3 10a9 9 0 0 1 17-2M20 3v5h-5M21 14a9 9 0 0 1-17 2M4 21v-5h5',
    'back': 'M10 5l-7 7 7 7M3 12h18',
    'next': 'M14 5l7 7-7 7M21 12H3',
    'sound': 'M3 9h4l5-5v16l-5-5H3zM16 8q4 4 0 8M19 5q6 7 0 14',
    'stop': 'M6 6h12v12H6z',
    'plus': 'M5 12h14M12 5v14',
    'minus': 'M5 12h14',
    'cross': 'M5 5l14 14M19 5L5 19',
    'check': 'M4 12l5 5L20 6',
    'microphone': 'M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0zM5 10v1a7 7 0 0 0 14 0v-1M12 18v4M8 22h8',
    'cards': 'M3 8h15v12H3zM7 4h14v12M7 12h7M7 16h4',
    'learn': 'M2 9l10-5 10 5-10 5zM6 11v6q6 5 12 0v-6M22 9v7',
    'stats': 'M4 20h17M6 16V9M12 16V4M18 16v-5',
    'settings': 'M3 7h10m4 0h4M3 17h4m4 0h10M15 5a2 2 0 1 1-.01 0ZM9 15a2 2 0 1 1-.01 0Z',
    'edit': 'M4 16L16 4q4-3 5 2L8 20l-5 1zM14 6l4 4',
    'fit': 'M8 4H3v16h5M16 4h5v16h-5M6 12h12M9 9l-3 3 3 3M15 9l3 3-3 3',
    'external': 'M14 3h7v7M21 3L11 13M10 5H4v15h15v-6',
    'search': 'M10 3a7 7 0 1 1-.01 0ZM15 15l6 6',
}


@lru_cache(None)
def icon(name, color='#156d68'):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24">'
           f'<path d="{_PATHS[name]}" stroke="{color}" fill="none" stroke-width="1.8" '
           'stroke-linejoin="round" stroke-linecap="round"/></svg>')
    pixmap = QPixmap()
    pixmap.loadFromData(svg.encode(), 'SVG')
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


def decorate(button, name, *, primary=False, compact=False, shortcut=None):
    label = button.text()
    button.setAccessibleName(label)
    if shortcut:
        label += '  ·  ' + QKeySequence(shortcut).toString(QKeySequence.NativeText)
    button.setToolTip(label)
    button.setStatusTip(label)
    button.setProperty('primary', primary)
    button.setProperty('compact', compact)
    if compact:
        button.setText('')
    if name:
        button.setIcon(icon(name, '#ffffff' if primary else '#156d68'))
        button.setIconSize(QSize(18, 18))
    return button


def tool(name, label, shortcut=None):
    return decorate(QPushButton(label), name, compact=True, shortcut=shortcut)


def caption(text=''):
    label = QLabel(text)
    label.setProperty('caption', True)
    return label


class WordDelegate(QStyledItemDelegate):
    """Keep the word readable while scanning the source or part of speech."""

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        word, _, note = opt.text.partition('  ·  ')
        opt.text = ''
        opt.widget.style().drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        painter.save()
        # macOS can draw the scroll thumb over the last part of the row.
        area = opt.rect.adjusted(11, 0, -21, 0)
        small = painter.font()
        small.setPixelSize(12)
        metrics = QFontMetrics(small)
        space = min(metrics.horizontalAdvance(note) + 10, area.width() // 2)
        painter.setPen(QColor('#19394a'))
        painter.drawText(area, Qt.AlignLeft | Qt.AlignVCenter,
                         opt.fontMetrics.elidedText(word, Qt.ElideRight, area.width() - space))
        painter.setPen(QColor('#4b6b78'))
        painter.setFont(small)
        painter.drawText(area, Qt.AlignRight | Qt.AlignVCenter, metrics.elidedText(note, Qt.ElideRight, space))
        painter.restore()


# Keep portable, pre-suite distributions working with their bundled theme.
try:
    from suite_ui.style import THEME, TOOLBAR, caption, decorate, icon, tool
except ModuleNotFoundError as error:
    if error.name != 'suite_ui':
        raise
