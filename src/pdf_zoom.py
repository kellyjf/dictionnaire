"""Shared pointer-centred zoom and panning for PDF pages displayed in a QScrollArea."""

from PyQt5.QtCore import QEvent, QObject, QTimer, Qt


class PdfZoom(QObject):
    def __init__(self, scroll, get_zoom, set_zoom, current_page):
        super().__init__(scroll)
        self.scroll = scroll
        self.image = scroll.widget()
        self.current_page = current_page
        self.get_zoom = get_zoom
        self.set_zoom = set_zoom
        self.timer = QTimer(self, singleShot=True, interval=32)
        self.timer.timeout.connect(self.apply)
        scroll.setWidgetResizable(False)
        self.image.adjustSize()
        self.drag = None
        scroll.setFocusPolicy(Qt.StrongFocus)
        for bar in (scroll.horizontalScrollBar(), scroll.verticalScrollBar()):
            bar.setSingleStep(40)
            bar.rangeChanged.connect(self.update_cursor)
        self.update_cursor()
        scroll.viewport().installEventFilter(self)
        self.image.installEventFilter(self)

    def update_cursor(self):
        self.can_pan = bool(self.scroll.horizontalScrollBar().maximum()
                            or self.scroll.verticalScrollBar().maximum())
        if not self.can_pan:
            self.drag = None
            self.image.unsetCursor()
        else:
            self.image.setCursor(Qt.ClosedHandCursor if self.drag else Qt.OpenHandCursor)

    def eventFilter(self, target, event):
        # QScrollArea already handles the arrow keys when it has focus.
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self.scroll.setFocus(Qt.MouseFocusReason)
            if self.can_pan:
                self.drag = (event.globalPos(), self.scroll.horizontalScrollBar().value(),
                             self.scroll.verticalScrollBar().value())
                self.update_cursor()
                return True
        if self.drag:
            if event.type() == QEvent.MouseMove and event.buttons() & Qt.LeftButton:
                start, x, y = self.drag
                delta = event.globalPos() - start
                self.scroll.horizontalScrollBar().setValue(x - delta.x())
                self.scroll.verticalScrollBar().setValue(y - delta.y())
                return True
            if event.type() in (QEvent.MouseButtonRelease, QEvent.Hide, QEvent.UngrabMouse):
                self.drag = None
                self.update_cursor()
                return event.type() == QEvent.MouseButtonRelease

        if event.type() == QEvent.Wheel and target is not self.image:
            # Precision devices report pixels or scroll phases. Preserve two-finger panning.
            pixels = event.pixelDelta()
            modified = event.modifiers() & (Qt.ControlModifier | Qt.MetaModifier)
            if not modified and not pixels.isNull():
                # Qt 5 scroll bars may ignore precision events without an angle delta.
                horizontal = self.scroll.horizontalScrollBar()
                vertical = self.scroll.verticalScrollBar()
                horizontal.setValue(horizontal.value() - pixels.x())
                vertical.setValue(vertical.value() - pixels.y())
                event.accept()
                return True
            if not modified and event.phase() != Qt.NoScrollPhase:
                return False
            delta = event.angleDelta().y() or pixels.y()
            if not delta:
                return False
            factor = 1.2 ** max(-4, min(4, delta / 120))
        elif event.type() == QEvent.NativeGesture and event.gestureType() == Qt.ZoomNativeGesture:
            factor = max(0.1, 1 + event.value())
        else:
            return False

        pixmap = self.image.pixmap()
        if not pixmap or pixmap.isNull():
            return False
        self.position = (
            target.mapTo(self.scroll.viewport(), event.pos()) if target is self.image else event.pos()
        )
        key = self.current_page()
        if not self.timer.isActive() or key != self.page_key:
            self.page_key = key
            self.factor = 1
            self.timer.start()
        self.factor *= factor
        event.accept()
        return True

    def apply(self):
        image = self.image
        if not image.pixmap() or self.current_page() != self.page_key:
            return
        # Keep the same page coordinates under the cursor even if the page
        # starts centred with margins and grows beyond the viewport.
        pos = self.position
        point = pos - image.pos()
        u = max(0, min(1, point.x() / max(1, image.width())))
        v = max(0, min(1, point.y() / max(1, image.height())))
        self.set_zoom(self.get_zoom() * self.factor)
        image.adjustSize()
        self.scroll.horizontalScrollBar().setValue(round(u * image.width() - pos.x()))
        self.scroll.verticalScrollBar().setValue(round(v * image.height() - pos.y()))
