<?php
declare(strict_types=1);

/**
 * CLI-only Microsoft OAuth2 device-code helper.
 * Run on a trusted terminal; never expose this script through a web server.
 */
if (PHP_SAPI !== 'cli') {
    http_response_code(404);
    exit("Not found\n");
}
$clientId = trim((string)getenv('MINDCODE_MAIL_CLIENT_ID'));
if ($clientId === '') {
    fwrite(STDERR, "Définis d'abord MINDCODE_MAIL_CLIENT_ID dans l'environnement.\n");
    exit(1);
}
if (!function_exists('curl_init')) {
    fwrite(STDERR, "L'extension PHP cURL est nécessaire.\n");
    exit(1);
}
$authority = 'https://login.microsoftonline.com/consumers/oauth2/v2.0/';
$scope = 'offline_access https://graph.microsoft.com/Mail.Send https://graph.microsoft.com/User.Read';

function oauth_post(string $url, array $fields): array {
    $ch = curl_init($url);
    curl_setopt_array($ch, [
        CURLOPT_POST => true,
        CURLOPT_POSTFIELDS => http_build_query($fields),
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CONNECTTIMEOUT => 10,
        CURLOPT_TIMEOUT => 30,
        CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_SSL_VERIFYPEER => true,
        CURLOPT_SSL_VERIFYHOST => 2,
        CURLOPT_HTTPHEADER => ['Content-Type: application/x-www-form-urlencoded']
    ]);
    $raw = curl_exec($ch);
    $status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);
    $data = is_string($raw) ? json_decode($raw, true) : null;
    return ['status' => $status, 'data' => is_array($data) ? $data : []];
}

$device = oauth_post($authority.'devicecode', [
    'client_id' => $clientId,
    'scope' => $scope
]);
if ($device['status'] < 200 || $device['status'] >= 300 || empty($device['data']['device_code'])) {
    fwrite(STDERR, "Impossible de démarrer l'autorisation Microsoft. Vérifie l'identifiant d'application et les comptes personnels autorisés.\n");
    exit(1);
}
$d = $device['data'];
fwrite(STDOUT, ($d['message'] ?? "Ouvre {$d['verification_uri']} et saisis le code {$d['user_code']}.")."\n");
$interval = max(5, (int)($d['interval'] ?? 5));
$deadline = time() + (int)($d['expires_in'] ?? 900);
while (time() < $deadline) {
    sleep($interval);
    $token = oauth_post($authority.'token', [
        'client_id' => $clientId,
        'grant_type' => 'urn:ietf:params:oauth:grant-type:device_code',
        'device_code' => $d['device_code']
    ]);
    $t = $token['data'];
    if (!empty($t['refresh_token'])) {
        $tokenFile = trim((string)getenv('MINDCODE_MAIL_TOKEN_FILE'));
        if ($tokenFile !== '') {
            $dir = dirname($tokenFile);
            if (!is_dir($dir) && !@mkdir($dir, 0700, true) && !is_dir($dir)) {
                fwrite(STDERR, "Impossible de créer le dossier privé du jeton.\n");
                exit(1);
            }
            if (@file_put_contents($tokenFile, (string)$t['refresh_token'], LOCK_EX) === false) {
                fwrite(STDERR, "Impossible d'enregistrer le jeton dans le fichier privé configuré.\n");
                exit(1);
            }
            @chmod($tokenFile, 0600);
            fwrite(STDOUT, "\nAutorisation réussie. Le jeton a été enregistré dans le fichier privé configuré.\n");
        } else {
            fwrite(STDOUT, "\nAutorisation réussie. Copie cette valeur dans l'environnement du serveur :\n");
            fwrite(STDOUT, "MINDCODE_MAIL_REFRESH_TOKEN=".$t['refresh_token']."\n");
            fwrite(STDOUT, "Ne la publie pas et ne la colle pas dans un dépôt Git.\n");
        }
        exit(0);
    }
    $error = (string)($t['error'] ?? '');
    if ($error === 'authorization_pending') continue;
    if ($error === 'slow_down') { $interval += 5; continue; }
    fwrite(STDERR, "Autorisation interrompue : ".($error !== '' ? $error : 'erreur inconnue')."\n");
    exit(1);
}
fwrite(STDERR, "Le code d'autorisation a expiré. Relance le script.\n");
exit(1);
