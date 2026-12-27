"""The visual and pointer paths for the two-clause workshop."""
from PyQt5.QtCore import Qt, QMimeData, QPointF, QRectF, pyqtSignal
from PyQt5.QtGui import QColor, QDrag, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPolygonF
from PyQt5.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLayout, QLineEdit,
                             QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from desktop_style import icon

from mission_views import tr

MIME = 'application/x-dictionnaire-connector'


def form_name(form):
    return {
        'indicative': tr('Indicatif', 'Indicative'),
        'subjunctive': tr('Subjonctif', 'Subjunctive'),
        'infinitive': tr('Infinitif', 'Infinitive'),
        'nominal': tr('Nom', 'Noun'),
        'conditional': tr('Conditionnel', 'Conditional'),
    }.get(form, tr('À vérifier', 'Review'))


class ConnectorButton(QPushButton):
    """A choice stays focusable and draggable even when it cannot be applied."""
    inspect = pyqtSignal(str)

    def __init__(self, key):
        super().__init__()
        self.key = key
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumHeight(46)
        self.setCursor(Qt.PointingHandCursor)
        self.start = None

    def enterEvent(self, event):
        self.inspect.emit(self.key)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.inspect.emit('')
        super().leaveEvent(event)

    def focusInEvent(self, event):
        if event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason):
            self.inspect.emit(self.key)
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.inspect.emit('')
        super().focusOutEvent(event)

    def mousePressEvent(self, event):
        self.start = event.pos() if event.button() == Qt.LeftButton else None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (self.start is not None and event.buttons() & Qt.LeftButton and
                (event.pos()-self.start).manhattanLength() >= QApplication.startDragDistance()):
            self.start = None
            self.setDown(False)
            drag = QDrag(self)
            data = QMimeData()
            data.setData(MIME, self.key.encode())
            drag.setMimeData(data)
            drag.setPixmap(self.grab())
            drag.exec_(Qt.CopyAction)
            self.inspect.emit('')
            return
        super().mouseMoveEvent(event)


class Block(QWidget):
    """Keep the phrase and its real keyboard controls together during a move."""

    def __init__(self, board, color, left=12):
        super().__init__(board)
        self.setStyleSheet('QLabel {background:transparent; color:' + color + '}'
                           'QPushButton {font-size:13px; padding:4px 7px}'
                           'QPushButton::menu-indicator {subcontrol-position:center right; right:4px}'
                           'QLineEdit {font-size:17px; padding:5px 6px; border:1px solid #bf3434}')
        box = QVBoxLayout(self)
        box.setSizeConstraint(QLayout.SetNoConstraint)
        box.setContentsMargins(left, 8, 10, 9)
        box.setSpacing(3)
        self.header = QHBoxLayout()
        box.addLayout(self.header)
        self.title = QLabel()
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.title.setStyleSheet('font-size:12px; font-weight:bold')
        self.title.setFixedHeight(22)
        self.header.addWidget(self.title)
        self.error = QLabel()
        self.error.setFixedSize(22, 22)
        self.error.setPixmap(icon('cross', '#d3202c').pixmap(22, 22))
        self.error.setAccessibleName(tr('À corriger', 'Correction needed'))
        self.header.addWidget(self.error)
        box.addStretch()
        phrase = QHBoxLayout()
        box.addLayout(phrase)
        box.addStretch()
        self.words = QLabel(textFormat=Qt.PlainText)
        self.words.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        if color != '#ffffff':
            self.words.setStyleSheet('color:#192f44')
        phrase.addWidget(self.words)
        self.editor = QLineEdit()
        self.editor.setCursor(Qt.IBeamCursor)
        self.editor.hide()
        phrase.addWidget(self.editor)
        self.bar = QHBoxLayout()
        self.bar.addStrut(29)
        self.bar.setSpacing(5)
        self.bar.setAlignment(Qt.AlignLeft)
        box.addLayout(self.bar)

    def add_controls(self, *widgets):
        for widget in widgets:
            widget.setCursor(Qt.PointingHandCursor)
            self.bar.addWidget(widget)

    def display(self, label, words, slot, editable, surface=''):
        self.title.setText(label.upper())
        self.text = words
        self.fit()
        error = slot.status == 'needs_change'
        self.error.setVisible(error)
        self.setAccessibleName(label + (' · ' + self.error.accessibleName() if error else ''))
        edit = error and editable
        if edit and self.editor.isHidden():
            self.editor.setText(surface)
        self.editor.setAccessibleName(self.accessibleName())
        self.editor.setVisible(edit)
        self.words.setVisible(not edit)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'text'):
            self.fit()

    def fit(self):
        width = self.width() - self.layout().contentsMargins().left() - 10
        font = QFont(self.font())
        for size in range(21, 11, -1):
            font.setPixelSize(size)
            metrics = QFontMetrics(font)
            if metrics.horizontalAdvance(self.text) <= width:
                break
        self.words.setFont(font)
        self.words.setText(metrics.elidedText(self.text, Qt.ElideRight, max(width, 0)))
        self.words.setToolTip(self.text)


class Board(QWidget):
    inspect = pyqtSignal(str)
    choose = pyqtSignal(str)
    swap = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(140)
        self.setMaximumHeight(190)
        self.result = Block(self, '#225785')
        self.marker = Block(self, '#ffffff')
        self.condition = Block(self, '#a04417', 26)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAcceptDrops(True)
        self.setCursor(Qt.OpenHandCursor)
        self.start = self.draft = None
        self.dragging = self.over = False
        self.setToolTip(tr('Glissez la condition de l’autre côté du résultat ou utilisez Inverser.',
                           'Drag the condition across the result or use Swap order.'))

    def display(self, draft, use, check, editable=False):
        self.draft = draft
        parts = list(draft.parts(use))
        parts[0] = parts[0][:1].upper() + parts[0][1:]
        main, connector, condition = (parts[2], *parts[:2]) if draft.first else parts
        self.required = check.slots[use.dependent].required
        self.mismatch = check.status == 'needs_change'
        self.arrange()
        self.result.display(tr('Résultat', 'Result'), main, check.slots['m'], editable, draft.main.surface)
        self.marker.display(form_name(self.required), connector, check.slots['c'], False)
        self.condition.display('Condition · ' + form_name(draft.condition.form), condition,
                               check.slots[use.dependent], editable, draft.condition.surface)
        self.setAccessibleName(tr('Condition vers résultat', 'Condition leads to result') + ' · ' +
                               draft.sentence(use))
        self.setAccessibleDescription(tr('Forme demandée', 'Required form') + ' · ' +
            form_name(self.required) + ' · ' + tr('Forme actuelle', 'Current form') +
            ' · ' + form_name(draft.condition.form))
        self.update()

    def dragEnterEvent(self, event):
        if isinstance(event.source(), ConnectorButton) and event.mimeData().hasFormat(MIME):
            self.over = True
            self.inspect.emit(event.source().key)
            event.acceptProposedAction()
            self.update()

    def dragLeaveEvent(self, event):
        self.over = False
        self.inspect.emit('')
        self.update()

    def dropEvent(self, event):
        if self.over and isinstance(event.source(), ConnectorButton):
            self.over = False
            self.choose.emit(event.source().key)
            event.acceptProposedAction()
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start = event.pos()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.start is not None:
            self.dragging = abs(event.x() - self.start.x()) >= QApplication.startDragDistance()
            self.update()

    def mouseReleaseEvent(self, event):
        if self.start is None or event.button() != Qt.LeftButton:
            return
        start = self.start
        self.dragging = False
        self.start = None
        self.setCursor(Qt.OpenHandCursor)
        if (abs(event.x()-start.x()) >= QApplication.startDragDistance()
                and self.rect().contains(event.pos())
                and (start.x() < self.boundary) != (event.x() < self.boundary)):
            self.swap.emit()
        self.update()

    @staticmethod
    def joint(x, y, form):
        path = QPainterPath()
        rect = QRectF(x-14, y-14, 28, 28)
        if form == 'indicative':
            path.addEllipse(rect)
        elif form == 'subjunctive':
            path.addRect(rect)
        elif form == 'infinitive':
            path.addPolygon(QPolygonF([QPointF(x, y-18), QPointF(x+18, y), QPointF(x, y+18),
                                       QPointF(x-18, y), QPointF(x, y-18)]))
        elif form == 'nominal':
            path.addPolygon(QPolygonF([QPointF(x-10,y-15),QPointF(x+17,y),
                                       QPointF(x-10,y+15),QPointF(x-10,y-15)]))
        return path

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        if not self.draft:
            return
        first = self.draft.first
        width, height = self.width(), self.height()
        margin = 9
        gap = 28 if self.mismatch else 5
        space = width - 40 - gap - 2*margin
        result_width, marker_width = int(space*.30), int(space*.29)
        cond_width = space - result_width - marker_width
        marker_x = margin if first else margin + result_width + 40
        cond_x = marker_x + marker_width + gap
        result_x = width - margin - result_width if first else margin
        self.boundary = result_x - 20 if first else marker_x - 20
        for block, x, w in ((self.result, result_x, result_width), (self.marker, marker_x, marker_width),
                            (self.condition, cond_x, cond_width)):
            block.setGeometry(x, margin, w, height - 2*margin)

    def paintEvent(self, event):
        if not self.draft:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        height = self.height()
        joint_y = height / 2
        navy, rust = '#163448', '#a04417'
        p.setPen(Qt.NoPen)
        for block, color in ((self.result, '#dcebf8'), (self.marker, navy), (self.condition, '#fce9d5')):
            p.setBrush(QColor(color))
            rect = block.geometry()
            if self.over or self.dragging:
                rect.adjust(0, -7, 0, 7)
            p.drawRoundedRect(rect, 10, 10)
        cond_x = self.condition.x()
        marker_end = self.marker.x() + self.marker.width()
        p.setPen(QPen(QColor('#f4f6f7'), 4))
        p.setBrush(QColor('#f4f6f7'))
        p.drawPath(self.joint(cond_x, joint_y, self.draft.condition.form))
        p.setBrush(QColor(navy))
        peg = self.joint(marker_end, joint_y, self.required)
        p.drawPath(peg)
        p.fillRect(QRectF(marker_end-22, joint_y-22, 22, 44), QColor(navy))
        if not self.condition.error.isHidden():
            p.setPen(QPen(QColor(rust), 2, Qt.DashLine))
            p.drawLine(cond_x-5, int(joint_y+19), cond_x-5, height-1)
        p.setPen(QPen(QColor('#22609c'), 2))
        x, y, direction = self.boundary, height//2, 1 if self.draft.first else -1
        p.drawLine(x-12, y, x+12, y)
        for dy in (-6,6):
            p.drawLine(x+12*direction,y,x+5*direction,y+dy)
        p.end()
