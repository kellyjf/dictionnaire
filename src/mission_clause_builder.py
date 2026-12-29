"""First page of the private workshop. Nothing is saved to a lesson."""
from PyQt5.QtCore import Qt, QSignalBlocker
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QListWidget, QSizePolicy, QVBoxLayout, QWidget

from desktop_style import caption
from mission_objectives import OBJECTIVES
from mission_views import button, combo, explain, row, tr


def populate(field, items, index=0):
    with QSignalBlocker(field):
        field.clear()
        for text, value in items:
            field.addItem(text, value)
            field.setItemData(field.count()-1, text, Qt.ToolTipRole)
        field.setCurrentIndex(index)
    field.setToolTip(field.currentText())


class Idea(QWidget):
    def __init__(self, workshop, tint, ink):
        super().__init__()
        self.setObjectName('idea')
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet('#idea {background:'+tint+'; border-radius:10px}'
                           '#idea QLabel {background:transparent;color:'+ink+'}')
        box = QVBoxLayout(self)
        box.setContentsMargins(16,12,16,14)
        self.heading = QLabel()
        self.heading.setStyleSheet('font-size:17px; font-weight:600')
        self.dictate = button(self, tr('Dicter…','Dictate…'), lambda:workshop.dictate(self), 'microphone')
        explain(self.dictate,'Dicter une idée puis relire la transcription avant de l’utiliser.',
                'Dictate one clause and review the transcript before using it.')
        row(box, self.heading, None, self.dictate)
        self.starter = combo()
        self.starter.setAccessibleName(tr('Amorce','Starter'))
        self.starter.activated.connect(self.insert_starter)
        self.models = QListWidget()
        self.models.setAccessibleName(tr('Exemples','Quick examples'))
        self.models.setStyleSheet('QListWidget::item {padding:4px 9px}')
        self.models.itemClicked.connect(self.insert_model)
        self.models.itemActivated.connect(self.insert_model)
        self.text = QLineEdit()
        self.text.setClearButtonEnabled(True)
        self.text.setStyleSheet('font-size:17px; padding:8px')
        self.text.setPlaceholderText(tr('Écrivez ou dictez une idée…','Type or dictate one idea…'))
        explain(self.text,'Écrivez une proposition sans connecteur. La dictée du système fonctionne aussi.',
                'Enter one clause without a connector. You can also use system dictation here.')
        for field in (self.starter,self.text,caption(tr('Exemples à essayer','Select a quick example'))):
            box.addWidget(field)
        box.addWidget(self.models,1)

    def setup(self, goal, side):
        name = tr(*(goal.dependent if side == 0 else goal.main))
        self.heading.setText(name)
        self.text.setAccessibleName(name)
        starters = dict.fromkeys(pair[side].split('|')[0] for pair in goal.examples)
        models = dict.fromkeys(pair[side] for pair in goal.pairs())
        populate(self.starter, [(tr('Choisir une amorce…','Choose a starter…'),None)] +
                 [(stem+' …',stem) for stem in starters])
        self.models.clear()
        self.models.addItems(list(models))

    def insert_starter(self, index):
        stem = self.starter.itemData(index)
        if stem:
            self.text.setText(stem+' ')
            self.text.setFocus()
            self.starter.setCurrentIndex(0)

    def insert_model(self, item):
        self.text.setText(item.text())
        self.text.setFocus()


class ClauseBuilder(QWidget):
    def __init__(self, workshop):
        super().__init__()
        self.workshop = workshop
        self.drafts = {}
        self.family = None
        box = QVBoxLayout(self)
        box.setContentsMargins(18,12,18,12)
        heading = QLabel(tr('1   Construire deux propositions','1   Build two clauses'))
        heading.setStyleSheet('font-size:20px;font-weight:600;color:#153a4b')
        self.count = caption()
        row(box, heading, None, self.count)
        self.goal = combo([(tr(*OBJECTIVES[k].title),k) for k in workshop.groups])
        self.goal.setAccessibleName(tr('Objectif','Objective'))
        self.pair = combo()
        self.pair.setAccessibleName(tr('Exemple complet','Example pair'))
        selectors = row(box, QLabel(self.goal.accessibleName()),self.goal, QLabel(tr('Exemple','Example')),self.pair)
        selectors.setStretch(1,2)
        selectors.setStretch(3,3)
        self.relation = QLabel(textFormat=Qt.PlainText)
        self.relation.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.relation.setStyleSheet('color:#3b5968; font-size:14px')
        box.addWidget(self.relation)
        self.ideas = QHBoxLayout()
        self.left = Idea(workshop,'#fce9d5','#8b421a')
        self.right = Idea(workshop,'#dcebf8','#225785')
        self.ideas.addWidget(self.left,1)
        self.ideas.addWidget(self.right,1)
        box.addLayout(self.ideas)
        self.note = caption(tr('Sans connecteur pour le moment. Les formulations inconnues restent sans note.',
                               'Leave out the connector for now. Unrecognized wording stays ungraded.'))
        self.note.setWordWrap(True)
        self.note.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.connect = button(self,tr('Relier les propositions','Connect clauses'),workshop.build,'diagram',True)
        explain(self.connect,'Comparer les connecteurs et déplacer les propositions.',
                'Compare connectors and move the clauses on the board.')
        row(box, self.note, self.connect).setStretch(0,1)
        for field in (self.left.text, self.right.text):
            field.textChanged.connect(self.validate)
            field.returnPressed.connect(self.connect.click)
        self.pair.activated.connect(self.pick_pair)
        self.goal.currentIndexChanged.connect(self.pick_goal)
        self.pick_goal()

    def validate(self):
        self.connect.setEnabled(all(any(c.isalpha() for c in field.text())
                                    for field in (self.left.text,self.right.text)))

    def pick_goal(self):
        if self.family:
            self.drafts[self.family] = (self.pair.currentIndex(),self.left.text.text(),self.right.text.text())
        self.family = self.goal.currentData()
        uses = self.workshop.groups[self.family]
        objective = OBJECTIVES[self.family]
        self.goal.setToolTip(self.goal.currentText())
        self.count.setText(str(len(uses))+tr(' connecteurs',' connectors'))
        self.left.setup(objective,0)
        self.right.setup(objective,1)
        self.ideas.setDirection(QHBoxLayout.LeftToRight if objective.toward_main else QHBoxLayout.RightToLeft)
        pairs = [p if objective.toward_main else p[::-1] for p in objective.pairs()]
        populate(self.pair, [('   ·   '.join(p),i) for i,p in enumerate(pairs)])
        names = '   ·   '.join(list(dict.fromkeys(u.connector.lower() for u in uses.values()))[:4])
        self.relation.setText(tr('À comparer','Compare')+'     '+names+('   …' if len(uses)>4 else ''))
        self.relation.setToolTip(self.relation.text())
        if self.family in self.drafts:
            index,dep,main = self.drafts[self.family]
            self.pair.setCurrentIndex(index)
            self.pair.setToolTip(self.pair.currentText())
            self.set_pair(dep,main)
        else:
            self.pick_pair()

    def pick_pair(self):
        self.pair.setToolTip(self.pair.currentText())
        self.set_pair(*OBJECTIVES[self.family].pairs()[self.pair.currentIndex()])

    def set_pair(self, dep, main):
        self.left.text.setText(dep)
        self.right.text.setText(main)
