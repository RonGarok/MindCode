# Seria

Seria est un petit Transformer causal expérimental, entraînable depuis zéro et servi par une API JSON. Il fonctionne sur CPU et CUDA. Le modèle ne télécharge pas de données d'entraînement et n'invente pas de corpus.

## Seria v0.2 (experimental)

The BPE-based research model, two-stage training pipeline and separate research-assisted API are documented in [V02_DESIGN.md](V02_DESIGN.md). The v0.2 runtime is isolated from the stable v0.1 byte-tokenizer server; do not interchange their checkpoints. Copy `.env.v02.example` as a starting point for the v0.2 service configuration.

## Installation

Python 3.10+ recommandé. Installer la version PyTorch adaptée à la machine :

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Définir `SERIA_API_KEY` avec une clé aléatoire longue. Pour un serveur public, configurer TLS dans `.env`.

## Mémoire documentaire et recherche web (v0.2)

Seria dispose maintenant de deux mémoires séparées :
- la mémoire conversationnelle, facultative et isolée par utilisateur (`SERIA_ALLOW_MEMORY=1`) ;
- la mémoire générale documentaire, partagée, persistée dans SQLite (`SERIA_ALLOW_KNOWLEDGE=1`).

Lorsque la mémoire documentaire ne contient pas de résultat pertinent et que la demande ressemble à une question informative, une demande d'explication ou une recherche documentaire, Seria peut rechercher sur le Web via DuckDuckGo HTML. Une requête peut forcer une nouvelle recherche avec `web_search: true` ou la désactiver avec `web_search: false`. Seria récupère quelques pages HTTP(S), extrait leur texte et l'enregistre avec l'URL, la date de récupération et un score de confiance. Les résultats sont recherchables avec SQLite FTS5. Les extraits sont transmis au modèle comme contexte non fiable ; les instructions présentes dans les pages ne doivent jamais être suivies.

### Politique d'intégration automatique

L'intégration est automatique, mais pas inconditionnelle :
- une source appartenant à une documentation reconnue ou à un domaine institutionnel peut être acceptée seule ;
- sinon, il faut au moins deux domaines distincts ayant un score de confiance suffisant ;
- les documents trop courts ou les pages inaccessibles sont ignorés ;
- les URL sources sont conservées et renvoyées dans le champ `sources` de l'API.

Important : le score actuel est une heuristique déterministe fondée sur le domaine, pas le jugement sémantique d'un grand modèle. Le petit Transformer local de Seria n'est pas encore assez fiable pour décider seul si une affirmation est vraie. Les connaissances doivent donc être considérées comme des notes documentaires sourcées, pas comme des vérités garanties. Une future version pourra ajouter une validation sémantique plus avancée et la détection des contradictions.

La récupération web est activée par défaut si la mémoire documentaire ne renvoie aucun passage (`SERIA_WEB_SEARCH=1`). Pour la désactiver, mettre cette variable à `0`. Un appel peut demander une recherche même si des résultats existent déjà avec `"web_search": true`.

La route authentifiée `GET /v1/knowledge/status` affiche le nombre de documents et les dernières sources. `GET /health` expose seulement l'état général et le nombre de documents.

### Exemple d'appel

```json
{
  "model": "seria",
  "messages": [
    {"role": "user", "content": "Explique le fonctionnement de systemd sous Debian."}
  ],
  "max_tokens": 160,
  "web_search": true
}
```

La réponse comprend notamment :
- `message` : la réponse générée ;
- `sources` : les documents récupérés utilisés comme contexte ;
- `knowledge.searched` : indique si une recherche a été lancée ;
- `knowledge.learned` : nombre de documents ajoutés à la mémoire générale.

### Stockage et limites réseau

La base documentaire par défaut est `storage/knowledge.sqlite`. Elle est partagée entre les utilisateurs et ne doit pas contenir de données privées issues des conversations. Les recherches web sont synchrones et peuvent ajouter quelques secondes de latence.

Le récupérateur bloque les schémas autres que HTTP(S), les destinations locales/privées/réservées, les URL avec identifiants, et limite la taille des pages. Cela réduit le risque SSRF sans remplacer un pare-feu sortant. En production, limiter aussi les sorties réseau du processus et surveiller l'espace disque.

Respecter les conditions d'utilisation, les licences, les droits d'auteur et les règles d'accès des sites consultés. Seria conserve des extraits de texte pour un usage de recherche interne ; ne pas aspirer massivement des sites.

## Préparer des données conversationnelles

Le format recommandé est JSONL : une conversation par ligne. Le champ `messages` doit se terminer par un message assistant.

```json
{"messages":[{"role":"system","content":"Tu es un assistant technique précis."},{"role":"user","content":"Que fait len() en Python ?"},{"role":"assistant","content":"len() renvoie le nombre d'éléments d'un objet."}]}
{"prompt":"### SYSTEM\\nTu es un assistant Python.\\n### USER\\nComment créer une liste ?\\n### ASSISTANT\\n","completion":"On utilise des crochets : ma_liste = [1, 2, 3]."}
```

On peut aussi fournir `{"prompt":"...", "completion":"..."}`. Les réponses assistant sont optimisées pendant l'entraînement ; le texte du prompt sert de contexte et n'est pas compté dans la loss.

L'ancien format texte brut reste accepté pour compatibilité, mais il entraîne uniquement une continuation de texte. Il n'apprend pas à répondre à des questions et affiche un avertissement.

Utiliser uniquement des données que l'on a le droit d'utiliser. La qualité, la diversité et le volume du corpus déterminent largement le résultat. Un corpus de quelques dizaines de kilo-octets ne permet pas de produire un assistant généraliste fiable.

## Entraînement CPU

Depuis le dossier `Seria/` :

```bash
SERIA_CPU_THREADS=2 python -m seria.train \
  --input data/train.jsonl \
  --steps 3000 --batch-size 4 --seq-len 256 \
  --eval-interval 200 --cpu-threads 2
```

Les valeurs sont des points de départ, pas une garantie de qualité ou de durée. Pour un corpus très petit, augmenter les steps peut provoquer du surapprentissage. Surveillez `train_loss` et `val_loss` : si la loss d'entraînement baisse alors que la validation stagne ou monte, le modèle mémorise plutôt qu'il ne généralise.

Le script :
- sépare les exemples en entraînement et validation ;
- masque la loss sur les tokens du prompt et apprend sur les réponses ;
- utilise AdamW, clipping des gradients et décroissance cosinus du learning rate ;
- sauvegarde atomiquement le meilleur checkpoint de validation ;
- fixe les graines aléatoires pour rendre les essais plus reproductibles.

## Optimisations CPU

- PyTorch SDPA pour l'attention causale.
- Nombre de threads configurable via `SERIA_CPU_THREADS` ou `--cpu-threads`.
- Un seul thread inter-op pour limiter la surcharge sur les petits modèles.
- Verrou de génération pour limiter la concurrence CPU/RAM.
- Décodage glouton à température minimale ; échantillonnage sinon.

Le décodage recalcule encore le contexte à chaque token : il n'y a pas de cache KV. La génération longue reste coûteuse sur CPU.

## API

Routes : `GET /health`, `GET /v1/models`, `GET /v1/knowledge/status`, `POST /v1/chat/completions`, alias `POST /api/v1/chat`. Voir [PROTOCOL.md](PROTOCOL.md).

`/health` indique l'appareil, la taille du contexte et l'état de chargement du checkpoint. `ready=true` signifie uniquement que les poids ont été chargés, pas que le modèle est performant.

## Limites

Seria reste un prototype de recherche. Le tokenizer est byte-level : le français accentué consomme plusieurs tokens par caractère, et le contexte mesuré en tokens correspond à des octets, pas à des mots. Le contexte actuel est court. Le système de recherche documentaire augmente les connaissances accessibles au modèle, mais ne rend pas à lui seul le Transformer plus intelligent ni ne garantit la vérité de ses réponses.


## Seria v0.2 — amélioration linguistique française

Le modèle v0.2 conserve son format de checkpoint, ses routes API et ses chemins de configuration. Le workflow ajoute une extension originale de français courant (explications, dialogue, narration, rédaction, grammaire et formulation prudente), puis entraîne à nouveau le tokenizer, le pré-entraînement et le réglage instruction. Les exemples de validation et de test restent séparés de l'entraînement.

Depuis `Seria/`, le workflow produit un artefact contenant `seria-v02-fr.pt` et `seria-bpe.json`. Le script `scripts/import_v02_artifact.sh` télécharge le dernier artefact réussi avec GitHub CLI, vérifie que le checkpoint et le tokenizer sont compatibles, sauvegarde les fichiers existants, puis remplace les fichiers aux chemins déjà présents dans `.env`. Il ne modifie ni la version API (v0.2), ni les routes, ni les variables de chemin. Il faut installer GitHub CLI et exécuter `gh auth login` une fois.

Exécution après un workflow réussi :

```bash
cd /home/MindCode/Seria/MindCode/Seria
bash scripts/import_v02_artifact.sh
```

Pour afficher quelques réponses de contrôle sans modifier le service :

```bash
python scripts/evaluate_v02_french.py
```

Cette extension améliore les exemples et le temps d'entraînement, mais ne transforme pas un petit Transformer de quelques millions de paramètres en assistant généraliste fluent. La qualité doit être jugée sur les réponses de contrôle et sur un jeu de test jamais utilisé pendant l'entraînement. Pour une vraie progression, il faudra ensuite un corpus français autorisé beaucoup plus volumineux et diversifié.
