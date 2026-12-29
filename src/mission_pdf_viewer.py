"""Scrollable display of the actual exported PDF, one physical side at a time."""
import sys

from PyQt5.QtCore import QEvent, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import QFrame, QLabel, QScrollArea

from pdf_zoom import PdfZoom


class HandoutViewer(QScrollArea):
    turn = pyqtSignal(int)
    magnification = pyqtSignal(float)

    def __init__(self):
        super().__init__()
        self.data = None
        self.page = -1
        self.zoom = 1.0
        self.image = QLabel(alignment=Qt.AlignCenter)
        self.mark = QFrame(self.image)
        self.mark.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.mark.setStyleSheet('border:2px solid #138a80; background:transparent')
        self.mark.hide()
        self.setWidget(self.image)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(205,155)
        self.setStyleSheet('QScrollArea {background:#dde5e8; border:0} QLabel {background:white}')
        self.controls = PdfZoom(self,lambda:self.zoom,self.set_zoom,lambda:(id(self.data),self.page))
        # macOS delivers trackpad magnification as native gestures to PdfZoom.
        # A second Qt recognizer can consume them before the image sees them.
        if sys.platform!='darwin':
            self.viewport().grabGesture(Qt.PinchGesture)
        self.repaint_timer = QTimer(self,singleShot=True,interval=35)
        self.repaint_timer.timeout.connect(self.render)

    def clear(self,message=''):
        self.controls.timer.stop()
        self.repaint_timer.stop()
        self.data,self.page = None,-1
        self.mark.hide()
        self.image.setText(message)
        self.image.adjustSize()

    def display(self,data,page,slot=None,up=1):
        self.controls.timer.stop()
        self.slot,self.up = slot,up
        self.data,self.page = data,page
        self.render()
        for bar in (self.horizontalScrollBar(),self.verticalScrollBar()):
            bar.setValue(0)

    def set_zoom(self,value):
        self.zoom = min(8.0,max(0.4,value))
        self.magnification.emit(self.zoom)
        self.render()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if getattr(self,'data',None):
            self.repaint_timer.start()

    def keyPressEvent(self,event):
        if event.key() in (Qt.Key_Up,Qt.Key_Down):
            self.turn.emit(-1 if event.key()==Qt.Key_Up else 1)
            return
        super().keyPressEvent(event)

    def viewportEvent(self,event):
        if event.type()==QEvent.Gesture:
            pinch = event.gesture(Qt.PinchGesture)
            if pinch:
                if pinch.state()==Qt.GestureStarted:
                    self.pinch_start = self.zoom
                self.set_zoom(getattr(self,'pinch_start',self.zoom)*pinch.totalScaleFactor())
                event.accept(pinch)
                return True
        return super().viewportEvent(event)

    def render(self):
        if not self.data or self.page<0:
            return
        import pymupdf
        self.repaint_timer.stop()
        with pymupdf.open(stream=self.data,filetype='pdf') as doc:
            page = doc[self.page]
            size = self.maximumViewportSize()
            fit = min(max(1,size.width()-4)/page.rect.width,max(1,size.height()-4)/page.rect.height)
            scale = fit*self.zoom
            # Bound raster memory while retaining the requested logical page size on Retina.
            ratio = min(self.devicePixelRatioF(),4400/(scale*max(page.rect.width,page.rect.height)))
            pix = page.get_pixmap(matrix=pymupdf.Matrix(scale*ratio,scale*ratio),colorspace=pymupdf.csRGB)
            image = QImage(pix.samples,pix.width,pix.height,pix.stride,QImage.Format_RGB888).copy()
            bitmap = QPixmap.fromImage(image)
            bitmap.setDevicePixelRatio(ratio)
            self.image.setPixmap(bitmap)
            self.image.adjustSize()
            if self.up>1 and self.slot is not None:
                w,h = self.image.width()//2,self.image.height()//(self.up//2)
                self.mark.setGeometry(self.slot%2*w,self.slot//2*h,w,h)
                self.mark.show()
            else:
                self.mark.hide()


try:
    from suite_ui.viewer import HandoutViewer
except ModuleNotFoundError as error:
    if error.name != 'suite_ui':
        raise
