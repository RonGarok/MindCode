<?php
declare(strict_types=1);

/*
 * Routeur de développement pour le serveur PHP intégré.
 * À lancer avec : php -S localhost:8000 router.php
 * En production Apache utilise .htaccess ; ce fichier n'est pas nécessaire.
 */
$uriPath = rawurldecode((string) (parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) ?: '/'));
$realFile = realpath(__DIR__ . $uriPath);

// Laisser PHP servir directement les vrais fichiers statiques (CSS, JS, images...).
if ($realFile !== false
    && str_starts_with($realFile, __DIR__ . DIRECTORY_SEPARATOR)
    && is_file($realFile)) {
    return false;
}

// Reproduire la règle Apache pour l'API.
if (preg_match('~^/api/v1/?(.*)$~', $uriPath, $matches)) {
    $_GET['route'] = trim($matches[1], '/');
    require __DIR__ . '/api.php';
    exit;
}

// Les pages sont rendues par index.php, qui gère aussi sa propre 404.
require __DIR__ . '/index.php';
