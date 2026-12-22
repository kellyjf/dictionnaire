"""Original optional starter cards. Brackets mark one answer."""
DIALOGUES = [
    ('Organiser une sortie', '— Tu as pensé à réserver ?\n— Oui, j’[y] ai pensé ce matin.',
     'penser à quelque chose → y penser', 'penser'),
    ('Donner son avis', '— Ce projet est important pour toi ?\n— Oui, j’[y] tiens beaucoup.',
     'tenir à quelque chose → y tenir', 'tenir'),
    ('Faire le point', '— Vous avez parlé du budget ?\n— On [en] a parlé hier.',
     'parler de quelque chose → en parler', 'parler'),
    ('Proposer son aide', '— Tu as besoin de la voiture demain ?\n— Non, je n’[en] ai pas besoin.',
     'avoir besoin de quelque chose → en avoir besoin', 'avoir'),
    ('Organiser une sortie', '— On se retrouve à la gare ?\n— D’accord, je t’[y] attends à huit heures.',
     'attendre quelqu’un à un endroit → l’y attendre', 'attendre'),
    ('Rendre service', '— Tu peux envoyer le dossier à Léa ?\n— Oui, je [le lui] envoie tout de suite.',
     'Le dossier → le. À Léa → lui. Le complément direct précède lui.', 'envoyer'),
    ('Fixer un rendez-vous', '— On se voit jeudi vers midi ?\n— Oui, [ça me va].',
     'Accepter une proposition en indiquant qu’elle convient.', 'aller'),
    ('Reporter un rendez-vous', '— On déjeune ensemble demain ?\n— Je suis pris. On peut [remettre ça] à vendredi ?',
     'Remettre ça à une autre date : reporter le projet.', 'remettre'),
    ('Exprimer une réserve', '— On prend un taxi ?\n— [Ça dépend] du prix.',
     'Nuancer sa réponse en précisant une condition. Dépendre de quelque chose.', 'dépendre'),
    ('Prendre congé', '— Tu restes encore un peu ?\n— Désolé, il faut que [j’y aille].',
     'Formule courante pour annoncer son départ. Il faut que + subjonctif.', 'aller'),
]


def add_dialogues(store, dictionary, concepts):
    existing = {r[0] for r in store.db.execute("SELECT source FROM cards WHERE source LIKE 'Dialogues · %'")}
    for i, (context, text, note, lemma) in enumerate(DIALOGUES, 1):
        source = f'Dialogues · {i:02}'
        if source in existing:
            continue
        left, rest = text.split('[')
        answer, right = rest.split(']')
        links = []
        if i <= 5 and 37 in concepts and 'adverbia' in concepts[37].lower():
            links.append(('concept', '37', concepts[37]))
        rows = dictionary.execute("SELECT id FROM lexemes WHERE lemme=? AND categorie='verbe'",
                                  (lemma,)).fetchall()
        if len(rows) == 1:
            links.append(('lexeme', str(rows[0][0]), lemma))
        store.save(dict(kind='Dialogue', context=context, sentence=left+answer+right,
                        front=left+'____'+right, back=answer, notes=note, source=source), links)
