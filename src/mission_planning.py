"""Preview a local conversation agenda without writing to the trial database."""
from dataclasses import dataclass, replace
import json

from mission_catalog import Resource, resolve
from mission_expressions import Expression, expressions
from mission_pilot import ORIGIN as TRAVEL, PAIR_PROMPT
from mission_topics import TOPICS, REVIEW_KINDS
from missions_source import digest, resource, resource_id


ORIGIN = 'local/planner'
REVIEW = resource_id('activity',ORIGIN,'review')
WELCOME = resource_id('activity',ORIGIN,'welcome')
CLOSING = resource_id('activity',ORIGIN,'closing')
FREE = resource_id('activity',ORIGIN,'free')
RETELL = resource_id('activity',TRAVEL,'retell')
GREETING = ('« Bonjour et bienvenue ! Je suis ravi de vous retrouver. Chacun peut prendre son temps. '
            'Commençons par un petit tour de table. Comment allez-vous aujourd’hui ? »')
FAREWELL = ('« Merci à tous pour cet échange ! Qu’est-ce qui vous a aidés ? Que pourrions-nous changer ? '
            'Quel sujet vous tente pour la prochaine fois ? Choisissons ensemble. À bientôt ! »')
# Title, default duration, shared instructions and private teaching cue.
ACTIVITIES = {
    'welcome': (('Accueil et présentations','Welcome and introductions'),5,
        ('Saluez le groupe. Présentez-vous et posez une question à votre voisin.',
         'Greet the group. Introduce yourself and ask your neighbour a question.'),
        ('Pour ouvrir la séance, dites '+GREETING,'Welcome the group in French. '+GREETING)),
    'free': (('Conversation libre','Free conversation'),30,
        ('Choisissez un sujet qui vous intéresse. Suivez les idées du groupe, posez des questions et invitez chacun à participer.',
         'Choose a topic you care about. Follow the conversation, ask follow-up questions and invite everyone to speak.'),
        ('Relancer au besoin. « Qui a vécu quelque chose de semblable ? »',
         'If the conversation slows, ask « Qui a vécu quelque chose de semblable ? »')),
    'closing': (('Bilan et prochain sujet','Feedback and next topic'),5,
        ('Dites ce qui vous a aidés et proposez une amélioration. Choisissez ensemble le prochain sujet et prenez congé.',
         'Share what helped and suggest one improvement. Agree on the next topic together and say goodbye.'),
        ('Pour conclure, dites '+FAREWELL,'Close the meeting in French. '+FAREWELL)),
    'opening': (('Pour commencer','Warm-up'),5,
        ('Posez une question à tour de rôle. Donnez une réponse personnelle ou inventée.',
         'Take turns asking a question. Give a real or invented answer.'),
        ('Accueillir plusieurs réponses possibles.','Invite several different answers.')),
    'review': (('Questions de langue','Language review'),10,
        ('Lisez les points de langue sur la fiche. Posez vos questions et essayez un nouvel exemple à deux.',
         'Read the language notes on the handout. Ask questions and try a new example together.'),
        ('Garder du temps pour les questions.','Leave time for questions.')),
    'connect': (('Relier deux idées','Connect two ideas'),7,
        ('Choisissez deux idées qui vont ensemble. Reliez-les avec le connecteur proposé. Demandez à votre partenaire quel rapport il a compris. Inversez les rôles.',
         'Think of two ideas that go together. Join them using the suggested connector. Ask your partner what relationship they heard. Swap roles.'),
        ('Faire préciser le lien voulu avant de discuter de la formulation.',
         'Ask about the intended meaning before discussing the wording.')),
    'model': (('Adapter une phrase','Make the sentence yours'),6,
        ('Lisez la phrase, puis changez un détail pour parler de vous. Votre partenaire pose une question. Recommencez sans lire.',
         'Read the sentence, then change one detail to make it true for you. Have your partner ask a question. Try again without reading.'),
        ('Demander ce qui a changé dans le sens de la phrase.',
         'Ask how the change affected the meaning.')),
    'complete': (('Finir la phrase','Finish the sentence'),5,
        ('Complétez le début de phrase à tour de rôle. Proposez deux fins différentes, puis posez une question sur l’une des réponses.',
         'Take turns completing the sentence starter. Suggest two different endings, then ask about one of the answers.'),
        ('Laisser le binôme proposer deux fins avant de donner un exemple.',
         'Let the pair try two endings before offering an example.')),
    'rephrase': (('Le dire autrement','Say it two ways'),7,
        ('Lisez l’objectif et imaginez une situation. Dites une phrase pour atteindre cet objectif. Votre partenaire essaie une autre formulation. Comparez le ton.',
         'Read the speaking goal and imagine a situation. Say something to achieve that goal. Have your partner try another way to say it. Compare the tone.'),
        ('Demander quelle formulation convient le mieux à la situation choisie.',
         'Ask which wording best suits the situation the pair chose.')),
    'round': (('Mission en binôme','Pair mission'),15,PAIR_PROMPT,
        ('Vérifier si le partenaire a compris l’intention.','Check whether the partner understood the intention.')),
    'listen': (('Écouter et reformuler','Listen and rephrase'),12,
        ('Reformule la réponse de ton partenaire. Demande « C’est bien ça ? » et laisse ton partenaire préciser son idée.',
         'Rephrase your partner’s reply. Ask « C’est bien ça ? » and give your partner time to clarify.'),
        ('Faire préciser un seul détail à la fois.','Ask for one detail at a time.')),
    'rotate': (('Changer de partenaire','New partner'),12,
        ('Changez de partenaire. Rejouez la mission en essayant une expression de la fiche. Puis échangez les rôles.',
         'Change partners. Try the mission using a phrase from the handout. Then swap roles.'),
        ('Former de nouveaux binômes ou proposer un autre rôle.','Form new pairs or suggest a different role.')),
    'change': (('Changer la situation','Change the situation'),10,
        ('Reprenez une mission sans la fiche. Changez un détail et adaptez votre réponse. Puis inversez les rôles.',
         'Repeat a mission without the sheet. Change one detail and adapt your reply. Then switch roles.'),
        ('Écouter la reformulation sans interrompre.','Listen for rephrasing without interrupting.')),
    'exit': (('Bilan oral','Spoken recap'),5,
        ('Dites ce que vous avez compris. Réutilisez une expression et gardez une question pour le groupe.',
         'Say what you understood. Reuse a phrase and bring one question to the group.'),
        ('Séparer la réussite de l’échange de la précision grammaticale.',
         'Assess the outcome of the exchange and grammatical accuracy separately.')),
}


@dataclass(frozen=True)
class Goal:
    context: Resource
    mission: Resource
    fr: str
    en: str


def goals(db):
    rows = db.execute("""SELECT m.context_id,m.resource_id,m.goal_fr,m.goal_en
        FROM lm_mission m JOIN lm_resource r ON r.id=m.resource_id JOIN lm_resource c ON c.id=m.context_id
        WHERE r.retired=0 AND c.retired=0 AND r.state<>'rejected' AND c.state<>'rejected'
        ORDER BY CAST(c.source_key AS INT), CAST(r.source_key AS INT),
                 CAST(substr(r.source_key,instr(r.source_key,'.')+1) AS INT), r.source_key""")
    return [Goal(resolve(db,c),resolve(db,r),fr,en or '') for c,r,fr,en in rows]


def local(db, kind, key, labels, data):
    rid = resource_id(kind,ORIGIN,key)
    if db.execute('SELECT 1 FROM lm_resource WHERE id=?',(rid,)).fetchone():
        if resolve(db,rid).digest != digest([*labels,data]):
            raise ValueError('Teaching material changed. Reopen the planner.')
        return rid
    return resource(db,kind,ORIGIN,key,*labels,data)


def activity(db, code, minutes, extra=''):
    from mission_lessons import Step
    title,default,prompt,cue = ACTIVITIES[code]
    rid = local(db,'activity',code,title,[default,prompt,cue])
    db.execute('INSERT OR IGNORE INTO lm_activity VALUES (?,?,2,NULL,?,?,?,?)',
               (rid,default,'["A","B"]','["papier"]',json.dumps(prompt),cue[0]))
    return Step(rid,minutes,*(line+extra for line in prompt))


@dataclass(frozen=True)
class HandoutItem:
    """One bilingual discussion point or just the printable text of a dictionary entry."""
    kind: str
    key: str
    fr: str
    en: str
    source: Resource | Expression | None = None

    @classmethod
    def phrase(cls, entry):
        return cls('expression',str(entry.id),entry.phrase,'',entry)

    @classmethod
    def saved(cls, resource):
        return cls(resource.kind,resource.key,resource.fr,resource.en,resource)

    @property
    def source_key(self):
        return self.key+'-'+digest((self.fr,self.en))[:12]

    @property
    def id(self):
        if isinstance(self.source,Resource):
            return self.source.id
        return resource_id(self.kind,ORIGIN,self.source_key)

    def store(self,db,entries):
        if self.kind not in REVIEW_KINDS:
            raise ValueError('Choose an expression or language point.')
        if isinstance(self.source,Resource):
            if HandoutItem.saved(resolve(db,self.id))!=self:
                raise ValueError('Handout material changed. Reopen the lesson.')
            return self.id
        if self.kind=='expression':
            if self.source not in entries or HandoutItem.phrase(self.source)!=self:
                raise ValueError('The selected dictionary entry has changed.')
        elif self.key not in TOPICS or getattr(TOPICS[self.key],self.kind)!=(self.fr,self.en):
            raise ValueError('The selected discussion point has changed.')
        return local(db,self.kind,self.source_key,(self.fr,self.en),self.key)


def discussion_points(context):
    return [HandoutItem(kind,context.key,*getattr(TOPICS[context.key],kind)) for kind in REVIEW_KINDS[:3]]


def handout_resources(db,draft):
    """Only the designated review's shared selections belong on both student copies."""
    if not draft:
        return []
    position = next((i for i,s in enumerate(draft.steps,1) if s.activity_id==REVIEW),None)
    resources = (resolve(db,p.resource_id) for p in draft.selections
                 if p.position==position and p.role=='prompt')
    return [r for r in resources if r.kind in REVIEW_KINDS]


@dataclass(frozen=True)
class Review:
    context: Resource
    minutes: int
    expression: Expression | None = None
    selected: tuple[HandoutItem,...] | None = None

    def notes(self):
        if self.selected is not None:
            yield from self.selected
            return
        yield from discussion_points(self.context)
        if self.expression:
            yield HandoutItem.phrase(self.expression)

    def materialize(self,db,position):
        from mission_lessons import Selection
        if not 5<=self.minutes<=10 or resolve(db,self.context.id)!=self.context:
            raise ValueError('Check the discussion time and context.')
        notes = {n.id:n for n in self.notes()}
        if not notes:
            raise ValueError('Choose at least one item for the handout.')
        entries = set(expressions(db)) if any(isinstance(n.source,Expression) for n in notes.values()) else set()
        picks = [Selection(position,n.store(db,entries),'prompt',i) for i,n in enumerate(notes.values())]
        return activity(db,'review',self.minutes),picks


@dataclass(frozen=True)
class Proposal:
    chosen: tuple
    minutes: int
    review: Review
    free: bool = True

    @property
    def minimum(self):
        return self.review.minutes + 3 + 3*len(self.chosen) + 4 + 3

    def agenda(self):
        """Reserve discussion time first. Give each selected mission its own speaking round."""
        if not self.chosen or self.review.context not in [g.context for g in self.chosen]:
            raise ValueError('Choose a mission for the review context.')
        if self.minutes < self.minimum:
            raise ValueError(f'{self.minimum} min')
        free = min(30,self.minutes-self.minimum) if self.free else 0
        if free<3:
            free = 0
        remaining = self.minutes-self.review.minutes-free
        opening = min(10,max(3,remaining//8))
        recap = min(8,max(3,remaining//10))
        change = min(20,max(4,remaining//5))
        rounds = remaining-opening-recap-change
        if rounds<3*len(self.chosen):
            opening,recap,change = 3,3,4
            rounds = remaining-10
        yield 'welcome',opening,None
        yield 'review',self.review.minutes,None
        follow_up = []
        for code in ('listen','rotate'):
            if rounds>20*(len(self.chosen)+len(follow_up)):
                follow_up.append(code)
        length,extra = divmod(rounds,len(self.chosen)+len(follow_up))
        for i,goal in enumerate(self.chosen):
            yield 'round',length+(i<extra),goal
        for i,code in enumerate(follow_up,len(self.chosen)):
            yield code,length+(i<extra),None
        yield 'change',change,None
        if free:
            yield 'free',free,None
        yield 'closing',recap,None

    def materialize(self, db, minutes):
        from mission_lessons import Selection
        available = goals(db)
        if minutes!=self.minutes or any(goal not in available for goal in self.chosen):
            raise ValueError('The mission selection changed. Reopen the planner.')
        steps,picks = [],[]
        for i,(code,duration,goal) in enumerate(self.agenda(),1):
            if code=='review':
                step,notes = self.review.materialize(db,i)
                picks.extend(notes)
            else:
                extra = ''
                if code=='welcome':
                    extra = ' « '+TOPICS[self.review.context.key].question+' »'
                if goal:
                    extra = '  ·  '+goal.mission.key
                    picks.append(Selection(i,goal.mission.id))
                step = activity(db,code,duration,extra)
            steps.append(step)
        return steps,picks


def hosted_times(minutes, durations, free=True, *, fixed=(), allow_overrun=False):
    """Reserve the host activities and share the remaining time between existing steps."""
    reserved = sum(durations[i] for i in fixed)
    count = len(durations)-len(fixed)
    minimum = 6+reserved+count
    if minutes<minimum and not allow_overrun:
        raise ValueError(f'{minimum} min')
    minutes = max(minutes,minimum)-reserved
    opening = min(5,(minutes-count)//2)
    available = minutes-2*opening
    spare = min(30,available-3*count) if free else 0
    spare = spare if spare>=3 else 0
    # Round cumulative boundaries to preserve the exact total and at least one minute per step.
    extra = available-spare-count
    weight = sum(durations)-reserved
    sizes = []
    elapsed = prior = 0
    for i,duration in enumerate(durations):
        if i in fixed:
            sizes.append(duration)
            continue
        elapsed += duration
        end = round(elapsed*extra/weight)
        sizes.append(1+end-prior)
        prior = end
    return opening,sizes,spare,opening


def draft_times(minutes,steps,free):
    """Preserve the chosen discussion time and the travel sample's timed 4–3–2 retelling."""
    fixed = {i for i,s in enumerate(steps) if s.activity_id in (REVIEW,RETELL)}
    return hosted_times(minutes,[s.minutes for s in steps],free,fixed=fixed,allow_overrun=True)


def host_steps(db,steps,picks,minutes,free=True):
    opening,sizes,spare,closing = draft_times(minutes,steps,free)
    result = [activity(db,'welcome',opening)]
    result.extend(replace(s,minutes=n) for s,n in zip(steps,sizes))
    if spare:
        result.append(activity(db,'free',spare))
    result.append(activity(db,'closing',closing))
    return result,[replace(p,position=p.position+1) for p in picks]


def before_closing(steps):
    return next((i for i,s in enumerate(steps) if s.activity_id in (FREE,CLOSING)),len(steps))


def update_review(book,draft,review):
    """Add or edit the discussion on an existing draft without shortening other activities."""
    from mission_lessons import write_steps
    with book.db as db:
        db.execute('BEGIN IMMEDIATE')
        lesson,_ = book.check(draft)
        steps = list(draft.steps)
        i = next((i for i,s in enumerate(steps) if s.activity_id==REVIEW),None)
        adding = i is None
        if adding:
            i = before_closing(steps)
        step,notes = review.materialize(db,i+1)
        if adding:
            steps.insert(i,step)
            picks = [replace(s,position=s.position+1) if s.position>i else s for s in draft.selections]
        else:
            steps[i] = replace(steps[i],minutes=review.minutes)
            picks = [s for s in draft.selections if not (s.position==i+1 and s.role=='prompt'
                     and resolve(db,s.resource_id).kind in REVIEW_KINDS)]
        write_steps(db,draft.id,steps,picks+notes)
        db.execute('UPDATE lm_revision SET version=version+1 WHERE id=?',(draft.id,))
        return book.draft(lesson),i
