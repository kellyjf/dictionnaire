"""Schematic mouth positions for the French oral vowel trainer."""
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QWidget

# Relative opening (0 to 3), tongue region, lip rounding.
POSES = {
    'i': (0, 'front', False), 'y': (0, 'front', True), 'u': (0, 'back', True),
    'e': (1, 'front', False), 'ø': (1, 'front', True), 'o': (1, 'back', True),
    'ɛ': (2, 'front', False), 'œ': (2, 'front', True), 'ɔ': (2, 'back', True),
    'a': (3, 'central', False),
}


class Articulation(QWidget):
    def __init__(self):
        super().__init__()
        self.sound = 'i'
        self.preview = False
        self.setMinimumSize(158, 214)
        self.setMaximumWidth(320)
        self.setToolTip('Suggested position, viewed from the side and front. The microphone measures sound only.')

    def display(self, sound, preview=False):
        self.sound = sound
        self.preview = preview
        if sound == 'ʁ':
            self.setAccessibleName('Uvular R · Raise the back of the tongue near the uvula. Keep the tip relaxed.')
            self.update()
            return
        height, region, rounded = POSES[sound]
        self.setAccessibleName(f'/{sound}/ · {self.describe(height, region)} · '
                               + ('rounded lips' if rounded else 'unrounded lips'))
        self.update()

    @staticmethod
    def describe(height, region):
        return ('High', 'Mid-high', 'Mid-low', 'Low')[height] + ', ' + region + ' tongue'

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor('#f9f4ec'))
        scale = min(self.width()/244, self.height()/320)
        p.translate((self.width()-244*scale)/2, (self.height()-320*scale)/2)
        p.scale(scale, scale)

        def label(y, title, size=14, color='#263f52'):
            font = p.font()
            font.setPixelSize(size)
            font.setBold(True)
            p.setFont(font)
            p.setPen(QColor(color))
            p.drawText(QRectF(0, y, 244, 24), Qt.AlignCenter, title)

        def shape(fill, start, *segments, outline='#855650'):
            path = QPainterPath(QPointF(*start))
            for segment in segments:
                if len(segment) == 2:
                    path.lineTo(*segment)
                else:
                    path.cubicTo(*segment)
            path.closeSubpath()
            p.setBrush(QColor(fill))
            p.setPen(QPen(QColor(outline), 1.2))
            p.drawPath(path)

        rhotic = self.sound == 'ʁ'
        level, region, rounded = (1, 'back', False) if rhotic else POSES[self.sound]
        label(4, ('Compare' if self.preview else 'Target') + f'   /{self.sound}/', 18, '#006c64')
        # Sagittal view. The nose and incisors are on the left.
        jaw = 7*level
        lip = 39 if rounded else 49
        shape('#f4d7bf', (71,35), (68,47,53,59,39,67), (35,74,54,76,56,75),
              (58,85), (lip,91), (lip+2,98), (lip+2,103+jaw),
              (50,108+jaw,60,108+jaw,58,118+jaw),
              (53,138+jaw,84,137+jaw,109,132+jaw),
              (122,132+jaw,128,148,127,159), (197,159), (197,35),
              outline='#b88a71')
        shape('#bd8577', (64,70), (83,48,142,47,169,65),
              (179,72,180,81,181,91), (160,79,111,62,74,78))
        shape('#61323d', (lip+1,96), (70,96), (84,64,142,63,159,79),
              (170,88,174,79,183,83), (188,101,182,135,184,158),
              (158,158), (145,123+jaw), (76,109+jaw), (lip+1,103+jaw))
        shape('#fffcf2', (65,85), (77,82), (75,98), (66,98))
        shape('#fffcf2', (68,105+jaw), (77,104+jaw), (80,118+jaw), (69,116+jaw))
        shape('#c76060', (lip,96), (lip-6,86,55,84,63,91), (65,96))
        shape('#d5756c', (lip,103+jaw), (64,103+jaw), (60,113+jaw,lip-4,115+jaw,lip,103+jaw))
        x = {'front': 103, 'central': 123, 'back': 148}[region]
        y = (82 if region == 'front' else 87) + level*12
        if rhotic:
            x, y = 158, 94
            shape('#cc8171', (159,76), (166,78,171,78,170,86),
                  (168,91,163,88,164,83), (157,78))
        shape('#e18180', (78,105+jaw), (86,104+jaw,x-17,y,x,y),
              (x+21,y,172,108+jaw,162,157), (136,157),
              (138,125+jaw,91,122+jaw,78,111+jaw), outline='#a44f59')
        p.setBrush(QColor('#007668'))
        p.setPen(QPen(Qt.white, 1.5))
        p.drawEllipse(QPointF(x,y), 4.5, 4.5)
        if rhotic:
            p.setPen(QPen(QColor('#f8dd85'), 2))
            p.drawLine(166,91,133,85)
            p.drawLine(133,85,139,82)
            p.drawLine(133,85,138,90)
            label(169, 'Uvular R · side view', 16, '#006c64')
            label(203, 'Raise the back of the')
            label(223, 'tongue toward the uvula.')
            label(254, 'Relax the tip and let')
            label(274, 'air pass through the gap.')
            return
        label(163, self.describe(level, region))
        label(184, ('Slight jaw opening', 'Small jaw opening', 'Wider jaw opening', 'Open jaw')[level],
              13, '#566974')
        # Front view. Lip aperture varies independently of tongue position.
        w = (27+4*level) if rounded else (65-4*level)
        h = (7 if rounded else 3) + 5*level
        p.translate(122, 251)
        shape('#c86b6e', (-w,0), (-w*.5,-h-18,-10,-h-10,0,-h-8),
              (10,-h-10,w*.5,-h-18,w,0), (w*.64,h+19,-w*.64,h+19,-w,0))
        if rounded:
            p.setBrush(QColor('#502e39'))
            p.drawEllipse(QPointF(0,0), w*.54, h)
        else:
            shape('#502e39', (-w*.84,0), (-w*.4,-1.33*h,w*.4,-1.33*h,w*.84,0),
                  (w*.4,1.33*h,-w*.4,1.33*h,-w*.84,0))
        p.translate(-122,-251)
        label(289, 'Rounded lips' if rounded else 'Unrounded lips')
