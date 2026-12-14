<?php
declare(strict_types=1);
function mindcode_mail_config(): array {
    static $config=null;
    if (is_array($config)) return $config;
    $file=__DIR__.'/mail-config.php';
    $local=is_file($file)?require $file:[];
    $config=is_array($local)?$local:[];
    return $config;
}
function mindcode_mail_token_path(): string {
    $path=trim((string)getenv('MINDCODE_MAIL_TOKEN_FILE'));
    return $path!==''?$path:__DIR__.'/storage/mindcode-mail-token.json';
}
function mindcode_graph_token(): ?string {
    $config=mindcode_mail_config();
    $clientId=trim((string)(getenv('MINDCODE_MAIL_CLIENT_ID')?:($config['client_id']??'')));
    $secret=trim((string)(getenv('MINDCODE_MAIL_CLIENT_SECRET')?:($config['client_secret']??'')));
    $tenant=trim((string)getenv('MINDCODE_MAIL_TENANT'))?:'consumers';
    $path=mindcode_mail_token_path(); $stored=[];
    if(is_file($path)&&is_readable($path)){ $v=json_decode((string)file_get_contents($path),true); if(is_array($v))$stored=$v; }
    $refresh=trim((string)($stored['refresh_token']??getenv('MINDCODE_MAIL_REFRESH_TOKEN')?:''));
    if($clientId===''||$secret===''||$refresh===''||!function_exists('curl_init')){error_log('MindCode mail: OAuth config or cURL missing.');return null;}
    $ch=curl_init('https://login.microsoftonline.com/'.rawurlencode($tenant).'/oauth2/v2.0/token');
    curl_setopt_array($ch,[CURLOPT_POST=>true,CURLOPT_POSTFIELDS=>http_build_query([
        'client_id'=>$clientId,'client_secret'=>$secret,'grant_type'=>'refresh_token','refresh_token'=>$refresh,
        'scope'=>'offline_access https://graph.microsoft.com/Mail.Send https://graph.microsoft.com/User.Read'
    ]),CURLOPT_RETURNTRANSFER=>true,CURLOPT_CONNECTTIMEOUT=>5,CURLOPT_TIMEOUT=>15,CURLOPT_FOLLOWLOCATION=>false,
    CURLOPT_SSL_VERIFYPEER=>true,CURLOPT_SSL_VERIFYHOST=>2,CURLOPT_HTTPHEADER=>['Content-Type: application/x-www-form-urlencoded']]);
    $raw=curl_exec($ch);$status=(int)curl_getinfo($ch,CURLINFO_HTTP_CODE);curl_close($ch);
    $data=is_string($raw)?json_decode($raw,true):null;
    if($status<200||$status>=300||!is_array($data)||empty($data['access_token'])){error_log('MindCode mail: token refresh failed HTTP '.$status);return null;}
    if(!empty($data['refresh_token'])){
        $dir=dirname($path);if(!is_dir($dir)&&!@mkdir($dir,0750,true)&&!is_dir($dir)){error_log('MindCode mail: token storage unavailable.');}
        else{@file_put_contents($path,json_encode(['refresh_token'=>(string)$data['refresh_token'],'updated_at'=>time()]),LOCK_EX);@chmod($path,0600);}
    }
    return (string)$data['access_token'];
}
function mindcode_send_verification_email(string $recipient,string $code): bool {
    $config=mindcode_mail_config();
    $sender=strtolower(trim((string)(getenv('MINDCODE_MAIL_FROM')?:($config['sender']??'mindcode.ai@outlook.com'))));
    if($sender!=='mindcode.ai@outlook.com')return false;
    $token=mindcode_graph_token();if($token===null)return false;
    $ch=curl_init('https://graph.microsoft.com/v1.0/me?$select=mail,userPrincipalName');
    curl_setopt_array($ch,[CURLOPT_RETURNTRANSFER=>true,CURLOPT_CONNECTTIMEOUT=>5,CURLOPT_TIMEOUT=>10,CURLOPT_FOLLOWLOCATION=>false,
    CURLOPT_SSL_VERIFYPEER=>true,CURLOPT_SSL_VERIFYHOST=>2,CURLOPT_HTTPHEADER=>['Authorization: Bearer '.$token,'Accept: application/json']]);
    $raw=curl_exec($ch);$status=(int)curl_getinfo($ch,CURLINFO_HTTP_CODE);curl_close($ch);
    $identity=is_string($raw)?json_decode($raw,true):null;
    $actual=is_array($identity)?strtolower(trim((string)($identity['mail']??$identity['userPrincipalName']??''))):'';
    if($status<200||$status>=300||$actual!==$sender){error_log('MindCode mail: authorized mailbox mismatch HTTP '.$status);return false;}
    $safe=htmlspecialchars($code,ENT_QUOTES,'UTF-8');
    $html='<div style="font-family:Arial,sans-serif;max-width:520px;margin:auto;color:#20242b"><div style="font-size:22px;font-weight:700;margin:28px 0">MindCode</div><h2>Vérification de ton adresse e-mail</h2><p>Utilise ce code pour confirmer ton adresse et activer ton compte MindCode :</p><div style="font-size:32px;font-weight:700;letter-spacing:8px;padding:18px 22px;background:#f1f2f4;border-radius:10px;display:inline-block">'.$safe.'</div><p>Ce code expire dans 15 minutes. Si tu n’es pas à l’origine de cette demande, ignore ce message.</p><p style="color:#737b86;font-size:12px">MindCode · Projet étudiant indépendant</p></div>';
    $payload=['message'=>['subject'=>'Ton code de vérification MindCode','body'=>['contentType'=>'HTML','content'=>$html],
    'toRecipients'=>[['emailAddress'=>['address'=>$recipient]]]],'saveToSentItems'=>true];
    $ch=curl_init('https://graph.microsoft.com/v1.0/me/sendMail');
    curl_setopt_array($ch,[CURLOPT_POST=>true,CURLOPT_POSTFIELDS=>json_encode($payload,JSON_UNESCAPED_UNICODE|JSON_UNESCAPED_SLASHES),
    CURLOPT_RETURNTRANSFER=>true,CURLOPT_CONNECTTIMEOUT=>5,CURLOPT_TIMEOUT=>15,CURLOPT_FOLLOWLOCATION=>false,
    CURLOPT_SSL_VERIFYPEER=>true,CURLOPT_SSL_VERIFYHOST=>2,CURLOPT_HTTPHEADER=>['Authorization: Bearer '.$token,'Content-Type: application/json','Accept: application/json']]);
    curl_exec($ch);$sendStatus=(int)curl_getinfo($ch,CURLINFO_HTTP_CODE);curl_close($ch);
    if($sendStatus!==202){error_log('MindCode mail: Graph sendMail failed HTTP '.$sendStatus);return false;}return true;
}
