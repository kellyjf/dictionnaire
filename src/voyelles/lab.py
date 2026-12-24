"""Local practice for ten sustained French oral vowels."""
from pathlib import Path
from datetime import datetime
from . import workout as vowel_workout
from .progress import Clouds, Confusions
from .pack import PackBrowser
from .rhythm import RhythmDialog
from . import routine
from .connected import ConnectedDialog
from .voicing import VoicingDialog
from . import listening
import random
import io
import sqlite3
import sys
import wave
import numpy as np
from .help import bind_help
from .version import version_label
from PyQt5.QtCore import QRectF, QSize, QStandardPaths, QPointF, QProcess, Qt, QTimer
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtMultimedia import QAudioFormat
from . import devices
from .appearance import Dock, Picker, Rail, STYLE, divider, icon, styled_label
from .devices import pcm_format as microphone_format
from PyQt5.QtWidgets import (QFrame, QSizePolicy, QApplication, QCheckBox, QComboBox, QDialog, QProgressBar, QFileDialog, QHBoxLayout, QLabel, QMessageBox,
                             QPushButton, QSpinBox, QVBoxLayout, QWidget, QTabBar, QTabWidget,
                             QTableWidget, QTableWidgetItem, QHeaderView, QMenu, QScrollArea,
                             QStackedWidget, QShortcut)

from .system_voice import SystemVoice
from .articulation import Articulation
from .nasal import NasalPractice

# Use vowel-only words so speech engines do not read the accent names.
SPELLING = {'i': 'i', 'y': 'u', 'u': 'ou', 'e': 'et', 'ɛ': 'haie', 'ø': 'eux',
            'œ': 'heure', 'o': 'eau', 'ɔ': 'or', 'a': 'a'}
# French medians and standard deviations, F1, F2, SD1, SD2 (Hz).
# Table III.1, source and interpretation in docs/vowel_lab.md.
TARGETS = {
    'Male': {'i': (308, 2064, 34, 134), 'y': (300, 1750, 37, 121),
             'u': (315, 764, 43, 59), 'e': (365, 1961, 31, 119),
             'ɛ': (530, 1718, 49, 132), 'ø': (381, 1417, 44, 106),
             'œ': (517, 1391, 42, 94), 'o': (383, 793, 22, 63),
             'ɔ': (531, 998, 39, 60), 'a': (684, 1256, 47, 32)},
    'Female': {'i': (306, 2456, 42, 111), 'y': (305, 2046, 68, 124),
               'u': (311, 804, 43, 53), 'e': (417, 2351, 31, 52),
               'ɛ': (660, 2080, 46, 108), 'ø': (469, 1605, 36, 90),
               'œ': (647, 1690, 58, 47), 'o': (461, 855, 38, 73),
               'ɔ': (634, 1180, 48, 59), 'a': (788, 1503, 51, 86)},
}
COLORS = {'Male': '#245aa2', 'Female': '#c2185b'}
WORDS = {'i': 'si · lit · riz', 'y': 'su · lu · rue', 'u': 'sous · loup · roue'}
PAIRS = {pair: list(zip(*(WORDS[v].split(' · ') for v in pair))) for pair in ('yu','iy','iu')}
PAIRS.update({
    'eɛ': [('épée','épais'), ('fée','fait'), ('été','était')],
    'øœ': [('jeûne','jeune'), ('deux','sœur'), ('feu','peur')],
    'oɔ': [('paume','pomme'), ('saute','sotte'), ('côte','cote')],
    'ɛœ': [('père','peur'), ('serre','sœur'), ('air','heure')],
    'øo': [('deux','dos'), ('feu','faux'), ('peu','peau')],
    'aɔ': [('patte','pote'), ('balle','bol'), ('lac','loque')],
})
FAMILIES = ('iyu', 'eɛ', 'øœ', 'oɔ', 'aɔ')
for vowel in SPELLING:
    examples = [pair[contrast.index(vowel)] for contrast, pairs in PAIRS.items()
                if vowel in contrast for pair in pairs]
    WORDS[vowel] = ' · '.join(dict.fromkeys(examples))
WORDS['y'] += ' · tu'
WORDS['u'] += ' · tout'
PHRASES = {'i': 'Lili lit ici.', 'y': 'Tu as vu la rue ?', 'u': 'Où est la roue ?'}
PHRASES.update({'e': 'Cet été, je vais au marché.', 'ɛ': 'Mon père serre la main de ma mère.',
                'ø': 'Je veux deux œufs.', 'œ': 'Ma sœur arrive dans une heure.',
                'o': 'Le bateau est sur l’eau.', 'ɔ': 'Paul apporte une pomme.',
                'a': 'Le chat cache sa patte.'})
TIPS = {'i': 'Keep your tongue high and forward. Leave your lips unrounded.',
        'y': 'Start with /i/. Hold your tongue still and round your lips.',
        'u': 'Keep your lips rounded and move the tongue back from /y/.',
        'e': 'Start from /i/ and open your jaw slightly. Keep the sound steady.',
        'ɛ': 'Open your jaw more than for /e/. Keep your lips unrounded.',
        'ø': 'Start with /e/. Round your lips while keeping your tongue forward.',
        'œ': 'Start with /ɛ/ and round your lips. Open more than for /ø/.',
        'o': 'Round your lips and keep the tongue back. Avoid gliding toward /u/.',
        'ɔ': 'Keep your tongue back and open your jaw more than for /o/.',
        'a': 'Open your jaw and relax your lips. Keep the tongue low.'}


def default_profile():
    base = QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)
    return (Path(base) if base else Path.home()) / 'Voyelles' / 'vowel_lab.db'


def open_profile(path):
    if path != ':memory:':
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(mode=0o600, exist_ok=True)
    db = sqlite3.connect(path, timeout=.4)
    db.executescript("""
        PRAGMA secure_delete=ON;
        CREATE TABLE IF NOT EXISTS comparison_preference(id INTEGER PRIMARY KEY, source TEXT);
        CREATE TABLE IF NOT EXISTS vocabulary_pack(id INTEGER PRIMARY KEY, path TEXT);
        CREATE TABLE IF NOT EXISTS audio_devices(id INTEGER PRIMARY KEY, input TEXT, output TEXT);
        CREATE TABLE IF NOT EXISTS samples(
            id INTEGER PRIMARY KEY, vowel TEXT, f1 REAL, f2 REAL, rate INTEGER, audio BLOB);
        CREATE TABLE IF NOT EXISTS guides(
            category TEXT, vowel TEXT, f1 INTEGER, f2 INTEGER, PRIMARY KEY(category, vowel));
        CREATE TABLE IF NOT EXISTS target_visibility(category TEXT PRIMARY KEY, visible INTEGER);
        CREATE TABLE IF NOT EXISTS drill_counts(
            day TEXT, source TEXT, target TEXT, heard TEXT, attempts INTEGER,
            PRIMARY KEY(day,source,target,heard));
    """)
    vowel_workout.initialize(db)
    listening.initialize(db)
    routine.initialize(db)
    return db


def measure(samples, rate, hints=None, track=None):
    """Median LPC resonances across steady voiced frames, or None if unusable."""
    def reject(message):
        if hints is not None:
            hints.append(message)
        return None

    if not len(samples):
        return reject('No audio arrived. Open Audio and test the microphone and its permissions.')
    if rate < 12000 or len(samples) < rate * .25:
        return reject('Recording cut short. Check the mic connection in Audio and try again.')
    if np.count_nonzero(abs(samples) >= .995) >= max(3, len(samples)//1000):
        return reject('Repeated peaks at the recording limit. Move back or lower the microphone gain.')
    # Low-pass before resampling to 12 kHz.
    t = np.arange(-48, 49) * 2 * 5300 / rate
    kernel = np.sinc(t) * np.hamming(len(t))
    x = np.convolve(samples, kernel / kernel.sum(), mode='same')
    x = np.interp(np.arange(0, len(x), rate / 12000), np.arange(len(x)), x)
    estimates = []
    last_frame = None
    active = voiced = 0
    for start in range(0, len(x)-479, 240):
        frame = x[start:start+480]
        frame = frame - frame.mean()
        if np.std(frame) < .005:
            continue
        active += 1
        ac = np.correlate(frame, frame, 'full')[479:]
        if ac[30:181].max() < .35 * ac[0]:
            continue
        voiced += 1
        z = (frame[1:] - .97 * frame[:-1]) * np.hamming(479)
        r = np.correlate(z, z, 'full')[478:493]
        r[0] *= 1.000001
        idx = np.arange(14)
        try:
            coef = np.linalg.solve(r[abs(idx[:, None]-idx)], -r[1:])
        except np.linalg.LinAlgError:
            continue
        roots = np.roots(np.r_[1., coef])
        hz = np.angle(roots) * 6000 / np.pi
        peaks = sorted(hz[(hz > 175) & (hz < 5000) & (abs(roots) > .91)])
        if len(peaks) >= 2 and peaks[0] < 1050 and 550 < peaks[1] < 3650:
            estimates.append(peaks[:2])
            if track is not None:
                if last_frame is not None and start-last_frame > 1200:
                    track.append(None)
                track.append(peaks[:2])
                last_frame = start
    if active == 0:
        return reject('Too quiet. Move closer, check mute or test the input in Audio.')
    if active < 10:
        return reject('Only a brief sound was audible. Start the vowel before pressing Record and hold it until recording ends.')
    if voiced < 10:
        return reject('Too little voiced sound. Avoid whispering and background noise. Sustain the vowel alone.')
    if len(estimates) < 10:
        return reject('Could not track two resonances. Try a comfortable speaking pitch and leave off consonants.')
    center = np.median(estimates, axis=0)
    if np.mean(np.all(abs(estimates-center) < [90, 220], axis=1)) < .7:
        return reject('The resonances moved too much. Keep your jaw and lips still and hold one vowel without gliding.')
    return center


def motion(track, anchors, target):
    """Describe one continuous vowel using robust medians over five time slices."""
    if len(track) < 25 or any(p is None for p in track):
        return [], ''
    path = np.array([np.median(chunk, axis=0) for chunk in np.array_split(track, 5)])
    scale = np.array([120, 350])
    steps = np.diff(path, axis=0)/scale
    delta = (path[-1]-path[0])/scale
    distance = np.linalg.norm(delta)
    travel = np.linalg.norm(steps, axis=1).sum()
    spread = np.percentile(np.linalg.norm((track-np.median(path, axis=0))/scale, axis=1), 80)
    if distance < .45 or distance < .65*travel:
        if spread <= .4 and distance < .45:
            return list(path), 'Steady vowel · No clear glide'
        return list(path), 'Variable vowel · Try keeping your jaw and lips still.'
    direction = ''
    if target in anchors:
        candidates = []
        for sound, anchor in anchors.items():
            offset = (anchor-path[0])/scale
            length = np.linalg.norm(offset)
            if sound == target or length < .4:
                continue
            alignment = np.dot(offset, delta)/(length*distance)
            if alignment >= .85 and np.linalg.norm(offset-delta) < length:
                candidates.append((np.linalg.norm(offset-delta), sound))
        if candidates:
            direction = f' toward /{min(candidates)[1]}/'
    if abs(delta[0]) >= abs(delta[1]):
        cue = 'Avoid closing your jaw at the end.' if delta[0] < 0 else 'Avoid opening your jaw at the end.'
    else:
        cue = 'Keep your tongue and lip position steady through the end.'
    return list(path), f'Possible glide{direction} · {cue}'


def calibration_issue(anchors, family=None):
    family = family or ''.join(anchors) or 'iyu'
    if len(anchors) < 2 or any(v not in anchors for v in family):
        missing = ' '.join(f'/{v}/' for v in family if v not in anchors)
        return f'Choose Calibrate to save a sample for {missing}.'
    if any(anchors[a][1]-anchors[b][1] < 180 for a,b in ('iy','yu') if a in family and b in family):
        return 'Your reference vowels overlap or are out of order. Try recording them again.'
    if any(np.linalg.norm((anchors[a]-anchors[b])/[120,350]) < .5
           for i,a in enumerate(family) for b in family[i+1:]):
        return 'Your reference vowels overlap or are out of order. Try recording them again.'
    return ''


def ranked_distances(anchors, point):
    return sorted((np.linalg.norm((point-v)/[120,350]), k) for k,v in anchors.items())


def classify(anchors, point):
    if point is None or calibration_issue(anchors):
        return None
    ranked = ranked_distances(anchors, point)
    (best, name), (second, _) = ranked[:2]
    return name if best <= 1.6 and second-best >= .35 else None


def compare(anchors, point, target, source='Personal'):
    issue = calibration_issue(anchors)
    if issue:
        return issue if source == 'Personal' else f'{source} guides overlap. Reset the adjusted targets.'
    name = classify(anchors, point)
    if name is None:
        if point is None:
            return 'No stable reading. Test the microphone in Audio.'
        (best, first), (_, second) = ranked_distances(anchors, point)[:2]
        if best > 1.6:
            return 'Uncertain match. Far from all guides. Check the selected guide or redo your calibration.'
        return f'Uncertain match between /{first}/ and /{second}/. {TIPS[target]}'
    label = f'your /{name}/ sample' if source == 'Personal' else f'the {source.lower()} /{name}/ guide'
    if name == target:
        return f'Consistent with {label}. Try the same vowel in another word.'
    f1, f2 = (float(a)-float(b) for a,b in zip(point, anchors[target]))
    if abs(f1)/80 >= abs(f2)/200:
        cue = 'Close your jaw slightly.' if f1 > 0 else 'Open your jaw slightly.'
    elif {target, name} == {'i', 'y'}:
        cue = 'Round your lips more.' if target == 'y' else 'Relax the lip rounding.'
    else:
        cue = 'Try moving your tongue forward.' if f2 < 0 else 'Try moving your tongue back.'
    return f'Closer to {label}. {cue} Try /{target}/ again.'


class Drill:
    """One pass through three word pairs, testing both sides."""
    def __init__(self, contrast):
        self.contrast = contrast
        self.rounds = [(sound, dict(zip(contrast, pair))) for pair in PAIRS[contrast] for sound in contrast]
        random.shuffle(self.rounds)
        self.index = self.first_try = self.retries = 0
        self.skipped = 0
        self.matched = False

    def answer(self, sound):
        if sound is None or self.matched:
            return
        self.matched = sound == self.rounds[self.index][0]
        if self.matched:
            self.first_try += int(self.retries == 0)
        else:
            self.retries += 1


class Chart(QWidget):
    def __init__(self):
        super().__init__()
        self.anchors = {}
        self.point = None
        self.trail = []
        self.past = []
        self.zone = None
        self.clouds = []
        self.path = []
        self.show_trail = True
        self.centers = {}
        self.visible_groups = tuple(TARGETS)
        self.show_personal = True
        self.selected = 'i'
        self.family = 'iyu'
        self.overview = False
        self.setMinimumSize(318, 215)
        self.scoring = None
        self.focus_contrast = False

    def center(self, group, sound):
        return self.centers.get((group, sound), TARGETS[group][sound][:2])

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        width, height = self.width(), self.height()
        font = p.font()
        font.setPixelSize(12)
        p.setFont(font)
        p.setPen(QColor('#4c687d'))
        horizontal = 'Front  ←  F2 (Hz)  →  Back' if width >= 410 else 'Front  ←  F2  →  Back'
        vertical = 'F1 (Hz)  ·  More open ↓' if width >= 410 else 'F1 · Open ↓'
        p.drawText(6, 17, horizontal)
        p.drawText(width-p.fontMetrics().horizontalAdvance(vertical)-6, 17, vertical)

        # Frame the contrast, keeping both guide sets on a common scale.
        # Retain the full range for clouds, live games and the all-vowels view.
        low, high, back, front = 150, 1050, 450, 3650
        if self.focus_contrast and not self.overview:
            centers = [self.center(g, v) for g in TARGETS for v in self.family]
            centers += [xy for v, xy in self.anchors.items() if v in self.family and self.show_personal]
            a, b = zip(*centers)
            low = max(100, 100 * (int(min(a)) // 100 - 2))
            high = 100 * (int(max(a)) // 100 + 3)
            back = max(250, 250 * (int(min(b)) // 250 - 2))
            front = 250 * (int(max(b)) // 250 + 3)
            # Include the whole trace, so a take can expand the scale but cannot
            # make it oscillate between frames or pin a distant point to an edge.
            trace = [xy for xy in self.trail if xy is not None] + self.path + self.past
            if self.point is not None:
                trace.append(self.point)
            for f1, f2 in trace:
                low, high = min(low, f1-50), max(high, f1+50)
                back, front = min(back, f2-100), max(front, f2+100)
        box = QRectF(36, 29, width-58, height-55)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#f4f8fb'))
        p.drawRoundedRect(box, 10, 10)

        def position(a, b):
            return QPointF(box.left()+(front-b)/(front-back)*box.width(),
                           box.top()+(a-low)/(high-low)*box.height())

        font.setPixelSize(11)
        p.setFont(font)
        f2_step = 500 if box.width()*500/(front-back) >= 44 else 1000
        f1_step = 100 if box.height()*100/(high-low) >= 40 else 200
        for b in range(f2_step, int(front), f2_step):
            if b <= back:
                continue
            x = position(0,b).x()
            p.setPen(QPen(QColor('#dee8ef'), 1))
            p.drawLine(QPointF(x,box.top()), QPointF(x,box.bottom()))
            p.setPen(QColor('#5a7286'))
            p.drawText(QRectF(x-20,height-23,40,20), Qt.AlignCenter, str(b))
        for a in range(f1_step, int(high), f1_step):
            if a <= low:
                continue
            y = position(a,0).y()
            p.setPen(QPen(QColor('#dee8ef'), 1, Qt.DotLine))
            p.drawLine(QPointF(box.left(),y), QPointF(box.right(),y))
            p.setPen(QColor('#5a7286'))
            p.drawText(QRectF(0,y-10,30,20), Qt.AlignRight | Qt.AlignVCenter, str(a))
        labels = []
        for group in self.visible_groups:
            for sound, (_, _, sd1, sd2) in TARGETS[group].items():
                if not self.overview and sound not in self.family:
                    continue
                a, b = self.center(group, sound)
                pos = position(a, b)
                edge = position(a + sd1, b - sd2)
                color = QColor(COLORS[group])
                active = sound == self.selected and self.scoring in (None, group)
                if self.scoring and group != self.scoring:
                    color.setAlpha(155)
                p.setPen(QPen(color, 2.5 if active else 1.3,
                              Qt.SolidLine if group == 'Male' else Qt.DashLine))
                tint = QColor(color)
                tint.setAlpha(44 if active else 13)
                p.setBrush(tint)
                rx, ry = abs(edge.x()-pos.x()), abs(edge.y()-pos.y())
                p.drawEllipse(pos, rx, ry)
                p.setPen(QPen(color, 3))
                p.drawPoint(pos)
                labels.append((pos, sound, QColor(COLORS[group]), group == 'Male', rx, ry))
        p.setBrush(Qt.NoBrush)
        for name, xy in (self.anchors.items() if self.show_personal else ()):
            if not self.overview and name not in self.family:
                continue
            pos = position(*xy)
            p.setPen(QPen(QColor('#007668'), 3 if name == self.selected and self.scoring == 'Personal' else 1))
            p.drawEllipse(pos, 10, 10)
            labels.append((pos, name, QColor('#007668'), False, 10, 10))
        # Pick a free spot alongside each marker, including in the full overview.
        font = p.font()
        font.setPixelSize(14)
        font.setBold(True)
        p.setFont(font)
        used = []
        for pos, sound, color, above, rx, ry in labels:
            sign = -1 if above else 1
            sx, sy = rx+13, (ry+13)*sign
            offsets = [(0, sy), (-sx,0), (sx,0), (0,-sy),
                       (-sx*.8,sy*.8), (sx*.8,sy*.8), (-sx*.8,-sy*.8), (sx*.8,-sy*.8)]
            options = []
            for dx, dy in offsets:
                point = pos + QPointF(dx, dy)
                if not box.adjusted(9,9,-9,-9).contains(point):
                    continue
                collision = sum(((point.x()-q.x())/(r+9))**2 + ((point.y()-q.y())/(s+10))**2 < 1
                                for q, _, _, _, r, s in labels)
                collision += 5*sum((point-q).manhattanLength() < 24 for q in used)
                options.append((collision, point))
                if not collision:
                    break
            if options:
                _, point = min(options, key=lambda option: option[0])
                used.append(point)
                text_rect = QRectF(point.x()-10,point.y()-10,20,20)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor('#f4f8fb'))
                p.drawRoundedRect(text_rect, 8, 8)
                p.setPen(color)
                p.drawText(text_rect, Qt.AlignCenter, sound)
        for _, color, points in self.clouds:
            ink = QColor(color)
            ink.setAlpha(86)
            p.setPen(Qt.NoPen)
            p.setBrush(ink)
            for xy in points:
                p.drawEllipse(position(*xy), 5, 5)
        for vowel, color, points in self.clouds:
            pos = position(*np.median(points, axis=0))
            for ink, width in (('#ffffff', 6), (color, 3)):
                p.setPen(QPen(QColor(ink), width))
                for offset in (QPointF(8, 0), QPointF(0, 8)):
                    p.drawLine(pos-offset, pos+offset)
            p.drawText(pos+QPointF(11, -8), vowel)
        p.setBrush(Qt.NoBrush)
        for i, xy in enumerate(self.past):
            p.setPen(QPen(QColor(109, 60, 180, 50 + 200*(i+1)//len(self.past)), 2))
            p.drawEllipse(position(*xy), 4, 4)
        if self.zone is not None:
            (a, b), radius = self.zone
            center = position(a, b)
            edge = position(a + radius*120, b - radius*350)
            p.setPen(QPen(QColor('#008366'), 3))
            p.drawEllipse(center, edge.x()-center.x(), edge.y()-center.y())
        if self.show_trail and self.path:
            points = [position(*xy) for xy in self.path]
            for i, (start, end) in enumerate(zip(points, points[1:])):
                p.setPen(QPen(QColor(30+60*i, 150-17*i, 115-19*i), 3))
                p.drawLine(start, end)
            for pos, color in ((points[0], '#008553'), (points[-1], '#da6439')):
                p.setPen(QPen(QColor(color), 3))
                p.drawEllipse(pos, 7, 7)
        elif self.show_trail:
            previous = None
            for i, xy in enumerate(self.trail):
                if xy is None:
                    previous = None
                    continue
                pos = position(*xy)
                ink = QColor('#da6439')
                ink.setAlpha(30 + int(200*(i+1)/len(self.trail)))
                p.setPen(QPen(ink, 2))
                if previous is not None:
                    p.drawLine(previous, pos)
                p.drawEllipse(pos, 2, 2)
                previous = pos
        if self.point is not None:
            p.setBrush(QColor('#da6439'))
            p.setPen(QPen(QColor('white'), 2))
            dot = position(*self.point)
            dot.setX(max(box.left()+6, min(box.right()-6, dot.x())))
            dot.setY(max(box.top()+6, min(box.bottom()-6, dot.y())))
            p.drawEllipse(dot, 7, 7)


class TargetGame(QDialog):
    """Follow a sequence of vowels with a rolling, in-memory microphone window."""
    def __init__(self, lab):
        super().__init__(lab)
        bind_help(self, 'live')
        self.setWindowTitle('Live vowel targets')
        self.resize(740, 550)
        layout = QVBoxLayout(self)
        selectors = QHBoxLayout()
        layout.addLayout(selectors)
        self.family = QComboBox()
        for family in dict.fromkeys((*FAMILIES, *PAIRS)):
            self.family.addItem(' → '.join(f'/{v}/' for v in family), family)
        self.family.setCurrentIndex(max(0, self.family.findData(lab.chart.family)))
        self.source = QComboBox()
        self.source.addItems(['Personal', 'Male', 'Female'])
        self.source.setCurrentText(lab.source.currentText())
        selectors.addWidget(self.family)
        selectors.addWidget(self.source)
        selectors.addStretch()
        self.steady = QCheckBox('Steady vowel · 2 s')
        self.steady.setToolTip('Hold inside the ring without drifting for two seconds.')
        selectors.addWidget(self.steady)
        self.listen = QPushButton(icon('play','#006c64'), 'Hear target')
        self.listen.clicked.connect(lambda: lab.play_key(self.chart.selected))
        selectors.addWidget(self.listen)
        self.goal = QLabel()
        self.goal.setStyleSheet('font-size: 19px; font-weight: bold')
        layout.addWidget(self.goal)
        self.chart = Chart()
        self.chart.centers = lab.chart.centers.copy()
        self.chart.anchors = lab.chart.anchors.copy()
        layout.addWidget(self.chart, 1)
        self.hold = QProgressBar()
        self.hold.setRange(0, 1000)
        self.hold.setFormat('Hold for 1 second   %p%')
        layout.addWidget(self.hold)
        self.note = QLabel()
        self.note.setObjectName('feedback')
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(60)
        layout.addWidget(self.note)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.start = QPushButton('Start microphone')
        self.start.setObjectName('primary')
        self.start.clicked.connect(self.toggle)
        self.skip = QPushButton('Skip')
        self.skip.setEnabled(False)
        self.skip.clicked.connect(lambda: self.advance(False))
        self.close_button = close = QPushButton('Close')
        close.clicked.connect(self.reject)
        for button in (self.start, self.skip, close):
            button.setAutoDefault(False)
            buttons.addWidget(button)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.mic = None
        self.steady.toggled.connect(self.prepare)
        self.family.currentIndexChanged.connect(self.prepare)
        self.source.currentIndexChanged.connect(self.prepare)
        self.prepare()

    def prepare(self):
        family = self.chart.family = self.family.currentData()
        ready = not calibration_issue(self.chart.anchors, family)
        self.source.model().item(0).setEnabled(ready)
        if not ready and self.source.currentIndex() == 0:
            self.source.setCurrentText('Male')
            return
        group = self.source.currentText()
        self.chart.show_personal = group == 'Personal'
        self.chart.visible_groups = () if self.chart.show_personal else (group,)
        self.anchors = {v: self.chart.anchors[v] if self.chart.show_personal else
                        np.array(self.chart.center(group, v)) for v in family}
        self.hold.setMaximum(2000 if self.steady.isChecked() else 1000)
        self.hold.setFormat('Hold steady for 2 seconds   %p%' if self.steady.isChecked()
                            else 'Hold for 1 second   %p%')
        self.index = self.hits = 0
        self.chart.trail.clear()
        self.chart.point = None
        self.target()
        issue = calibration_issue(self.anchors, family)
        self.start.setEnabled(not issue)
        if issue:
            self.note.setText('These guides overlap. Adjust them or choose another reference.')

    def target(self):
        self.raw = bytearray()
        self.positions = []
        self.elapsed = 0
        self.hold.setValue(0)
        v = self.chart.selected = self.chart.family[self.index]
        center = self.anchors[v]
        nearest = min(np.linalg.norm((xy-center)/[120, 350])
                      for key, xy in self.anchors.items() if key != v)
        self.chart.zone = (center, min(.85, .45*nearest))
        self.goal.setText(f'{self.index+1} / {len(self.anchors)}     Hold /{v}/     ·     {self.hits} reached')
        self.note.setText('Keep the orange dot inside the green ring. ' + TIPS[v])
        self.chart.update()

    def toggle(self):
        if self.mic is not None:
            self.stop()
            self.note.setText('Microphone stopped. Start again to retry the sequence.')
            return
        self.parent().stop_playback()
        self.prepare()
        try:
            self.mic, self.stream, self.fmt = devices.start_input(self.parent().audio_names[0])
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        for control in (self.family, self.source, self.listen, self.steady):
            control.setEnabled(False)
        self.skip.setEnabled(True)
        self.start.setText('Stop microphone')
        self.timer.start(100)

    def tick(self):
        data = self.stream.readAll().data()
        rate = self.fmt.sampleRate()
        channels = self.fmt.channelCount()
        self.raw.extend(data)
        del self.raw[:-(rate//3 * 2 * channels)]
        samples = np.frombuffer(devices.mono(self.raw, channels), '<i2') / 32768.
        hints = []
        point = measure(samples, rate, hints) if data and len(samples) >= rate//4 else None
        self.chart.point = point
        self.chart.trail.append(point)
        del self.chart.trail[:-20]
        self.chart.update()
        center, radius = self.chart.zone
        inside = point is not None and np.linalg.norm((point-center)/[120, 350]) <= radius
        if inside and self.steady.isChecked():
            self.positions.append(point)
            if len(self.positions) >= 4:
                origin = np.median(self.positions[:3], axis=0)
                recent = np.median(self.positions[-3:], axis=0)
                if np.linalg.norm((recent-origin)/[120, 350]) >= .45:
                    self.positions.clear()
                    self.elapsed = 0
                    self.hold.setValue(0)
                    self.note.setText('You drifted inside the ring. Hold your jaw and lips still and try again.')
                    return
        if inside:
            self.elapsed += min(120, 1000*len(data)/(2*channels*rate))
            self.note.setText('On target. Keep it steady…')
        else:
            self.elapsed = 0
            self.positions.clear()
            if point is not None:
                self.note.setText('Move toward the green ring. ' + TIPS[self.chart.selected])
            elif hints:
                self.note.setText(hints[-1])
            elif not data:
                self.raw.clear()
                self.note.setText('No input. Check your microphone in Audio.')
        self.hold.setValue(min(self.hold.maximum(), int(self.elapsed)))
        if self.elapsed >= self.hold.maximum():
            self.advance(True)

    def advance(self, hit):
        self.hits += int(hit)
        self.index += 1
        if self.index < len(self.anchors):
            self.target()
            return
        self.stop()
        self.goal.setText(f'Finished     ·     {self.hits} of {self.index} targets reached')
        self.note.setText('Microphone stopped. Start again or try another vowel group.')

    def stop(self):
        self.timer.stop()
        if self.mic is not None:
            self.mic.stop()
            self.mic = None
        self.raw.clear()
        for control in (self.family, self.source, self.listen, self.steady):
            control.setEnabled(True)
        self.skip.setEnabled(False)
        self.start.setText('Start microphone')

    def done(self, result):
        self.stop()
        self.parent().stop_playback()
        super().done(result)


class Lab(QWidget):
    def __init__(self, profile=None, speech=None):
        super().__init__()
        self.speech = speech
        self.system_voice = SystemVoice()
        self.system_voice.on_error = self.playback_error
        self.playback_result = None
        self.profile_error = ''
        try:
            self.db = open_profile(profile if profile is not None else default_profile())
        except (OSError, sqlite3.Error):
            self.db = open_profile(':memory:')
            self.profile_error = 'Local profile unavailable. Changes last only for this session.'
        self.setWindowTitle('Voyelles  ·  French vowel practice')
        self.revision = version_label()
        self.resize(1100, 740)
        self.setStyleSheet(STYLE)
        self.setObjectName('lab')
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        mast = QFrame()
        mast.setObjectName('mast')
        nav = QHBoxLayout(mast)
        nav.setContentsMargins(20, 12, 18, 12)
        nav.setSpacing(9)
        outer.addWidget(mast)
        logo = QLabel()
        logo.setPixmap(icon('wave').pixmap(30,30))
        nav.addWidget(logo)
        brand = QLabel('Voyelles')
        brand.setObjectName('brand')
        nav.addWidget(brand)
        nav.addStretch()
        self.tabs = QTabBar()
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        for name in ('Practice', 'Calibration', 'Progress'):
            self.tabs.addTab(name)
        nav.addWidget(self.tabs)
        nav.addStretch()
        self.routine_dialog = None
        rail = Rail()
        activities = rail.column
        self.lesson = QPushButton('Start · tu / tout')
        self.lesson.setObjectName('start')
        self.lesson.setToolTip('Hear tu and tout, then hold just the vowel for chart feedback.')
        self.lesson.clicked.connect(self.start_lesson)
        self.pack_button = QPushButton('Minimal pairs')
        self.pack_button.clicked.connect(self.open_pack)
        self.routine_button = QPushButton('Daily routine')
        self.routine_button.clicked.connect(self.open_routine)
        self.more = QPushButton('Activities')
        menu = QMenu(self.more)
        menu.addAction('Live targets', self.open_game)
        menu.addAction('Consonants', self.open_voicing)
        menu.addAction('Connected speech', self.open_connected)
        menu.addAction('Pitch && rhythm', self.open_rhythm)
        self.more.setMenu(menu)
        self.practice_tools = (self.lesson, self.pack_button, self.routine_button, self.more)
        self.art_toggle = QCheckBox('Mouth position')
        self.art_toggle.setStyleSheet('font-size: 13px; color: #34566c;')
        self.art_toggle.setToolTip('Show how to position your tongue and lips.')
        self.audio_names = self.db.execute('SELECT input,output FROM audio_devices WHERE id=1').fetchone() or ('','')
        self.devices_button = QPushButton(icon('audio'), 'Audio')
        self.devices_button.clicked.connect(self.choose_devices)
        self.settings_button = QPushButton(icon('settings'), 'Settings')
        self.help_button = QPushButton(icon('help'), '')
        self.help_button.setAccessibleName('Help')
        self.help_button.setToolTip('Help and PDF guides · F1')
        self.help_shortcut = bind_help(self, self.help_topic)
        self.help_button.clicked.connect(self.help_shortcut.activated)
        for button in (self.devices_button, self.settings_button, self.help_button):
            policy = button.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            button.setSizePolicy(policy)
            button.setObjectName('utility')
            button.setIconSize(QSize(18,18))
            nav.addWidget(button)
        self.workspace = QWidget()
        self.pages = QStackedWidget()
        self.pages.setObjectName('pages')
        outer.addWidget(self.pages, 1)
        self.pages.addWidget(self.workspace)
        self.calibration_intro = QWidget()
        pause = QVBoxLayout(self.calibration_intro)
        note = QFrame()
        note.setObjectName('map')
        note.setFixedWidth(480)
        intro = QVBoxLayout(note)
        intro.setContentsMargins(28, 28, 28, 28)
        intro.setSpacing(16)
        intro.addWidget(styled_label('CALIBRATION', 'eyebrow'))
        intro.addWidget(styled_label('Your exercise is paused', 'promptTitle'))
        intro.addWidget(styled_label('Calibration records your own vowel targets. Starting it ends this set. '
                                     'Your saved scores will stay in Progress.', 'cue'))
        buttons = QHBoxLayout()
        resume = QPushButton('Resume practice')
        resume.clicked.connect(lambda: self.tabs.setCurrentIndex(0))
        buttons.addWidget(resume)
        start = QPushButton('Start calibration')
        start.setObjectName('primary')
        start.clicked.connect(self.toggle_calibration)
        buttons.addWidget(start)
        intro.addLayout(buttons)
        pause.addWidget(note, alignment=Qt.AlignCenter)
        self.pages.addWidget(self.calibration_intro)
        columns = QHBoxLayout(self.workspace)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(0)
        columns.addWidget(rail)
        layout = QVBoxLayout()
        columns.addLayout(layout, 1)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(13)
        self.budget_label = styled_label('', 'aside')
        self.budget_label.hide()
        layout.addWidget(self.budget_label)
        self.settings = QDialog(self)
        bind_help(self.settings, 'settings')
        self.settings.setWindowTitle('Voyelles · Settings')
        self.settings.resize(850, 465)
        panel = QVBoxLayout(self.settings)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        scroll.setWidget(content)
        panel.addWidget(scroll)
        done = QPushButton('Done')
        done.clicked.connect(self.settings.accept)
        panel.addWidget(done, alignment=Qt.AlignRight)
        options = QVBoxLayout(content)
        options.setSpacing(12)
        self.settings_button.clicked.connect(self.open_options)
        self.drill = None
        self.nasal = False
        self.workout = None
        self.steps = []
        self.pending_samples = []
        self.section = styled_label('EXERCISE', 'eyebrow')
        activities.addWidget(self.section)
        self.practice = QHBoxLayout()
        self.mode = Picker()
        self.mode.addItem('Free practice', '')
        for pair in PAIRS:
            self.mode.addItem(f'Drill   /{pair[0]}/  and  /{pair[1]}/', pair)
        self.mode.addItem('Lesson · tu / tout', 'intro')
        self.mode.addItem('Nasal vowels', 'nasal')
        self.mode.setAccessibleName('Exercise')
        activities.addWidget(self.mode)
        self.daily = QPushButton('Daily workout')
        self.daily.clicked.connect(self.toggle_workout)
        self.skip_activity = QPushButton('Skip activity')
        self.skip_activity.clicked.connect(lambda: self.end_workout(skip_activity=True))
        self.skip_activity.hide()
        self.weak = QPushButton('Weak spots')
        self.weak.setToolTip('Eight prompts based on listening and speaking results')
        self.weak.clicked.connect(lambda: self.toggle_workout(weak=True))
        self.map_title = QLabel('Vowel map')
        self.map_title.setObjectName('mapTitle')
        self.practice.addWidget(self.map_title)
        self.practice.addStretch()
        self.practice.addWidget(self.art_toggle)
        self.practice.addSpacing(10)
        self.source_label = QLabel('Guide')
        self.source_label.setObjectName('aside')
        self.practice.addWidget(self.source_label)
        self.source = Picker()
        self.source.addItems(['Personal', 'Male', 'Female'])
        self.practice.addWidget(self.source)
        self.reveal_source = QPushButton('Show guide')
        self.reveal_source.clicked.connect(lambda: self.target_toggles[self.source.currentText()].setChecked(True))
        self.practice.addWidget(self.reveal_source)
        self.calibrate = QPushButton('Calibrate')
        self.calibrate.clicked.connect(self.toggle_calibration)
        self.calibrate.setObjectName('primary')
        self.drill_panel = QWidget()
        controls = QVBoxLayout(self.drill_panel)
        self.progress = styled_label('', 'aside')
        controls.addWidget(self.progress)
        self.round_bar = QProgressBar()
        self.round_bar.setTextVisible(False)
        self.round_bar.setFixedHeight(5)
        self.round_bar.setStyleSheet('QProgressBar{background:#e3edf0;border:0;border-radius:2px;}'
                                     'QProgressBar::chunk{background:#118a80;border-radius:2px;}')
        controls.addWidget(self.round_bar)
        self.compare_label = styled_label('Compare sounds', 'caption')
        controls.addWidget(self.compare_label)
        controls.setContentsMargins(0, 0, 0, 0)
        self.pair_buttons = []
        for index in range(2):
            button = QPushButton()
            button.clicked.connect(lambda _, i=index: self.play_side(i))
            self.pair_buttons.append(button)
            controls.addWidget(button)
        self.advance = QPushButton('Next')
        self.advance.clicked.connect(self.next_round)
        activities.addWidget(self.drill_panel)
        self.drill_panel.hide()
        self.choice = Picker()
        for sound, words in WORDS.items():
            self.choice.addItem(f'/{sound}/   as in {words.split(" · ")[0]}', sound)
        self.prompt = Picker()
        self.sound_label = styled_label('Sound', 'caption')
        self.prompt_label = styled_label('Listen to', 'caption')
        for caption, box in ((self.sound_label,self.choice), (self.prompt_label,self.prompt)):
            activities.addWidget(caption)
            activities.addWidget(box)
            box.setAccessibleName(caption.text())
        for box in (self.mode, self.choice, self.prompt):
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(6)
            box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            box.currentIndexChanged.connect(lambda _, b=box: b.setToolTip(b.currentText()))
            box.setToolTip(box.currentText())
        self.howto = styled_label('', 'aside')
        activities.addWidget(self.howto)
        activities.addWidget(self.calibrate)
        self.tools_rule = divider()
        self.tools_title = styled_label('PRACTICE LIBRARY', 'eyebrow')
        activities.addSpacing(5)
        activities.addWidget(self.tools_rule)
        activities.addSpacing(5)
        activities.addWidget(self.tools_title)
        for button, glyph in ((self.lesson, 'play'), (self.pack_button, 'pairs'),
                              (self.routine_button, 'routine'), (self.daily, 'clock'),
                              (self.weak, 'focus'), (self.more, 'grid')):
            button.setIcon(icon(glyph, '#006c64' if button is self.lesson else '#42687d'))
            button.setIconSize(QSize(19,19))
            if button is not self.lesson:
                button.setObjectName('tool')
            activities.addWidget(button)
        activities.addWidget(self.skip_activity)
        self.heading = QWidget()
        headline = QHBoxLayout(self.heading)
        headline.setContentsMargins(0, 0, 0, 0)
        headline.setSpacing(15)
        self.phoneme = QLabel()
        self.phoneme.setObjectName('sound')
        self.phoneme.setAlignment(Qt.AlignCenter)
        self.phoneme.setFixedSize(78, 74)
        headline.addWidget(self.phoneme)
        title = QVBoxLayout()
        title.setSpacing(4)
        headline.addLayout(title, 1)
        self.goal = styled_label('', 'promptTitle')
        title.addWidget(self.goal)
        layout.addWidget(self.heading)
        self.heard_key = None
        self.listen = QPushButton(icon('play','#006c64'), 'Hear target')
        self.listen.setToolTip('Repeat the assigned prompt without scoring')
        self.listen.clicked.connect(self.play_target)
        self.audio_options = QHBoxLayout()
        self.voice_choice = Picker()
        self.voice_choice.addItem(speech.label if speech else 'System French voice', None)
        self.audio_options.addWidget(self.voice_choice, 1)
        self.load_clip = QPushButton('Choose WAV…')
        self.load_clip.clicked.connect(self.choose_clip)
        self.audio_options.addWidget(self.load_clip)
        self.clear_clip = QPushButton('Use voice')
        self.clear_clip.clicked.connect(self.use_voice)
        self.audio_options.addWidget(self.clear_clip)
        self.clips = {}
        self.personal = {}
        self.tip = styled_label('', 'cue')
        title.addWidget(self.tip)
        self.surface = QFrame()
        self.surface.setObjectName('map')
        map_area = QVBoxLayout(self.surface)
        map_area.setContentsMargins(16, 10, 16, 12)
        map_area.setSpacing(6)
        map_area.addLayout(self.practice)
        layout.addWidget(self.surface, 1)
        self.chart = Chart()
        self.chart.focus_contrast = True
        self.chart.centers = {(g, v): (a, b) for g,v,a,b in self.db.execute('SELECT * FROM guides')}
        guides = QHBoxLayout()
        options.addWidget(QLabel('<b>Chart</b> · Visibility is independent of scoring.'))
        options.addLayout(guides)
        visibility = dict(self.db.execute('SELECT category, visible FROM target_visibility'))
        self.target_toggles = {}
        for name, label, color in [('Male', 'Male · solid', COLORS['Male']),
                                   ('Female', 'Female · dashed', COLORS['Female']),
                                   ('Personal', 'My targets', '#007668')]:
            box = QCheckBox(label)
            box.setStyleSheet(f'color: {color}')
            box.setChecked(bool(visibility.get(name, True)))
            box.toggled.connect(lambda checked, key=name: self.toggle_target(key, checked))
            self.target_toggles[name] = box
            guides.addWidget(box)
        guides.addStretch()
        overview = QCheckBox('All vowels')
        overview.toggled.connect(self.show_overview)
        guides.addWidget(overview)
        self.trail_toggle = QCheckBox('Vowel trail')
        self.trail_toggle.setChecked(True)
        self.trail_toggle.toggled.connect(self.toggle_trail)
        guides.addWidget(self.trail_toggle)
        self.history_toggle = QCheckBox('Past attempts')
        self.history_toggle.setStyleSheet('color: #6d3cb4')
        self.history_toggle.setToolTip('Last ten scored attempts for this vowel and reference. Darker purple is newer.')
        self.history_toggle.toggled.connect(self.refresh_past)
        guides.addWidget(self.history_toggle)
        views = QHBoxLayout()
        map_area.addLayout(views, 1)
        views.addWidget(self.chart, 3)
        self.nasal_panel = NasalPractice(self)
        self.nasal_panel.hide()
        views.addWidget(self.nasal_panel, 1)
        self.blind_card = QWidget()
        self.blind_card.setStyleSheet('background: #edf5f4; border-radius: 10px')
        card = QVBoxLayout(self.blind_card)
        card.addStretch()
        self.blind_question = QLabel()
        self.blind_question.setAlignment(Qt.AlignCenter)
        self.blind_question.setStyleSheet('font-size: 26px; font-weight: bold; color: #006c64')
        card.addWidget(self.blind_question)
        answers = QHBoxLayout()
        card.addLayout(answers)
        answers.addStretch()
        self.answers = []
        for index in range(2):
            button = QPushButton()
            button.setStyleSheet('font-size: 24px; padding: 18px 32px; background: white')
            button.clicked.connect(lambda _, i=index: self.play_side(i))
            answers.addWidget(button)
            self.answers.append(button)
        answers.addStretch()
        card.addStretch()
        views.addWidget(self.blind_card, 1)
        self.blind_card.hide()
        self.art = Articulation()
        views.addWidget(self.art, 1)
        self.art_toggle.setChecked(bool(visibility.get('Articulation', False)))
        self.art.setVisible(self.art_toggle.isChecked())
        self.art_toggle.toggled.connect(self.toggle_articulation)
        adjust = QHBoxLayout()
        options.addLayout(adjust)
        options.addWidget(QLabel('<b>Voice, target recording and calibration takes</b>'))
        options.addLayout(self.audio_options)
        daily_options = QHBoxLayout()
        options.addWidget(QLabel('<b>Daily workout</b> · Duration and mastery criteria'))
        options.addLayout(daily_options)
        stored = self.db.execute('SELECT minutes,threshold,streak FROM workout_options WHERE id=1').fetchone()
        self.parameters = []
        for label, value, low, high in zip(('Minutes', 'Mastery %', 'Successes'), stored or (10,80,3),
                                           (3,50,1), (60,100,10)):
            spin = QSpinBox()
            spin.setRange(low, high)
            spin.setValue(value)
            daily_options.addWidget(QLabel(label))
            daily_options.addWidget(spin)
            self.parameters.append(spin)
            spin.valueChanged.connect(self.save_parameters)
        self.edit_label = QLabel()
        adjust.addWidget(self.edit_label)
        self.group = Picker()
        self.group.addItems(list(TARGETS))
        adjust.addWidget(self.group)
        self.formants = []
        for label, low, high, step in [('F1', 220, 1000, 5), ('F2', 600, 3500, 25)]:
            spin = QSpinBox()
            spin.setRange(low, high)
            spin.setSingleStep(step)
            spin.setPrefix(label+'  ')
            spin.setSuffix(' Hz')
            spin.valueChanged.connect(self.move_target)
            adjust.addWidget(spin)
            self.formants.append(spin)
        reset_target = QPushButton('Reset target')
        reset_target.clicked.connect(self.restore_target)
        adjust.addWidget(reset_target)
        self.group.currentIndexChanged.connect(self.load_target)
        self.reset_target = reset_target
        self.legend = QLabel()
        self.legend_default = ''
        self.legend.setWordWrap(True)
        self.legend.setObjectName('legend')
        map_area.addWidget(self.legend)
        self.status = QLabel()
        self.status.setObjectName('coach')
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(58)
        layout.addWidget(self.status)
        for title, action, attr in [('Record 2 s', self.record, 'rec'),
                                    ('Replay me', self.replay, 'play'),
                                    ('Save sample', self.save, 'save_button')]:
            button = QPushButton(title)
            button.clicked.connect(action)
            setattr(self, attr, button)
        self.skip = QPushButton('Skip')
        self.skip.clicked.connect(self.skip_round)
        self.skip.hide()
        self.rec.setIcon(icon('record', '#ffffff'))
        self.play.setIcon(icon('replay'))
        self.advance.setIcon(icon('next', '#ffffff'))
        self.advance.hide()
        for button in (self.rec, self.advance, self.save_button):
            button.setObjectName('primary')
        self.dock = Dock([self.listen, self.rec, self.play], [self.save_button, self.skip, self.advance])
        layout.addWidget(self.dock)
        self.references = QWidget()
        references = QVBoxLayout(self.references)
        references.setContentsMargins(0, 0, 0, 0)
        activities.addWidget(self.references)
        activities.addStretch()
        self.counts = styled_label('', 'aside')
        references.addWidget(self.counts, 1)
        self.attempts = Picker()
        for count in (3, 5):
            self.attempts.addItem(f'Average {count}', count)
        self.audio_options.addWidget(self.attempts)
        self.redo = QPushButton()
        self.redo.clicked.connect(lambda: self.begin_calibration([self.choice.currentData()]))
        references.addWidget(self.redo)
        self.sample_play = QPushButton('Hear latest')
        self.sample_play.clicked.connect(lambda: self.play_pcm(*self.personal[self.choice.currentData()]))
        references.addWidget(self.sample_play)
        self.remove = QPushButton('Clear vowel')
        self.remove.clicked.connect(self.clear_samples)
        references.addWidget(self.remove)
        shortcuts = QLabel('F1 Help. Ctrl/⌘ + 1–3 tabs, D audio, T first lesson, R hear target, E record, M replay me, '
                           'S accept or save, N next, K skip. Use 1–3 alone for listening answers.')
        shortcuts.setWordWrap(True)
        options.addWidget(shortcuts)
        options.addStretch()
        filename = self.db.execute('PRAGMA database_list').fetchone()[2]
        profile_label = QLabel('Local profile  ·  ' + (filename or 'In memory only'))
        profile_label.setTextFormat(Qt.PlainText)
        profile_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        profile_label.setWordWrap(True)
        options.addWidget(profile_label)
        revision = QLabel(self.revision)
        revision.setTextFormat(Qt.PlainText)
        revision.setTextInteractionFlags(Qt.TextSelectableByMouse)
        options.addWidget(revision)
        if self.profile_error:
            outer.addWidget(QLabel(self.profile_error))
        self.history = QTabWidget()
        self.history.tabBar().setElideMode(Qt.ElideNone)
        self.history.tabBar().setStyleSheet('QTabBar::tab { min-width: 120px; padding: 8px 12px; }')
        self.progress_page = QWidget()
        progress_layout = QVBoxLayout(self.progress_page)
        progress_layout.setContentsMargins(20, 15, 20, 20)
        progress_layout.addWidget(self.history)
        self.pages.addWidget(self.progress_page)
        overview_page = QWidget()
        self.history.addTab(overview_page, 'Summary')
        self.clouds = Clouds(self.db, Chart(), dict.fromkeys((*FAMILIES, *PAIRS)))
        self.matrix = Confusions(self.db, SPELLING)
        self.history.addTab(self.clouds, 'Vowel clouds')
        self.history.addTab(self.matrix, 'Confusion matrix')
        self.dashboard = routine.Dashboard(self.db)
        self.history.addTab(self.dashboard, 'Routine')
        history = QVBoxLayout(overview_page)
        history.setSpacing(13)
        summaries = QHBoxLayout()
        history.addLayout(summaries)
        self.summary, self.daily_history, self.pack_progress = (styled_label('', 'cue') for _ in range(3))
        for name, value in [('FIRST TRIES', self.summary), ('WORKOUTS', self.daily_history),
                            ('MINIMAL PAIRS', self.pack_progress)]:
            panel = QFrame()
            panel.setObjectName('metric')
            metric = QVBoxLayout(panel)
            metric.setContentsMargins(14, 13, 14, 13)
            metric.addWidget(styled_label(name, 'eyebrow'))
            metric.addWidget(value, 1, Qt.AlignTop)
            summaries.addWidget(panel, 1)
            if value is self.pack_progress:
                pack_metric = metric
        self.results = QTableWidget(0, 6)
        self.results.setHorizontalHeaderLabels(['Date','Reference','Vowel','First tries','Matched','Closest misses'])
        self.results.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.results.verticalHeader().hide()
        self.results.setEditTriggers(QTableWidget.NoEditTriggers)
        self.results.setAlternatingRowColors(True)
        self.review_words = QPushButton('Review words')
        self.review_words.clicked.connect(lambda: self.open_pack(review=True))
        pack_metric.addWidget(self.review_words, alignment=Qt.AlignLeft)
        history.addWidget(styled_label('Guided drills and nasal identification', 'mapTitle'))
        history.addWidget(self.results, 1)
        self.empty = styled_label('Choose Start · tu / tout in Practice to record your first two vowels. '
                                  'Your first clear attempt at each word will appear here.', 'cue')
        self.empty.setAlignment(Qt.AlignCenter)
        history.addWidget(self.empty, 1)
        scoring_note = QLabel('Only the first clear reading per drill round counts. Uncertain readings and retries are excluded.')
        scoring_note.setWordWrap(True)
        history.addWidget(scoring_note)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.audio = self.output = None
        self.hints = []
        self.voice = None
        self.choice.currentIndexChanged.connect(self.change_sound)
        self.prompt.currentIndexChanged.connect(self.reset)
        self.mode.currentIndexChanged.connect(self.start_drill)
        stored_source = self.db.execute('SELECT source FROM comparison_preference WHERE id=1').fetchone()
        self.preferred_source = stored_source[0] if stored_source else None
        self.reload_samples()
        self.source.currentIndexChanged.connect(self.change_source)
        self.change_sound()
        self.tabs.currentChanged.connect(self.switch_page)
        self.active_page = 0
        self.switch_page(0)
        for index in range(3):
            shortcut = QShortcut(f'Ctrl+{index+1}', self)
            shortcut.activated.connect(lambda i=index: self.tabs.setCurrentIndex(i) if self.tabs.isEnabled() else None)
        for button, key in ((self.listen, 'R'), (self.rec, 'E'), (self.play, 'M'),
                            (self.save_button, 'S'), (self.devices_button, 'D'), (self.lesson, 'T'),
                            (self.advance, 'N'), (self.skip, 'K')):
            shortcut = QShortcut('Ctrl+' + key, self)
            shortcut.activated.connect(lambda b=button: b.click() if b.isVisible() and b.isEnabled() else None)
            button.setToolTip(f'{button.text()} · Ctrl/⌘ + {key}')
        for index in range(3):
            shortcut = QShortcut(str(index + 1), self)
            shortcut.activated.connect(lambda i=index: self.choose_answer(i))
        self.show_targets()
        if not stored_source and not self.personal and not self.db.execute(
                'SELECT 1 FROM audio_devices UNION ALL SELECT 1 FROM drill_counts '
                'UNION ALL SELECT 1 FROM listening_progress UNION ALL SELECT 1 FROM workout_scores LIMIT 1').fetchone():
            self.status.setText('New here? Check Audio, then choose Start · tu / tout for a two-word lesson.')
        if not self.personal and not stored_source:
            self.lesson.setFocus()

    def help_topic(self):
        if self.tabs.currentIndex() == 2:
            return 'progress'
        if self.tabs.currentIndex() == 1:
            return 'calibrate'
        if self.workout:
            return 'daily'
        if self.nasal:
            return 'nasal'
        if self.mode.currentData() == 'intro':
            return 'lesson'
        return 'practice' if self.drill else 'start'

    def choose_answer(self, index):
        buttons = self.nasal_panel.buttons if self.nasal else self.answers
        if index < len(buttons) and buttons[index].isVisible() and buttons[index].isEnabled():
            buttons[index].click()

    def focusNextPrevChild(self, forward):
        # The default macOS focus policy can omit every practice button.
        if sys.platform == 'darwin' and QApplication.styleHints().tabFocusBehavior() != Qt.TabFocusAllControls:
            start = self.focusWidget() or self
            widget = start
            while True:
                widget = widget.nextInFocusChain() if forward else widget.previousInFocusChain()
                if widget is start:
                    break
                if widget.isVisible() and widget.isEnabled() and widget.focusPolicy() & Qt.TabFocus:
                    widget.setFocus(Qt.TabFocusReason if forward else Qt.BacktabFocusReason)
                    return True
        return super().focusNextPrevChild(forward)

    def start_lesson(self):
        index = self.mode.findData('intro')
        if self.mode.currentIndex() == index:
            self.start_drill()
        else:
            self.mode.setCurrentIndex(index)
        self.rec.setFocus()

    def open_routine(self):
        self.stop_playback()
        if self.nasal:
            self.mode.setCurrentIndex(0)
        dialog = self.routine_dialog = routine.Routine(self, TargetGame)
        dialog.finished.connect(self.close_routine)
        dialog.open()

    def close_routine(self):
        self.routine_dialog.deleteLater()
        self.routine_dialog = None

    def open_connected(self):
        self.stop_playback()
        dialog = ConnectedDialog(self)
        dialog.exec_()
        dialog.deleteLater()

    def open_voicing(self):
        self.stop_playback()
        dialog = VoicingDialog(self)
        dialog.exec_()
        dialog.deleteLater()

    def open_rhythm(self, *, sentence="", take=None):
        self.stop_playback()
        dialog = RhythmDialog(self)
        dialog.text.setText(sentence)
        if take is not None and dialog.accept_audio(1, *take):
            dialog.note.setText('Your take is ready. Generate a reference or open a WAV, then choose Reference → Me.')
        dialog.exec_()
        dialog.deleteLater()

    def open_pack(self, *, review=False):
        self.stop_playback()
        dialog = PackBrowser(self)
        if review and dialog.groups:
            dialog.begin(False)
        dialog.exec_()
        dialog.deleteLater()
        if self.tabs.currentIndex() == 2:
            self.show_history()

    def open_game(self):
        self.stop_playback()
        dialog = TargetGame(self)
        dialog.exec_()
        dialog.deleteLater()

    def choose_devices(self):
        self.stop_playback()
        dialog = devices.DeviceDialog(self, self.audio_names)
        previous = self.audio_names
        def test_output():
            self.audio_names = dialog.names()
            def report(ok):
                if not ok:
                    dialog.message.setText('French voice unavailable. Check your output and French voice in Settings, then retry.')
            self.request_playback('Bonjour', report, literal=True)
        dialog.test_output.clicked.connect(test_output)
        accepted = dialog.exec_()
        self.stop_playback()
        self.audio_names = dialog.names() if accepted else previous
        if accepted:
            self.write_profile([('INSERT OR REPLACE INTO audio_devices VALUES(1,?,?)', self.audio_names)])
        dialog.deleteLater()

    def save_parameters(self):
        self.write_profile([('INSERT OR REPLACE INTO workout_options VALUES(1,?,?,?)',
                             tuple(spin.value() for spin in self.parameters))])

    def refresh_past(self):
        self.chart.past = []
        if self.history_toggle.isChecked() and self.tabs.currentIndex() == 0:
            self.chart.past = self.db.execute("""SELECT f1,f2 FROM vowel_attempts
                WHERE skill='Speak' AND target=? AND source=? AND f1 IS NOT NULL
                ORDER BY id DESC LIMIT 10""", (self.choice.currentData(), self.source.currentText())).fetchall()[::-1]
        self.chart.update()

    def toggle_workout(self, weak=False, listen_only=False):
        if self.workout:
            self.end_workout()
            return
        parameters = [s.value() for s in self.parameters]
        self.workout = (vowel_workout.weak_plan(self.db, PAIRS, *parameters[1:]) if weak else
                        vowel_workout.plan(self.db, PAIRS, *parameters))
        if listen_only:
            self.workout = [item for item in self.workout if item.skill == 'Listen']
        self.weak.hide()
        for button in self.practice_tools:
            button.hide()
        self.session_id = datetime.now().isoformat(timespec='microseconds')
        previous = self.db.execute("""SELECT 1.0*sum(hits)/sum(total) FROM workout_scores
            GROUP BY session ORDER BY session DESC LIMIT 1""").fetchone()
        self.previous_score = previous[0] if previous else None
        self.scores = []
        self.skips = 0
        self.round_number = 0
        self.settings_button.setEnabled(False)
        self.tabs.setEnabled(False)
        self.mode.hide()
        routine_step = self.routine_dialog is not None and self.routine_dialog.in_lab
        self.daily.setText('Finish activity' if routine_step else 'End workout')
        self.skip_activity.setVisible(routine_step)
        self.source.setEnabled(False)
        self.source.blockSignals(True)
        self.daily_round()

    def daily_round(self):
        current = self.workout[self.round_number]
        self.answered = False
        self.drill = Drill(current.pair)
        self.drill.rounds = [(current.target, current.words)]
        self.chart.family = current.pair
        self.refresh_family()
        listening = current.skill == 'Listen'
        blind = listening or current.phase == 'Assessment'
        self.settings_button.hide()
        if not blind:
            self.blind_card.hide()
        self.art_toggle.setVisible(not blind)
        self.art.setVisible(not blind and self.art_toggle.isChecked())
        self.chart.setVisible(not blind)
        self.legend.setVisible(not blind)
        self.source.setVisible(not listening)
        self.show_targets()
        self.source_label.setVisible(not listening)
        self.choice.hide()
        self.prompt.hide()
        self.goal.setVisible(not blind)
        self.drill_panel.show()
        self.advance.show()
        self.skip.show()
        self.rec.setVisible(not listening)
        self.play.setVisible(not listening)
        self.show_round(autoplay=False)
        self.progress.setText(f'{current.phase} · {current.skill}\nPrompt {self.round_number+1} of {len(self.workout)}')
        self.round_bar.setRange(0, len(self.workout))
        self.round_bar.setValue(self.round_number+1)
        self.advance.setText('Finish' if self.round_number+1 == len(self.workout) else 'Next')
        for button, answer, v in zip(self.pair_buttons, self.answers, current.pair):
            button.setEnabled(True)
            button.setVisible(not blind)
            answer.setVisible(listening)
            answer.setEnabled(False)
            answer.setText(current.words[v])
        if listening:
            self.blind_question.setText('Which word did you hear?')
            self.status.setText('Choose one of the two words above. Replay target repeats the prompt.')
        elif blind:
            self.blind_question.setText(f'Hold the vowel in « {current.words[current.target]} »')
        self.tip.setVisible(not blind)
        self.present_task()
        self.blind_card.setVisible(blind)
        self.play_target()

    def score_workout(self, heard):
        current = self.workout[self.round_number]
        if self.answered or (current.skill == 'Listen' and not self.answers[0].isEnabled()):
            return
        if heard is None:
            if current.phase == 'Assessment' or self.chart.point is None:
                self.status.setText('No clear match. Try again or skip this prompt.')
            else:
                self.status.setText(compare(self.comparison(), self.chart.point, current.target, self.source.currentText()))
            return
        hit = heard == current.target
        self.scores.append((current, hit))
        self.answered = True
        self.skip.setEnabled(False)
        self.rec.setEnabled(False)
        self.advance.setEnabled(True)
        self.advance.setFocus()
        for button in self.pair_buttons + self.answers:
            button.setEnabled(False)
        if current.phase == 'Assessment':
            self.status.setText('Answer recorded. Continue to see your results at the end.')
        elif current.skill == 'Listen':
            word = current.words[current.target]
            self.status.setText(('Correct. ' if hit else 'You heard ') + f'« {word} »  /{current.target}/')
        else:
            self.status.setText(compare(self.comparison(), self.chart.point, current.target, self.source.currentText()))
        self.write_profile([("""INSERT INTO workout_scores VALUES(?,?,?,?,?,1)
            ON CONFLICT(session,skill,pair) DO UPDATE SET hits=hits+excluded.hits,total=total+1""",
            (self.session_id, self.session_id[:10], current.skill, current.pair, hit)),
            vowel_workout.attempt(current.skill, current.target, heard,
                                  self.source.currentText() if current.skill == 'Speak' else '',
                                  self.chart.point if current.skill == 'Speak' else None)])

    def end_workout(self, *, skip_activity=False):
        self.skip_activity.hide()
        self.workout = None
        self.blind_card.hide()
        self.source.blockSignals(False)
        self.tabs.setEnabled(True)
        self.settings_button.setEnabled(True)
        self.daily.setText('Daily workout')
        self.weak.show()
        for button in self.practice_tools:
            button.show()
        for widget in (self.chart, self.tip, self.legend, self.rec, self.play, self.settings_button,
                       self.art_toggle, self.mode, self.source, self.source_label):
            widget.show()
        self.art.setVisible(self.art_toggle.isChecked())
        self.source.setEnabled(True)
        for button in self.pair_buttons:
            button.setEnabled(True)
            button.show()
        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(0)
        self.mode.blockSignals(False)
        self.start_drill()
        summary = vowel_workout.report(self.scores, self.previous_score)
        self.status.setText(summary + (f'  ·  Skipped {self.skips}' if self.skips else ''))

        if self.routine_dialog is not None and self.routine_dialog.in_lab:
            self.routine_dialog.returned(self.scores, skip=skip_activity)

    def open_options(self):
        if self.voice_choice.count() == 1:
            options = self.speech.voices() if self.speech else self.system_voice.voices()
            for key, label in options.items():
                self.voice_choice.addItem(label, key)
        self.settings.open()

    def toggle_articulation(self, enabled):
        self.art.setVisible(enabled)
        self.write_profile([('INSERT OR REPLACE INTO target_visibility VALUES(?,?)',
                             ('Articulation', enabled))])

    def present_task(self):
        """Group controls by the current task, keeping the target and actions in place."""
        calibration = self.tabs.currentIndex() == 1
        current = self.workout[self.round_number] if self.workout else None
        blind = current is not None and (current.skill == 'Listen' or current.phase == 'Assessment')
        oral = not (blind or self.nasal)
        self.lesson.setText('Restart · tu / tout' if self.mode.currentData() == 'intro' else 'Start · tu / tout')
        self.section.setText('CALIBRATION' if calibration else 'WORKOUT' if self.workout else 'EXERCISE')
        self.sound_label.setVisible(not self.choice.isHidden())
        self.prompt_label.setVisible(not self.prompt.isHidden())
        self.heading.setVisible(oral)
        self.goal.setVisible(oral)
        self.map_title.setVisible(oral)
        self.tools_title.setVisible(not calibration and not self.workout)
        self.tools_rule.setVisible(not calibration and not self.workout)
        self.compare_label.setVisible(not blind)
        self.howto.setVisible(calibration or bool(self.workout))
        if calibration:
            sound = self.choice.currentData()
            example = WORDS[sound].split(' · ')[0]
            timing = (f'<b>/{sound}/ as in <i>{example}</i></b><br>'
                      'Start the vowel <b>before</b> pressing Record. '
                      'Hold it steady for the full <b>2 seconds</b>, until you see “You can stop”.')
            if self.steps:
                count = len(self.pending_samples)
                total = self.attempts.currentData()
                timing += (f'<p><b>/{sound}/ · {count} of {total} accepted</b><br>'
                           f'On take {total}, choose <b>Save average</b> to keep all {total}. '
                           'Exiting early discards this unfinished set.</p>')
            self.howto.setText(timing)
        elif self.workout:
            self.howto.setText('Choose the word you hear. Use 1 or 2 to answer.' if self.workout[self.round_number].skill == 'Listen'
                               else 'Listen, then record only the vowel in the word.')
        if oral:
            sound = self.choice.currentData()
            self.phoneme.setText(f'/{sound}/')
            if self.steps:
                position = self.calibration_count - len(self.steps) + 1
                text = f'Vowel {position} of {self.calibration_count}   ·   Take {len(self.pending_samples)+1} of {self.attempts.currentData()}'
            elif calibration:
                text = 'Your reference' + '   ·   ' + WORDS[sound].split(' · ')[0]
            elif self.drill:
                text = self.drill.rounds[self.drill.index][1][sound]
            elif self.whole_prompt():
                text = self.prompt.currentData()
            else:
                text = '   ·   '.join(WORDS[sound].split(' · ')[:3])
            self.goal.setText(text)
        self.dock.arrange()

    def switch_page(self, index):
        self.stop_playback()
        for button in self.practice_tools:
            button.setVisible(index == 0)
        paused = index == 1 and (self.drill or self.nasal) and not self.steps
        self.pages.setCurrentWidget(self.progress_page if index == 2 else
                                    self.calibration_intro if paused else self.workspace)
        self.settings_button.setVisible(index != 2)
        self.devices_button.setVisible(index != 2)
        self.art_toggle.setVisible(index != 2)
        if paused:
            return
        if index == 2:
            self.show_history()
            return
        if index == 0 and self.nasal:
            self.present_task()
            self.art_toggle.hide()
            self.settings_button.hide()
            return
        calibration = index == 1
        changed = index != self.active_page
        self.active_page = index
        if calibration and changed:
            family = self.chart.family
            self.mode.setCurrentIndex(0)
            self.chart.family = family
            self.refresh_family()
            self.prompt.setCurrentIndex(0)
        self.mode.setVisible(not calibration)
        self.daily.setVisible(not calibration)
        self.weak.setVisible(not calibration)
        self.source_label.setVisible(not calibration)
        self.source.setVisible(not calibration)
        self.show_targets()
        self.references.setVisible(calibration)
        self.calibrate.setVisible(calibration)
        self.prompt.setVisible(not calibration and not self.drill)
        self.save_button.setVisible(calibration)
        self.present_task()
        if calibration and changed:
            self.status.setText('Choose Calibrate for a guided series, or record just one vowel and choose Save sample.')
        elif changed:
            self.reset()

    def show_history(self):
        self.clouds.refresh()
        self.matrix.refresh()
        self.dashboard.refresh()
        scores = self.db.execute("""SELECT skill,sum(hits),sum(total) FROM workout_scores
                                    GROUP BY skill ORDER BY skill""").fetchall()
        self.daily_history.setText('\n'.join(
            f'{skill} {hits}/{total} ({hits/total:.0%})' for skill,hits,total in scores) if scores else '')
        for skill in ('Listen', 'Speak'):
            top = self.db.execute("""SELECT target,heard,count(*) FROM
                (SELECT target,heard FROM vowel_attempts WHERE skill=? ORDER BY id DESC LIMIT 50)
                WHERE target<>heard GROUP BY target,heard HAVING count(*) >= 2
                ORDER BY count(*) DESC LIMIT 2""", (skill,)).fetchall()
            if top:
                self.daily_history.setText(self.daily_history.text() + f'\n{skill} · Recent confusions   ' +
                    '     '.join(f'/{t}/ → /{h}/ ×{n}' for t,h,n in top))
        if 'Recent confusions' in self.daily_history.text():
            self.daily_history.setText(self.daily_history.text() + '\nTry Weak spots in Practice to revisit these contrasts.')
        if not self.daily_history.text():
            self.daily_history.setText('Try a daily workout to track listening and speaking.')
        rows = self.db.execute("""SELECT day,source,target,sum(attempts),
            sum(CASE WHEN target=heard THEN attempts ELSE 0 END),
            group_concat(CASE WHEN target<>heard THEN '/'||heard||'/ ×'||attempts END, '  ')
            FROM drill_counts GROUP BY day,source,target ORDER BY day DESC,source,target""").fetchall()
        self.results.setRowCount(len(rows))
        self.results.setVisible(bool(rows))
        self.empty.setVisible(not rows)
        for row, (day, source, target, total, hits, misses) in enumerate(rows):
            for col, value in enumerate((day, source, f'/{target}/', str(total),
                                         f'{hits/total:.0%}', misses or '—')):
                item = QTableWidgetItem(value)
                item.setTextAlignment(Qt.AlignCenter)
                self.results.setItem(row, col, item)
        self.results.resizeRowsToContents()
        totals = []
        for nasal, title in ((False, 'Oral vowel matches'), (True, 'Nasal listening')):
            subset = [r for r in rows if (r[1] == 'Nasal listening') == nasal]
            count = sum(r[3] for r in subset)
            if count:
                hits = sum(r[4] for r in subset)
                totals.append(f'{title}   {hits}/{count} ({hits/count:.0%})')
        self.summary.setText('\n'.join(totals) or 'No guided drill or nasal identification results yet.')
        words, attempts, hits, due = self.db.execute("""
            SELECT count(DISTINCT word), coalesce(sum(attempts),0), coalesce(sum(hits),0),
                   count(DISTINCT CASE WHEN due <= CAST(strftime('%s','now') AS INTEGER) THEN word END)
            FROM listening_progress""").fetchone()
        practiced = '1 word' if words == 1 else f'{words} words'
        scheduled = '1 word' if due == 1 else f'{due} words'
        self.pack_progress.setText(f'{practiced} practiced\n{hits}/{attempts} correct   ·   {scheduled} due'
                                   if attempts else 'Identify a word in Minimal pairs to start your review list.')
        self.review_words.setVisible(bool(attempts))

    def comparison(self):
        group = self.source.currentText()
        if group == 'Personal':
            return {v: self.chart.anchors[v] for v in self.chart.family if v in self.chart.anchors}
        return {v: np.array(self.chart.center(group, v)) for v in self.chart.family}

    def show_overview(self, enabled):
        self.chart.overview = enabled
        self.show_targets()

    def change_source(self):
        self.preferred_source = self.source.currentText()
        self.write_profile([('INSERT OR REPLACE INTO comparison_preference VALUES(1,?)', (self.preferred_source,))])
        self.show_targets()
        if self.drill:
            self.start_drill()
        else:
            self.reset()

    def toggle_calibration(self):
        if self.steps:
            self.end_calibration()
            return
        family = self.chart.family
        self.begin_calibration([v for v in family if v not in self.personal] or list(family))

    def begin_calibration(self, vowels):
        self.steps = vowels
        self.calibration_count = len(vowels)
        self.tabs.setCurrentIndex(1)
        if self.pages.currentWidget() is self.calibration_intro:
            self.switch_page(1)
        self.tabs.setEnabled(False)
        self.mode.setCurrentIndex(0)
        self.mode.setEnabled(False)
        self.source.setEnabled(False)
        self.calibrate.setText('Exit calibration')
        self.calibration_step()

    def guide_take(self, action, instruction):
        """Use the feedback bar above the recording controls for the next action."""
        take = f'Take {len(self.pending_samples)+1} of {self.attempts.currentData()}   ·   ' if self.steps else ''
        self.status.setText(f'<b>{take}{action}</b><br>{instruction}')

    def calibration_step(self, saved=''):
        self.skip.show()
        pending = len(self.pending_samples)
        self.skip.setText(f'Skip vowel · discard {pending}' if pending else 'Skip vowel')
        sound = self.steps[0]
        self.choice.setCurrentIndex(self.choice.findData(sound))
        self.prompt.setCurrentIndex(0)
        self.references.hide()
        self.choice.hide()
        self.choice.setEnabled(False)
        self.prompt.setEnabled(False)
        self.reset()
        last = len(self.pending_samples)+1 == self.attempts.currentData()
        self.save_button.setText('Save average' if last else 'Accept take')
        self.save_button.setToolTip(f'{self.save_button.text()} · Ctrl/⌘ + S')
        if saved:
            self.guide_take(f'Start /{sound}/, then press Record', saved)
        self.rec.setFocus()

    def end_calibration(self):
        self.skip.setText('Skip')
        self.skip.hide()
        cancelled = bool(self.steps)
        self.steps.clear()
        self.pending_samples.clear()
        self.tabs.setEnabled(True)
        self.references.show()
        self.choice.show()
        for control in (self.choice, self.prompt, self.mode, self.source):
            control.setEnabled(True)
        self.refresh_family()
        self.save_button.setText('Save sample')
        self.save_button.setToolTip('Save sample · Ctrl/⌘ + S')
        self.reset()
        issue = calibration_issue(self.chart.anchors, self.chart.family)
        if cancelled:
            self.status.setText('Calibration stopped. Completed vowels are saved. The unfinished vowel is unchanged.')
            return
        if not issue:
            self.source.setCurrentText('Personal')
        self.status.setText(issue or 'Calibration complete. Open Practice and choose a guided drill.')

    def toggle_trail(self, enabled):
        self.chart.show_trail = enabled
        self.chart.update()

    def reload_samples(self):
        self.personal.clear()
        self.chart.anchors.clear()
        self.sample_counts = {}
        for v in WORDS:
            rows = self.db.execute('SELECT f1,f2,rate,audio FROM samples WHERE vowel=? ORDER BY id DESC',
                                   (v,)).fetchall()
            self.sample_counts[v] = len(rows)
            if rows:
                self.chart.anchors[v] = np.mean([row[:2] for row in rows], axis=0)
                self.personal[v] = (microphone_format(rows[0][2]), rows[0][3])
        self.refresh_family()
        self.reference_controls()
        self.chart.update()

    def refresh_family(self):
        family = self.chart.family
        counts = [f'{"✓" if v in self.personal else "○"} /{v}/ ×{self.sample_counts[v]}' for v in family]
        ready = not calibration_issue(self.chart.anchors, family)
        self.source.model().item(0).setEnabled(ready)
        source = self.preferred_source or 'Personal'
        blocked = self.source.blockSignals(True)
        self.source.setCurrentText('Male' if source == 'Personal' and not ready else source)
        self.source.blockSignals(blocked)
        self.show_targets()
        self.counts.setText(('Ready' if ready else 'Saved takes') + '\n' + '\n'.join(counts))
        if not self.steps:
            self.calibrate.setText('Redo group' if all(v in self.personal for v in family) else 'Calibrate')

    def reference_controls(self):
        available = self.choice.currentData() in self.personal and not self.timer.isActive()
        self.redo.setText(f'Redo /{self.choice.currentData()}/')
        self.redo.setEnabled(not self.steps and not self.timer.isActive() and self.drill is None)
        self.attempts.setEnabled(not self.steps and not self.timer.isActive())
        self.sample_play.setEnabled(available)
        self.remove.setEnabled(available and self.drill is None and not self.steps)

    def clear_samples(self):
        sound = self.choice.currentData()
        if QMessageBox.question(self, 'Clear calibration', f'Delete all saved recordings and measurements for /{sound}/?',
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        if self.write_profile([('DELETE FROM samples WHERE vowel=?', (sound,))]):
            self.reset()
            self.reload_samples()
            self.status.setText(f'Cleared saved samples for /{sound}/.')

    def write_profile(self, statements):
        try:
            with self.db:
                for sql, values in statements:
                    self.db.execute(sql, values)
        except sqlite3.Error as error:
            self.status.setText(f'Could not update local calibration. {error}')
            return False
        return True

    def start_drill(self):
        pair = self.mode.currentData()
        if self.nasal or pair == 'nasal':
            self.nasal = pair == 'nasal'
            if not self.nasal:
                self.nasal_panel.hide()
            for control in (self.chart, self.art_toggle, self.legend, self.tip, self.source_label,
                            self.source, self.settings_button, self.daily, self.weak):
                control.setVisible(not self.nasal)
            self.art.setVisible(not self.nasal and self.art_toggle.isChecked())
            self.rec.show()
            self.play.show()
            self.rec.setEnabled(True)
            if self.nasal:
                self.drill = None
                for control in (self.prompt, self.choice, self.drill_panel, self.goal, self.save_button):
                    control.hide()
                self.skip.show()
                self.advance.show()
                self.reveal_source.hide()
                self.nasal_panel.start()
                self.present_task()
                self.nasal_panel.show()
                return
        if pair == 'intro':
            pair = 'yu'
            self.drill = Drill(pair)
            self.drill.rounds = [(sound, {'y': 'tu', 'u': 'tout'}) for sound in pair]
        else:
            self.drill = Drill(pair) if pair else None
        if not self.steps:
            if pair:
                self.chart.family = 'iyu' if pair in ('yu','iy','iu') else pair
            else:
                self.chart.family = next(f for f in FAMILIES if self.choice.currentData() in f)
            self.refresh_family()
        self.drill_panel.setVisible(bool(pair))
        self.advance.setVisible(bool(pair))
        self.skip.setVisible(bool(pair))
        self.goal.setVisible(bool(pair) or self.tabs.currentIndex() == 1)
        self.prompt.setVisible(not pair and self.tabs.currentIndex() == 0)
        self.choice.setVisible(not pair)
        self.save_button.setVisible(self.tabs.currentIndex() == 1)
        self.choice.setEnabled(not pair)
        self.prompt.setEnabled(not pair)
        self.show_round()

    def show_round(self, autoplay=True):
        if self.drill:
            sound, words = self.drill.rounds[self.drill.index]
            self.choice.setCurrentIndex(self.choice.findData(sound))
            self.prompt.setCurrentIndex(self.prompt.findData(words[sound]))
            for button, v in zip(self.pair_buttons, self.drill.contrast):
                button.setText(f'▶  {words[v]}  /{v}/')
            self.advance.setEnabled(False)
            self.advance.setText('New set' if self.drill.index == len(self.drill.rounds)-1 else 'Next')
            self.update_progress()
        else:
            self.prompt.setCurrentIndex(0)
        self.reset()
        if self.drill and autoplay:
            self.play_target()

    def update_progress(self):
        d = self.drill
        if not self.workout:
            self.progress.setText(f'Round {d.index+1} of {len(d.rounds)}\nFirst-try matches   {d.first_try}')
            self.round_bar.setRange(0, len(d.rounds))
            self.round_bar.setValue(d.index+1)

    def play_side(self, index):
        d = self.drill
        sound = d.contrast[index]
        if self.workout and self.workout[self.round_number].skill == 'Listen':
            self.score_workout(sound)
            return
        self.art.display(sound, preview=sound != self.choice.currentData())
        self.play_key(d.rounds[d.index][1][sound])

    def skip_round(self):
        if self.timer.isActive():
            return
        self.stop_playback()
        if self.nasal:
            self.nasal_panel.advance_round()
            return
        if self.steps:
            self.pending_samples.clear()
            self.steps.pop(0)
            if self.steps:
                self.calibration_step()
            else:
                self.end_calibration()
                self.status.setText('Skipped. The previous reference was kept, if available.')
            return
        if self.workout:
            self.skips += 1
        elif self.drill:
            if not self.drill.retries:
                self.drill.skipped += 1
            if self.drill.index+1 == len(self.drill.rounds):
                self.finish_set()
                return
        self.next_round()

    def finish_set(self):
        d = self.drill
        self.rec.setEnabled(False)
        self.skip.setEnabled(False)
        self.advance.setEnabled(True)
        count = len(d.rounds)-d.skipped
        result = f'{d.first_try} of {count} first tries matched.' if count else 'No scored answers.'
        self.status.setText(f'Set complete. {result} {d.skipped} unscored skips.')

    def next_round(self):
        if self.nasal:
            self.nasal_panel.advance_round()
            return
        if self.workout:
            self.round_number += 1
            if self.round_number == len(self.workout):
                self.end_workout()
            else:
                self.daily_round()
            return
        d = self.drill
        if d.index+1 == len(d.rounds):
            self.start_drill()
            return
        d.index += 1
        d.retries = 0
        d.matched = False
        self.show_round()
        self.rec.setFocus()

    def whole_prompt(self):
        return self.drill is None and self.prompt.currentIndex() > 0

    def change_sound(self):
        sound = self.choice.currentData()
        if not self.drill and not self.steps:
            self.chart.family = next(f for f in FAMILIES if sound in f)
            self.refresh_family()
        self.chart.selected = sound
        self.load_target()
        self.prompt.blockSignals(True)
        self.prompt.clear()
        self.prompt.addItem(f'Vowel  /{sound}/', sound)
        for word in WORDS[sound].split(' · '):
            self.prompt.addItem('Word  ·  '+word, word)
        self.prompt.addItem('Phrase  ·  '+PHRASES[sound], PHRASES[sound])
        self.prompt.blockSignals(False)
        self.reset()

    def toggle_target(self, name, checked):
        self.show_targets()
        self.write_profile([('INSERT OR REPLACE INTO target_visibility VALUES(?,?)', (name, checked))])

    def show_targets(self):
        visible = tuple(g for g in TARGETS if self.target_toggles[g].isChecked())
        self.chart.visible_groups = visible
        self.chart.show_personal = self.target_toggles['Personal'].isChecked()
        source = self.source.currentText()
        self.chart.scoring = source if self.tabs.currentIndex() == 0 else None
        hidden = not self.target_toggles[source].isChecked()
        self.reveal_source.setVisible(hidden and not self.source.isHidden() and not self.chart.isHidden() and self.tabs.currentIndex() == 0)
        self.source_label.setText('Hidden guide' if hidden else 'Guide')
        parts = ['<font color="#c04d21">● Your voice</font>']
        if self.chart.show_personal and any(self.chart.overview or v in self.chart.family for v in self.chart.anchors):
            parts.append('<font color="#007668">○ Personal</font>')
        parts.extend(f'<font color="{COLORS[g]}">{g}</font>' for g in visible)
        if self.chart.scoring:
            if hidden:
                parts.append(f'<b>Comparing with {source} (hidden)</b>')
            if self.preferred_source == 'Personal' and source != 'Personal':
                parts.append('Personal unavailable · using Male')
        self.legend_default = ' &nbsp; &nbsp; '.join(parts)
        self.legend.setText(self.legend_default)
        self.group.setEnabled(len(visible) == 2)
        if len(visible) == 1:
            self.group.setCurrentText(visible[0])
        for control in (*self.formants, self.reset_target):
            control.setEnabled(bool(visible))
        self.chart.update()

    def load_target(self):
        sound = self.chart.selected
        self.edit_label.setText(f'Adjust /{sound}/')
        for spin, value in zip(self.formants, self.chart.center(self.group.currentText(), sound)):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)

    def move_target(self):
        key = self.group.currentText(), self.chart.selected
        values = tuple(spin.value() for spin in self.formants)
        if not self.write_profile([('INSERT OR REPLACE INTO guides VALUES(?,?,?,?)', key+values)]):
            self.load_target()
            return
        self.chart.centers[key] = values
        self.chart.update()

    def restore_target(self):
        key = self.group.currentText(), self.chart.selected
        if not self.write_profile([('DELETE FROM guides WHERE category=? AND vowel=?', key)]):
            return
        self.chart.centers.pop(key, None)
        self.load_target()
        self.chart.update()

    def choose_clip(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Choose a target recording', '', 'WAV (*.wav)')
        if not path:
            return
        try:
            with wave.open(path, 'rb') as f:
                if (f.getsampwidth() != 2 or f.getnchannels() not in (1, 2)
                        or not 0 < f.getnframes() <= 30*f.getframerate()):
                    raise ValueError()
                fmt = QAudioFormat()
                fmt.setCodec('audio/pcm')
                fmt.setChannelCount(f.getnchannels())
                fmt.setSampleRate(f.getframerate())
                fmt.setSampleSize(16)
                fmt.setSampleType(QAudioFormat.SignedInt)
                fmt.setByteOrder(QAudioFormat.LittleEndian)
                data = f.readframes(f.getnframes())
        except (OSError, EOFError, ValueError, wave.Error):
            self.status.setText('Choose a 16-bit PCM WAV file up to 30 seconds long.')
            return
        self.clips[self.prompt.currentData()] = (fmt, data)
        self.clear_clip.setEnabled(True)
        self.play_target()

    def use_voice(self):
        self.clips.pop(self.prompt.currentData(), None)
        self.clear_clip.setEnabled(False)
        self.play_target()

    def request_playback(self, key, report, literal=False):
        """Route the result to the requester, including before its dialog opens."""
        result = self.play_key(key, literal=True) if literal else self.play_key(key)
        if result is None:  # The dictionary process will report completion.
            self.playback_result = report
        else:
            if result and (self.speech is None or self.output is not None):
                self.playback_result = report
            report(bool(result))

    def playback_error(self):
        report, self.playback_result = self.playback_result, None
        if report:
            report(False)

    def play_target(self):
        if self.nasal:
            self.nasal_panel.hear()
            return
        self.art.display(self.choice.currentData())
        listening = self.workout and self.workout[self.round_number].skill == 'Listen' and not self.answered
        if listening:
            for button in self.answers:
                button.setEnabled(False)

        def report(ok):
            self.heard_key = self.prompt.currentData() if ok else None
            self.listen.setText('Replay target' if ok else 'Retry target')
            if listening and not self.answered:
                for button in self.answers:
                    button.setEnabled(ok)
                self.status.setText('Choose the word you heard.' if ok else
                                    'No target audio. Check Audio, retry the target or skip without scoring.')

        self.request_playback(self.prompt.currentData(), report)

    def play_key(self, key, literal=False):
        self.playback_key = None if literal else key
        if not literal and key in self.clips:
            if not self.drill and not self.nasal:
                self.status.setText('Playing your selected target recording.')
            return self.play_pcm(*self.clips[key])
        self.stop_playback()
        text = key if literal else SPELLING.get(key, key)
        key = self.voice_choice.currentData()
        if self.speech is None:
            return self.system_voice.speak(key, text) or self.voice_unavailable()
        cmd = self.speech.command(key, text)
        if not cmd:
            return self.voice_unavailable()
        if not literal and not self.drill and not self.nasal:
            self.status.setText(f'French voice · « {text} »')
        if cmd[0] == '/usr/bin/say':
            # Let the output device wake up before a short vowel starts.
            route = ['-a', self.audio_names[1]] if self.audio_names[1] else []
            cmd = (cmd[0], [*route, *cmd[1][:-1], f'[[slnc 200]] {text} [[slnc 300]]'])
        elif self.audio_names[1] and cmd[0] == 'spd-say':
            self.status.setText('Speech Dispatcher uses the system speech output. Replay uses your selected device.')
        self.start_voice(*cmd, payload=text.encode() if cmd[0] == sys.executable else None)

    def voice_unavailable(self):
        key = self.playback_key
        if key is None and isinstance(QApplication.activeModalWidget(), (PackBrowser, VoicingDialog, ConnectedDialog)):
            QApplication.activeModalWidget().no_voice()
            return False
        if not self.nasal and key in self.personal:
            self.status.setText('Voice unavailable. Playing your own calibration sample.')
            return self.play_pcm(*self.personal[key])
        self.status.setText('French voice unavailable. Check Audio and your installed French voice.')
        return False

    def start_voice(self, program, args, payload=None):
        process = self.voice = QProcess(self)

        def done(code, status):
            if self.voice is not process:
                return
            self.voice = None
            process.deleteLater()
            report, self.playback_result = self.playback_result, None
            ok = True
            if code or status != QProcess.NormalExit:
                ok = self.voice_unavailable()
            elif program == sys.executable:
                audio = process.readAllStandardOutput()
                try:
                    with wave.open(io.BytesIO(bytes(audio)), 'rb') as f:
                        if f.getsampwidth() != 2 or f.getnchannels() not in (1,2):
                            raise ValueError()
                        ok = self.play_pcm(microphone_format(f.getframerate(), f.getnchannels()),
                                           f.readframes(f.getnframes()))
                except (EOFError, wave.Error, ValueError):
                    ok = self.voice_unavailable()
            if report:
                if ok and self.output is not None:
                    self.playback_result = report
                report(ok)

        process.finished.connect(done)
        process.errorOccurred.connect(
            lambda error: done(1, QProcess.CrashExit) if error == QProcess.FailedToStart else None)
        process.start(program, args)
        if payload is not None:
            process.write(payload)
            process.closeWriteChannel()

    def stop_playback(self):
        self.playback_result = None
        self.system_voice.stop()
        if self.voice is not None:
            process, self.voice = self.voice, None
            process.kill()
            process.waitForFinished(500)
            process.deleteLater()
        if self.output:
            output, self.output = self.output, None
            output.stop()

    def reset(self):
        self.stop_playback()
        self.skip.setEnabled(True)
        self.hints.clear()
        self.chart.path = []
        self.present_task()
        self.legend.setText(self.legend_default)
        self.listen.setText('Replay target' if self.heard_key == self.prompt.currentData() else 'Hear target')
        self.art.display(self.choice.currentData())
        self.reference_controls()
        self.chart.trail.clear()
        self.clear_clip.setEnabled(self.prompt.currentData() in self.clips)
        self.tip.setText(TIPS[self.choice.currentData()])
        if self.tabs.currentIndex() == 1:
            self.guide_take(f'Start /{self.choice.currentData()}/, then press Record',
                            'Hold for 2 seconds until this bar says “You can stop”.')
        else:
            self.status.setText('Listen first. Hold the vowel for one second and watch for your orange dot.'
                                if not self.whole_prompt() else
                                'Record the whole prompt and compare by ear. Vowel scoring is off.')
        self.rec.setText('Record · 5 s' if self.whole_prompt() else 'Record · 2 s')
        self.rec.setEnabled(not self.drill or not self.drill.matched)
        if self.drill:
            self.tip.setText(f'Hold only /{self.choice.currentData()}/. '
                             + TIPS[self.choice.currentData()])
        self.chart.point = None
        self.refresh_past()
        self.play.setEnabled(False)
        self.save_button.setEnabled(False)
        self.dock.arrange()

    def record(self):
        if self.nasal:
            self.stop_playback()
            self.play.setEnabled(False)
        else:
            self.reset()
        try:
            self.audio, self.stream, self.fmt = devices.start_input(self.audio_names[0])
        except ValueError as error:
            self.status.setText(str(error))
            self.rec.setFocus()
            return
        self.raw = bytearray()
        self.nasal_panel.setEnabled(False)
        self.advance.setEnabled(False)
        self.skip.setEnabled(False)
        self.devices_button.setEnabled(False)
        self.rec.setEnabled(False)
        self.mode.setEnabled(False)
        self.tabs.setEnabled(False)
        self.settings_button.setEnabled(False)
        self.daily.setEnabled(False)
        self.skip_activity.setEnabled(False)
        self.weak.setEnabled(False)
        for button in self.practice_tools:
            button.setEnabled(False)
        self.source.setEnabled(False)
        self.calibrate.setEnabled(False)
        self.drill_panel.setEnabled(False)
        self.choice.setEnabled(False)
        self.clear_clip.setEnabled(False)
        for control in (self.prompt, self.listen, self.load_clip):
            control.setEnabled(False)
        if self.tabs.currentIndex() == 1:
            self.guide_take(f'Keep holding /{self.choice.currentData()}/…',
                            'Recording for 2 seconds. Keep your voice steady until this message changes.')
        else:
            self.status.setText('Listening…')
        self.timer.start(100)
        self.reference_controls()
        QTimer.singleShot(5000 if not self.nasal and self.whole_prompt() else 2000, self.finish)

    def tick(self):
        self.raw.extend(self.stream.readAll().data())
        if self.nasal or self.whole_prompt():
            return
        data = devices.mono(self.raw, self.fmt.channelCount())
        x = np.frombuffer(data, '<i2', count=len(data)//2) / 32768.
        rate = self.fmt.sampleRate()
        if self.timer.isActive():
            x = x[-rate//3:]
            self.chart.point = measure(x, rate)
        else:
            track = []
            self.chart.point = measure(x, rate, self.hints, track)
            if self.tabs.currentIndex() == 0 and not (self.workout and self.workout[self.round_number].phase == 'Assessment'):
                group = self.source.currentText()
                guides = self.chart.anchors if group == 'Personal' else {
                    v: np.array(self.chart.center(group, v)) for v in TARGETS[group]}
                self.chart.path, feedback = motion(track, guides, self.choice.currentData())
                if feedback:
                    self.legend.setText(self.legend_default + '<br>' + feedback)
        if self.timer.isActive():
            self.chart.trail.append(self.chart.point)
            del self.chart.trail[:-20]
        self.chart.update()

    def finish(self):
        if not self.timer.isActive():
            return
        self.timer.stop()
        self.tabs.setEnabled(not self.steps and not self.workout)
        self.daily.setEnabled(True)
        self.skip_activity.setEnabled(True)
        self.weak.setEnabled(True)
        for button in self.practice_tools:
            button.setEnabled(True)
        self.settings_button.setEnabled(not self.workout)
        self.reference_controls()
        self.tick()
        self.audio.stop()
        self.skip.setEnabled(True)
        self.devices_button.setEnabled(True)
        if self.raw and self.fmt.channelCount() == 2:
            self.raw = devices.mono(self.raw, 2)
            self.fmt = microphone_format(self.fmt.sampleRate())
        self.rec.setEnabled(True)
        self.rec.setFocus()
        self.mode.setEnabled(not self.steps)
        self.source.setEnabled(not self.steps and not self.workout)
        self.calibrate.setEnabled(True)
        self.drill_panel.setEnabled(True)
        self.choice.setEnabled(self.drill is None and not self.steps)
        self.clear_clip.setEnabled(self.prompt.currentData() in self.clips)
        self.prompt.setEnabled(self.drill is None and not self.steps)
        for control in (self.listen, self.load_clip):
            control.setEnabled(True)
        self.play.setEnabled(bool(self.raw))
        self.nasal_panel.setEnabled(True)
        if self.nasal:
            self.advance.setEnabled(True)
            self.status.setText('Compare Replay target and Replay me. Nasal production is unscored.' if self.raw
                                else 'No audio captured. Test your microphone in Audio.')
            return
        if self.whole_prompt():
            self.status.setText('Compare Replay target with Replay me.' if self.raw else 'No audio captured. Test your mic in Audio.')
            return
        point = self.chart.point
        if point is None:
            reason = self.hints[-1] if self.hints else 'No stable reading. Try the microphone test in Audio.'
            if self.tabs.currentIndex() == 1:
                self.guide_take('You can stop · Try this take again', reason)
            else:
                self.status.setText(reason)
            self.rec.setText('Try again')
            return
        self.save_button.setEnabled(self.drill is None)
        if self.tabs.currentIndex() == 1:
            self.save_button.setFocus()
            self.guide_take('You can stop · Choose Replay me',
                            f'If it sounds steady, choose <b>{self.save_button.text()}</b>. Otherwise record again.')
            return
        anchors = self.comparison()
        if self.workout:
            self.score_workout(classify(anchors, point))
            return
        self.status.setText(f'F1 {point[0]:.0f} Hz  ·  F2 {point[1]:.0f} Hz\n' +
                            compare(anchors, point, self.choice.currentData(), self.source.currentText()))
        if self.drill:
            d = self.drill
            heard = classify(anchors, point)
            if heard and not d.retries and not d.matched:
                self.write_profile([("""INSERT INTO drill_counts VALUES(date('now','localtime'),?,?,?,1)
                    ON CONFLICT(day,source,target,heard) DO UPDATE SET attempts=attempts+1""",
                    (self.source.currentText(), self.choice.currentData(), heard)),
                    vowel_workout.attempt('Speak', self.choice.currentData(), heard,
                                          self.source.currentText(), self.chart.point)])
            d.answer(heard)
            self.update_progress()
            self.advance.setEnabled(d.matched)
            if d.matched:
                self.advance.setFocus()
            self.skip.setEnabled(not d.matched)
            self.rec.setEnabled(not d.matched)
            if d.matched and d.index+1 == len(d.rounds):
                self.finish_set()
            elif d.matched:
                self.status.setText(f'Matched /{heard}/. Choose Next to continue.')
            else:
                self.rec.setText('Try again')

    def save(self):
        sound = self.choice.currentData()
        sample = (sound, *map(float, self.chart.point), self.fmt.sampleRate(), bytes(self.raw))
        insert = 'INSERT INTO samples(vowel,f1,f2,rate,audio) VALUES(?,?,?,?,?)'
        if self.steps:
            if len(self.pending_samples)+1 < self.attempts.currentData():
                self.pending_samples.append(sample)
                self.calibration_step()
                return
            changes = [('DELETE FROM samples WHERE vowel=?', (sound,))]
            changes.extend((insert, take) for take in [*self.pending_samples, sample])
        else:
            changes = [(insert, sample),
                       ('DELETE FROM samples WHERE id IN (SELECT id FROM samples WHERE vowel=? '
                        'ORDER BY id DESC LIMIT -1 OFFSET 5)', (sound,))]
        if not self.write_profile(changes):
            return
        self.pending_samples.clear()
        self.reload_samples()
        if self.steps:
            self.steps.pop(0)
            saved = f'Saved {self.sample_counts[sound]} takes for /{sound}/.'
            if self.steps:
                self.calibration_step(saved)
            else:
                self.end_calibration()
                self.status.setText(saved + ' ' + self.status.text())
            return
        issue = calibration_issue(self.chart.anchors, self.chart.family)
        self.status.setText(f'Saved /{sound}/. ' + (issue or 'Personal references ready.'))
        self.save_button.setEnabled(False)

    def replay(self):
        played = self.play_pcm(self.fmt, bytes(self.raw))
        if played and self.tabs.currentIndex() == 1 and self.save_button.isEnabled():
            action = self.save_button.text()
            if self.steps and len(self.pending_samples) + 1 == self.attempts.currentData():
                detail = f'This saves all {self.attempts.currentData()} takes for /{self.choice.currentData()}/.'
            elif self.steps:
                detail = 'This keeps the take until you save the average.'
            else:
                detail = 'This saves one recording for this vowel.'
            self.guide_take(f'Sounds steady? Choose {action}', detail + ' Or record again.')

    def play_pcm(self, fmt, data):
        self.stop_playback()
        try:
            self.output, self.buffer = devices.play(self.audio_names[1], fmt, data)
            self.output.stateChanged.connect(self.check_output)
            return True
        except ValueError as error:
            self.status.setText(str(error))
            return False

    def check_output(self, state):
        if state == devices.QAudio.StoppedState and self.sender() is self.output and self.output.error():
            self.status.setText('Playback failed. Check the selected output in Audio.')
            self.playback_error()

    def closeEvent(self, event):
        self.timer.stop()
        self.stop_playback()
        if self.audio:
            self.audio.stop()
        self.db.close()
        super().closeEvent(event)
