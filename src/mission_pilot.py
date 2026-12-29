"""The handbook's offline travel lesson. Installing the sample grants no distribution rights."""
import json
import re
from uuid import uuid4

from missions_source import ATLAS, resource

ORIGIN = 'local/travel'
# Stable key, duration, activity name, classroom directions and facilitator cue.
ACTIVITIES = (
    ('opening', 5, 'Un projet à deux', 'Plans in pairs',
     'Qu’aimerais-tu faire l’année prochaine ? Complète « Je vais… » avec un verbe. Ajoute un lieu ou une date. Pose la même question à ton partenaire.',
     'What would you like to do next year? Complete « Je vais… » with an infinitive. Add a place or a date. Ask your partner « Qu’aimerais-tu faire l’année prochaine ? »',
     'Former quatre binômes. Recueillir deux idées sans interrompre les échanges.'),
    ('contrast', 10, 'Aider ou assister ?', 'Choosing a verb',
     'Une voisine prépare une exposition. Le soir, tu vas au vernissage. Raconte les deux scènes avec aider et assister. Quels mots suivent chaque verbe ?',
     'A neighbour is preparing an exhibition. You go to the opening that evening. Describe the two scenes using « aider » and « assister ». What follows each verb?',
     'Demander ce que la personne veut dire avant de proposer une correction.'),
    ('luggage', 10, 'Dans ma valise', 'Packing a bag',
     'La personne qui voyage lit les six mots, puis cache sa liste. Elle nomme trois objets utiles et explique son choix. L’autre devine la destination et propose un objet de plus.',
     'The traveller reads the six words on the speaker card, covers the list and names three useful items aloud. After hearing why, the listener guesses the destination and suggests one more item.',
     'Montrer les objets, puis masquer les étiquettes. Accepter un objet proposé par le groupe.'),
    ('workshop', 15, 'À quelle condition ?', 'Under what condition?',
     'Choisis une contrainte et un projet. Commence par « Si je peux… » et donne le résultat au futur. Déplace la condition à la fin. Essaie ensuite sans modèle.',
     'Choose a condition and a plan. Say a sentence starting with « Si je peux… » and give the result in the future tense. Move the condition to the end. Then try again without looking.',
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
     'Tell the same story three times. Take four minutes, then three, then two. Keep the main condition and change partners after each turn.',
     'Prévoir deux transitions de trente secondes. Inverser les rôles à la prochaine séance.'),
    ('exit', 5, 'Une nouvelle situation', 'A new situation',
     'Une place se libère pour un concert demain. Iras-tu ? Dis ce qui pourrait changer ta décision, sans regarder les phrases précédentes. Garde une question pour la prochaine rencontre.',
     'A ticket becomes available for a concert tomorrow. Will you go? Explain what could change your mind without looking back. Bring one question to the next meeting.',
     'Noter une difficulté anonyme et préparer une question différente pour la prochaine fois.'),
)

# Match the original wording as well as the translation. Never replace a teacher's edit.
_EARLIER_SUPPORT = {
    'opening': 'What would you like to do next year? Start with one verb, add a place or date and ask your partner.',
    'contrast': 'A neighbour is preparing an exhibition. You go to the opening. Use a different verb in each scene and compare what follows it.',
    'luggage': 'The traveller reads the six words, hides the list and explains three choices. The listener guesses the destination and suggests one more item.',
    'workshop': 'Choose a constraint and a plan. Put the result in the future. Move the condition to the end, then try without a cue.',
    'retell': 'Tell the story to three listeners in four, three and two minutes. Keep the main condition and change partners after each turn.',
}
PRINT_DIRECTIONS = {(fr, _EARLIER_SUPPORT[code]): en
                    for code, _, _, _, fr, en, _ in ACTIVITIES if code in _EARLIER_SUPPORT}
PRINT_TITLES = {fr: en for _, _, fr, en, *_ in ACTIVITIES}
_CUES = {
    'opening': 'Form four pairs. Listen for two ideas without interrupting.',
    'contrast': 'Ask what the speaker means before suggesting a correction.',
    'luggage': 'Show the objects, then hide their labels. Accept an item suggested by the group.',
    'workshop': 'Say « peux » and « puisse » aloud. Keep the second connector optional.',
    'story': 'Ask which sentence explains the hesitation. Gradually remove the prompts.',
    'missions': 'Give the partner a separate card. Check whether the speaker reached the goal and which form they used.',
    'retell': 'Allow 30 seconds for each change of partner. Reverse roles next time.',
    'exit': 'Save an anonymous observation in Meeting and journal. Write a fresh prompt for next time.',
}
PRINT_CUES = {cue: _CUES[code] for code, *_, cue in ACTIVITIES}

PARTNER_FR = ('Les billets ont augmenté de 30 %. Annonce la hausse. Demande ce qui ferait changer la décision. '
              'Reformule le projet et attends la confirmation.')
PARTNER_EN = ('Tell your partner « Les billets ont augmenté de 30 %. » Ask what would change the decision. '
              'Restate the plan and wait for confirmation.')
_EARLIER_PARTNER = ('Ticket prices have gone up by 30%. Break the news. Ask what would change the decision. '
                    'Restate the plan and ask for confirmation.')
PRINT_DIRECTIONS[PARTNER_FR, _EARLIER_PARTNER] = PARTNER_EN

# Existing editions keep the exact source records and checksums used at publication.
# Adapt only the stock role-card directions for one shared participant handout.
PAIR_PROMPT = (
    'L’orateur lit sa mission et lance l’échange. Le partenaire demande une précision. Échangez les rôles et les fiches.',
    'The speaker reads the goal and starts the exchange. The partner asks for a detail. Swap roles and handouts.')
_STOCK_TEXT = {text for *_,fr,en,cue in ACTIVITIES for text in (fr,en,cue)} | set(_CUES.values())
SHARED_WORDING = {
    'Échangez les rôles et les fiches.': 'Inversez les rôles.',
    'échangez les rôles et les fiches.': 'inversez les rôles.',
    'Swap roles and handouts.': 'Swap roles.',
    'swap roles and sheets.': 'swap roles.',
    'the six words on the speaker card': 'the six words on this handout',
    'Donner la fiche partenaire séparément.': 'Laisser chaque binôme présenter son projet avant d’intervenir.',
    'Give the partner a separate card.': 'Let each pair present their plan before intervening.',
}
LIVE_FR = ('Après la première proposition, annoncez « Les billets ont augmenté de 30 %. » '
           'Demandez au groupe ce qui change et faites préciser la nouvelle décision.')
LIVE_EN = ('After the first proposal, announce « Les billets ont augmenté de 30 %. » '
           'Ask what changes and have the pair confirm their new decision.')


def pair_template(text, prompt):
    if not text:
        return False
    base,separator,key = text.partition('  ·  ')
    return base==prompt and (not separator or bool(re.fullmatch(r'\d+\.\d+',key)))


def classroom_text(text):
    if not text:
        return text
    # Planned rounds can end in a mission number. Leave all teacher edits intact.
    if text not in _STOCK_TEXT and not any(pair_template(text,prompt) for prompt in PAIR_PROMPT):
        return text
    for old,new in SHARED_WORDING.items():
        text = text.replace(old,new)
    return text


def live_cue(fr,en):
    if fr==PARTNER_FR and en in (PARTNER_EN,_EARLIER_PARTNER):
        return LIVE_FR,LIVE_EN
    return fr,en


EARLIER_MOOD_KEY = 'Si je peux partir, je réserverai. Je réserverai à condition que je puisse partir.'
MOOD_KEY = ('Si je peux partir, tu réserveras. Tu réserveras à condition que je puisse partir. '
            'Je réserverai à condition de pouvoir partir.')
MOOD_GUIDE = 'Listen for the difference between the indicative and the subjunctive.'

RESOURCES = (
    ('theme','next-year','L’année prochaine','Next year'),
    ('situation','travel','Voyager entre amis','Travel with friends'),
    ('goal','condition','Exprimer une condition','Express a condition'),
    ('vocabulary','bag','Un passeport · un billet · un plan · une gourde · un pull · une trousse',
     'A passport · a ticket · a map · a water bottle · a jumper · a washbag'),
    ('vocabulary','saving','Mettre de l’argent de côté','To save money'),
    ('vocabulary','advance','S’y prendre à l’avance','To plan ahead'),
    ('partner','surprise',PARTNER_FR,PARTNER_EN),
    ('key','verbs','J’aide ma voisine à préparer son exposition. J’assiste au vernissage. On peut aussi assister une personne dans son travail.',
     'Helping someone and attending an event involve different complements.'),
    ('key','mood',MOOD_KEY,MOOD_GUIDE),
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
