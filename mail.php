<?php
declare(strict_types=1);

/**
 * MindCode email delivery through Microsoft Graph (delegated OAuth2).
 * Secrets are environment variables only; never commit them.
 */
function mindcode_graph_token(): ?string {
    $clientId = trim((string)getenv('MINDCODE_MAIL_CLIENT_ID'));
    $tokenFile = trim((string)getenv('MINDCODE_MAIL_TOKEN_FILE'));
    $refreshToken = '';
    if ($tokenFile !== '' && is_file($tokenFile) && is_readable($tokenFile)) {
        $refreshToken = trim((string)file_get_contents($tokenFile));
    }
    if ($refreshToken === '') $refreshToken = trim((string)getenv('MINDCODE_MAIL_REFRESH_TOKEN'));
    $clientSecret = (string)getenv('MINDCODE_MAIL_CLIENT_SECRET');
    if ($clientId === '' || $refreshToken === '' || !function_exists('curl_init')) {
        error_log('MindCode mail: OAuth2 configuration or cURL extension missing.');
        return null;
    }
    $fields = [
        'client_id' => $clientId,
        'grant_type' => 'refresh_token',
        'refresh_token' => $refreshToken,
        'scope' => 'https://graph.microsoft.com/Mail.Send https://graph.microsoft.com/User.Read offline_access'
    ];
    if ($clientSecret !== '') $fields['client_secret'] = $clientSecret;
    $tenant = trim((string)getenv('MINDCODE_MAIL_TENANT')) ?: 'consumers';
    $ch = curl_init('https://login.microsoftonline.com/'.rawurlencode($tenant).'/oauth2/v2.0/token');
    curl_setopt_array($ch, [
        CURLOPT_POST => true,
        CURLOPT_POSTFIELDS => http_build_query($fields),
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CONNECTTIMEOUT => 3,
        CURLOPT_TIMEOUT => 8,
        CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_SSL_VERIFYPEER => true,
        CURLOPT_SSL_VERIFYHOST => 2,
        CURLOPT_HTTPHEADER => ['Content-Type: application/x-www-form-urlencoded']
    ]);
    $raw = curl_exec($ch);
    $status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);
    $data = is_string($raw) ? json_decode($raw, true) : null;
    if ($status < 200 || $status >= 300 || !is_array($data) || empty($data['access_token'])) {
        error_log('MindCode mail: Microsoft OAuth token refresh failed (HTTP '.$status.').');
        return null;
    }
    // Microsoft may issue a replacement refresh token. Persist it outside the web root
    // when a private token file is configured, so unattended renewals keep working.
    if (!empty($data['refresh_token']) && $tokenFile !== '') {
        $dir = dirname($tokenFile);
        if (!is_dir($dir) && !@mkdir($dir, 0700, true) && !is_dir($dir)) {
            error_log('MindCode mail: cannot create private token directory.');
        } else {
            $written = @file_put_contents($tokenFile, (string)$data['refresh_token'], LOCK_EX);
            if ($written === false) {
                error_log('MindCode mail: cannot persist rotated refresh token.');
            } else {
                @chmod($tokenFile, 0600);
            }
        }
    }
    return (string)$data['access_token'];
}

function mindcode_send_verification_email(string $recipient, string $code): bool {
    $sender = strtolower(trim((string)getenv('MINDCODE_MAIL_FROM')));
    if ($sender !== 'mindcode.ai@outlook.com') {
        error_log('MindCode mail: MINDCODE_MAIL_FROM must be mindcode.ai@outlook.com.');
        return false;
    }
    $token = mindcode_graph_token();
    if ($token === null) return false;

    $ch = curl_init('https://graph.microsoft.com/v1.0/me?$select=mail,userPrincipalName');
    curl_setopt_array($ch, [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CONNECTTIMEOUT => 3,
        CURLOPT_TIMEOUT => 6,
        CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_SSL_VERIFYPEER => true,
        CURLOPT_SSL_VERIFYHOST => 2,
        CURLOPT_HTTPHEADER => ['Authorization: Bearer '.$token, 'Accept: application/json']
    ]);
    $raw = curl_exec($ch);
    $status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);
    $identity = is_string($raw) ? json_decode($raw, true) : null;
    $actualSender = is_array($identity) ? strtolower(trim((string)($identity['mail'] ?? ''))) : '';
    if ($actualSender === '' && is_array($identity)) {
        $actualSender = strtolower(trim((string)($identity['userPrincipalName'] ?? '')));
    }
    if ($status < 200 || $status >= 300 || $actualSender !== $sender) {
        error_log('MindCode mail: OAuth mailbox does not match configured sender (HTTP '.$status.').');
        return false;
    }

    $html = '<div style="font-family:Arial,sans-serif;max-width:520px;margin:auto;color:#20242b">'
        .'<div style="font-size:22px;font-weight:700;margin:28px 0">MindCode</div>'
        .'<h2>Vérification de ton adresse e-mail</h2>'
        .'<p>Utilise ce code pour confirmer ton adresse et activer ton compte MindCode :</p>'
        .'<div style="font-size:32px;font-weight:700;letter-spacing:8px;padding:18px 22px;background:#f1f2f4;border-radius:10px;display:inline-block">'
        .htmlspecialchars($code, ENT_QUOTES, 'UTF-8').'</div>'
        .'<p>Ce code expire dans 15 minutes. Si tu n’es pas à l’origine de cette demande, ignore ce message.</p>'
        .'<p style="color:#737b86;font-size:12px">MindCode · Projet étudiant indépendant</p></div>';
    $payload = [
        'message' => [
            'subject' => 'Ton code de vérification MindCode',
            'body' => ['contentType' => 'HTML', 'content' => $html],
            'toRecipients' => [['emailAddress' => ['address' => $recipient]]]
        ],
        'saveToSentItems' => true
    ];
    $ch = curl_init('https://graph.microsoft.com/v1.0/me/sendMail');
    curl_setopt_array($ch, [
        CURLOPT_POST => true,
        CURLOPT_POSTFIELDS => json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES),
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CONNECTTIMEOUT => 3,
        CURLOPT_TIMEOUT => 10,
        CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_SSL_VERIFYPEER => true,
        CURLOPT_SSL_VERIFYHOST => 2,
        CURLOPT_HTTPHEADER => ['Authorization: Bearer '.$token, 'Content-Type: application/json', 'Accept: application/json']
    ]);
    curl_exec($ch);
    $status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);
    if ($status !== 202) {
        error_log('MindCode mail: Graph sendMail failed (HTTP '.$status.').');
        return false;
    }
    return true;
}
