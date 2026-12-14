<?php
declare(strict_types=1);
ini_set('display_errors','0');ini_set('log_errors','1');ini_set('session.use_strict_mode','1');
$https=!empty($_SERVER['HTTPS'])&&$_SERVER['HTTPS']!=='off';
session_set_cookie_params(['lifetime'=>0,'path'=>'/','secure'=>$https,'httponly'=>true,'samesite'=>'Lax']);
if(session_status()!==PHP_SESSION_ACTIVE)session_start();
$configFile=__DIR__.'/mail-config.php';$config=is_file($configFile)?require $configFile:[];
if(!is_array($config))$config=[];
$clientId=trim((string)($config['client_id']??''));$secret=trim((string)($config['client_secret']??''));
$key=(string)($config['setup_key']??'');$sender=strtolower(trim((string)($config['sender']??'')));
$host=(string)($_SERVER['HTTP_HOST']??'');
if(!$https||$host===''||!preg_match('/^[A-Za-z0-9.-]+(?::[0-9]+)?$/',$host)){http_response_code(400);exit('HTTPS et un nom de domaine valide sont obligatoires.');}
$redirect='https://'.$host.'/mail-setup.php?action=callback';
function page_out(string $title,string $message,int $status=200):never{
 http_response_code($status);header('Content-Type: text/html; charset=utf-8');header('Cache-Control: no-store');
 echo '<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'.htmlspecialchars($title,ENT_QUOTES,'UTF-8').'</title><body style="font:16px system-ui;max-width:680px;margin:10vh auto;padding:24px;color:#20242b"><h1>'.htmlspecialchars($title,ENT_QUOTES,'UTF-8').'</h1><p>'.htmlspecialchars($message,ENT_QUOTES,'UTF-8').'</p></body></html>';exit;
}
function post_form(string $url,array $fields):array{
 $ch=curl_init($url);curl_setopt_array($ch,[CURLOPT_POST=>true,CURLOPT_POSTFIELDS=>http_build_query($fields),CURLOPT_RETURNTRANSFER=>true,
 CURLOPT_CONNECTTIMEOUT=>8,CURLOPT_TIMEOUT=>25,CURLOPT_FOLLOWLOCATION=>false,CURLOPT_SSL_VERIFYPEER=>true,CURLOPT_SSL_VERIFYHOST=>2,
 CURLOPT_HTTPHEADER=>['Content-Type: application/x-www-form-urlencoded']]);
 $body=curl_exec($ch);$status=(int)curl_getinfo($ch,CURLINFO_HTTP_CODE);$err=curl_error($ch);curl_close($ch);
 $json=is_string($body)?json_decode($body,true):null;return ['status'=>$status,'data'=>is_array($json)?$json:[],'error'=>$err];
}
if($clientId===''||$clientId==='APPLICATION_CLIENT_ID'||$secret===''||$secret==='APPLICATION_CLIENT_SECRET'||strlen($key)<32||str_starts_with($key,'REMPLACE_')||$sender!=='mindcode.ai@outlook.com')page_out('Configuration incomplète','Crée mail-config.php à partir de mail-config.example.php et renseigne les quatre valeurs.',503);
if(!function_exists('curl_init'))page_out('Extension manquante','Active PHP cURL dans le panneau InfinityFree.',503);
if(($_GET['action']??'')==='callback'){
 if(!isset($_SESSION['mc_state'],$_SESSION['mc_verifier'],$_SESSION['mc_redirect'])||!hash_equals((string)$_SESSION['mc_redirect'],$redirect)
 ||!isset($_GET['state'])||!is_string($_GET['state'])||!hash_equals((string)$_SESSION['mc_state'],$_GET['state']))page_out('Autorisation refusée','La session OAuth ne correspond pas. Recommence.',400);
 if(!empty($_GET['error']))page_out('Autorisation annulée','Microsoft a annulé la connexion. Tu peux recommencer.');
 $code=(string)($_GET['code']??'');if($code==='')page_out('Code absent','Microsoft n’a pas renvoyé de code.',400);
 $token=post_form('https://login.microsoftonline.com/consumers/oauth2/v2.0/token',[
 'client_id'=>$clientId,'client_secret'=>$secret,'grant_type'=>'authorization_code','code'=>$code,'redirect_uri'=>$redirect,
 'code_verifier'=>(string)$_SESSION['mc_verifier'],'scope'=>'openid profile offline_access https://graph.microsoft.com/Mail.Send https://graph.microsoft.com/User.Read']);
 unset($_SESSION['mc_state'],$_SESSION['mc_verifier'],$_SESSION['mc_redirect']);
 if($token['status']<200||$token['status']>=300||empty($token['data']['refresh_token'])||empty($token['data']['access_token'])){
 error_log('MindCode OAuth callback failed HTTP '.$token['status'].' '.$token['error']);page_out('Échec Microsoft OAuth','Vérifie le secret et l’URI de redirection Web dans Microsoft Entra.',502);}
 $ch=curl_init('https://graph.microsoft.com/v1.0/me?$select=mail,userPrincipalName');
 curl_setopt_array($ch,[CURLOPT_RETURNTRANSFER=>true,CURLOPT_CONNECTTIMEOUT=>8,CURLOPT_TIMEOUT=>15,CURLOPT_FOLLOWLOCATION=>false,
 CURLOPT_SSL_VERIFYPEER=>true,CURLOPT_SSL_VERIFYHOST=>2,CURLOPT_HTTPHEADER=>['Authorization: Bearer '.$token['data']['access_token'],'Accept: application/json']]);
 $body=curl_exec($ch);$status=(int)curl_getinfo($ch,CURLINFO_HTTP_CODE);curl_close($ch);$identity=is_string($body)?json_decode($body,true):null;
 $actual=is_array($identity)?strtolower(trim((string)($identity['mail']??$identity['userPrincipalName']??''))):'';
 if($status<200||$status>=300||$actual!==$sender)page_out('Mauvais compte Microsoft','Connecte-toi avec mindcode.ai@outlook.com. Aucun jeton n’a été enregistré.',403);
 $dir=__DIR__.'/storage';if(!is_dir($dir)&&!@mkdir($dir,0750,true)&&!is_dir($dir))page_out('Stockage indisponible','PHP ne peut pas créer storage. Vérifie les permissions dans InfinityFree.',500);
 $saved=json_encode(['refresh_token'=>(string)$token['data']['refresh_token'],'updated_at'=>time()],JSON_UNESCAPED_SLASHES);
 if(@file_put_contents($dir.'/mindcode-mail-token.json',$saved,LOCK_EX)===false)page_out('Écriture impossible','PHP ne peut pas enregistrer le jeton dans storage.',500);
 @chmod($dir.'/mindcode-mail-token.json',0600);
 page_out('Messagerie autorisée','Microsoft Graph est connecté à mindcode.ai@outlook.com. Le jeton est enregistré. Supprime mail-setup.php après le test. Conserve mail-config.php : le site en a besoin pour renouveler le jeton ; son accès direct est bloqué par .htaccess.');
}
if($_SERVER['REQUEST_METHOD']==='POST'){
 $provided=(string)($_POST['setup_key']??'');if($provided===''||!hash_equals($key,$provided))page_out('Accès refusé','Clé de configuration incorrecte.',403);
 $state=bin2hex(random_bytes(32));$verifier=rtrim(strtr(base64_encode(random_bytes(48)),'+/','-_'),'=');
 $challenge=rtrim(strtr(base64_encode(hash('sha256',$verifier,true)),'+/','-_'),'=');
 $_SESSION['mc_state']=$state;$_SESSION['mc_verifier']=$verifier;$_SESSION['mc_redirect']=$redirect;
 $params=['client_id'=>$clientId,'response_type'=>'code','redirect_uri'=>$redirect,'response_mode'=>'query',
 'scope'=>'openid profile offline_access https://graph.microsoft.com/Mail.Send https://graph.microsoft.com/User.Read',
 'state'=>$state,'code_challenge'=>$challenge,'code_challenge_method'=>'S256','prompt'=>'select_account'];
 header('Location: https://login.microsoftonline.com/consumers/oauth2/v2.0/authorize?'.http_build_query($params));exit;
}
header('Content-Type: text/html; charset=utf-8');header('Cache-Control: no-store');
echo '<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Configuration e-mail MindCode</title><body style="font:16px system-ui;max-width:680px;margin:10vh auto;padding:24px;color:#20242b"><h1>Configuration de la messagerie</h1><p>Autorisation Microsoft pour <strong>mindcode.ai@outlook.com</strong>.</p><p>URI de redirection à ajouter dans Microsoft Entra (plateforme Web) :</p><p><code>'.htmlspecialchars($redirect,ENT_QUOTES,'UTF-8').'</code></p><form method="post"><label for="setup_key">Clé de configuration privée</label><br><input id="setup_key" name="setup_key" type="password" required autocomplete="off" style="width:100%;padding:12px;margin:12px 0"><button style="padding:12px 18px">Connecter Outlook</button></form></body></html>';
