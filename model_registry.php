<?php
declare(strict_types=1);

/**
 * Loads the model registry from the canonical model branch on GitHub.
 * A short local temp cache prevents one GitHub request per page/API request.
 */
function mindcode_models(): array {
    $cache = rtrim(sys_get_temp_dir(), DIRECTORY_SEPARATOR) . DIRECTORY_SEPARATOR . 'mindcode-models-' . hash('sha256', __DIR__) . '.cache';
    $raw = false;
    if (is_file($cache) && (time() - (int)filemtime($cache)) < 60) {
        $raw = file_get_contents($cache);
    }
    if (!is_string($raw)) {
        $remote = false;
        if (function_exists('curl_init')) {
            $ch = curl_init('https://raw.githubusercontent.com/RonGarok/MindCode/model/models.txt');
            curl_setopt_array($ch, [
                CURLOPT_RETURNTRANSFER => true,
                CURLOPT_CONNECTTIMEOUT => 2,
                CURLOPT_TIMEOUT => 3,
                CURLOPT_USERAGENT => 'MindCode-Web',
                CURLOPT_HTTPHEADER => ['Accept: text/plain']
            ]);
            $body = curl_exec($ch);
            $status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
            curl_close($ch);
            if (is_string($body) && $status === 200) $remote = $body;
        } else {
            $context = stream_context_create(['http' => [
                'timeout' => 3,
                'header' => "User-Agent: MindCode-Web\r\nAccept: text/plain\r\n"
            ]]);
            $body = @file_get_contents('https://raw.githubusercontent.com/RonGarok/MindCode/model/models.txt', false, $context);
            if (is_string($body)) $remote = $body;
        }
        if (is_string($remote)) {
            $raw = $remote;
            @file_put_contents($cache, $raw, LOCK_EX);
        } else {
            $local = __DIR__ . '/models.txt';
            $raw = is_readable($local) ? (string)file_get_contents($local) : '';
        }
    }
    $models = [];
    foreach (preg_split('/\r\n|\r|\n/', $raw) ?: [] as $line) {
        $line = trim($line);
        if ($line === '' || str_starts_with($line, '#')) continue;
        $parts = array_map('trim', explode('|', $line, 2));
        if (preg_match('/^[a-zA-Z0-9._:-]{1,100}$/', $parts[0])) {
            $models[] = ['id' => $parts[0], 'label' => (($parts[1] ?? '') !== '') ? $parts[1] : $parts[0]];
        }
    }
    return $models;
}
