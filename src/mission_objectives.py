"""Offline two-clause exercises. The family identifies the relationship, not a grade."""
from dataclasses import dataclass
from functools import lru_cache

from mission_catalog import fold


@dataclass(frozen=True)
class Objective:
    title: tuple
    dependent: tuple
    main: tuple
    toward_main: bool
    preferred: tuple
    # Each example is a pair of simple clauses, with a starter boundary.
    examples: tuple

    def pairs(self):
        return tuple(tuple(part.replace('|', '') for part in pair) for pair in self.examples)


# First clause here is the movable idea, second the main idea. The learner
# sees them in the starting order of the preferred construction.
OBJECTIVES = {
    'fam-007': Objective(('Poser une condition', 'Set a condition'),
        ('Condition', 'Condition'), ('Résultat', 'Result'), True, (88, 90, 89), (
            ('je peux| partir', 'je réserverai|'),
            ('j’ai| assez d’argent', 'je partirai|'),
            ('je peux| partir', 'tu réserveras|'),
            ('j’ai| assez d’argent', 'tu partiras|'),
            ('je suis| libre', 'je partirai| en mai'),
            ('je pourrai| partir', 'je réserverai|'))),
    'fam-002': Objective(('Donner une raison', 'Give a reason'),
        ('Raison', 'Reason'), ('Résultat', 'Result'), True, (13, 15, 16), (
            ('il pleut| beaucoup', 'on prend| la voiture'),
            ('il y a| une grève', 'on va| rentrer à pied'),
            ('je suis| fatigué', 'je préfère| rester ici'))),
    'fam-003': Objective(('Montrer une conséquence', 'Show a consequence'),
        ('Conséquence', 'Consequence'), ('Cause', 'Cause'), False, (29, 30, 31), (
            ('on prend| la voiture', 'il pleut| beaucoup'),
            ('on va| rentrer à pied', 'il y a| une grève'))),
    'fam-005': Objective(('Déjouer une attente', 'Defy an expectation'),
        ('Obstacle', 'Obstacle'), ('Résultat', 'Result'), True, (62, 63, 56), (
            ('il pleut| beaucoup', 'on va| au parc'),
            ('je suis| fatigué', 'je continue| à marcher'),
            ('il fait| froid', 'on mange| dehors'))),
    'fam-006': Objective(('Exprimer un but', 'Explain a purpose'),
        ('But', 'Purpose'), ('Action', 'Action'), False, (75, 74, 76), (
            ('tu peux| suivre', 'je parle| lentement'),
            ('j’ai| le temps de lire', 'je pars| tôt'),
            ('nous pouvons| discuter', 'nous arrivons| en avance'))),
    'fam-010': Objective(('Situer un événement', 'Place an event in time'),
        ('Repère', 'Time cue'), ('Événement', 'Event'), True, (138, 140, 144), (
            ('le train arrive| en gare', 'les voyageurs se lèvent|'),
            ('je pars| de chez moi', 'je ferme| la porte'),
            ('les invités arrivent|', 'on prépare| le café'))),
    'fam-004': Objective(('Marquer un contraste', 'Contrast two ideas'),
        ('Contraste', 'Contrast'), ('Constat', 'Observation'), False, (44, 48, 49), (
            ('tu préfères| la ville', 'je préfère| la campagne'),
            ('le bus coûte| moins cher', 'le train va| plus vite'))),
    'fam-001': Objective(('Ajouter une idée', 'Add information'),
        ('Ajout', 'Addition'), ('Première idée', 'First idea'), False, (1, 3, 4), (
            ('je peux| te conduire', 'je peux| porter ton sac'),
            ('il y a| un jardin', 'il y a| une terrasse'))),
    'fam-008': Objective(('Proposer un choix', 'Offer alternatives'),
        ('Autre choix', 'Alternative'), ('Premier choix', 'First option'), False, (104, 105, 107), (
            ('on peut| rentrer à pied', 'on peut| prendre le bus'),
            ('on peut| lire au calme', 'on peut| jouer aux cartes'))),
    'fam-009': Objective(('Faire une comparaison', 'Make a comparison'),
        ('Référence', 'Reference'), ('Observation', 'Observation'), True, (116, 118, 120), (
            ('tu fais| du vélo', 'je fais| du ski'),
            ('il respire|', 'il chante|'))),
    'fam-011': Objective(('Illustrer une idée', 'Give an example'),
        ('Exemple', 'Example'), ('Idée', 'Idea'), False, (153, 158), (
            ('on peut| louer un vélo', 'on peut| voyager sans voiture'),
            ('il y a| un concert ce soir', 'il y a| beaucoup de spectacles'))),
    'fam-012': Objective(('Reformuler', 'Rephrase an idea'),
        ('Reformulation', 'Restatement'), ('Idée', 'Idea'), False, (163, 164, 171), (
            ('on va| arriver en retard', 'on va| rater le début du film'),
            ('je suis| libre', 'je peux| venir'))),
    'fam-013': Objective(('Poser une limite', 'Qualify a statement'),
        ('Limite', 'Limit'), ('Projet', 'Plan'), True, (175, 176, 180), (
            ('il pleut| beaucoup', 'on va| au parc'),
            ('il y a| une grève', 'on prend| le train'))),
    'fam-014': Objective(('Organiser ses idées', 'Organize ideas'),
        ('Suite', 'Next point'), ('Sujet', 'Topic'), False, (196, 197, 198), (
            ('il faut| réserver une salle', 'on va| organiser une fête'),
            ('tu peux| venir aussi', 'on va| au parc'))),
    'fam-015': Objective(('Tirer une conclusion', 'Sum up'),
        ('Conclusion', 'Conclusion'), ('Constat', 'Observation'), False, (203, 206, 207), (
            ('on va| changer nos plans', 'le train est| annulé'),
            ('je suis| ravi', 'tout se passe| bien'))),
    'fam-016': Objective(('Décrire les circonstances', 'Describe circumstances'),
        ('Circonstance', 'Circumstance'), ('Action', 'Action'), False, (229, 231, 241), (
            ('je fais| du bruit', 'je rentre| à la maison'),
            ('tu peux| me voir', 'je passe| devant la fenêtre'))),
}


def simple(text):
    return fold(text).rstrip(' .!?…')


@lru_cache(None)
def phrases(family, side):
    return frozenset(simple(pair[side]) for pair in OBJECTIVES[family].pairs())


# Exact transformations only. Keep the full clause and the form that a learner
# can supply on its own. The subject is preserved even in a shortened phrase.
@dataclass(frozen=True)
class Pattern:
    subject: str
    verb: str
    forms: dict

    def words(self, form):
        return self.forms[form].replace('|', '')

    def answer(self, form):
        return self.forms[form].split('|')[1]


def forms(subject, verb, indicative, subjunctive, infinitive=None, conditional=None, **others):
    values = dict(indicative=indicative, subjunctive=subjunctive,
                  infinitive=infinitive, conditional=conditional, **others)
    return Pattern(subject, verb, {key: value for key,value in values.items() if value})


PATTERNS = (
    forms('je', 'pouvoir', 'je |peux| partir', 'je |puisse| partir', '|pouvoir| partir',
          'je |pourrais| partir', future='je |pourrai| partir'),
    forms('je', 'avoir', 'j’|ai| assez d’argent', 'j’|aie| assez d’argent', '|avoir| assez d’argent',
          'j’|aurais| assez d’argent', future='j’|aurai| assez d’argent'),
    forms('je', 'être', 'je |suis| libre', 'je |sois| libre', '|être| libre', 'je |serais| libre'),
    forms('il', 'pleuvoir', 'il |pleut| beaucoup', 'il |pleuve| beaucoup'),
    forms('il', 'avoir', 'il y |a| une grève', 'il y |ait| une grève'),
    forms('on', 'pouvoir', 'on |peut| rentrer à pied', 'on |puisse| rentrer à pied', '|pouvoir| rentrer à pied'),
    forms('on', 'pouvoir', 'on |peut| lire au calme', 'on |puisse| lire au calme', '|pouvoir| lire au calme'),
    forms('je', 'être', 'je |suis| fatigué', 'je |sois| fatigué', '|être| fatigué'),
    forms('il', 'faire', 'il |fait| froid', 'il |fasse| froid'),
    forms('tu', 'pouvoir', 'tu |peux| suivre', 'tu |puisses| suivre', '|pouvoir| suivre'),
    forms('je', 'avoir', 'j’|ai| le temps de lire', 'j’|aie| le temps de lire', '|avoir| le temps de lire'),
    forms('nous', 'pouvoir', 'nous |pouvons| discuter', 'nous |puissions| discuter', '|pouvoir| discuter'),
    forms('je', 'partir', 'je |pars| de chez moi', 'je |parte| de chez moi', '|partir| de chez moi'),
    forms('je', 'faire', 'je |fais| du bruit', 'je |fasse| du bruit', '|faire| du bruit', imperfect='je |faisais| du bruit'),
    forms('tu', 'pouvoir', 'tu |peux| me voir', 'tu |puisses| me voir', '|pouvoir| me voir', imperfect='tu |pouvais| me voir'),
    forms('il', 'respirer', 'il |respire|', None, imperfect='il |respirait|'),
    forms('tu', 'faire', 'tu |fais| du vélo', 'tu |fasses| du vélo', imperfect='tu |faisais| du vélo'),
)
BY_WORDS = {simple(pattern.words(form)): (pattern,form) for pattern in PATTERNS for form in pattern.forms}
