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

La variable d'environnement `MINDCODE_DB_PATH` permet de placer la base SQLite hors de la racine publique. Sur un hébergement mutualisé sans variables d'environnement, les paramètres privés Seria et Mailjet peuvent être renseignés dans `mail-config.php`, créé à partir du modèle `mail-config.example.php` et conservé uniquement sur l'hébergement.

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

La page publique d'accueil présente MindCode comme un petit projet étudiant indépendant et expérimental. L'espace de discussion est accessible sur `/app` après connexion. Trois thèmes sont disponibles : clair, gris foncé (`dark-gray`) et nuit brillante (`midnight`). Le choix est mémorisé localement dans le navigateur et n'altère pas les données du compte.

Après chaque connexion par mot de passe, MindCode envoie un code à six chiffres par e-mail. Le code expire après 15 minutes, le nombre de tentatives est limité et un délai protège le renvoi. La session authentifiée n'est créée qu'après validation du code.

Le compteur de tokens affiche la consommation cumulée du compte (entrée, sortie et nombre de requêtes) et le détail de la dernière réponse. Les chiffres proviennent exclusivement du champ `usage` renvoyé par Seria ; si le moteur ne fournit pas ces données, MindCode ne les invente pas et ne les ajoute pas au total. Les statistiques sont enregistrées dans la table SQLite `token_usage`.

 
## Vérification des adresses e-mail\n\nLes nouveaux comptes restent inactifs jusqu'à la confirmation de leur adresse. MindCode envoie un code à six chiffres, valable 15 minutes. Le code est stocké sous forme de hash, les tentatives sont limitées et un renvoi est soumis à un délai minimal. Une adresse modifiée dans les paramètres doit également être vérifiée. Les comptes déjà présents dans une base existante sont conservés comme vérifiés lors de la migration.\n\nL'envoi transactionnel utilise **Mailjet Send API v3.1** via HTTPS et cURL. Les clés API restent exclusivement côté serveur, dans les variables d'environnement ou dans le fichier privé mail-config.php. Aucun SDK ni dépendance Composer n'est nécessaire.\n\n### Configuration sur InfinityFree (sans terminal)\n\n1. Dans le tableau de bord Mailjet, ouvre **Paramètres du compte → Expéditeurs et domaines**.\n2. Ajoute mindcode.ai@outlook.com comme adresse d'expéditeur, puis ouvre le message de confirmation reçu dans cette boîte et active l'adresse. Mailjet doit afficher son statut comme actif.\n3. Récupère la clé API publique et la clé secrète depuis la gestion des clés API Mailjet. Ne les partage jamais et ne les ajoute jamais à GitHub.\n4. Dans le gestionnaire de fichiers InfinityFree, copie mail-config.example.php sous le nom mail-config.php dans le même dossier que api.php.\n5. Renseigne mailjet_api_key, mailjet_secret_key, sender et reply_to. Conserve aussi model_api_url et renseigne model_api_key avec une nouvelle clé Seria. Ne modifie pas l'URL Seria : https://silver-parrot-56422.zap.cloud/v1/chat/completions (HTTPS, port 443).\n6. Vérifie que le fichier .htaccess fourni est présent dans le dossier webroot. Il bloque l'accès HTTP direct à mail-config.php et au dossier storage.\n\n### Important concernant l'adresse Outlook\n\nLe code demande à Mailjet d'utiliser mindcode.ai@outlook.com dans le champ From et comme Reply-To. Mailjet exige que l'adresse d'expéditeur soit validée et active. Cependant, Mailjet avertit que les adresses de messagerie gratuites (Outlook, Gmail, Yahoo, etc.) peuvent être classées comme spam ou ne pas être délivrées, car leur domaine ne peut pas être authentifié par tes propres enregistrements SPF/DKIM. L'acceptation de l'adresse par Mailjet ne garantit donc pas la remise du message. Si Mailjet refuse l'expéditeur ou si les messages n'arrivent pas, utilise une adresse sur un domaine que tu contrôles, puis configure SPF et DKIM.\n\n### Test\n\nLe fichier mail-test.php est réservé à la ligne de commande et envoie un vrai message de test : php mail-test.php destinataire@example.com. InfinityFree ne donnant pas de terminal, le test pratique sur cet hébergement consiste à créer un compte MindCode avec une adresse de test que tu contrôles, puis à vérifier la réception du code. Un succès de l'API signifie que Mailjet a accepté la demande, pas que le fournisseur du destinataire a nécessairement livré le message.\n\nL'ancien assistant OAuth Microsoft n'est plus utilisé. Tu peux supprimer les anciens fichiers mail-setup.php et mail-oauth-setup.php de ton hébergement après avoir déployé cette version. Supprime également l'ancien fichier storage/mindcode-mail-token.json s'il existe : il n'est plus nécessaire. Conserve mail-config.php, qui contient maintenant les paramètres privés Seria et Mailjet.\n\n## Préférences supplémentaires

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
