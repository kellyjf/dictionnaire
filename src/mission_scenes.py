"""Finite, teacher-preview conversations. No private partner or answer-key resources."""
from dataclasses import dataclass
import json

from missions_text import MISSIONS

FINISH = 'finish'
FREE = 'free'
STARTS = ('15.1', '15.4', 'hotel')


@dataclass(frozen=True)
class Frame:
    stem: str
    endings: tuple


@dataclass(frozen=True)
class Intention:
    label: tuple
    destination: str
    frames: tuple


@dataclass(frozen=True)
class Node:
    key: str
    mission: str
    prompt: str
    choices: tuple


@dataclass(frozen=True)
class Scene:
    key: str
    title: tuple
    goal: tuple
    source: str


@dataclass(frozen=True)
class Script:
    scenes: tuple
    nodes: tuple

    def scene(self, key):
        return next(s for s in self.scenes if s.key == key)

    def node(self, key):
        return next(n for n in self.nodes if n.key == key)

    def validate(self):
        scenes = {s.key for s in self.scenes}
        nodes = {n.key: n for n in self.nodes}
        if scenes != set(STARTS) or len(scenes) != len(self.scenes) or len(nodes) != len(self.nodes):
            raise ValueError('Invalid conversation entry points')
        if FINISH in nodes or FREE not in nodes:
            raise ValueError('Missing free exchange or invalid finish')
        reached = set()

        def visit(key, path):
            if key == FINISH:
                return
            if key not in nodes or key in path:
                raise ValueError(f'Unknown destination or conversation loop · {key}')
            if key in reached:
                return
            node = nodes[key]
            if (not node.prompt.strip() or not node.choices or
                    (key != FREE and node.mission not in scenes)):
                raise ValueError(f'Incomplete turn · {key}')
            for choice in node.choices:
                if len({f.stem for f in choice.frames}) != len(choice.frames):
                    raise ValueError(f'Duplicate opening · {key}')
                if key == FREE and (choice.destination != FINISH or choice.frames):
                    raise ValueError('The free exchange must lead to a finish')
                for frame in choice.frames:
                    if (not frame.stem.strip() or not frame.endings or
                            len(set(frame.endings)) != len(frame.endings) or
                            not all(e.strip() for e in frame.endings)):
                        raise ValueError(f'Invalid completion · {key}')
                visit(choice.destination, path | {key})
            reached.add(key)

        for key in (*STARTS, FREE):
            visit(key, set())
        if reached != nodes.keys():
            raise ValueError('Unreachable conversation turn')
        return self


def travel_source(db, key):
    """Read only the mission goal and the two public replies from the normalized exchange."""
    row = db.execute("""SELECT r.id, r.digest, m.goal_fr, m.goal_en
        FROM lm_mission m JOIN lm_resource r ON m.resource_id=r.id
        WHERE r.kind='mission' AND r.origin=? AND r.source_key=? AND r.retired=0
        AND r.state<>'rejected' AND NOT EXISTS
        (SELECT 1 FROM lm_override WHERE resource_id=r.id)""", (MISSIONS, key)).fetchone()
    if not row:
        raise ValueError(f'Mission unavailable · {key}')
    rid, version, fr, en = row
    turns = {(branch, pos): (speaker, words, targets) for branch, pos, speaker, words, targets in
             db.execute("""SELECT branch,position,speaker,
                 CASE WHEN position=2 AND speaker='B' THEN prompt_fr END,next_json
                 FROM lm_turn WHERE mission_id=?""", (rid,))}
    expected = {('shared', 1): [['reference', 2], ['variation', 2]]}
    for branch in ('reference', 'variation'):
        expected[branch, 2] = [[branch, 3]]
        expected[branch, 3] = []
    if turns.keys() != expected.keys():
        raise ValueError(f'Incomplete Atlas dialogue · {key}')
    for address, destinations in expected.items():
        role, text, next_json = turns[address]
        if (role != ('B' if address[1] == 2 else 'A') or json.loads(next_json) != destinations
                or (role == 'B' and not (text or '').strip())):
            raise ValueError(f'Invalid Atlas turn · {key} · {address}')
    title = ('Un projet', 'Making plans') if key == '15.1' else ('Une hésitation', 'Second thoughts')
    return (Scene(key, title, (fr, en or fr), version),
            turns['reference', 2][1], turns['variation', 2][1])


def intent(fr, en, dest, *frames):
    return Intention((fr, en), dest, tuple(Frame(stem, endings) for stem, endings in frames))


def conversations(db):
    """Combine the two Atlas exchanges into one rehearsal. Reception is locally authored."""
    plan, when, ticket = travel_source(db, '15.1')
    rethink, unsure, reason = travel_source(db, '15.4')
    hotel = Scene('hotel', ('À la réception', 'At reception'),
                  ('Votre chambre est bruyante. Négociez une solution avec la réception.',
                   'Your room is noisy. Agree on a solution with reception.'), 'local/reception-1')
    trips = ('partir.', 'aller à Lyon.', 'rendre visite à des amis.')
    requests = ('changer de chambre ?', 'avoir une chambre au calme ?')
    return Script((plan, rethink, hotel), (
        Node('15.1', '15.1', 'Tu as des projets de voyage ?', (
            intent('Présenter un projet', 'Describe a plan', 'date',
                   ('Je compte', trips), ('Je vais', trips),
                   ('J’ai envie de', ('partir.', 'voir mes amis.'))),
            intent('Exprimer un doute', 'Express a doubt', 'doubt',
                   ('Je me demande si', ('je dois partir.', 'je vais pouvoir partir.'))),
        )),
        Node('date', '15.1', when, (
            intent('Préciser la date', 'Give a date', 'ticket',
                   ('En mai.', ('Tu viens ?', 'Tu es libre ?')),
                   ('Je pars', ('en mai.', 'le mois prochain.'))),
        )),
        Node('ticket', '15.1', ticket, (
            intent('Donner la première étape', 'Name the first step', FINISH,
                   ('Non, je vais', ('comparer les prix.', 'regarder les horaires.')),
                   ('Oui, je dois encore', ('réserver une chambre.', 'prévenir mes amis.'))),
            intent('Revoir le projet · 15.4', 'Reconsider the trip · 15.4', 'obstacle',
                   ('Non, j’attends de', ('voir les prix.', 'connaître mes dates de congé.')),
                   ('Non, je me demande si', ('je peux encore partir.', 'je dois reporter le voyage.'))),
        )),
        Node('15.4', '15.4', 'Alors, tu pars toujours ?', (
            intent('Hésiter', 'Express uncertainty', 'doubt',
                   ('Je me demande si', ('je dois partir.', 'je peux encore partir.')),
                   ('Je ne sais pas si', ('je peux encore partir.', 'je vais pouvoir venir.'))),
            intent('Reporter le voyage', 'Postpone the trip', 'obstacle',
                   ('Je pense', ('partir plus tard.', 'reporter le voyage.'))),
        )),
        Node('doubt', '15.4', unsure, (
            intent('Expliquer le doute', 'Explain your hesitation', 'decision',
                   ('Oui,', ('les billets sont chers.', 'je n’ai pas encore mes dates.'))),
        )),
        Node('obstacle', '15.4', reason, (
            intent('Expliquer la difficulté', 'Explain the difficulty', 'decision',
                   ('Les billets', ('coûtent trop cher.', 'ont augmenté.')),
                   ('Mes amis.', ('Ils vont me manquer.', 'Ils ne peuvent plus venir.'))),
        )),
        Node('decision', '15.4', 'Qu’est-ce qui pourrait te faire changer d’avis ?', (
            intent('Poser une condition', 'Give a condition', FINISH,
                   ('Si les prix baissent,', ('je partirai.', 'je prendrai mon billet.')),
                   ('Je partirai à condition que', ('les prix baissent.', 'mes amis puissent venir.'))),
            intent('Le dire autrement', 'Put it another way', FINISH,
                   ('Un billet moins cher', ('changerait tout.', 'me ferait changer d’avis.'))),
        )),
        Node('hotel', 'hotel', 'Bonsoir, que se passe-t-il ?', (
            intent('Signaler le bruit', 'Report the noise', 'request',
                   ('Ma chambre', ('est trop bruyante.', 'donne sur une rue très passante.')),
                   ('Il y a', ('trop de bruit dans ma chambre.', 'une fête à côté.'))),
        )),
        Node('request', 'hotel', 'Je comprends. Que puis-je faire pour vous ?', (
            intent('Demander une autre chambre', 'Request a room change', 'full',
                   ('Serait-il possible de', requests), ('Est-ce que je peux', requests),
                   ('Auriez-vous', ('une chambre plus calme ?', 'une autre chambre ?'))),
        )),
        Node('full', 'hotel', 'Désolé, nous sommes complets ce soir.', (
            intent('Demander pour demain', 'Ask about tomorrow', 'tomorrow',
                   ('Et', ('demain matin ?', 'pour demain soir ?')),
                   ('Pourrais-je', ('changer de chambre demain ?',))),
            intent('Dormir au calme ce soir', 'Find a quieter solution tonight', 'quiet',
                   ('Auriez-vous', ('des bouchons d’oreilles ?',)),
                   ('Pourriez-vous', ('me donner des bouchons d’oreilles ?',))),
            intent('Proposer autre chose', 'Try another solution', FREE),
        )),
        Node('tomorrow', 'hotel', 'Une chambre côté cour se libère demain à midi. Cela vous convient ?', (
            intent('Confirmer le changement', 'Confirm the change', FINISH,
                   ('Oui, merci.', ('Je passerai à midi.', 'Je vous laisse mes bagages.'))),
            intent('Négocier autrement', 'Negotiate another way', FREE),
        )),
        Node('quiet', 'hotel', 'Je peux vous apporter des bouchons. Cela vous aiderait ?', (
            intent('Répondre à la proposition', 'Respond to the offer', FINISH,
                   ('Oui,', ('merci beaucoup.', 'cela devrait suffire.')),
                   ('Non,', ('je préfère une autre solution.',))),
            intent('Continuer à négocier', 'Keep negotiating', FREE),
        )),
        Node(FREE, '', 'À vous de poursuivre la conversation.', (
            intent('Échange libre', 'Free exchange', FINISH),
        )),
    )).validate()
