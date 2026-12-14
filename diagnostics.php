<?php
declare(strict_types=1);

/**
 * CLI smoke test for the MindCode web runtime and Seria API.
 * Run: php diagnostics.php
 * This sends one short test prompt to Seria and may consume a small amount of usage.
 */
if (PHP_SAPI !== 'cli') {
    http_response_code(404);
    exit("Not found\n");
}

require_once __DIR__ . '/model_registry.php';

$failed = false;
function check_result(string $name, bool $ok, string $detail): void {
    global $failed;
    fwrite(STDOUT, ($ok ? "[OK] " : "[ÉCHEC] ").$name." — ".$detail."\n");
    if (!$ok) $failed = true;
}

check_result('PHP', PHP_VERSION_ID >= 80100, PHP_VERSION);
check_result('PDO SQLite', extension_loaded('pdo_sqlite'), extension_loaded('pdo_sqlite') ? 'extension active' : 'installer pdo_sqlite');
check_result('cURL', extension_loaded('curl'), extension_loaded('curl') ? 'extension active' : 'installer php-curl');
check_result('OpenSSL', extension_loaded('openssl'), extension_loaded('openssl') ? 'extension active' : 'installer OpenSSL');

$dbPath = trim((string)getenv('MINDCODE_DB_PATH')) ?: __DIR__.'/storage/mindcode.sqlite';
$dbDir = dirname($dbPath);
if (!is_dir($dbDir)) @mkdir($dbDir, 0750, true);
$dbOk = is_dir($dbDir) && is_writable($dbDir);
if ($dbOk && extension_loaded('pdo_sqlite')) {
    try {
        $pdo = new PDO('sqlite:'.$dbPath, null, null, [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);
        $pdo->query('SELECT sqlite_version()')->fetchColumn();
    } catch (Throwable $e) {
        $dbOk = false;
    }
}
check_result('Base SQLite', $dbOk, $dbOk ? 'dossier accessible et connexion SQLite possible' : 'vérifier MINDCODE_DB_PATH, les droits et pdo_sqlite');

$models = mindcode_models();
check_result('Registre des modèles', count($models) > 0, count($models).' modèle(s) chargé(s)'.(count($models) ? ' : '.implode(', ', array_column($models, 'id')) : ' — vérifier models.txt'));

$url = trim((string)getenv('MINDCODE_MODEL_API_URL')) ?: 'https://silver-parrot-56422.zap.cloud:6473/v1/chat/completions';
$key = trim((string)getenv('MINDCODE_MODEL_API_KEY'));
$caInfo = trim((string)getenv('MINDCODE_MODEL_CAINFO'));
$parts = parse_url($url);
$local = is_array($parts) && in_array(strtolower((string)($parts['host'] ?? '')), ['localhost', '127.0.0.1', '::1'], true);
$configOk = $key !== '' && is_array($parts) && isset($parts['scheme'], $parts['host'])
    && ($parts['scheme'] === 'https' || ($parts['scheme'] === 'http' && $local))
    && ($caInfo === '' || is_readable($caInfo));
check_result('Configuration Seria', $configOk, $configOk ? 'URL, clé et certificat cohérents' : 'définir MINDCODE_MODEL_API_KEY et vérifier URL/CAINFO');
if ($configOk && extension_loaded('curl') && count($models) > 0) {
    $model = $models[0]['id'];
    $payload = [
        'model' => $model,
        'messages' => [
            ['role' => 'system', 'content' => 'Réponds uniquement par le mot OK.'],
            ['role' => 'user', 'content' => 'Réponds OK.']
        ],
        'max_tokens' => 16,
        'temperature' => 0
    ];
    $ch = curl_init($url);
    $options = [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_POST => true,
        CURLOPT_POSTFIELDS => json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES),
        CURLOPT_HTTPHEADER => ['Content-Type: application/json', 'Accept: application/json', 'Authorization: Bearer '.$key],
        CURLOPT_CONNECTTIMEOUT => 5,
        CURLOPT_TIMEOUT => 35,
        CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_SSL_VERIFYPEER => true,
        CURLOPT_SSL_VERIFYHOST => 2
    ];
    if ($caInfo !== '') $options[CURLOPT_CAINFO] = $caInfo;
    curl_setopt_array($ch, $options);
    $body = curl_exec($ch);
    $status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $curlError = curl_error($ch);
    curl_close($ch);
    $json = is_string($body) ? json_decode($body, true) : null;
    $answer = is_array($json) ? (string)($json['message'] ?? $json['choices'][0]['message']['content'] ?? '') : '';
    $ok = $status >= 200 && $status < 300 && $answer !== '';
    $detail = $ok ? 'réponse reçue du modèle '.$model : 'HTTP '.$status.($curlError !== '' ? ' ; '.$curlError : ' ; vérifier le journal Seria');
    check_result('Appel réel à Seria', $ok, $detail);
} else {
    check_result('Appel réel à Seria', false, 'impossible tant que la configuration, cURL ou le registre ne sont pas valides');
}

if (!$failed) {
    fwrite(STDOUT, "\nDiagnostic terminé : les tests locaux et l'appel Seria ont réussi. Teste ensuite inscription et vérification depuis le navigateur.\n");
    exit(0);
}
fwrite(STDOUT, "\nDiagnostic incomplet : corrige les lignes en échec puis relance php diagnostics.php.\n");
exit(1);
