"""Suggestions for the selected activity. A teacher can always adapt the draft."""
from dataclasses import dataclass

from mission_catalog import Resource, content, fold, resolve
from mission_lessons import Conflict, Selection, Step, move
from mission_pilot import ACTIVITIES as TRAVEL_ACTIVITIES, ORIGIN as TRAVEL, classroom_text
from mission_planning import ACTIVITIES, ORIGIN as PLANNER, REVIEW, activity, before_closing
from mission_topics import REVIEW_KINDS
from missions_source import resource_id


@dataclass(frozen=True)
class Need:
    title: tuple
    help: tuple
    kind: str
    keys: tuple = ()
    required: bool = False
    role: str = 'prompt'
    preferred_key: str = ''

    def matches(self, resource):
        if self.kind=='review':
            return resource.kind in REVIEW_KINDS
        if self.kind=='topic':
            return resource.kind in ('conversation_context','theme','situation')
        if self.kind=='intention':
            return resource.kind in ('function','semantic_goal','pattern','goal')
        return resource.kind==self.kind and (not self.keys or resource.key in self.keys)


EXAMPLE = Need(('Phrase modèle','Model sentence'),
               ('Proposez une phrase dont le groupe pourra changer la fin.',
                'Give the group a sentence and ask them to change the ending.'),'example')
MISSION = Need(('Mission','Speaking goal'),
               ('Choisissez ce que le binôme doit réussir à dire.',
                'Choose what the pair should achieve in the conversation.'),'mission',required=True)
REPEAT = Need(('Rappel de la mission','Mission reminder'),
              ('Reprenez une mission précédente ou choisissez un nouvel objectif.',
               'Repeat an earlier mission or choose another goal.'),'mission')

# Use the source and stable key. Travel and planner templates can share a name.
GUIDES = {
    (PLANNER,'connect'): (
        Need(('Connecteur','Connector'),
             ('Reliez deux idées et expliquez le rapport entre elles.',
              'Join two ideas and explain how they relate.'),'use',required=True),),
    (PLANNER,'model'): (
        Need(('Phrase modèle','Model sentence'),
             ('Changez un détail de la phrase et posez une question.',
              'Change one detail in the example and ask a follow-up question.'),'example',required=True),),
    (PLANNER,'complete'): (
        Need(('Amorce','Sentence starter'),
             ('Imaginez deux fins pour cette amorce.',
              'Invent two endings for this starter.'),'starter',required=True),),
    (PLANNER,'rephrase'): (
        Need(('Intention','Speaking goal'),
             ('Exprimez la même intention de deux façons et comparez le ton.',
              'Express the same intention twice and compare the tone.'),'intention',required=True),),
    (PLANNER,'opening'): (
        Need(('Sujet','Topic'),
             ('Posez une question sur ce sujet à votre partenaire.',
              'Ask a partner a question about this topic.'),'topic'),),
    (TRAVEL,'luggage'): (
        Need(('Liste de six mots','Six-word list'),
             ('Le voyageur doit lire les six objets avant de cacher la liste.',
              'The traveller reads these six objects before covering the list.'),
             'vocabulary',('bag',),True),),
    (TRAVEL,'contrast'): (
        Need(('Corrigé des verbes','Verb answer key'),
             ('Gardez les exemples avec « aider » et « assister » pour la correction.',
              'Keep the examples with « aider » and « assister » for feedback.'),
             'key',('verbs',),role='key'),),
    (TRAVEL,'workshop'): (
        Need(('Condition avec « si »','Condition with « si »'),
             ('Faites suivre « si » du présent et donnez le résultat au futur.',
              'Use the present after « si » and the future for the result.'),
             'use',('use-0088',),True),
        Need(('Phrase modèle','Model sentence'),
             ('Choisissez un modèle avec « si » au présent et le résultat au futur.',
              'Choose a model with « si » in the present and a result in the future.'),
             'example',preferred_key='si-pattern-04'),
        Need(('« À condition que »','« À condition que »'),
             ('Comparez avec une condition au subjonctif.',
              'Contrast this with a condition using the subjunctive.'),'use',('use-0090',)),
        Need(('Corrigé des modes','Mood answer key'),
             ('Comparez « je peux » et « je puisse » après les essais.',
              'Compare « je peux » and « je puisse » after the group has tried.'),
             'key',('mood',),role='key')),
    (TRAVEL,'story'): (
        Need(('Vocabulaire du projet','Planning vocabulary'),
             ('Proposez une expression pour parler du budget ou de la préparation.',
              'Offer a phrase about saving or planning ahead.'),'vocabulary',('saving','advance')),),
    (TRAVEL,'missions'): (
        Need(('Projet de départ','Initial plan'),
             ('Demandez au binôme de présenter son projet et la première étape.',
              'Ask the pair to describe a plan and the first step.'),'mission',('15.1',),True),
        Need(('Imprévu','Live cue'),
             ('Après la première proposition, annoncez ce changement ou écrivez votre propre consigne.',
              'After the first proposal, announce this change or write your own cue.'),
             'partner',required=True,role='partner'),
        Need(('Réagir au changement','Respond to the change'),
             ('Invitez le binôme à reconsidérer son choix.',
              'Invite the pair to reconsider their decision.'),'mission',('15.4',)), EXAMPLE),
    (PLANNER,'round'): (MISSION,EXAMPLE),
    (PLANNER,'rotate'): (REPEAT,EXAMPLE),
    (PLANNER,'change'): (REPEAT,),
    (PLANNER,'review'): (
        Need(('Point de langue ou expression','Language point or expression'),
             ('Choisissez au moins un élément pour la discussion.',
              'Choose at least one item to discuss together.'),'review',required=True),),
}


def needs(activity):
    return GUIDES.get((activity.origin,activity.key),()) if activity else ()


def attached(need, picks, catalog):
    return {p.resource_id for p in picks if p.role==need.role and
            (r:=catalog.items.get(p.resource_id)) and not r.conflict and
            (need.role=='partner' or need.matches(r))}


def missing(guide, picks, catalog):
    return [need for need in guide if need.required and not attached(need,picks,catalog)]


def mission_models(catalog, picks):
    """Follow the mission's own sentence patterns, never an indirect topic link."""
    for p in picks:
        r = catalog.items.get(p.resource_id)
        if p.role!='prompt' or not r or r.kind!='mission':
            continue
        for pattern,*_ in catalog.references.get(r.id,()):
            if catalog.items[pattern].kind=='pattern':
                for ident,*_ in catalog.references.get(pattern,()):
                    if catalog.items[ident].kind=='example':
                        yield ident


def suggestions(need, picks, catalog, language, *, preferred=()):
    """Follow the selected connectors or missions for models, independent of Explorer filters."""
    catalog.refresh()
    selected = attached(need,picks,catalog)
    related = set()
    if need==EXAMPLE:
        related.update(mission_models(catalog,picks))
    elif need.kind=='example':
        for p in picks:
            r = catalog.items.get(p.resource_id)
            if p.role!='prompt' or not r:
                continue
            if r.kind=='use':
                for links in (catalog.edges,catalog.references):
                    related.update(rid for rid,*_ in links.get(r.id,()) if catalog.items[rid].kind=='example')
    choices = []
    for r in catalog.items.values():
        if r.conflict or not (need.matches(r) or r.id in selected):
            continue
        # Never suggest a private cue written for another activity.
        if r.kind=='partner' and r.id not in selected and (r.origin!=TRAVEL or selected):
            continue
        if (related or need==EXAMPLE) and r.id not in related and r.id not in selected:
            continue
        choices.append(r)
    return sorted(choices,key=lambda r:(r.id not in selected,r.key!=need.preferred_key,r.id not in preferred,fold(r.fr),r.id))


# Reverse lookup is stricter than browsing suggestions. A graph path by itself
# does not establish a teaching use, e.g. every example linked to « si ».
_TRAVEL_TEMPLATES = {key:((fr,en),minutes,(prompt,support),cue)
                     for key,minutes,fr,en,prompt,support,cue in TRAVEL_ACTIVITIES}


@dataclass(frozen=True)
class ActivityChoice:
    resource: Resource
    template: tuple
    title: tuple
    need: Need
    step: Step
    existing: int = 0    # one-based position, zero for an insertion
    linked: bool = False

    def prepare(self,draft):
        """Preview and save use identical step order, duration and audience."""
        steps,picks = draft.steps,draft.selections
        position = self.existing
        if not position:
            position = before_closing(steps)+1
            steps,picks = move((*steps,self.step),picks,len(steps)+1,position)
        if not self.linked:
            rank = 1+max((p.rank for p in picks if p.position==position),default=-1)
            picks = [*picks,Selection(position,self.resource.id,self.need.role,rank)]
        return steps,picks,position


def activity_choices(catalog, resource, draft):
    """List only templates with an explicit use for this single resource."""
    catalog.refresh()
    if not resource or resource.conflict or resource!=catalog.items.get(resource.id):
        return []
    if resource.kind=='partner' and resource.origin!=TRAVEL:
        return []
    try:
        content(catalog.db,resource)
    except ValueError:
        return []
    picks = draft.selections if draft else ()
    practiced = any(p.resource_id==resource.id and p.role=='prompt' for p in picks)
    choices = []
    for template,guide in GUIDES.items():
        need = next((g for g in guide if g.matches(resource)),None)
        if not need or (need==REPEAT and not practiced):
            continue
        origin,key = template
        if need.preferred_key and resource.key!=need.preferred_key:
            continue
        rid = resource_id('activity',origin,key)
        stored = catalog.items.get(rid)
        if (stored and stored.conflict) or (not stored and origin==TRAVEL):
            continue
        title,minutes,directions,_ = (_TRAVEL_TEMPLATES if origin==TRAVEL else ACTIVITIES)[key]
        existing = []
        for pos,step in enumerate(draft.steps if draft else (),1):
            if step.activity_id!=rid:
                continue
            here = [p for p in picks if p.position==pos]
            used = attached(need,here,catalog)
            linked = resource.id in used
            if not linked:
                if used and rid!=REVIEW and need!=EXAMPLE:
                    continue
                if need==EXAMPLE and resource.id not in mission_models(catalog,here):
                    continue
            existing.append(ActivityChoice(resource,template,title,need,step,pos,linked))
        if need!=EXAMPLE and not any(c.linked for c in existing) and not (existing and rid==REVIEW):
            suffix = '  ·  '+resource.key if template==(PLANNER,'round') else ''
            step = Step(rid,minutes,*(classroom_text(line)+suffix for line in directions))
            choices.append(ActivityChoice(resource,template,title,need,step))
        choices.extend(existing)
    return sorted(choices,key=lambda c:(c.linked,bool(c.existing),not c.need.required))


def apply_choice(book,catalog,draft,choice):
    """Create the template if necessary and link the selected item in one transaction."""
    with book.db as db:
        db.execute('BEGIN IMMEDIATE')
        lesson,_ = book.check(draft)
        if (resolve(db,choice.resource.id)!=choice.resource or
                choice not in activity_choices(catalog,choice.resource,draft)):
            raise Conflict()
        steps,picks,position = choice.prepare(draft)
        if not choice.linked:
            origin,key = choice.template
            if not choice.existing and origin==PLANNER:
                activity(db,key,choice.step.minutes)
            book.activity_content(steps[position-1],[p for p in picks if p.position==position],for_review=True)
            book.replace_steps(draft,steps,picks)
        return book.draft(lesson),position
