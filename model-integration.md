# Contrat Web ↔ Model

Le site lit `models.txt` à la racine du dépôt. Format : `id` ou `id|Nom affiché`, une entrée par ligne. Le modèle sélectionné est enregistré dans `users.preferred_model`.

Routes attendues :
- `GET /api/v1/models` → `{ok:true,models:[{id,label}]}`
- `POST /api/v1/chat` avec `{message,model}`, session authentifiée et jeton CSRF.

Le chat renvoie actuellement `503 MODEL_NOT_CONNECTED` sans inventer de réponse. Le moteur devra valider le modèle côté serveur, appliquer les limites de contexte et de génération, puis retourner une réponse JSON, par exemple `{ok:true,message:{role:"assistant",content:"..."}}`.
