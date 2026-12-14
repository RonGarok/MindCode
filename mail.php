<?php
declare(strict_types=1);

/**
 * MindCode transactional email delivery through the Brevo API.
 * Secrets are read from environment variables or private mail-config.php.
 */
function mindcode_mail_config(): array {
    static $config = null;
    if (is_array($config)) return $config;
    $file = __DIR__ . '/mail-config.php';
    $local = is_file($file) ? require $file : [];
    $config = is_array($local) ? $local : [];
    return $config;
}

function mindcode_brevo_send(string $recipient, string $subject, string $text, string $html): bool {
    if (!filter_var($recipient, FILTER_VALIDATE_EMAIL)) {
        error_log('MindCode Brevo: invalid recipient address.');
        return false;
    }
    if (!function_exists('curl_init')) {
        error_log('MindCode Brevo: PHP cURL extension is unavailable.');
        return false;
    }

    $config = mindcode_mail_config();
    $apiKey = trim((string)(getenv('MINDCODE_BREVO_API_KEY') ?: ($config['brevo_api_key'] ?? '')));
    $sender = trim((string)(getenv('MINDCODE_MAIL_FROM') ?: ($config['sender'] ?? 'mindcode.ai@outlook.com')));
    $senderName = trim((string)(getenv('MINDCODE_MAIL_FROM_NAME') ?: ($config['sender_name'] ?? 'MindCode')));
    $replyTo = trim((string)(getenv('MINDCODE_MAIL_REPLY_TO') ?: ($config['reply_to'] ?? 'mindcode.ai@outlook.com')));

    if ($apiKey === '') {
        error_log('MindCode Brevo: API key is not configured.');
        return false;
    }
    if (!filter_var($sender, FILTER_VALIDATE_EMAIL) || !filter_var($replyTo, FILTER_VALIDATE_EMAIL)) {
        error_log('MindCode Brevo: sender or Reply-To address is invalid.');
        return false;
    }

    $payload = [
        'sender' => [
            'email' => $sender,
            'name' => ($senderName !== '' ? $senderName : 'MindCode')
        ],
        'to' => [['email' => $recipient]],
        'replyTo' => [
            'email' => $replyTo,
            'name' => ($senderName !== '' ? $senderName : 'MindCode')
        ],
        'subject' => $subject,
        'textContent' => $text,
        'htmlContent' => $html,
        'tags' => ['mindcode-transactional']
    ];

    $json = json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    if (!is_string($json)) {
        error_log('MindCode Brevo: could not encode message payload.');
        return false;
    }

    $ch = curl_init('https://api.brevo.com/v3/smtp/email');
    curl_setopt_array($ch, [
        CURLOPT_POST => true,
        CURLOPT_POSTFIELDS => $json,
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CONNECTTIMEOUT => 8,
        CURLOPT_TIMEOUT => 20,
        CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_SSL_VERIFYPEER => true,
        CURLOPT_SSL_VERIFYHOST => 2,
        CURLOPT_HTTPHEADER => [
            'Content-Type: application/json',
            'Accept: application/json',
            'api-key: ' . $apiKey
        ]
    ]);

    $raw = curl_exec($ch);
    $status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $curlError = curl_error($ch);
    $curlErrno = curl_errno($ch);
    curl_close($ch);

    if (!is_string($raw)) {
        $safeCurlError = preg_replace('/[^A-Za-z0-9 _.-]/', '', $curlError);
        error_log('MindCode Brevo: cURL request failed (errno ' . $curlErrno . ')' . ($safeCurlError !== '' ? ': ' . substr($safeCurlError, 0, 180) : '.'));
        return false;
    }

    if ($status !== 201 && $status !== 200) {
        // Log only a short, sanitized provider diagnostic. Never log the API key or message body.
        $response = json_decode($raw, true);
        $providerMessage = is_array($response) ? (string)($response['message'] ?? $response['error'] ?? '') : '';
        $providerCode = is_array($response) ? (string)($response['code'] ?? '') : '';
        $providerMessage = preg_replace('/[^A-Za-z0-9 _.,:;()\/-]/', '', $providerMessage);
        $providerCode = preg_replace('/[^A-Za-z0-9_-]/', '', $providerCode);
        error_log(
            'MindCode Brevo: send failed HTTP ' . $status
            . ($providerCode !== '' ? ' [' . $providerCode . ']' : '')
            . ($providerMessage !== '' ? ' - ' . substr($providerMessage, 0, 220) : '')
            . '.'
        );
        return false;
    }

    // Brevo documents HTTP 201 as the successful acceptance response.
    // Do not reject an accepted send just because an optional response field is absent.
    return true;
}

function mindcode_send_verification_email(string $recipient, string $code): bool {
    $safeCode = htmlspecialchars($code, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    $html = '<!doctype html><html lang="fr"><body style="font-family:Arial,sans-serif;max-width:520px;margin:auto;color:#20242b">'
        . '<div style="font-size:22px;font-weight:700;margin:28px 0">MindCode</div>'
        . '<h2>Vérification de ton adresse e-mail</h2>'
        . '<p>Utilise ce code pour confirmer ton adresse et activer ton compte MindCode :</p>'
        . '<div style="font-size:32px;font-weight:700;letter-spacing:8px;padding:18px 22px;background:#f1f2f4;border-radius:10px;display:inline-block">'
        . $safeCode . '</div>'
        . '<p>Ce code expire dans 15 minutes. Si tu n’es pas à l’origine de cette demande, ignore ce message.</p>'
        . '<p style="color:#737b86;font-size:12px">MindCode · Projet étudiant indépendant</p>'
        . '</body></html>';

    $text = "MindCode\n\nVérification de ton adresse e-mail\n"
        . "Utilise ce code pour confirmer ton adresse et activer ton compte MindCode :\n\n"
        . $code . "\n\nCe code expire dans 15 minutes. Si tu n’es pas à l’origine de cette demande, ignore ce message.\n";

    return mindcode_brevo_send($recipient, 'Ton code de vérification MindCode', $text, $html);
}

/**
 * One-time code required after a password-based login.
 */
function mindcode_send_login_code_email(string $recipient, string $code): bool {
    $safeCode = htmlspecialchars($code, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    $html = '<!doctype html><html lang="fr"><body style="font-family:Arial,sans-serif;max-width:520px;margin:auto;color:#20242b">'
        . '<div style="font-size:22px;font-weight:700;margin:28px 0">MindCode</div>'
        . '<h2>Code de connexion</h2>'
        . '<p>Utilise ce code pour confirmer ta connexion à ton compte MindCode :</p>'
        . '<div style="font-size:32px;font-weight:700;letter-spacing:8px;padding:18px 22px;background:#f1f2f4;border-radius:10px;display:inline-block">'
        . $safeCode . '</div>'
        . '<p>Ce code expire dans 15 minutes. Si tu n’es pas à l’origine de cette connexion, ignore ce message et change ton mot de passe.</p>'
        . '<p style="color:#737b86;font-size:12px">MindCode · Projet étudiant indépendant</p>'
        . '</body></html>';
    $text = "MindCode\n\nCode de connexion\nUtilise ce code pour confirmer ta connexion :\n\n"
        . $code . "\n\nCe code expire dans 15 minutes. Si tu n’es pas à l’origine de cette connexion, ignore ce message.\n";
    return mindcode_brevo_send($recipient, 'Ton code de connexion MindCode', $text, $html);
}
