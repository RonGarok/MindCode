# MindCode ↔ Seria HTTP/JSON protocol v1

Base URL de production : `https://seria.ton-domaine.fr` derrière un reverse proxy avec certificat TLS valide. Le service écoute par défaut sur localhost ; `SERIA_HOST=0.0.0.0` est nécessaire uniquement si le reverse proxy ou l'hôte PHP doit l'atteindre via le réseau. N'expose pas directement le port 6473 sur Internet. L'adresse IP publique `87.237.53.97:6473` ne doit pas être utilisée en HTTP avec une clé Bearer ; utilise un tunnel/réseau privé ou configure HTTPS.

## Authentification

Toutes les routes sauf `GET /health` exigent :
`Authorization: Bearer <SERIA_API_KEY>`.

La clé doit être partagée entre le service Seria et la variable d'environnement `MINDCODE_MODEL_API_KEY` du serveur PHP. Elle ne doit jamais être envoyée au navigateur ni commitée dans Git.

## Routes

- `GET /health` — état du processus et disponibilité des poids.
- `GET /v1/models` — liste des modèles chargés.
- `POST /v1/chat/completions` — chat JSON.
- `POST /api/v1/chat` — alias de compatibilité MindCode.

## Requête

```json
{
  "model": "seria",
  "messages": [
    {"role": "user", "content": "Écris une fonction Python qui trie une liste."}
  ],
  "max_tokens": 256,
  "temperature": 0.7,
  "memory": false
}
```

Le serveur PHP transmet également un `user_id` numérique interne et `memory: false` par défaut. La mémoire n'est utilisée que si `SERIA_ALLOW_MEMORY=1`, si la requête porte explicitement `memory: true` et si un `user_id` valide est fourni. Les données sont cloisonnées par identifiant et limitées aux 20 derniers échanges. Le serveur PHP peut envoyer en plus `prompt` et `message`.

## Réponse réussie

```json
{
  "ok": true,
  "id": "chatcmpl-...",
  "model": "seria",
  "message": "Réponse générée",
  "choices": [{"index": 0, "message": {"role": "assistant", "content": "Réponse générée"}, "finish_reason": "stop"}],
  "usage": {"prompt_tokens": 42, "completion_tokens": 30, "total_tokens": 72}
}
```

## Erreurs

Toutes les erreurs sont JSON : `{ "ok": false, "error": "CODE", "message": "..." }`.

- 400 `INVALID_JSON` / `INVALID_REQUEST`
- 401 `UNAUTHORIZED`
- 404 `NOT_FOUND` / `UNKNOWN_MODEL`
- 413 `REQUEST_TOO_LARGE`
- 503 `MODEL_NOT_TRAINED` / `MODEL_UNAVAILABLE`
- 500 `INTERNAL_ERROR`

Le site PHP fait office de proxy : le navigateur ne connaît jamais l'adresse interne du modèle ni sa clé API. La connexion entre PHP et Seria doit être privée ou chiffrée (HTTPS). Le port TCP 6473 doit être autorisé uniquement depuis l'hôte PHP lorsque c'est possible.

## Versionnement

Le préfixe `/v1` est stable. Les changements incompatibles doivent utiliser `/v2`. Les routes alias `/api/v1` sont réservées à l'intégration MindCode.
