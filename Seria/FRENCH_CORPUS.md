# Corpus français Seria v0.2

Le corpus de démarrage est généré par `scripts/build_french_corpus.py`. Les textes sont originaux et rédigés pour ce dépôt ; ils sont publiés sous CC0-1.0. Aucun contenu web ou conversation privée n'est aspiré.

## Contenu et limites

Il couvre les bases de Linux, des réseaux, de Python, de Git, de SQL, de l'électronique, des microcontrôleurs et des modèles de langage. Le générateur produit des fichiers distincts pour le pré-entraînement, les instructions, la validation et les tests. Les séparations se font par document ou question complète, jamais par fenêtre adjacente.

Ce corpus est volontairement un **corpus bootstrap de petite taille**. Il sert à vérifier toute la chaîne de génération, tokenisation, pré-entraînement, réglage instruction, chargement et mémoire documentaire. Il ne suffit pas à produire un assistant généraliste compétent en français. Le checkpoint généré doit être considéré comme expérimental.

## Mémoire documentaire existante

Depuis le dossier `Seria/`, après avoir généré les données :

```bash
python scripts/build_french_corpus.py --output data/fr
python -m seria.v02.memory_seed --db storage/knowledge.sqlite --seed data/fr/knowledge-seed.json
```

Le seeder utilise la base SQLite existante. Il ajoute des identifiants `seria://corpus/fr/...` uniquement s'ils n'existent pas déjà. Il ne supprime aucune ligne, ne remplace pas les fiches existantes et ne recrée pas la base. Exécuter deux fois la commande ne duplique pas les documents.

**Important :** GitHub Actions ne peut pas modifier la base SQLite de ton VPS sans accès distant explicitement configuré. Le workflow teste le seeder sur une base temporaire, mais l'ajout à la mémoire réellement utilisée par ton serveur se fait avec la commande ci-dessus, sur le VPS, après sauvegarde habituelle du fichier de base.

## Entraînement GitHub Actions

Le workflow `.github/workflows/seria-v02.yml` se lance à chaque push pertinent sur la branche dédiée et manuellement depuis l'onglet Actions avec `workflow_dispatch`. Il :
1. génère le corpus et ses manifestes ;
2. compile et lance les tests unitaires ;
3. vérifie le caractère idempotent de l'ajout mémoire ;
4. entraîne un tokenizer BPE de 1 024 entrées ;
5. entraîne le Transformer sur CPU puis effectue le réglage instruction ;
6. charge le checkpoint et effectue une génération de contrôle ;
7. publie un artefact contenant le checkpoint, le tokenizer et les jeux de données de test.

Les poids ne sont pas commités dans Git. L'artefact est conservé 30 jours. Les jeux de test sont fournis pour une évaluation ultérieure et ne sont jamais utilisés par les commandes d'entraînement.

## Utilisation sur le VPS

Télécharger l'artefact de la dernière exécution GitHub Actions, puis placer le checkpoint et le tokenizer dans des chemins persistants. Configurer `SERIA_V02_CHECKPOINT` et `SERIA_V02_TOKENIZER` en conséquence. Le checkpoint v0.2 ne remplace pas le checkpoint v0.1 et ne lui est pas compatible.

Sur un VPS de 4 Go de RAM, commencer avec les paramètres conservateurs du workflow. Surveiller la RAM, l'espace disque et les pertes de validation. Une génération de contrôle réussie prouve seulement que le checkpoint se charge et produit du texte, pas que les réponses sont correctes.
