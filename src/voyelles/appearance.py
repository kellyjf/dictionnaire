"""Presentation components shared by the practice and calibration screens."""
from PyQt5.QtCore import QEvent, Qt, QPointF, QRectF
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPainterPath
from PyQt5.QtWidgets import (QComboBox, QFrame, QGridLayout, QLabel, QScrollArea,
                             QSizePolicy, QVBoxLayout, QWidget)

STYLE = """
QWidget#lab, QStackedWidget#pages { background: #f2f6f8; }
QLabel { color: #20374b; }
QPushButton, QComboBox, QSpinBox {
    padding: 7px 10px; color: #21394c; background: white;
    border: 1px solid #d0dce3; border-radius: 8px;
}
QComboBox#picker { padding: 7px 6px 7px 10px; font-size: 14px; }
QComboBox#picker::drop-down { border: none; width: 24px; }
QComboBox#picker::down-arrow { image: none; }
QPushButton:hover, QComboBox:hover { background: #eef7f7; border-color: #8abbbc; }
QPushButton:disabled, QComboBox:disabled { color: #819197; background: #f1f4f6; }
QPushButton#primary:enabled, QPushButton:checked {
    background: #006d68; color: white; border-color: #006d68; font-weight: bold;
}
QPushButton#primary:hover { background: #005854; }
QTabBar::tab { padding: 8px 13px; min-width: 100px; color: #51677b; border-radius: 8px; }
QTabBar::tab:selected { color: #00635e; font-weight: bold; background: #dff2ee; }
QTabBar::tab:hover:!selected { background: #f0f5f7; }
QLabel#feedback { background: #e5f2ee; border-radius: 8px; padding: 8px 12px; }
QFrame#mast { background: #fff; border: none; border-bottom: 1px solid #dce5eb; }
QLabel#brand { font-size: 21px; font-weight: bold; color: #112f43; }
QPushButton#utility { border-color: transparent; color: #355265; padding: 6px; }
QPushButton#utility:hover { background: #edf5f5; }
QScrollArea#rail { border: none; border-right: 1px solid #dce5eb; background: white; }
QWidget#railContent { background: white; }
QLabel#eyebrow { color: #526d80; font-size: 11px; font-weight: bold; letter-spacing: 1px; }
QLabel#caption { color: #4a6478; font-size: 13px; font-weight: bold; }
QLabel#aside { color: #4e677a; font-size: 13px; }
QFrame#rule { background: #e2eaee; border: none; }
QPushButton#tool, QPushButton#start {
    border: 1px solid transparent; padding: 8px 9px; text-align: left;
    font-size: 14px; color: #244358; background: transparent;
}
QPushButton#start { background: #e1f4ef; color: #00655e; font-weight: bold; }
QPushButton#tool:hover, QPushButton#start:hover { background: #e9f1f5; }
QPushButton#tool:disabled, QPushButton#start:disabled { color: #869ba8; background: transparent; }
QLabel#sound { font-size: 31px; font-weight: bold; border-radius: 16px; background: #d7f1eb; color: #00665e; }
QLabel#promptTitle { font-size: 26px; font-weight: bold; color: #122e42; }
QLabel#cue { color: #456075; font-size: 15px; }
QFrame#map { background: #fff; border-radius: 16px; border: 1px solid #dce5ea; }
QLabel#mapTitle { font-size: 16px; font-weight: bold; color: #19384d; }
QLabel#legend { font-size: 13px; color: #496174; }
QLabel#coach { background: #e3f1f3; border-radius: 10px; color: #164658; padding: 9px 13px; font-size: 14px; }
QWidget#dock QPushButton { font-size: 14px; padding: 10px 8px; border-radius: 10px; }
QPushButton#tool:focus, QPushButton#start:focus, QPushButton#utility:focus,
QPushButton:focus, QComboBox:focus, QSpinBox:focus, QWidget#dock QPushButton:focus {
    border: 2px solid #3784bd;
}
QWidget#dock QPushButton#primary:enabled { background: #006d68; color: white; font-weight: bold; border-color: #006d68; }
QWidget#dock QPushButton#primary:hover { background: #005854; }
QWidget#dock QPushButton#primary:focus { border: 2px solid #154e65; }
QFrame#metric { background: #f0f6f8; border-radius: 12px; }
QTabWidget::pane { background: white; border: 1px solid #dce5eb; border-radius: 12px; }
QHeaderView::section { background: #eaf2f5; color: #335065; border: none; padding: 5px; }
QTableWidget { background: white; alternate-background-color: #f6f9fb; gridline-color: #e2eaee; border: none; }
"""


def icon(name, color='#316073'):
    """Draw at double resolution so small icons also work in a portable ZIP."""
    image = QPixmap(48, 48)
    image.fill(Qt.transparent)
    image.setDevicePixelRatio(2)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(color), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))

    def line(*points):
        for a, b in zip(points, points[1:]):
            p.drawLine(QPointF(*a), QPointF(*b))

    def circle(x, y, r):
        p.drawEllipse(QPointF(x, y), r, r)

    if name == 'wave':
        for x, h in enumerate((3, 6, 10, 5, 8, 3)):
            p.setPen(QPen(QColor('#008577' if x < 4 else '#ef874e'), 2.7, cap=Qt.RoundCap))
            line((2+x*4, 12-h), (2+x*4, 12+h))
    elif name == 'audio':
        p.drawArc(QRectF(3, 3, 18, 18), 0, 180*16)
        for x in (3, 16):
            p.drawRoundedRect(QRectF(x, 11, 5, 9), 2, 2)
    elif name == 'help':
        circle(12, 12, 9.5)
        shape = QPainterPath(QPointF(9, 9))
        shape.cubicTo(9, 5, 16, 5, 15, 10)
        shape.cubicTo(15, 12, 12, 12, 12, 14)
        p.drawPath(shape)
        line((12, 17), (12, 17.2))
    elif name == 'settings':
        for x, y in ((8, 6), (16, 12), (10, 18)):
            line((3, y), (x-2, y))
            circle(x, y, 2)
            line((x+2, y), (21, y))
    elif name == 'record':
        p.drawRoundedRect(QRectF(9, 2, 6, 13), 3, 3)
        p.drawArc(QRectF(5, 4, 14, 14), 180*16, 180*16)
        line((12, 18), (12, 22))
    elif name == 'play':
        p.setBrush(QColor(color))
        shape = QPainterPath(QPointF(7, 5))
        shape.lineTo(18, 12)
        shape.lineTo(7, 19)
        shape.closeSubpath()
        p.drawPath(shape)
    elif name == 'replay':
        p.drawArc(QRectF(4, 4, 16, 16), 180*16, 302*16)
        line((4, 4), (4, 11), (11, 11))
    elif name == 'pairs':
        for x, y in ((3, 10), (7, 6), (11, 9), (16, 4), (20, 8)):
            line((x, y), (x, 24-y))
    elif name == 'routine':
        p.drawRoundedRect(QRectF(3, 5, 18, 16), 3, 3)
        line((3, 10), (21, 10))
        for x in (8, 16):
            line((x, 3), (x, 7))
        line((9, 15), (11, 17), (15, 13))
    elif name == 'clock':
        circle(12, 12, 9)
        line((12, 7), (12, 12), (16, 14))
    elif name == 'focus':
        for r in (9, 5, 1):
            circle(12, 12, r)
    elif name == 'grid':
        for x in (3, 14):
            for y in (3, 14):
                p.drawRoundedRect(QRectF(x, y, 7, 7), 1.5, 1.5)
    elif name == 'next':
        line((4, 12), (20, 12))
        line((14, 6), (20, 12), (14, 18))
    p.end()
    return QIcon(image)


def styled_label(text, style):
    item = QLabel(text)
    item.setObjectName(style)
    item.setWordWrap(True)
    return item


def divider():
    line = QFrame()
    line.setObjectName('rule')
    line.setFixedHeight(1)
    return line


class Picker(QComboBox):
    def __init__(self):
        super().__init__()
        self.setObjectName('picker')

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor('#547082'), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y = self.width()-16, self.height()/2
        p.drawLine(QPointF(x-4, y-2), QPointF(x, y+2))
        p.drawLine(QPointF(x, y+2), QPointF(x+4, y-2))


class Rail(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setObjectName('rail')
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFixedWidth(234)
        content = QWidget()
        content.setObjectName('railContent')
        self.setWidget(content)
        self.column = QVBoxLayout(content)
        self.column.setContentsMargins(16, 20, 16, 16)
        self.column.setSpacing(7)


class Dock(QWidget):
    """Keep the listening sequence together and wrap navigation on smaller screens."""
    def __init__(self, first, last):
        super().__init__()
        self.setObjectName('dock')
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(8)
        self.first, self.last = first, last
        self.arrangement = None
        for button in first + last:
            button.setParent(self)
            button.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            button.installEventFilter(self)
        self.arrange()

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.ShowToParent, QEvent.HideToParent):
            self.arrange()
        return False

    def arrange(self):
        first = [b for b in self.first if not b.isHidden()]
        last = [b for b in self.last if not b.isHidden()]
        buttons = first + last
        wrap = bool(last and first and max(b.sizeHint().width()+8 for b in buttons)*len(buttons) > self.width())
        state = (buttons, wrap)
        if state == self.arrangement:
            return
        self.arrangement = state
        while self.grid.count():
            self.grid.takeAt(0)
        for row, group in enumerate((first, last) if wrap else (buttons,)):
            for i, button in enumerate(group):
                # Two or three equal cells per row, or a single row of up to five.
                span = 60 // len(group)
                self.grid.addWidget(button, row, i*span, 1, span)

    def resizeEvent(self, event):
        self.arrange()
        super().resizeEvent(event)
