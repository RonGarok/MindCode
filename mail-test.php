<?php
declare(strict_types=1);

/**
 * CLI-only check for the MindCode Microsoft Graph mail configuration.
 * Run: php mail-test.php
 * Send a real test message: php mail-test.php --send recipient@example.com
 */
if (PHP_SAPI !== 'cli') {
    http_response_code(404);
    exit("Not found\n");
}

require_once __DIR__ . '/mail.php';

function mail_test_request(string $url, string $token, ?array $payload = null): array {
    $ch = curl_init($url);
    $options = [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CONNECTTIMEOUT => 5,
        CURLOPT_TIMEOUT => 15,
        CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_SSL_VERIFYPEER => true,
        CURLOPT_SSL_VERIFYHOST => 2,
        CURLOPT_HTTPHEADER => ['Authorization: Bearer '.$token, 'Accept: application/json']
    ];
    if ($payload !== null) {
        $options[CURLOPT_POST] = true;
        $options[CURLOPT_POSTFIELDS] = json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
        $options[CURLOPT_HTTPHEADER][] = 'Content-Type: application/json';
    }
    curl_setopt_array($ch, $options);
    $raw = curl_exec($ch);
    $status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $error = curl_error($ch);
    curl_close($ch);
    return ['status' => $status, 'body' => is_string($raw) ? $raw : '', 'error' => $error];
}

if (!function_exists('curl_init')) {
    fwrite(STDERR, "ÉCHEC : l'extension PHP cURL n'est pas installée.\n");
    exit(1);
}
$sender = strtolower(trim((string)getenv('MINDCODE_MAIL_FROM')));
if ($sender !== 'mindcode.ai@outlook.com') {
    fwrite(STDERR, "ÉCHEC : MINDCODE_MAIL_FROM doit valoir mindcode.ai@outlook.com.\n");
    exit(1);
}
$token = mindcode_graph_token();
if ($token === null) {
    fwrite(STDERR, "ÉCHEC : impossible d'obtenir un jeton Microsoft Graph. Vérifie CLIENT_ID, le jeton privé et les journaux PHP.\n");
    exit(1);
}
$identityResult = mail_test_request('https://graph.microsoft.com/v1.0/me?$select=mail,userPrincipalName', $token);
$identity = json_decode($identityResult['body'], true);
$actualSender = is_array($identity) ? strtolower((string)($identity['mail'] ?? '')) : '';
if ($actualSender === '' && is_array($identity)) {
    $actualSender = strtolower((string)($identity['userPrincipalName'] ?? ''));
}
if ($identityResult['status'] < 200 || $identityResult['status'] >= 300 || $actualSender !== $sender) {
    fwrite(STDERR, "ÉCHEC : le compte Microsoft autorisé ne correspond pas à mindcode.ai@outlook.com (HTTP ".$identityResult['status'].").\n");
    exit(1);
}
fwrite(STDOUT, "OK : OAuth2 fonctionne et la boîte autorisée est bien ".$sender.".\n");

if (($argv[1] ?? '') !== '--send') {
    fwrite(STDOUT, "Aucun e-mail de test envoyé. Pour tester la réception : php mail-test.php --send ton-adresse@example.com\n");
    exit(0);
}
$recipient = trim((string)($argv[2] ?? ''));
if (!filter_var($recipient, FILTER_VALIDATE_EMAIL)) {
    fwrite(STDERR, "Utilisation : php mail-test.php --send destinataire@example.com\n");
    exit(2);
}
$payload = [
    'message' => [
        'subject' => 'Test de configuration MindCode',
        'body' => [
            'contentType' => 'Text',
            'content' => "Ceci est un message de test envoyé par MindCode. La connexion Microsoft Graph est opérationnelle."
        ],
        'toRecipients' => [['emailAddress' => ['address' => $recipient]]]
    ],
    'saveToSentItems' => true
];
$sent = mail_test_request('https://graph.microsoft.com/v1.0/me/sendMail', $token, $payload);
if ($sent['status'] !== 202) {
    fwrite(STDERR, "ÉCHEC : Microsoft Graph n'a pas accepté l'e-mail (HTTP ".$sent['status']."). Vérifie les journaux et les autorisations Mail.Send.\n");
    exit(1);
}
fwrite(STDOUT, "OK : Microsoft Graph a accepté l'e-mail de test destiné à ".$recipient.". Vérifie aussi la boîte de réception et les courriers indésirables.\n");
