"""Offline French sound comparisons using the dictionary's IPA."""
from collections import defaultdict
from html import escape
import random
import re
import unicodedata

from PyQt5.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
from sense_view import table
from interface_language import ui

VOWELS = set('aeiouyɑɛœøəɔɐɪʊæɒ')
VOICING = ('pb', 'td', 'kɡ', 'fv', 'sz', 'ʃʒ')
CLOSE = VOICING + ('yu', 'iy', 'øœ', 'eɛ', 'oɔ', 'ɛœ', 'ɑa', 'œə', 'øə', 'eø', 'ui', 'ʁl', 'mn')
NASALS = ('ɑ̃', 'ɛ̃', 'ɔ̃', 'œ̃')


def phones(ipa):
    raw = unicodedata.normalize('NFD', ipa.strip('/[] ')).replace('g', 'ɡ')
    raw = re.sub(r'[.ˈˌː\s‿-]', '', raw)
    if not raw or any(c in raw for c in ',/;()[]'):
        return ()
    result = []
    for c in raw:
        if unicodedata.combining(c) and result:
            result[-1] += c
        else:
            result.append(c)
    return tuple(result)


def rhyme(seq):
    for i in range(len(seq)-1, -1, -1):
        if seq[i][0] in VOWELS:
            return seq[i:]
    return ()


def contrast(a, b):
    if a in NASALS and b in NASALS:
        return 1, 'Voyelles nasales'
    for pair in CLOSE:
        if a+b in (pair, pair[::-1]):
            return (0, 'Voisement') if pair in VOICING else (1, 'Sons proches')
    return (2, 'Voyelles') if a[0] in VOWELS and b[0] in VOWELS else (3, 'Substitution')


class Sounds:
    def __init__(self, db):
        self.forms = defaultdict(list)
        self.by_length = defaultdict(list)
        self.rhymes = defaultdict(list)
        for lid, word, ipa in db.execute("""
                SELECT l.id,l.lemme,p.api FROM prononciations p JOIN lexemes l ON l.id=p.lexeme_id
                LEFT JOIN frequencies f ON f.word=l.lemme ORDER BY f.rank IS NULL,f.rank,l.id,p.id"""):
            seq = phones(ipa)
            if not seq:
                continue
            if seq not in self.forms[lid]:
                self.forms[lid].append(seq)
            row = lid, word, seq
            self.by_length[len(seq)].append(row)
            if rhyme(seq):
                self.rhymes[rhyme(seq)].append(row)

    def groups(self, lid, lemma, seq):
        groups = defaultdict(list)
        pairs = []
        near = []
        n = len(seq)
        for row in self.by_length[n]:
            _, word, other = row
            if word == lemma:
                continue
            if other == seq:
                groups['Homophones'].append((row, (), 'Même prononciation'))
                continue
            diff = []
            for i, (a, b) in enumerate(zip(seq, other)):
                if a != b:
                    diff.append(i)
                    if len(diff) > 2:
                        break
            if len(diff) == 1:
                i = diff[0]
                weight, label = contrast(seq[i], other[i])
                pairs.append((weight, row, diff, label))
            elif len(diff) == 2 and all(contrast(seq[i], other[i])[0] <= 1 for i in diff):
                near.append((row, diff, 'Deux sons proches'))
        for _, row, diff, label in sorted(pairs, key=lambda p: p[0]):
            groups['Paires minimales'].append((row, diff, label))
        dropped = {seq[:i]+seq[i+1:] for i in range(n)}
        for row in self.by_length[n-1]:
            if row[2] in dropped:
                near.append((row, (), 'Un son en moins'))
        for row in self.by_length[n+1]:
            other = row[2]
            if any(other[:i]+other[i+1:] == seq for i in range(n+1)):
                near.append((row, (), 'Un son en plus'))
        groups['Voisins phonétiques'] = near
        for row in self.rhymes[rhyme(seq)]:
            if row[2] != seq:
                groups['Rimes'].append((row, (), '/' + ''.join(rhyme(seq)) + '/'))
        return groups


def marked(seq, diff):
    return '/' + ''.join(f'<b style="color:#ad3b42">{escape(c)}</b>' if i in diff else escape(c)
                         for i, c in enumerate(seq)) + '/'


def render(sounds, lid, lemma, pairs):
    parts = [ui('<p>Comparaisons selon les API enregistrées. La voix système peut choisir une autre variante.</p>')]
    for variant, seq in enumerate(sounds.forms[lid]):
        parts.append(f'<h3>{escape(lemma)} · {marked(seq, ())}</h3>')
        groups = sounds.groups(lid, lemma, seq)
        sections = ('Paires minimales', 'Homophones', 'Voisins phonétiques', 'Rimes')
        jumps = []
        start = len(parts)
        for number, name in enumerate(sections):
            rows, seen = [], set()
            for (target, word, other), diff, label in groups[name]:
                if word == lemma or word in seen:
                    continue
                seen.add(word)
                idx = len(pairs)
                pairs.append((target, word, seq, other))
                link = f'<a href="lexeme:{target}">{escape(word)}</a>'
                controls = (f'<a href="first:{idx}">A</a> · <a href="second:{idx}">B</a> · '
                            f'<a href="listen:{idx}">A/B</a>')
                if other != seq:
                    controls += (f' · <a href="quiz:{idx}">Quiz</a>'
                                 f' · <a href="soundcard:{idx}">' + ui('★ Carte') + '</a>')
                rows.append((link, marked(seq, diff), marked(other, diff), escape(ui(label)), controls))
                if len(rows) == 40:
                    break
            if rows:
                anchor = f'sounds{variant}-{number}'
                jumps.append(f'<a href="#{anchor}">{ui(name)}</a>')
                parts.append(f'<h4><a name="{anchor}">{ui(name)}</a></h4>')
                parts.append(table((ui('Mot B'), ui('API A'), ui('API B'), ui('Contraste'), ui('Écouter')),
                                   (18, 16, 16, 21, 29), rows))
        if jumps:
            parts.insert(start, ' &nbsp;·&nbsp; '.join(jumps))
        else:
            parts.append(ui('<p>Aucun voisin trouvé.</p>'))
    if not sounds.forms[lid]:
        parts.append(ui('<p>Transcription non reconnue.</p>'))
    return ''.join(parts)


class ListeningQuiz(QDialog):
    def __init__(self, app, words):
        super().__init__(app)
        self.setWindowTitle(ui('Discrimination auditive'))
        self.app, self.words = app, words
        layout = QVBoxLayout(self)
        self.prompt = QLabel()
        layout.addWidget(self.prompt)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.choices = []
        for word in words:
            choice = QPushButton(word)
            choice.clicked.connect(lambda _, w=word: self.check(w))
            self.choices.append(choice)
            row.addWidget(choice)
        replay = QPushButton(ui('Réécouter'))
        replay.clicked.connect(lambda: app.speak(self.answer))
        layout.addWidget(replay)
        self.again = QPushButton(ui('Encore'))
        self.again.clicked.connect(self.start)
        layout.addWidget(self.again)
        self.start()

    def start(self):
        self.answer = random.choice(self.words)
        self.prompt.setText(ui('Quel mot entendez-vous ?'))
        for button in self.choices:
            button.setEnabled(True)
        self.again.setEnabled(False)
        self.app.speak(self.answer)

    def check(self, word):
        self.prompt.setText((ui('Bravo ! ') if word == self.answer else ui('Réponse · ')) + self.answer)
        for button in self.choices:
            button.setEnabled(False)
        self.again.setEnabled(True)
