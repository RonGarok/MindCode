<?php
declare(strict_types=1);

/*
 * Routeur de développement pour le serveur PHP intégré.
 * À lancer avec : php -S localhost:8000 router.php
 * En production Apache utilise .htaccess ; ce fichier n'est pas nécessaire.
 */
$uriPath = rawurldecode((string) (parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) ?: '/'));

// Ne jamais exposer la base SQLite, même avec le serveur PHP intégré.
if ($uriPath === '/storage' || str_starts_with($uriPath, '/storage/')) {
    http_response_code(404);
    exit('Not found');
}

// Laisser PHP servir directement les fichiers statiques du dossier assets.
if (str_starts_with($uriPath, '/assets/')) {
    $realFile = realpath(__DIR__ . $uriPath);
    if ($realFile !== false
        && str_starts_with($realFile, __DIR__ . DIRECTORY_SEPARATOR . 'assets' . DIRECTORY_SEPARATOR)
        && is_file($realFile)) {
        return false;
    }
    http_response_code(404);
    exit('Not found');
}

// Autoriser aussi l'endpoint PHP direct utilisé comme solution de repli sans mod_rewrite.
if ($uriPath === '/api.php') {
    require __DIR__ . '/api.php';
    exit;
}

// Reproduire la règle Apache pour l'API.
if (preg_match('~^/api/v1/?(.*)$~', $uriPath, $matches)) {
    $_GET['route'] = trim($matches[1], '/');
    require __DIR__ . '/api.php';
    exit;
}

// Les pages (dont /verify-email) sont rendues par index.php, qui gère aussi sa propre 404.
require __DIR__ . '/index.php';
