"""The handbook's offline travel lesson. Installing the sample grants no distribution rights."""
import json
from uuid import uuid4

from missions_source import ATLAS, resource

ORIGIN = 'local/travel'
# Stable key, duration, activity name, classroom directions and facilitator cue.
ACTIVITIES = (
    ('opening', 5, 'Un projet à deux', 'Plans in pairs',
     'Qu’aimerais-tu faire l’année prochaine ? Complète « Je vais… » avec un verbe. Ajoute un lieu ou une date. Pose la même question à ton partenaire.',
     'What would you like to do next year? Start with one verb, add a place or date and ask your partner.',
     'Former quatre binômes. Recueillir deux idées sans interrompre les échanges.'),
    ('contrast', 10, 'Aider ou assister ?', 'Choosing a verb',
     'Une voisine prépare une exposition. Le soir, tu vas au vernissage. Raconte les deux scènes avec aider et assister. Quels mots suivent chaque verbe ?',
     'A neighbour is preparing an exhibition. You go to the opening. Use a different verb in each scene and compare what follows it.',
     'Demander ce que la personne veut dire avant de proposer une correction.'),
    ('luggage', 10, 'Dans ma valise', 'Packing a bag',
     'La personne qui voyage lit les six mots, puis cache sa liste. Elle nomme trois objets utiles et explique son choix. L’autre devine la destination et propose un objet de plus.',
     'The traveller reads the six words, hides the list and explains three choices. The listener guesses the destination and suggests one more item.',
     'Montrer les objets, puis masquer les étiquettes. Accepter un objet proposé par le groupe.'),
    ('workshop', 15, 'À quelle condition ?', 'Under what condition?',
     'Choisis une contrainte et un projet. Commence par « Si je peux… » et donne le résultat au futur. Déplace la condition à la fin. Essaie ensuite sans modèle.',
     'Choose a constraint and a plan. Put the result in the future. Move the condition to the end, then try without a cue.',
     'Faire entendre peux et puisse. Garder le second connecteur facultatif.'),
    ('story', 15, 'Cinq phrases', 'Five sentences',
     'Raconte ton projet en cinq phrases. Donne une intention, une raison, un obstacle, une condition et une première étape. Recommence en changeant l’obstacle, puis sans regarder la fiche.',
     'Tell your story in five sentences. Give an intention, reason, obstacle, condition and first step. Change the obstacle, then speak without this card.',
     'Faire retrouver la phrase qui explique l’hésitation. Retirer les indices progressivement.'),
    ('missions', 20, 'Le voyage en question', 'A change of plans',
     'Présente ton projet. Écoute la question et adapte ta décision. À mi-parcours, échangez les rôles et les fiches. Vérifiez ensemble le projet, la première étape et la condition.',
     'Present your plan and respond to a question. Halfway through, swap roles and sheets. Check the plan, first step and condition together.',
     'Donner la fiche partenaire séparément. Distinguer la réussite de la mission et la forme utilisée.'),
    ('retell', 10, 'Quatre, trois, deux', 'Four, three, two',
     'Raconte la même histoire à trois personnes. Tu as quatre minutes, puis trois, puis deux. Garde la condition essentielle. Après chaque tour, change de partenaire.',
     'Tell the story to three listeners in four, three and two minutes. Keep the main condition and change partners after each turn.',
     'Prévoir deux transitions de trente secondes. Inverser les rôles à la prochaine séance.'),
    ('exit', 5, 'Une nouvelle situation', 'A new situation',
     'Une place se libère pour un concert demain. Iras-tu ? Dis ce qui pourrait changer ta décision, sans regarder les phrases précédentes. Garde une question pour la prochaine rencontre.',
     'A ticket becomes available for a concert tomorrow. Will you go? Explain what could change your mind without looking back. Bring one question to the next meeting.',
     'Noter une difficulté anonyme et préparer une question différente pour la prochaine fois.'),
)

RESOURCES = (
    ('theme','next-year','L’année prochaine','Next year'),
    ('situation','travel','Voyager entre amis','Travel with friends'),
    ('goal','condition','Exprimer une condition','Express a condition'),
    ('vocabulary','bag','Un passeport · un billet · un plan · une gourde · un pull · une trousse',
     'A passport · a ticket · a map · a water bottle · a jumper · a washbag'),
    ('vocabulary','saving','Mettre de l’argent de côté','To save money'),
    ('vocabulary','advance','S’y prendre à l’avance','To plan ahead'),
    ('partner','surprise','Les billets ont augmenté de 30 %. Annonce la hausse. Demande ce qui ferait changer la décision. Reformule le projet et attends la confirmation.',
     'Ticket prices have gone up by 30%. Break the news. Ask what would change the decision. Restate the plan and ask for confirmation.'),
    ('key','verbs','J’aide ma voisine à préparer son exposition. J’assiste au vernissage. On peut aussi assister une personne dans son travail.',
     'Helping someone and attending an event involve different complements.'),
    ('key','mood','Si je peux partir, je réserverai. Je réserverai à condition que je puisse partir.',
     'Listen for the difference between the indicative and the subjunctive.'),
)
# Step numbers are one-based throughout the database.
CHOICES = ((2,'verbs','key'), (3,'bag','prompt'), (4,'use-0088','prompt'),
           (4,'use-0090','prompt'), (4,'mood','key'), (5,'saving','prompt'),
           (6,'15.1','prompt'), (6,'15.4','prompt'), (6,'surprise','partner'))


def pilot_ids(db):
    return {key: rid for key,rid in db.execute("""
        SELECT source_key,id FROM lm_resource WHERE origin=?
        OR (kind='mission' AND source_key IN ('15.1','15.4'))
        OR (origin=? AND kind='use' AND source_key IN ('use-0088','use-0090'))""", (ORIGIN,ATLAS))}


def install_pilot(db):
    """Explicit, idempotent installation on a trial library. Keep imports untouched."""
    with db:
        db.execute('BEGIN IMMEDIATE')
        ids = pilot_ids(db)
        if 'travel' in ids:
            return ids
        if not {'15.1','15.4','use-0088','use-0090'} <= ids.keys():
            raise ValueError('Import missions 15.1, 15.4 and both conditional uses first.')
        for kind,code,fr,en in RESOURCES:
            ids[code] = resource(db,kind,ORIGIN,code,fr,en,code)
        for code,minutes,fr,en,prompt,support,cue in ACTIVITIES:
            rid = ids[code] = resource(db,'activity',ORIGIN,code,fr,en,[minutes,prompt,support,cue])
            db.execute('INSERT INTO lm_activity VALUES (?,?,2,NULL,?,?,?,?)',
                       (rid, minutes, '["A","B"]', '["papier"]', json.dumps([prompt,support]), cue))
        def edge(a, relation, b, fr, en, weight=3):
            db.execute("INSERT INTO lm_edge VALUES (?,?,?,?,?,?,'approved')",
                       (ids[a],relation,ids[b],weight,fr,en))

        edge('next-year','takes_place_in','travel','Préparer un voyage','Plan a trip')
        for code in ('15.1','15.4'):
            edge('travel','practises',code,'Voyage · mission '+code,'Travel · mission '+code)
            edge(code,'practises','condition','Dire ce qui changerait le projet','Say what could change the plan')
        for code in ('bag','saving','advance'):
            edge('travel','illustrated_by',code,'Vocabulaire du voyage','Travel vocabulary')
        edge('travel','practises','condition','Le départ dépend du prix','The trip depends on the fare')
        edge('workshop','practises','condition','Atelier oral','Oral practice')
        for code,mood in [('use-0088','indicative'),('use-0090','subjunctive')]:
            fr = 'indicatif' if code=='use-0088' else 'subjonctif'
            edge('condition','practises',code,'Condition + '+fr,'Condition + '+mood)
            for rid, in db.execute("""SELECT r.id FROM lm_resource r JOIN lm_atlas_example e
                    ON r.source_key=e.id WHERE r.kind='example' AND r.origin=? AND e.use_id=?""", (ATLAS,code)):
                ids[rid] = rid
                edge(code,'illustrated_by',rid,'Exemple de '+code,'Example of '+code,2)
        db.execute('INSERT INTO lm_target VALUES (?,?,?,?,?)',
                   (str(uuid4()),ids['condition'],'production','Exprimer une condition sans modèle',ids['travel']))
        return pilot_ids(db)
