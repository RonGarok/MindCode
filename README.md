# MindCode — Web

Interface PHP/HTML/CSS/JavaScript du projet MindCode.

## Inclus
- Inscription (nom d'utilisateur, e-mail, mot de passe) et connexion (e-mail ou pseudo).
- Sessions PHP, déconnexion, paramètres de compte.
- Base SQLite créée automatiquement.
- Sélecteur de modèles alimenté par le fichier racine `models.txt`.
- API JSON versionnée et point d'intégration du chat pour la branche `model`.

## Installation
PHP 8.1+ avec PDO SQLite, Apache avec mod_rewrite et .htaccess activés. Déployer la branche `web`, vérifier les droits d'écriture sur `storage/`, puis ouvrir `/register`. HTTPS est requis en production. La variable d'environnement `MINDCODE_DB_PATH` permet de placer la base SQLite hors de la racine publique.

## Registre de modèles
Le fichier `models.txt` est volontairement vide sur `main`. Une ligne par modèle, au format `identifiant` ou `identifiant|Nom affiché`. Les lignes vides et commentaires commençant par # sont ignorés. Aucun modèle n'est sélectionnable tant que le fichier est vide.

## API
- POST `/api/v1/auth/register`
- POST `/api/v1/auth/login`
- POST `/api/v1/auth/logout`
- GET `/api/v1/auth/me`
- GET `/api/v1/models`
- PATCH `/api/v1/account/settings`
- POST `/api/v1/chat`

Le chat répond `503 MODEL_NOT_CONNECTED` jusqu'au raccordement du moteur de la branche `model`. Il ne simule pas de réponse.

## Sécurité
Mots de passe traités par `password_hash()` / `password_verify()`, PDO préparé, validation serveur, jetons CSRF, session régénérée après connexion et cookie HttpOnly/SameSite. Avant toute ouverture publique, ajouter vérification d'e-mail, récupération de mot de passe, limitation de débit, journalisation, tests de sécurité et stockage DB hors webroot.
