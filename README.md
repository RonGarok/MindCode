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

La variable d'environnement `MINDCODE_DB_PATH` permet de placer la base SQLite hors de la racine publique. Sur un hébergement mutualisé sans variables d'environnement, les paramètres privés Seria et Microsoft Graph peuvent être renseignés dans `mail-config.php`, créé à partir du modèle `mail-config.example.php` et conservé uniquement sur l'hébergement.

## Registre de modèles
Le fichier `models.txt` contient au minimum `seria|Seria` afin que le site garde un modèle sélectionnable même si GitHub est momentanément inaccessible. Une ligne par modèle, au format `identifiant` ou `identifiant|Nom affiché`. Les lignes vides et commentaires commençant par # sont ignorés. Le registre distant de la branche `model` est utilisé avec cache ; le fichier local sert de repli.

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

Les formulaires et le JavaScript appellent directement `api.php?route=...` pour ne pas dépendre de `mod_rewrite`. Les URLs propres `/api/v1/...` restent disponibles via `.htaccess`. Les réponses de l'API sont au format JSON, y compris les erreurs PHP interceptables. Le chat relaie les prompts vers Seria avec les variables d'environnement décrites ci-dessous. Le registre est lu depuis `https://raw.githubusercontent.com/RonGarok/MindCode/model/models.txt`, avec cache de 60 secondes et repli local.

## Sécurité et limites connues
Mots de passe traités par `password_hash()` / `password_verify()`, PDO préparé, validation serveur, jetons CSRF, session régénérée après connexion et cookie HttpOnly/SameSite. Avant toute ouverture publique, ajouter vérification d'e-mail, récupération de mot de passe, limitation de débit, journalisation, tests de sécurité et stockage DB hors webroot.


## Connexion à Seria

Le serveur lit les variables suivantes :
- `MINDCODE_MODEL_API_URL` : URL HTTPS publique de l'API compatible OpenAI, par défaut `https://silver-parrot-56422.zap.cloud/v1/chat/completions` (VPS Zap-Hosting). Le port HTTPS 443 est utilisé par défaut. Le chemin `/v1/chat/completions` doit correspondre à la route réellement exposée par Seria.
- `MINDCODE_MODEL_API_KEY` : clé Bearer réelle attendue par le serveur Seria. **Obligatoire** ; aucune clé n'est intégrée au dépôt.
- `MINDCODE_MODEL_CAINFO` : chemin absolu du certificat CA si le serveur Seria utilise une autorité privée. Laisser absent si son certificat est publiquement reconnu.

Le contrôle TLS reste activé : ne le désactive pas pour contourner une erreur de certificat. Le fichier `api.php` reste exécuté côté serveur ; ne copie jamais ces valeurs dans le JavaScript, le HTML ou Git. Sur InfinityFree, renseigne `model_api_url` et `model_api_key` dans le fichier privé `mail-config.php` (modèle `mail-config.example.php`). Ne publie jamais ce fichier : il contient la clé privée Seria.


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

Configuration compatible avec un hébergement mutualisé sans terminal (comme InfinityFree) :

1. Dans Microsoft Entra, crée une application qui accepte les comptes Microsoft personnels.
2. Ajoute une plateforme **Web** et, après le déploiement, inscris exactement l'URI affichée par `https://TON-DOMAINE/mail-setup.php` (elle sera également affichée sur la page de configuration).
3. Crée un secret client et ajoute les autorisations déléguées Microsoft Graph `Mail.Send`, `User.Read` et `offline_access`. Accorde le consentement demandé.
4. Dans le gestionnaire de fichiers InfinityFree, copie `mail-config.example.php` vers `mail-config.php`, puis renseigne `client_id`, `client_secret` et une longue valeur privée pour `setup_key`. Ne partage jamais ce fichier et ne le pousse jamais dans Git.
5. Ouvre `https://TON-DOMAINE/mail-setup.php`, saisis la clé privée et connecte-toi avec **mindcode.ai@outlook.com**. La page vérifie l'identité de la boîte avant d'enregistrer le refresh token dans `storage/mindcode-mail-token.json`.
6. Une fois la page confirmée, supprime uniquement `mail-setup.php` avec le gestionnaire de fichiers. **Conserve `mail-config.php`** : MindCode en a besoin pour renouveler les jetons ; son accès HTTP direct est bloqué par `.htaccess`. Le jeton demeure dans le dossier `storage`, bloqué par `.htaccess`.

Le code renouvelle ensuite automatiquement le jeton Microsoft et conserve les jetons de remplacement. L'extension PHP cURL et l'écriture PHP dans `storage/` sont nécessaires. Le secret client et le refresh token ne doivent jamais être copiés dans le navigateur, dans le JavaScript ou dans GitHub.

**Test réel :** après la configuration, inscris un compte MindCode avec une adresse de test que tu contrôles. Le code de vérification doit arriver depuis `mindcode.ai@outlook.com`. Si l'envoi échoue, consulte les journaux d'erreurs PHP disponibles dans le panneau InfinityFree. Un succès Microsoft Graph confirme l'acceptation de la demande d'envoi, pas nécessairement la remise finale dans la boîte du destinataire.

Les scripts `mail-oauth-setup.php` et `mail-test.php` restent des outils CLI pour les hébergements disposant d'un terminal ; ils ne sont pas nécessaires sur InfinityFree.

## Préférences supplémentaires

Les préférences d'interface (envoi avec Entrée, affichage des tokens, confirmation avant suppression, réduction des animations et densité des messages) sont stockées localement dans le navigateur. Elles ne modifient pas les paramètres du compte.


## Validation avant mise en service

Sur le serveur qui héberge le site, depuis le dossier du projet :

```bash
php diagnostics.php
```

Ce diagnostic vérifie PHP, PDO SQLite, cURL, OpenSSL, l'accès à SQLite, le registre des modèles, puis effectue un petit appel réel au modèle Seria (cela consomme une petite quantité d'utilisation). Il n'affiche jamais la clé API. Corrige chaque ligne `[ÉCHEC]` avant de poursuivre.

Ensuite, vérifie la messagerie avec les deux commandes ci-dessus, puis teste dans le navigateur :
1. Crée un compte avec une adresse e-mail à laquelle tu as accès.
2. Vérifie que le message arrive depuis `mindcode.ai@outlook.com`.
3. Saisis le code à six chiffres dans `/verify-email`.
4. Vérifie que tu arrives sur `/app`.
5. Envoie un message simple à Seria, puis recharge la page et rouvre la discussion.
6. Déconnecte-toi et reconnecte-toi pour vérifier la session.

Le dépôt ne peut pas configurer à distance les secrets de ton hébergement : ces dernières étapes doivent être réalisées sur ton serveur.
