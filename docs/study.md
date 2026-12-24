# Grammaire et apprentissage

## Créer une carte

Dans **Mes cartes**, choisissez **Nouvelle carte**. Collez une phrase ou plusieurs
répliques dans **Texte complet**. Sélectionnez exactement la partie à retrouver,
puis cliquez sur **Masquer la sélection**. La question et la réponse restent
modifiables. Donnez une situation à la carte, par exemple « Réserver une table ».
Les notes, les références et le texte complet apparaissent après la réponse.

> — Tu as pensé à réserver ?
> — Oui, j’____ ai pensé ce matin.

La réponse est « y ». Ajoutez « penser à quelque chose → y penser » dans les
notes. Pour réviser un autre élément de la même phrase, créez une deuxième
carte. Chaque carte suit son propre calendrier.

- Dans **Dictionnaire**, choisissez un sens et cliquez sur **+ Carte** à côté
  du mot. La carte reprend le lemme, un exemple et le sens choisi.
- **Collocations** permet de sélectionner un passage du Robert. Vérifiez les
  lectures OCR à l’aide des liens vers le scan.
- **Grammaire** propose les exemples, les règles et les notions. Filtrez les
  exemples par notion ou cherchez dans le texte. Le surlignage indique une cible
  déjà annotée. Une sélection manuelle a priorité sur cette suggestion. Les
  règles sont des brouillons et certains extraits sont incomplets.
- Dans les panneaux de texte, sélectionnez un mot ou un groupe puis utilisez
  le clic droit **Créer une carte**. L’application reprend le paragraphe.
- **Mes cartes → Suggestions** permet de parcourir les expressions, les
  constructions et les exemples de vocabulaire avant de préparer une carte.
- **Ajouter 10 dialogues** ajoute un lot facultatif de dialogues originaux.
  Le bouton disparaît lorsque le lot a été ajouté.

Pour lier plusieurs notions ou sens, tapez une partie du nom dans **Liens**,
choisissez une suggestion puis cliquez sur **Ajouter**. Les références sont
cliquables au verso. Un texte libre peut être enregistré sans aucun lien.
La recherche dans **Mes cartes** inclut les situations, les notes et les liens.

## Apprendre

Dans **Mes cartes**, le crayon permet de modifier la carte sélectionnée.
Le compteur indique combien de cartes correspondent à vos filtres et
combien sont nouvelles. Choisissez **Apprendre ce filtre** pour commencer.
Le prochain lot contient au maximum dix nouvelles cartes dans l’ordre de création.
Un lot en cours reprend avant le suivant. **Apprentissage** permet aussi de
commencer un lot sans filtre. Les cartes sont mélangées à chaque tour par défaut.
Une réponse négative remet à zéro la série de cette carte. Après quatre réponses
positives consécutives, elle passe en révision. Les autres cartes restent dans
le lot jusqu’à leur réussite. **Déjà acquise** saute cette phase. **Suspendre**
met une carte de côté sans effacer sa progression.

- Espace révèle le verso.
- Flèche gauche indique une réponse à revoir, flèche droite une réussite.
- P lit la question ou le texte complet après révélation. Échap arrête la voix.
- **Annuler la note** rétablit l’état précédent immédiatement après une réponse
  et avant de changer d’onglet ou de commencer un autre lot.

## Réviser

**Révision** présente les cartes échues, la plus ancienne en premier. Quand
vous êtes à jour, **Mes cartes** vous ramène à votre collection. Le filtre
de situation est facultatif. Le premier intervalle est de 20 heures. Une réussite
multiplie l’intervalle par 1,25 et un échec par 0,75. Les limites par défaut
sont de 20 et 2 000 heures. Le délai court à partir de la réponse effective.
Une carte en révision reste en révision après une erreur.

Dans **Paramètres**, réglez les intervalles et le mélange sous
**Apprentissage et révision**. Les options de lecture automatique se trouvent
sous **Voix et écoute**. Cliquez sur **Enregistrer** en bas de la fenêtre.
Les échéances déjà fixées sont conservées
jusqu’à la prochaine note. **Statistiques** affiche les échéances, les séries
terminées, la répartition des intervalles et la réussite en révision.

## Données locales

Après regroupement, `data/dictionnaire.db` contient les cartes, les liens,
les médias, les révisions, les questions et les paramètres. Les anciennes
installations utilisent encore `data/apprentissage.db` pour ces données.

Les textes sont enregistrés dans les
cartes et restent disponibles en l’absence de la source. Les liens reposent
sur les identifiants locaux. Si vous remplacez une source par une autre édition
ou reconstruisez une base, vérifiez les liens. Fermez l’application avant de
copier les bases pour les sauvegarder.

## Images et enregistrements

Dans **Mes cartes**, créez ou modifiez une carte. Choisissez une image pour
la question et, si vous le souhaitez, un enregistrement pour chaque face.
Une image ou un son peut remplacer le texte de la question. Un son peut aussi
remplacer le texte de la réponse. **Retirer** prend effet à l’enregistrement.
Les fichiers sont enregistrés dans la base avec la carte.

**P** joue l’enregistrement de la face visible ou lit le texte avec la voix
choisie. **Paramètres** permet d’activer séparément la lecture automatique
de la question et de la réponse. Pour les enregistrements, privilégiez WAV
ou MP3. macOS utilise `afplay`, Ubuntu utilise `ffplay` du paquet `ffmpeg`
ou `aplay` pour WAV.

Dans le dictionnaire, un clic droit sur une ligne permet de marquer le sens
ou son exemple comme carte. Dans **Grammaire → Exemples et règles**, utilisez
l’étoile pour enregistrer directement un exemple ou **Créer une carte** pour
modifier la proposition.

### Trouver ou générer une image

Dans **Image · question → Choisir…**, sélectionnez **Google Images**.
Vérifiez les mots à chercher avant d’ouvrir le navigateur. Sur l’image
souhaitée, utilisez **Copier l’image**, puis revenez dans **Choisir… → Coller
l’image**. Si le navigateur ne propose que le lien, enregistrez le fichier
puis sélectionnez **Fichier…**. Utilisez **Aperçu** pour vérifier le résultat.

**Indice visuel avec OpenAI** propose une scène à partir de la question,
de la réponse et de la phrase. Modifiez la consigne avant de la transmettre.

### Choisir une voix

Chaque face peut utiliser la **Voix du système** réglée dans **Paramètres**,
un fichier ou **Voix OpenAI**. La voix système suit les modifications du texte.
Pour OpenAI, vérifiez le texte à lire et choisissez une voix. Le verso propose
la phrase complète si elle existe. Écoutez le résultat avec **▶**. Après
modification du texte, générez un nouvel enregistrement si nécessaire.

**Générer avec OpenAI · payant** envoie le texte affiché et déclenche une
facturation, même si vous annulez ensuite la modification de la carte.
**Enregistrer** conserve l’image ou le son dans la base locale. La révision
ne déclenche aucun appel réseau. Les voix OpenAI sont synthétiques.

La génération utilise la clé enregistrée dans **Paramètres → Clé API OpenAI**.
Effacez la clé puis cliquez sur **Enregistrer** pour utiliser `OPENAI_API_KEY`.
La clé reste dans le trousseau de cet ordinateur. Le modèle d’image est `gpt-image-2.5-flare`
et le modèle vocal Realtime `gpt-realtime-2.1-mini`. Les variables
`OPENAI_IMAGE_MODEL` et `OPENAI_TTS_MODEL` permettent de choisir des modèles
compatibles avec les mêmes API.

## Comparer des mots

Dans **Nuances**, lisez la colonne **Exemple en contexte** pour repérer
ce qui distingue chaque mot. Utilisez **Créer une carte** pour réviser
le groupe entier, ou sélectionnez un passage et faites un clic droit
pour créer une carte à trous. Le lien source permet de revoir le groupe.

Dans **Phonétique**, écoutez les deux mots en mode A/B. Une seconde
les sépare. Pour travailler la distinction à l’oreille, essayez le quiz
puis créez une carte d’écoute pour les sons que vous confondez.

### Personnaliser une illustration

Dans **Indice visuel avec OpenAI**, choisissez un modèle ou saisissez son
identifiant. Modifiez la consigne et précisez le décor, le style ou les
détails à éviter. **Générer** et **Régénérer** lancent chacun une requête
payante. Examinez l’aperçu, puis choisissez **Utiliser cette image** et
enregistrez la carte. Annuler conserve l’image précédente.
