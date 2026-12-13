# Seria

Seria est le premier moteur de langage de MindCode. Cette version fournit une architecture de recherche entraînable depuis zéro, un tokenizer byte-level, un petit Transformer causal, un orchestrateur à Skills et un serveur HTTP JSON.

> État initial : le code est présent, mais aucun poids entraîné n'est livré. Le serveur répond `503 MODEL_NOT_TRAINED` tant que `checkpoints/seria.pt` n'existe pas. Un modèle aléatoire n'est jamais présenté comme une IA fonctionnelle.

## Démarrage

Python 3.10+ recommandé. Installer PyTorch adapté à la machine, puis :

```bash
python -m venv .venv
# Linux
source .venv/bin/activate
# Windows PowerShell
# .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
```

Définir au minimum `SERIA_API_KEY` avec une clé longue et aléatoire, puis lancer :

```bash
python -m seria.server
```

Pour servir directement l'API sur `87.237.53.97:6473`, configure `SERIA_HOST=0.0.0.0`, `SERIA_PORT=6473`, `SERIA_TLS_CERT` et `SERIA_TLS_KEY`. Le serveur refuse de démarrer sur une interface publique sans TLS. Le certificat doit contenir l'adresse IP `87.237.53.97` dans son Subject Alternative Name (SAN). Si le certificat est auto-signé, installe sa partie publique sur l'hébergement PHP et définis `MINDCODE_MODEL_CAINFO`. Le port 6473 doit rester filtré par pare-feu pour n'autoriser que l'hôte PHP lorsque possible.

## Entraînement initial

Placer des corpus dont l'utilisation est autorisée dans `data/train.txt`, puis :

```bash
python -m seria.train --input data/train.txt --steps 2000
```

Le script produit `checkpoints/seria.pt`. Le nombre de paramètres initial est volontairement modeste et configurable dans `seria/config.py`. Le corpus doit être de qualité : le script ne télécharge pas de données et n'invente pas de corpus.

## Architecture

- tokenizer : encodage UTF-8 byte-level, vocabulaire fixe de 258 tokens ;
- modèle : Transformer causal decoder-only avec embeddings positionnels ;
- agents : sélection d'une stratégie (code, debug, documentation, Skills ou généraliste) ;
- Skills : fondamentaux chargés par défaut, puis Skills pertinents selon le prompt ;
- limites : contexte, sortie et nombre de Skills bornés par configuration ;
- mémoire : désactivée par défaut ; aucune conversation n'est persistée par défaut. Pour l'activer, définir `SERIA_ALLOW_MEMORY=1` ET envoyer explicitement `memory: true` avec un `user_id` numérique. Chaque compte est isolé et l'historique est limité aux 20 derniers échanges.

## Routes HTTP

Voir [PROTOCOL.md](PROTOCOL.md). Routes principales : `GET /health`, `GET /v1/models`, `POST /v1/chat/completions`. Alias MindCode : `POST /api/v1/chat`.

## Tests

Depuis le dossier `Seria/` :

```bash
python -m unittest discover -s tests -v
```

## Limites honnêtes de cette première version

Ce prototype est un socle logiciel et un petit modèle entraînable, pas un concurrent immédiat des grands assistants. La qualité dépendra fortement des données, du matériel, de la durée d'entraînement et des évaluations. Les agents sont des composants d'orchestration qui préparent le contexte ; ils ne sont pas plusieurs modèles autonomes.
