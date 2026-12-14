<?php
// Copie ce fichier sous le nom mail-config.php dans InfinityFree.
// Ne téléverse JAMAIS mail-config.php dans GitHub.
return [
    // Seria — URL inchangée, HTTPS sur le port 443.
    'model_api_url' => 'https://silver-parrot-56422.zap.cloud/v1/chat/completions',
    'model_api_key' => 'COLLE_ICI_TA_NOUVELLE_CLE_API_SERIA',

    // Brevo — clé API créée dans SMTP & API > API keys.
    'brevo_api_key' => 'COLLE_ICI_TA_CLE_API_BREVO',

    // Expéditeur déjà ajouté et vérifié dans Brevo.
    'sender' => 'mindcode.ai@outlook.com',
    'sender_name' => 'MindCode',
    'reply_to' => 'mindcode.ai@outlook.com'
];
