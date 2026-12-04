# Mode d'emploi

Cette notice est en `Français` et s'adresse aux personnes qui utilisent le Hoerbuchgenerator. Elle décrit seulement
l'utilisation : ce qu'il faut saisir, ce que l'application fait, quels messages apparaissent et
quoi faire quand quelque chose ne fonctionne pas.

Les manuels des autres langues : [BEDIENUNGSANLEITUNG.md](BEDIENUNGSANLEITUNG.md) (Deutsch),
[USERMANUAL.md](USERMANUAL.md) (English), [INSTRUKCJA_OBSLUGI.md](INSTRUKCJA_OBSLUGI.md) (Polski).

## 1. Ce que fait l'application

L'application travaille avec une voix qui est la sienne. Elle comporte trois domaines :

1. **Clonage de la voix** - un profil de voix est créé à partir d'un enregistrement de référence.
2. **Synthèse vocale** - du texte ou des fichiers TXT, PDF et EPUB deviennent un livre audio.
3. **Audio vers texte** - un fichier audio est transcrit et donné comme texte.

Les trois domaines partagent le même emplacement de tâche. Une seule tâche tourne à la fois. Les
tâches sont exécutées en arrière-plan ; l'interface montre l'état en continu.

## 2. Préparer et démarrer

Prérequis :

- Les modèles sont initialisés une fois (les poids des modèles se trouvent dans le dossier des
  modèles sous `data/`).
- FFmpeg et FFprobe sont installés et atteignables dans le chemin de recherche. Sans eux, aucun
  fichier audio ne peut être lu.
- L'application tourne. En mode Docker le conteneur est lancé par `initialize.sh` ou
  `initialize.ps1`.

Ensuite l'interface est atteignable dans le navigateur sous `http://127.0.0.1:8000/ui`.
L'application calcule localement ; une connexion vers Hugging Face est nécessaire pour le seul
chargement des modèles, pas dans le fonctionnement normal.

À l'ouverture, en haut : **Modèles et état des tâches sont chargés ...**. Ce n'est que quand
**Prêt** apparaît que les tâches peuvent démarrer. Tant que les modèles manquent, l'application
reste utilisable, mais les tâches sont refusées.

## 3. L'interface en un coup d'œil

- **En haut :** l'état de la tâche et les boutons **Interrompre la tâche**.
- **Au milieu :** quatre onglets : Voix, Synthèse de voix, Synthèse vocale, Audio vers texte. Dans
  l'onglet Synthèse vocale se trouve aussi le stock de livres audio avec lecture, téléchargement
  et suppression.
- **En bas :** les paramètres Gradio avec le choix de la langue.

L'état est renouvelé toutes les deux secondes. Les nouveaux livres audio apparaissent pendant
qu'une tâche tourne encore.

## 4. Créer une voix

1. Ouvrir l'onglet `Synthèse de voix`.
2. Saisir `Nom de la voix`, par exemple `Ma voix`. Le nom est transformé en nom d'ordre ; il peut
   avoir au plus 120 caractères.
3. Choisir un fichier sous `Enregistrement de référence (WAV ou MP3)`.
4. Lire l'avertissement sur le consentement.
5. Cliquer sur `Créer une voix`.

Ce que fait l'application :

- Le fichier est sécurisé et ramené à la même sonorité.
- Un passage d'environ 30 secondes est choisi (possible entre 20 et 40 secondes).
- Le passage est transcrit et la langue est reconnue.
- Le profil de voix est créé à partir du nom, du texte, du prompt et de l'audio d'exemple.
- Le profil n'apparaît que quand toutes les parties ont réussi. Jusque-là il n'est pas visible.

Bon enregistrement de référence :

- une seule personne parle, pas de musique, pas de bruit, pas d'écho
- des phrases clairement prononcées, au moins une demi-minute
- au début et à la fin une pause courte d'au moins 0,2 seconde
- WAV vaut mieux que MP3 ; le fichier peut avoir au plus 100 MB et au plus 4 heures

Le passage est placé aux frontières de mots. Quand une frontière tombe hors d'une pause prouvée,
elle est tirée dans la pause. S'il n'y a pas de frontière acceptable, une fenêtre de remplacement
est prise des frontières de mots. Cela reste comme note dans le dossier de travail.

Ensuite `Voix existantes` montre le profil ; `Audio d'exemple` est lu.

## 5. Créer un livre audio

1. Ouvrir l'onglet `Synthèse vocale`.
2. Choisir `Voix`.
3. Saisir du texte **ou** choisir des fichiers TXT, PDF et EPUB (au plus 20 fichiers).
4. Donner `Nom de sortie (pour une saisie directe de texte)` quand le texte est saisi directement.
5. Choisir `Langue` : `Automatique depuis la voix` ou un code de langue comme `de`, `en`, `es`,
   `fr`, `it`, `ja`, `ko`, `pt`, `ru`, `zh`.
6. Choisir `Format de sortie` : `mp3` ou `wav`.
7. Cliquer sur `Synthétiser le texte`.

Il est possible de régler `Température (facultatif)` et
`Valeur top-p (facultatif)`. La température doit être un nombre fini supérieur à 0 ; top-p
doit être compris entre 0 et 1 inclus. Utiliser un point décimal, par exemple
0.8. Les champs vides utilisent les valeurs du modèle. Ces réglages influencent
le hasard, mais ne garantissent pas une voix constante.

`Taille minimale des sections (caractères)` et
`Taille maximale des sections (caractères)` valent initialement 400 et 600.
Ce sont des entiers positifs ; le minimum doit être inférieur au maximum.
Le maximum est une cible : une phrase longue peut le dépasser, nécessiter plus
de temps et de mémoire ou atteindre les limites du modèle. Les sections très
longues peuvent produire un audio incomplet ; son intégralité n'est pas
vérifiée automatiquement.

Ce que fait l'application :

- Dans chaque paragraphe, la coupure se fait à la dernière fin de phrase
  détectée dans la plage choisie, sinon à la première après celle-ci. Une fin
  de paragraphe peut produire une section plus courte.
  Les abréviations courantes et les dates sont prises en compte lors de la
  séparation des phrases, mais toutes les formes ne sont pas reconnues.
- Entre les sections une pause courte est mise (0,3 seconde), entre les paragraphes 0,7 seconde.
- La sonorité est ramenée à -20 LUFS, la valeur de crête à -2 dBTP.
- La sortie n'est déposée qu'après la vérification. Un fichier incomplet n'est pas montré.

Fichiers lisibles :

- **TXT** est lu en UTF-8 ; un BOM au début est ignoré.
- **PDF** est lu seulement dans la couche de texte existante. Un PDF scanné sans couche de texte
  n'est pas reconnu. Les lignes répétées d'en-tête et de pied, les numéros de page et les numéros
  romains sont laissés.
- **EPUB** est lu dans l'ordre de lecture. La navigation, les en-têtes et pieds, la table des
  matières et les contenus cachés sont laissés. Une référence hors de l'archive est refusée.
- Avec plusieurs fichiers, chaque fichier est nommé séparément. Des noms de sortie identiques
  mènent à un message.

L'état de la tâche montre l'avancement et le temps restant. Quand le temps restant n'est pas
encore connu, `(temps restant suivi)` apparaît.

## 6. Le stock de livres audio

Sous `Livres audio créés` se trouvent tous les fichiers WAV et MP3 du dossier de sortie, y compris
les fichiers ajoutés à la main. Les majuscules, les espaces et les accents sont permis. Les
sous-dossiers, les fichiers intermédiaires cachés et les liens ne sont pas montrés.

Le fichier le plus récent est en haut. L'ordre est gardé dans un fichier de catalogue
(`data/config/output-catalog.json`) et reste égal après les redémarrages. Un fichier de catalogue
illisible est signalé comme erreur et n'est pas remplacé en silence.

Chaque ligne a :

- un lecteur qui ne charge le fichier qu'au besoin,
- `Télécharger`,
- `Supprimer`.

`Supprimer` est sans retour. La demande obligatoire nomme exactement un fichier : `Le fichier `
 suivi du nom, puis ` est supprimé définitivement de la sortie. Cette action est irréversible.`
`Annuler` ferme la demande sans suppression. Il n'y a pas de choix multiple et pas de suppression
groupée. Un fichier remplacé entre-temps doit être choisi et confirmé de nouveau. Un
téléchargement ne peut pas être annulé.

## 7. Audio vers texte

1. Ouvrir l'onglet `Audio vers texte`.
2. Choisir un fichier WAV ou MP3.
3. Cliquer sur `Transcrire`.

Le fichier est transcrit complètement. Après la fin, le texte et la langue reconnue apparaissent
dans `Texte reconnu`. Le texte n'est pas gardé comme fichier. Sans texte, l'application donne un
message.

La transcription partage l'emplacement de tâche avec les autres tâches.

## 8. État de la tâche et interruption

Les états possibles :

| État | Sens |
|---|---|
| ****Prêt** · Modèles: ** | les deux modèles sont chargés |
| ****Modèles chargés** · Modèles: ** | les modèles sont préparés |
| La voix est préparée ... / La transcription est préparée ... | la tâche est acceptée |
| Clonage de la voix en cours · Étapes:  | la tâche travaille |
| Synthèse vocale · Segments / temps restant :  | une section est parlée |
| Interruption demandée ; le worker est arrêté et rechargé. | l'interruption agit, les modèles sont rechargés |
| Voix créée :  / Synthèse vocale terminée. / Texte reconnu | la tâche est finie |
| **Clonage de la voix interrompu.** | la tâche a été terminée |
| Échec de la synthèse vocale :  | la tâche est finie avec un message |

`Interrompre la tâche` n'est actif que quand une tâche tourne. Une interruption arrête le processus
des modèles aussitôt. Les modèles sont rechargés ensuite ; pendant ce temps l'emplacement de tâche
reste occupé. Les fichiers inachevés de la tâche interrompue sont enlevés. Un profil de voix déjà
fini reste gardé.

## 9. Langue de l'interface

L'interface démarre en allemand. La langue se choisit dans les paramètres Gradio en bas,
sans menu supplémentaire. `Deutsch`, `English`, `Français` et `Polski` sont traduits.
Le choix reste dans le navigateur après un rechargement. Tous les textes de l'application,
y compris l'état des tâches et les livres audio, changent. Cela ne change **pas** la langue
de la synthèse vocale et **pas** la langue de la transcription.

## 10. Limites

| Élément | Limite |
|---|---|
| Fichier audio (référence et transcription) | 100 MB, au plus 4 heures |
| Format | WAV et MP3 |
| Fichiers d'entrée pour la synthèse | TXT, PDF, EPUB, au plus 20 fichiers |
| Quantité de texte | 10 MB |
| Passage pour la voix | 20 à 40 secondes, visé 30 secondes |
| Tâches en même temps | une |
| Renouvellement de l'état | toutes les 2 secondes |

## 11. Messages et ce qu'ils signifient

| Message | Cause | Quoi faire |
|---|---|---|
| **Une autre tâche est déjà en cours.** | une seule tâche à la fois | terminer la tâche qui tourne ou attendre |
| **Le service de voix n'est pas encore prêt.** | les modèles manquent ou ne sont pas chargés | vérifier l'initialisation, redémarrer |
| **Le fichier audio dépasse la limite de téléversement.** | plus de 100 MB | prendre un fichier plus petit |
| **Le fichier audio est vide.** | fichier vide | vérifier le fichier |
| **Seuls les fichiers WAV et MP3 sont autorisés.** | mauvais format | choisir WAV ou MP3 |
| **La voix choisie n'a pas été trouvée.** | le profil manque ou le nom a changé | choisir la voix de nouveau |
| **Aucun texte n'a pu être extrait du document.** | PDF scanné, fichier vide, EPUB illisible | vérifier la couche de texte, prendre un autre fichier |
| **Plusieurs fichiers ont le même nom de sortie.** | noms identiques | changer les noms |
| **Un fichier de sortie avec ce nom existe déjà.** | nom déjà pris | choisir un autre nom ou supprimer le fichier |
| **Le catalogue de livres audio est invalide ou illisible.** | fichier de catalogue endommagé | sauvegarder le catalogue et le rétablir |
| **Le livre audio a été modifié. Veuillez le choisir à nouveau.** | le fichier a été remplacé hors de l'application | charger l'état de nouveau, choisir le fichier de nouveau |
| **La transcription Whisper n'est pas disponible.** | Whisper n'est pas chargé | vérifier les modèles |

## 12. Dossiers et sauvegarde

Sous `data/` se trouvent :

- `data/voices/` - les profils de voix avec texte, prompt et audio d'exemple,
- `data/output/` - les livres audio finis,
- `data/config/` - le fichier de catalogue ; la langue reste dans le navigateur,
- `data/models/` - les dossiers de modèles,
- `data/work/` - le dossier de travail ; au démarrage les dossiers de travail abandonnés sont
  enlevés.

Sauvegarder : `data/voices`, `data/output` et `data/config` ensemble. Le catalogue appartient aux
sorties ; sans catalogue l'ordre n'est pas sauvegardé. Les sauvegardes regardent l'exploitant.

## 13. Situations fréquentes

- **En haut, Prêt n'apparaît pas.** Les modèles manquent ou ne sont pas complets. Répéter
  l'initialisation ; l'application ne télécharge pas de modèles pendant le fonctionnement.
- **La tâche ne démarre pas.** Une autre tâche tourne encore.
- **L'interruption dure.** Le processus des modèles est arrêté et les deux modèles sont rechargés.
- **L'audio ne joue pas.** Le téléchargement et la suppression restent possibles ; vérifier FFmpeg
  ou le format du navigateur.
- **Le livre audio n'est pas montré.** Le fichier est dans un sous-dossier, est caché ou est un
  lien. Ceux-ci ne sont pas montrés.
- **Deux fenêtres du navigateur montrent des états différents.** L'état est renouvelé toutes les
  deux secondes ; l'autre fenêtre le montre au prochain relevé.
- **Les livres longs demandent du temps.** Les sections sont parlées l'une après l'autre. L'état
  montre les segments et le temps restant.

## 14. Vue rapide

1. Démarrer l'application, attendre **Prêt** en haut.
2. Créer une voix : nom, enregistrement de référence (parole claire, environ 30 secondes, pause au
  bord), `Créer une voix`.
3. Livre audio : choisir la voix, texte ou TXT/PDF/EPUB, nom de sortie, `Langue`, format,
  `Synthétiser le texte`.
4. Dans le stock de livres audio : écouter, télécharger ou supprimer. Supprimer est sans retour.
5. Transcription : choisir le fichier audio, `Transcrire`.
6. Quand quelque chose ne va pas : lire le message, terminer la tâche, vérifier les limites.
