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

La variable d'environnement `MINDCODE_DB_PATH` permet de placer la base SQLite hors de la racine publique. La configuration de connexion à Seria se trouve en haut de `api.php`.

## Registre de modèles
Le fichier `models.txt` est volontairement vide sur `main` et `web`. Une ligne par modèle, au format `identifiant` ou `identifiant|Nom affiché`. Les lignes vides et commentaires commençant par # sont ignorés. Aucun modèle n'est sélectionnable tant que le fichier est vide.

## API
- POST `/api/v1/auth/register`
- POST `/api/v1/auth/login`
- POST `/api/v1/auth/logout`
- GET `/api/v1/auth/me`
- GET `/api/v1/models`
- PATCH `/api/v1/account/settings`
- GET/PATCH `/api/v1/profile`
- GET/POST `/api/v1/conversations`
- GET/PATCH/DELETE `/api/v1/conversations/{id}`
- POST `/api/v1/chat`

Les formulaires et le JavaScript appellent directement `api.php?route=...` pour ne pas dépendre de `mod_rewrite`. Les URLs propres `/api/v1/...` restent disponibles via `.htaccess`. Les réponses de l'API sont au format JSON, y compris les erreurs PHP interceptables. Le chat relaie les prompts vers Seria avec les constantes définies en haut de `api.php`. Le registre est lu depuis `https://raw.githubusercontent.com/RonGarok/MindCode/model/models.txt`, avec cache de 60 secondes et repli local.

## Sécurité et limites connues
Mots de passe traités par `password_hash()` / `password_verify()`, PDO préparé, validation serveur, jetons CSRF, session régénérée après connexion et cookie HttpOnly/SameSite. Avant toute ouverture publique, ajouter vérification d'e-mail, récupération de mot de passe, limitation de débit, journalisation, tests de sécurité et stockage DB hors webroot.


## Connexion à Seria

Les paramètres de connexion sont regroupés directement en haut de `api.php` :
`MINDCODE_MODEL_API_URL`, `MINDCODE_MODEL_API_KEY` et `MINDCODE_MODEL_CAINFO`.
Renseigne la clé réelle sur le serveur et le chemin absolu du certificat si nécessaire.
Le fichier `api.php` doit rester exécuté côté serveur ; ne copie jamais ces valeurs dans le JavaScript ni dans le code HTML.
Ne publie jamais une vraie clé API sur un dépôt public. Si une clé est publiée, remplace-la.


## Profil, mémoire et historique du site

Les données de profil sont stockées dans la table SQLite `user_profiles`. Les conversations et leurs messages sont enregistrés dans `conversations` et `messages`, avec une association stricte au compte connecté. L'interface permet de retrouver, rouvrir, renommer et supprimer une discussion. Les données ne sont pas envoyées vers un service de mémoire tiers : elles restent dans la base configurée par `MINDCODE_DB_PATH`.

Le profil contient notamment le nom préféré, une présentation, les centres d'intérêt, les compétences, les objectifs, le style de réponse, la langue et des consignes personnelles. Le réglage « mémoire de conversation » contrôle l'envoi du profil et des derniers messages comme contexte à Seria. Même lorsque ce réglage est désactivé, le site conserve l'historique pour pouvoir l'afficher ; il n'est simplement pas réinjecté dans le contexte du modèle.

La suppression d'une conversation supprime également ses messages grâce aux clés étrangères SQLite. Prévoir une sauvegarde et une politique de conservation adaptées avant une ouverture publique.


## Interface et apparence

La page publique d'accueil présente MindCode comme un petit projet étudiant indépendant et expérimental. L'espace de discussion est accessible sur `/app` après connexion. Trois thèmes sont disponibles : clair, gris foncé (`dark-gray`) et nuit brillante (`midnight`). Le choix est mémorisé localement dans le navigateur et n'altère pas les données du compte.

Le chat affiche un petit indicateur de tokens après une réponse lorsque Seria renvoie les statistiques `usage.total_tokens`. Le détail entrée/sortie est visible au survol ou via l'intitulé du bouton. Si le moteur ne fournit pas ces statistiques, l'interface l'indique au lieu d'estimer un nombre.

 
## Vérification des adresses e-mail

Les nouveaux comptes restent inactifs jusqu'à la confirmation de leur adresse. MindCode envoie un code à six chiffres, valable 15 minutes. Le code est stocké sous forme de hash, les tentatives sont limitées et un renvoi est soumis à un délai minimal. Une adresse modifiée dans les paramètres doit également être vérifiée. Les comptes déjà présents dans une base existante sont conservés comme vérifiés lors de la migration.

L'expéditeur prévu est **mindcode.ai@outlook.com**. L'envoi utilise Microsoft Graph avec OAuth2 (compte Microsoft personnel), et non un mot de passe SMTP enregistré dans le dépôt. Le jeton OAuth doit être autorisé pour la boîte expéditrice elle-même.

Variables d'environnement à configurer sur le serveur :

- `MINDCODE_MAIL_FROM=mindcode.ai@outlook.com`
- `MINDCODE_MAIL_CLIENT_ID` : identifiant de l'application Microsoft.
- `MINDCODE_MAIL_REFRESH_TOKEN` : jeton de renouvellement OAuth2 autorisé pour Microsoft Graph Mail.Send.
- `MINDCODE_MAIL_CLIENT_SECRET` : secret si l'application enregistrée en utilise un ; sinon laisser absent.
- `MINDCODE_MAIL_TENANT=consumers` pour un compte Outlook.com personnel.

L'application Microsoft doit prendre en charge les comptes Microsoft personnels et disposer des autorisations déléguées `Mail.Send`, `User.Read` et `offline_access`. Active le flux d'appareil/public client dans l'enregistrement de l'application. L'adresse associée au jeton OAuth est contrôlée avant chaque envoi ; elle doit correspondre à `mindcode.ai@outlook.com`. L'extension PHP cURL est nécessaire. Ne jamais placer le client secret ou le refresh token dans Git, le HTML ou le JavaScript.

Pour obtenir le jeton sans l'écrire dans le code, configure d'abord `MINDCODE_MAIL_CLIENT_ID` dans ton environnement, puis lance depuis un terminal de confiance : `php mail-oauth-setup.php`. Suis l'instruction affichée par Microsoft en te connectant avec la boîte `mindcode.ai@outlook.com`. Le script affiche ensuite la variable `MINDCODE_MAIL_REFRESH_TOKEN` à configurer côté serveur. Le script est limité à la ligne de commande et renvoie une 404 s'il est appelé depuis le web. Si l'autorisation est révoquée ou expire, il faudra refaire cette étape.

**Important :** le code de vérification est intégré, mais l'envoi réel ne fonctionnera pas tant que l'application Microsoft et les variables d'environnement ci-dessus ne seront pas configurées sur l'hébergement.

## Préférences supplémentaires

Les préférences d'interface (envoi avec Entrée, affichage des tokens, confirmation avant suppression, réduction des animations et densité des messages) sont stockées localement dans le navigateur. Elles ne modifient pas les paramètres du compte.
