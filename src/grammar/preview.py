"""Compact grammar reader for a passage selected in the dictionary."""
import pymupdf

from PyQt5.QtCore import QEvent, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (QApplication, QHBoxLayout, QInputDialog, QLabel, QScrollArea,
                             QSpinBox, QVBoxLayout, QWidget)

from desktop_style import tool
from interface_language import ui
from pdf_zoom import PdfMenu, PdfZoom
from . import common


class GrammarPreview(QWidget):
    """Follow the book index, including single covers and the two halves of a scan."""

    pageChanged = pyqtSignal()

    def __init__(self, links):
        super().__init__()
        self.links = links
        self.doc = self.target = self.current = None
        self.pages = []
        self.zoom = 1
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        bar.setSpacing(4)
        layout.addLayout(bar)
        self.prev = tool('back', ui('Page précédente'))
        self.next = tool('next', ui('Page suivante'))
        self.number = QSpinBox(prefix='PDF ', keyboardTracking=False)
        self.number.setToolTip(ui('Page du fichier PDF'))
        self.printed = QLabel()
        self.printed.setStyleSheet('font-size:13px')
        self.printed.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.minus = tool('minus', ui('Réduire'))
        self.fit = tool('fit', ui('Ajuster à la largeur'))
        self.plus = tool('plus', ui('Agrandir'))
        self.back = tool('history', ui('Revenir au résultat'))
        self.prev.clicked.connect(lambda: self.turn(self.index - 1))
        self.next.clicked.connect(lambda: self.turn(self.index + 1))
        self.number.valueChanged.connect(self.jump)
        self.minus.clicked.connect(lambda: self.scale(self.zoom / 1.25))
        self.fit.clicked.connect(lambda: self.scale(1))
        self.plus.clicked.connect(lambda: self.scale(self.zoom * 1.25))
        self.back.clicked.connect(self.restore)
        for w in (self.prev, self.number, self.next, self.printed, self.minus, self.fit, self.plus, self.back):
            bar.addWidget(w)
            if w is self.printed:
                bar.addStretch()

        self.scroll = QScrollArea()
        self.scroll.setAlignment(Qt.AlignCenter)
        self.scroll.setStyleSheet('QScrollArea {background:#e0e7e7; border:none}')
        self.image = QLabel()
        self.scroll.setWidget(self.image)
        self.zoom_input = PdfZoom(self.scroll, lambda: self.zoom, self.scale, lambda: (self.target, self.current))
        self.page_links = {}
        self.pressed = None
        self.image.setMouseTracking(True)
        self.image.installEventFilter(self)
        self.page_menu = PdfMenu(self.scroll)
        for button, shortcut in ((self.prev, 'Alt+Left'), (self.next, 'Alt+Right'),
                                 (self.minus, 'Ctrl+-'), (self.fit, 'Ctrl+0'),
                                 (self.plus, 'Ctrl++'), (self.back, 'Alt+Home')):
            button.setAutoDefault(False)
            self.page_menu.button(button, shortcut)
        self.go_printed = self.page_menu.command(ui('Aller à la page imprimée…'), 'Ctrl+G', self.jump_printed)
        self.printed.linkActivated.connect(self.jump_printed)
        self.printed.setToolTip(self.go_printed.text() + '  ·  ' +
                                self.go_printed.shortcut().toString(QKeySequence.NativeText))
        layout.addWidget(self.scroll, 1)
        self.message = QLabel(alignment=Qt.AlignCenter, wordWrap=True, textFormat=Qt.PlainText)
        self.message.setStyleSheet('background:white; color:#51697a; padding:12px; border-radius:7px')
        layout.addWidget(self.message, 1)
        self.delay = QTimer(self, interval=65, singleShot=True)
        self.delay.timeout.connect(self.render)
        self.clear('')

    def clear(self, message):
        self.delay.stop()
        self.image.clear()
        self.page_links = {}
        self.current = self.target = None
        self.setEnabled(False)
        self.printed.clear()
        self.number.blockSignals(True)
        self.number.setRange(0, 0)
        self.number.setSpecialValueText('PDF —')
        self.number.blockSignals(False)
        self.scroll.hide()
        self.message.setText(message)
        self.message.show()
        self.pageChanged.emit()

    def open(self, target, *, contents=False):
        if not self.doc or target.code != self.code:
            if self.doc:
                self.doc.close()
                self.doc = None
            self.code = target.code
            self.pages = self.links.book_pages(self.code)
            self.print_index = {int(label): i for i, (_, _, label) in enumerate(self.pages)
                                if label and str(label).isdecimal()}
            self.go_printed.setVisible(bool(self.print_index))
            try:
                path = common.reference_pdf(self.code)
                self.doc = pymupdf.open(path)
                if self.doc.needs_pass or not len(self.doc):
                    self.doc.close()
                    self.doc = None
                    return self.clear(ui('PDF vide ou protégé.'))
            except (KeyError, OSError, RuntimeError, ValueError):
                return self.clear(ui('PDF introuvable · {}').format(target.book))
        self.target = target
        self.page_links = self.links.contents_links(target.topic_id) if contents else {}
        self.restore()

    def restore(self):
        self.jump(self.target.page, self.target.half)

    def jump_printed(self):
        if not self.current or not self.print_index:
            return
        start, end = min(self.print_index), max(self.print_index)
        printed = self.pages[self.index][2]
        value = int(printed) if printed and str(printed).isdecimal() else start
        number, ok = QInputDialog.getInt(self, self.target.book,
                                         ui('Page imprimée ({} – {})').format(start, end), value, start, end)
        if ok and number in self.print_index:
            self.turn(self.print_index[number])

    def jump(self, page, half=None, top=0):
        for index, (number, side, _) in enumerate(self.pages):
            if page == number and (half is None or side == half):
                self.turn(index, top)
                return
        self.clear(ui('Le PDF ne correspond pas à la source importée.'))

    def turn(self, index, top=0):
        if not 0 <= index < len(self.pages):
            return
        page, half, printed = self.pages[index]
        if not 1 <= page <= len(self.doc):
            return self.clear(ui('Le PDF ne correspond pas à la source importée.'))
        self.index = index
        self.current = page, half
        self.page_top = top or 0
        self.pressed = None
        self.zoom_input.update_cursor()
        self.setEnabled(True)
        self.number.blockSignals(True)
        self.number.setSpecialValueText('')
        self.number.setRange(1, self.pages[-1][0])
        self.number.setValue(page)
        self.number.setToolTip(f'{self.target.book} · PDF 1 – {self.pages[-1][0]}')
        self.number.blockSignals(False)
        side = {'L': ui('Gauche'), 'R': ui('Droite')}.get(half, '')
        label = f'p. {printed}' if printed else ''
        if printed and str(printed).isdecimal():
            label = f'<a style="color:#14675f" href="print">{label}</a>'
        self.printed.setText('<br>'.join(filter(None, (side, label))))
        self.prev.setEnabled(index > 0)
        self.next.setEnabled(index + 1 < len(self.pages))
        self.message.hide()
        self.scroll.show()
        self.render()
        self.pageChanged.emit()

    def at_target(self):
        return self.target is not None and self.current == (self.target.page, self.target.half)

    def link_at(self, position):
        width, height = self.page_size
        x = position.x() * width / self.image.width()
        y = position.y() * height / self.image.height()
        if self.current[1] == 'R':
            x += width
        for x0, y0, x1, y1, *destination in self.page_links[self.current]:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return destination

    def eventFilter(self, watched, event):
        # Let PdfZoom handle the drag. Only a stationary click follows a book link.
        if watched is self.image and self.current in self.page_links:
            if event.type() == QEvent.MouseMove and not event.buttons():
                if self.link_at(event.pos()):
                    self.image.setCursor(Qt.PointingHandCursor)
                else:
                    self.zoom_input.update_cursor()
            elif event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                self.pressed = event.globalPos()
            elif event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
                start, self.pressed = self.pressed, None
                if start and (start - event.globalPos()).manhattanLength() < QApplication.startDragDistance():
                    destination = self.link_at(event.pos())
                    if destination:
                        self.jump(*destination)
        return super().eventFilter(watched, event)

    def scale(self, zoom):
        self.zoom = max(0.5, min(5, zoom))
        self.render()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.delay.start()

    def render(self):
        self.delay.stop()
        if not self.current:
            return
        from .desktop import page_pixmap
        number, half = self.current
        target = self.target
        size = self.scroll.maximumViewportSize()
        fit = (size.width() - 16, size.height() - 4)
        try:
            page = self.doc[number - 1]
            height = page.rect.height
            mark = None
            top = self.page_top
            if self.at_target() and target.top is not None and 0 <= target.top < height:
                # A contents entry can locate a heading without specifying a passage extent.
                top = target.top
                if target.bottom is not None and target.bottom > top:
                    mark = top, target.bottom
            width = page.rect.width / (2 if half else 1)
            self.page_size = width, height
            limit = 5000 * min(1, width / height) / (max(1, fit[0]) * self.devicePixelRatioF())
            pixmap = page_pixmap(page, half, mark, min(self.zoom, limit), fit, 'width')
        except (IndexError, RuntimeError, ValueError, OSError, ZeroDivisionError):
            return self.clear(ui('Le PDF ne correspond pas à la source importée.'))
        self.image.setPixmap(pixmap)
        self.image.adjustSize()
        self.scroll.horizontalScrollBar().setValue(self.scroll.horizontalScrollBar().maximum() // 2)
        offset = self.image.height() * top / height
        self.scroll.verticalScrollBar().setValue(int(offset - self.scroll.viewport().height() / 5))
