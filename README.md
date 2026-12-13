# MindCode — Web

Interface PHP/HTML/CSS/JavaScript du projet MindCode.

## Inclus
- Inscription (nom d'utilisateur, e-mail, mot de passe) et connexion (e-mail ou pseudo).
- Sessions PHP, déconnexion, paramètres de compte.
- Base SQLite créée automatiquement.
- Sélecteur de modèles alimenté par le fichier racine `models.txt`.
- API JSON versionnée et point d'intégration du chat pour la branche `model`.

## Prérequis
PHP 8.1+ avec les extensions PDO et PDO SQLite. En hébergement Apache, activer `mod_rewrite` et autoriser les fichiers `.htaccess`. Le dossier `storage/` doit être accessible en écriture par PHP. HTTPS est requis en production.

## Lancement local (serveur PHP intégré)
Depuis la racine du dépôt :

```bash
php -S localhost:8000 router.php
```

Puis ouvrir `http://localhost:8000`. **Ne lance pas seulement `php -S localhost:8000`** : le serveur PHP intégré ignore les règles `.htaccess`. Le fichier `router.php` fourni reproduit le routage des pages et de l'API pour le développement local.

Pour Apache, utiliser simplement les règles de `.htaccess`.

La variable d'environnement `MINDCODE_DB_PATH` permet de placer la base SQLite hors de la racine publique. La configuration Seria est chargée depuis `../private/mindcode.php` (hors webroot) ; voir `private-config.example.php`.

## Registre de modèles
Le fichier `models.txt` est volontairement vide sur `main` et `web`. Une ligne par modèle, au format `identifiant` ou `identifiant|Nom affiché`. Les lignes vides et commentaires commençant par # sont ignorés. Aucun modèle n'est sélectionnable tant que le fichier est vide.

## API
- POST `/api/v1/auth/register`
- POST `/api/v1/auth/login`
- POST `/api/v1/auth/logout`
- GET `/api/v1/auth/me`
- GET `/api/v1/models`
- PATCH `/api/v1/account/settings`
- POST `/api/v1/chat`

Les formulaires et le JavaScript appellent directement `api.php?route=...` pour ne pas dépendre de `mod_rewrite`. Les URLs propres `/api/v1/...` restent disponibles via `.htaccess`. Les réponses de l'API sont au format JSON, y compris les erreurs PHP interceptables. Le chat relaie les prompts vers Seria via le fichier PHP privé `../private/mindcode.php` (voir l'exemple fourni). Le registre est lu depuis `https://raw.githubusercontent.com/RonGarok/MindCode/model/models.txt`, avec cache de 60 secondes et repli local.

## Sécurité et limites connues
Mots de passe traités par `password_hash()` / `password_verify()`, PDO préparé, validation serveur, jetons CSRF, session régénérée après connexion et cookie HttpOnly/SameSite. Avant toute ouverture publique, ajouter vérification d'e-mail, récupération de mot de passe, limitation de débit, journalisation, tests de sécurité et stockage DB hors webroot.


## Connexion à Seria

La configuration réelle doit rester **hors de la racine publique**. Si le site est installé dans
`/home/ACCOUNT/public_html`, crée le fichier :

`/home/ACCOUNT/private/mindcode.php`

Copie le modèle `private-config.example.php`, adapte les valeurs, puis place le fichier à cet emplacement privé. Le code PHP le charge automatiquement. Exemple :

```php
<?php
return [
    'MINDCODE_MODEL_API_URL' => 'https://87.237.53.97:6473/v1/chat/completions',
    'MINDCODE_MODEL_API_KEY' => 'LA_MEME_CLE_QUE_SERIA_API_KEY',
    'MINDCODE_MODEL_CAINFO' => '/home/ACCOUNT/private/seria.crt',
];
```

Restreins les permissions : `chmod 600 /home/ACCOUNT/private/mindcode.php`. Le certificat public peut être placé dans ce même dossier privé. La clé privée TLS de Seria ne doit jamais être copiée sur l'hébergement web.

Le navigateur n'obtient ni la clé Bearer ni la configuration : seul `api.php` lit le fichier côté serveur. Les variables d'environnement correspondantes restent prises en charge comme solution de repli. La connexion utilise HTTPS avec validation du certificat et du nom d'hôte. Pour un certificat auto-signé, `MINDCODE_MODEL_CAINFO` indique le certificat/CA public à approuver.

Ne mets jamais de vraie clé dans Git, même dans une branche privée ou un fichier d'exemple. Si une clé a déjà été publiée, remplace-la.
