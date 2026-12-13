# Seria

Seria est un petit Transformer causal expérimental, entraînable depuis zéro et servi par une API JSON. Il fonctionne sur CPU et CUDA. Le modèle ne télécharge pas de données et n'invente pas de corpus.

## Installation

Python 3.10+ recommandé. Installer la version PyTorch adaptée à la machine :

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Définir `SERIA_API_KEY` avec une clé aléatoire longue. Pour un serveur public, configurer TLS dans `.env`.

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
# Réglage prudent pour un petit VPS CPU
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

Le checkpoint contient la configuration, les poids et des métadonnées d'entraînement. Il est incompatible avec un ancien checkpoint uniquement si l'architecture change ; les poids actuels restent de même architecture, mais doivent être réentraînés pour apprendre le nouveau format.

## Optimisations CPU

- PyTorch SDPA pour l'attention causale, avec sélection du noyau disponible.
- Nombre de threads configurable via `SERIA_CPU_THREADS` ou `--cpu-threads`.
- Un seul thread inter-op pour limiter la surcharge sur les petits modèles.
- Verrou de génération : évite que plusieurs requêtes saturent simultanément le CPU et la RAM.
- Décodage glouton à température minimale ; échantillonnage sinon.

Le décodage recalcule encore le contexte à chaque token : il n'y a pas de cache KV. C'est volontairement simple et robuste, mais la génération longue reste coûteuse sur CPU.

## API

Routes : `GET /health`, `GET /v1/models`, `POST /v1/chat/completions`, alias `POST /api/v1/chat`. Voir [PROTOCOL.md](PROTOCOL.md).

`/health` indique l'appareil, la taille du contexte en octets et l'état de chargement du checkpoint. `ready=true` signifie uniquement que les poids ont été chargés, pas que le modèle est performant.

## Limites

Seria reste un prototype de recherche. Le tokenizer est byte-level : le français accentué consomme plusieurs tokens par caractère, et le contexte mesuré en tokens correspond à des octets, pas à des mots. Un contexte de 256 tokens est donc très court. L'architecture ne dispose pas encore de cache KV, de tokenizer subword, ni d'évaluation de qualité sémantique automatisée. Les agents classent les requêtes ; ce ne sont pas des modèles autonomes.
