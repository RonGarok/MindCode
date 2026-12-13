# Contrat Web ↔ Seria

Le registre canonique est `models.txt` sur la branche `model`, lu par le serveur PHP depuis :
`https://raw.githubusercontent.com/RonGarok/MindCode/model/models.txt`.
Format : `id` ou `id|Nom affiché`, une entrée par ligne. Le PHP met le registre en cache 60 secondes. Le modèle sélectionné est enregistré dans `users.preferred_model`.

## Proxy PHP → Seria

Variables d'environnement sur l'hébergement PHP :
- `MINDCODE_MODEL_API_URL=https://87.237.53.97:6473/v1/chat/completions`
- `MINDCODE_MODEL_API_KEY=<même secret que SERIA_API_KEY>`
- `MINDCODE_MODEL_CAINFO=/chemin/vers/seria.crt` (si certificat auto-signé)

Le navigateur n'accède jamais directement à l'adresse IP et ne reçoit jamais la clé. Le proxy PHP refuse HTTP sur un hôte public : configure TLS directement sur Seria avec un certificat dont le SAN contient `IP:87.237.53.97`. HTTP n'est accepté que pour localhost en développement. La préférence `memory_enabled` est désactivée par défaut dans le compte ; elle est envoyée au moteur uniquement après activation explicite. Le serveur Seria doit aussi avoir `SERIA_ALLOW_MEMORY=1`. Le site envoie `POST /api.php?route=chat` avec session + CSRF ; PHP vérifie le compte, le prompt et le modèle, puis relaie en Bearer token au moteur.

## Protocole Seria

- `GET /health` (état public sans secret)
- `GET /v1/models` (Bearer)
- `POST /v1/chat/completions` (Bearer)
- alias `POST /api/v1/chat`

Voir `Seria/PROTOCOL.md` dans la branche `model`. Toutes les réponses sont JSON. Erreurs attendues : `MODEL_NOT_TRAINED`, `UNKNOWN_MODEL`, `UNAUTHORIZED`, `MODEL_UNAVAILABLE`.

Le service renvoie `503 MODEL_NOT_TRAINED` tant que les poids entraînés n'existent pas. Le site transmet alors l'erreur au chat au lieu de présenter une réponse inventée.
