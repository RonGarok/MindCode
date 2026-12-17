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

La variable d'environnement `MINDCODE_DB_PATH` permet de placer la base SQLite hors de la racine publique. Sur un hébergement mutualisé sans variables d'environnement, les paramètres privés Seria et Brevo peuvent être renseignés dans `mail-config.php`, créé à partir du modèle `mail-config.example.php` et conservé uniquement sur l'hébergement.

## Registre de modèles
Le fichier `models.txt` contient au minimum `seria|Seria` afin que le site garde un modèle sélectionnable même si GitHub est momentanément inaccessible. Une ligne par modèle, au format `identifiant` ou `identifiant|Nom affiché`. Les lignes vides et commentaires commençant par # sont ignorés. Le registre distant de la branche `model` est utilisé avec cache ; le fichier local sert de repli.

## API
- POST `/api/v1/auth/register`
- POST `/api/v1/auth/login` (mot de passe puis code e-mail à usage unique)
- POST `/api/v1/auth/verify-login` et `/api/v1/auth/resend-login-code`
- POST `/api/v1/auth/logout`
- GET `/api/v1/auth/me`
- GET `/api/v1/models`
- PATCH `/api/v1/account/settings`
- GET/PATCH `/api/v1/profile`
- GET/POST `/api/v1/conversations`
- GET/PATCH/DELETE `/api/v1/conversations/{id}`
- POST `/api/v1/chat`
- GET `/api/v1/usage/stats` (consommation cumulée de tokens du compte)
- GET/PATCH `/api/v1/preferences` (thème et préférences d’interface du compte)

Les formulaires et le JavaScript appellent directement `api.php?route=...` pour ne pas dépendre de `mod_rewrite`. Les URLs propres `/api/v1/...` restent disponibles via `.htaccess`. Les réponses de l'API sont au format JSON, y compris les erreurs PHP interceptables. Le chat relaie les prompts vers Seria avec les variables d'environnement décrites ci-dessous. Le registre est lu depuis `https://raw.githubusercontent.com/RonGarok/MindCode/model/models.txt`, avec cache de 60 secondes et repli local.

## Sécurité et limites connues
Mots de passe traités par `password_hash()` / `password_verify()`, PDO préparé, validation serveur, jetons CSRF, session régénérée après connexion et cookie HttpOnly/SameSite. Avant toute ouverture publique, ajouter une récupération de mot de passe, une limitation de débit plus complète, une journalisation adaptée, des tests de sécurité et un stockage DB hors webroot. Le code e-mail de connexion est une seconde étape, mais ne remplace pas un mot de passe robuste ni une protection anti-abus.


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

La page publique d'accueil présente MindCode comme un petit projet étudiant indépendant et expérimental. L'espace de discussion est accessible sur `/app` après connexion. Trois thèmes sont disponibles : clair, gris foncé (`dark-gray`) et nuit brillante (`midnight`). Pour les comptes connectés, le thème et les préférences d’interface sont synchronisés avec la base SQLite du compte ; le navigateur conserve une copie locale de secours.

Après chaque connexion par mot de passe, MindCode envoie un code à six chiffres par e-mail. Le code expire après 15 minutes, le nombre de tentatives est limité et un délai protège le renvoi. La session authentifiée n'est créée qu'après validation du code.

Le compteur de tokens affiche la consommation cumulée du compte (entrée, sortie et nombre de requêtes) et le détail de la dernière réponse. Les chiffres proviennent exclusivement du champ `usage` renvoyé par Seria ; si le moteur ne fournit pas ces données, MindCode ne les invente pas et ne les ajoute pas au total. Les statistiques sont enregistrées dans la table SQLite `token_usage`.

 
## Vérification des adresses e-mail\n\nLes nouveaux comptes restent inactifs jusqu'à la confirmation de leur adresse. MindCode envoie un code à six chiffres, valable 15 minutes. Le code est stocké sous forme de hash, les tentatives sont limitées et un renvoi est soumis à un délai minimal. Une adresse modifiée dans les paramètres doit également être vérifiée. Les comptes déjà présents dans une base existante sont conservés comme vérifiés lors de la migration.\n\nL'envoi transactionnel utilise **l'API Brevo v3** via HTTPS et cURL. L'authentification se fait avec une seule clé API transmise dans l'en-tête `api-key`. Les clés restent exclusivement côté serveur, dans les variables d'environnement ou dans le fichier privé `mail-config.php`. Aucun SDK ni dépendance Composer n'est nécessaire.

### Configuration sur InfinityFree (sans terminal)

1. Dans Brevo, vérifie que l'expéditeur `mindcode.ai@outlook.com` apparaît comme vérifié dans **Paramètres → Expéditeurs, domaines et IP → Expéditeurs**.
2. Dans **SMTP & API → Clés API**, crée une clé API pour MindCode et copie-la immédiatement. Ne la partage jamais et ne l'ajoute jamais à GitHub.
3. Dans le gestionnaire de fichiers InfinityFree, ouvre le fichier privé `mail-config.php` (créé à partir de `mail-config.example.php`).
4. Dans `mail-config.php`, supprime les anciennes entrées `mailjet_api_key` et `mailjet_secret_key`, puis ajoute `brevo_api_key` avec ta clé Brevo. Garde `sender`, `sender_name` et `reply_to` avec l'adresse vérifiée. Conserve aussi `model_api_url` et `model_api_key` pour Seria.
5. Vérifie que le fichier `.htaccess` fourni est présent dans le webroot et bloque l'accès HTTP direct à `mail-config.php` et au dossier `storage`.

### Test

Sur InfinityFree, crée un compte de test avec une adresse e-mail que tu contrôles, puis vérifie la réception du code d'activation. Déconnecte-toi ensuite et reconnecte-toi pour tester le code de connexion. Dans Brevo, consulte **Transactional → Email → Logs** pour voir si le message a été accepté, livré ou rejeté.

Un succès de l'API signifie que Brevo a accepté la demande d'envoi, pas que le fournisseur du destinataire a nécessairement livré le message. Si l'envoi échoue, consulte les journaux PHP côté hébergement et les logs transactionnels Brevo.\n\n## Préférences supplémentaires

Les préférences d'interface (envoi avec Entrée, affichage des tokens, confirmation avant suppression, réduction des animations et densité des messages) sont enregistrées dans la table SQLite `user_preferences` pour les comptes connectés. Elles suivent ainsi le compte sur les autres appareils. Pour les visiteurs non connectés, elles restent locales au navigateur.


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
