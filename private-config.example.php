<?php
declare(strict_types=1);

/*
 * EXAMPLE ONLY — do not put real secrets in this repository.
 *
 * Copy this file to:
 *   /home/ACCOUNT/private/mindcode.php
 * (a sibling of public_html, outside the web document root)
 *
 * Restrict permissions on the server:
 *   chmod 600 /home/ACCOUNT/private/mindcode.php
 */

return [
    // Seria HTTPS endpoint (IP address is not a secret).
    'MINDCODE_MODEL_API_URL' => 'https://87.237.53.97:6473/v1/chat/completions',

    // Must match SERIA_API_KEY on the Seria VPS. Never commit the real value.
    'MINDCODE_MODEL_API_KEY' => 'REPLACE_WITH_THE_REAL_LONG_RANDOM_SECRET',

    // Absolute path to the public CA/certificate file, if using a private or self-signed CA.
    // Leave empty when the certificate chains to a trusted public CA.
    'MINDCODE_MODEL_CAINFO' => '/home/ACCOUNT/private/seria.crt',
];
