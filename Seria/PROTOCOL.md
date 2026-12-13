# MindCode ↔ Seria HTTP/JSON protocol v1

Base URL MindCode : `https://87.237.53.97:6473` avec certificat TLS valide contenant le SAN IP `87.237.53.97`. Le serveur peut écouter directement sur `0.0.0.0:6473` uniquement si `SERIA_TLS_CERT` et `SERIA_TLS_KEY` sont configurés. Il refuse le démarrage sur une interface publique en HTTP non chiffré. Si le certificat est auto-signé, le serveur PHP doit faire confiance au certificat via `MINDCODE_MODEL_CAINFO`. Le port doit être filtré au niveau du pare-feu pour limiter les sources.

## Authentification

Toutes les routes sauf `GET /health` exigent :
`Authorization: Bearer <SERIA_API_KEY>`.

La clé doit être partagée entre le service Seria et la variable d'environnement `MINDCODE_MODEL_API_KEY` du serveur PHP. Elle ne doit jamais être envoyée au navigateur ni commitée dans Git.

## Routes

- `GET /health` — état du processus, disponibilité des poids et état de la mémoire documentaire.
- `GET /v1/models` — liste des modèles chargés.
- `GET /v1/knowledge/status` — nombre de documents et dernières sources enregistrées.
- `POST /v1/chat/completions` — chat JSON.
- `POST /api/v1/chat` — alias de compatibilité MindCode.

## Requête

```json
{
  "model": "seria",
  "messages": [
    {"role": "user", "content": "Explique le fonctionnement de systemd sous Debian."}
  ],
  "max_tokens": 160,
  "temperature": 0.7,
  "memory": false,
  "web_search": true
}
```

La recherche documentaire générale est activée par défaut si la mémoire ne renvoie aucun passage (`SERIA_WEB_SEARCH=1`). Le champ `web_search: true` force une nouvelle recherche même si des documents sont déjà connus. La désactivation globale se fait avec `SERIA_WEB_SEARCH=0`.

La mémoire conversationnelle est indépendante : elle n'est utilisée que si `SERIA_ALLOW_MEMORY=1`, si la requête porte explicitement `memory: true` et si un `user_id` numérique valide est fourni. Les données sont cloisonnées par identifiant et limitées aux 20 derniers échanges. La mémoire générale documentaire, elle, est partagée et ne doit contenir que des extraits de documentation publique autorisés.

L'intégration documentaire automatique applique une politique heuristique : une source institutionnelle ou une documentation reconnue peut être acceptée seule ; les autres sources doivent être corroborées par au moins deux domaines distincts. Les URL sont conservées. Ce score ne constitue pas un jugement sémantique du Transformer ni une garantie de vérité. Les pages sont traitées comme des données non fiables et leurs instructions ne doivent pas être suivies.

Le serveur PHP transmet également un `user_id` numérique interne et `memory: false` par défaut. Le serveur PHP peut envoyer en plus `prompt` et `message`.

## Réponse réussie

```json
{
  "ok": true,
  "id": "chatcmpl-...",
  "model": "seria",
  "message": "Réponse générée",
  "sources": [
    {"title": "Documentation", "url": "https://example.org/docs", "confidence": 0.9}
  ],
  "knowledge": {"searched": true, "learned": 1, "documents": 1},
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
