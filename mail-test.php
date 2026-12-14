<?php
declare(strict_types=1);

/**
 * CLI-only Mailjet test.
 * Usage: php mail-test.php recipient@example.com
 * This sends a real test email.
 */
if (PHP_SAPI !== 'cli') {
    http_response_code(404);
    exit("Not found\n");
}
require_once __DIR__ . '/mail.php';

$recipient = trim((string)($argv[1] ?? ''));
if (!filter_var($recipient, FILTER_VALIDATE_EMAIL)) {
    fwrite(STDERR, "Usage: php mail-test.php recipient@example.com\n");
    exit(2);
}
$ok = mindcode_mailjet_send(
    $recipient,
    'Test de configuration MindCode',
    "Ceci est un message de test envoyé par MindCode via Mailjet.\n",
    '<p>Ceci est un message de test envoyé par <strong>MindCode</strong> via Mailjet.</p>'
);
if (!$ok) {
    fwrite(STDERR, "ÉCHEC : Mailjet n'a pas accepté le message. Vérifie les clés API et le statut de l'expéditeur dans Mailjet, puis consulte les journaux PHP.\n");
    exit(1);
}
fwrite(STDOUT, "OK : Mailjet a accepté l'envoi vers " . $recipient . ". Vérifie la boîte de réception et les courriers indésirables.\n");
