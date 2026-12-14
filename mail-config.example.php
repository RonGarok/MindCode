<?php
// Copie ce fichier sous le nom mail-config.php dans InfinityFree.
// Ne téléverse JAMAIS mail-config.php dans GitHub.
return [
    // Seria — URL inchangée, HTTPS sur le port 443.
    'model_api_url' => 'https://silver-parrot-56422.zap.cloud/v1/chat/completions',
    'model_api_key' => 'COLLE_ICI_TA_NOUVELLE_CLE_API_SERIA',

    // Mailjet — clés disponibles dans le tableau de bord Mailjet.
    'mailjet_api_key' => 'TA_CLE_API_MAILJET',
    'mailjet_secret_key' => 'TON_SECRET_API_MAILJET',

    // L'adresse Outlook sera utilisée comme From ET Reply-To si Mailjet l'accepte.
    'sender' => 'mindcode.ai@outlook.com',
    'sender_name' => 'MindCode',
    'reply_to' => 'mindcode.ai@outlook.com'
];
