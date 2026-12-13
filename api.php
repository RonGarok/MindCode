<?php
declare(strict_types=1);

// Private configuration lives outside the document root:
// if the site is /home/account/public_html, use /home/account/private/mindcode.php.
$mindcodePrivateConfigPath = dirname(__DIR__) . '/private/mindcode.php';
$mindcodePrivateConfig = is_file($mindcodePrivateConfigPath)
    ? require $mindcodePrivateConfigPath
    : [];
if (!is_array($mindcodePrivateConfig)) {
    error_log('MindCode: private config must return an array.');
    $mindcodePrivateConfig = [];
}
function mindcode_setting(string $key, string $default = ''): string {
    global $mindcodePrivateConfig;
    $value = $mindcodePrivateConfig[$key] ?? getenv($key);
    return is_string($value) ? $value : $default;
}
require_once __DIR__ . '/model_registry.php';
ini_set('display_errors','0'); ini_set('log_errors','1');
set_exception_handler(static function (Throwable $e): void {
    error_log('MindCode API: '.$e);
    if (!headers_sent()) {
        http_response_code(500);
        header('Content-Type: application/json; charset=utf-8');
        header('Cache-Control: no-store');
    }
    echo json_encode(['ok'=>false,'error'=>'SERVER_ERROR','message'=>'Une erreur interne est survenue. Consulte les journaux PHP.'], JSON_UNESCAPED_UNICODE|JSON_UNESCAPED_SLASHES);
});
ini_set('session.use_only_cookies','1'); ini_set('session.use_strict_mode','1');
$https=isset($_SERVER['HTTPS']) && $_SERVER['HTTPS']!=='off' && $_SERVER['HTTPS']!=='';
session_set_cookie_params(['lifetime'=>0,'path'=>'/','secure'=>$https,'httponly'=>true,'samesite'=>'Lax']);
if(session_status()!==PHP_SESSION_ACTIVE) session_start();

function api_db():PDO {
 static $pdo=null; if($pdo instanceof PDO)return $pdo;
 $path=getenv('MINDCODE_DB_PATH') ?: __DIR__.'/storage/mindcode.sqlite';
 if(!is_dir(dirname($path)) && !mkdir(dirname($path),0750,true) && !is_dir(dirname($path))) throw new RuntimeException('Cannot create storage directory');
 $pdo=new PDO('sqlite:'.$path,null,null,[PDO::ATTR_ERRMODE=>PDO::ERRMODE_EXCEPTION,PDO::ATTR_DEFAULT_FETCH_MODE=>PDO::FETCH_ASSOC,PDO::ATTR_EMULATE_PREPARES=>false]);
 $pdo->exec('PRAGMA foreign_keys=ON'); $pdo->exec('PRAGMA busy_timeout=5000');
 $pdo->exec('CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,username TEXT NOT NULL COLLATE NOCASE UNIQUE,email TEXT NOT NULL COLLATE NOCASE UNIQUE,password_hash TEXT NOT NULL,preferred_model TEXT NULL,memory_enabled INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)');
 $cols=$pdo->query('PRAGMA table_info(users)')->fetchAll();if(!in_array('memory_enabled',array_column($cols,'name'),true))$pdo->exec('ALTER TABLE users ADD COLUMN memory_enabled INTEGER NOT NULL DEFAULT 0');
 return $pdo;
}
function out(array $data,int $status=200):never{http_response_code($status);header('Content-Type: application/json; charset=utf-8');header('Cache-Control: no-store');echo json_encode($data,JSON_UNESCAPED_UNICODE|JSON_UNESCAPED_SLASHES);exit;}
function data_in():array{$raw=file_get_contents('php://input');$json=json_decode($raw?:'',true);return is_array($json)?$json:$_POST;}
function need_method(string $m):void{if(strtoupper($_SERVER['REQUEST_METHOD']??'GET')!==$m){header('Allow: '.$m);out(['ok'=>false,'error'=>'METHOD_NOT_ALLOWED'],405);}}
function need_csrf(array $d):void{$v=$_SERVER['HTTP_X_CSRF_TOKEN']??($d['csrf_token']??'');$known=$_SESSION['csrf']??'';if(!is_string($v)||$known===''||!hash_equals($known,$v))out(['ok'=>false,'error'=>'CSRF_INVALID','message'=>'La session a expiré. Recharge la page.'],419);}
function api_user():?array{if(empty($_SESSION['uid']))return null;$q=api_db()->prepare('SELECT id,username,email,preferred_model,memory_enabled,created_at FROM users WHERE id=?');$q->execute([(int)$_SESSION['uid']]);$u=$q->fetch();if(!$u)unset($_SESSION['uid']);return $u?:null;}
function api_models():array{return mindcode_models();}
function valid_name(string $s):bool{return (bool)preg_match('/^[A-Za-z0-9_-]{3,32}$/',$s);}
$route=trim((string)($_GET['route']??''),'/');$method=strtoupper($_SERVER['REQUEST_METHOD']??'GET');

if($route==='models'&&$method==='GET')out(['ok'=>true,'models'=>api_models()]);
if($route==='auth/me'&&$method==='GET'){$u=api_user();if(!$u)out(['ok'=>false,'error'=>'UNAUTHENTICATED'],401);out(['ok'=>true,'user'=>$u]);}

if($route==='auth/register'){
 need_method('POST');$d=data_in();need_csrf($d);
 $name=trim((string)($d['username']??''));$email=strtolower(trim((string)($d['email']??'')));$pass=(string)($d['password']??'');
 if(!valid_name($name))out(['ok'=>false,'error'=>'INVALID_USERNAME','message'=>'Le nom doit contenir 3 à 32 caractères : lettres, chiffres, _ ou -.'],422);
 if(!filter_var($email,FILTER_VALIDATE_EMAIL)||strlen($email)>254)out(['ok'=>false,'error'=>'INVALID_EMAIL','message'=>'Adresse e-mail invalide.'],422);
 if(strlen($pass)<10||strlen($pass)>200)out(['ok'=>false,'error'=>'INVALID_PASSWORD','message'=>'Le mot de passe doit contenir entre 10 et 200 caractères.'],422);
 try{$q=api_db()->prepare('INSERT INTO users(username,email,password_hash) VALUES(?,?,?)');$q->execute([$name,$email,password_hash($pass,PASSWORD_DEFAULT)]);session_regenerate_id(true);$_SESSION['uid']=(int)api_db()->lastInsertId();$_SESSION['csrf']=bin2hex(random_bytes(32));out(['ok'=>true,'message'=>'Compte créé.','redirect'=>'/']);}
 catch(PDOException $e){if(str_contains(strtolower($e->getMessage()),'unique'))out(['ok'=>false,'error'=>'ACCOUNT_EXISTS','message'=>'Ce nom d’utilisateur ou cette adresse e-mail est déjà utilisé.'],409);error_log($e->getMessage());out(['ok'=>false,'error'=>'SERVER_ERROR','message'=>'Impossible de créer le compte.'],500);}
}
if($route==='auth/login'){
 need_method('POST');$d=data_in();need_csrf($d);$identity=trim((string)($d['identity']??''));$pass=(string)($d['password']??'');
 if($identity===''||$pass==='')out(['ok'=>false,'error'=>'MISSING_FIELDS','message'=>'Renseigne ton identifiant et ton mot de passe.'],422);
 $q=api_db()->prepare('SELECT id,password_hash FROM users WHERE username=:u OR email=:e LIMIT 1');$q->execute([':u'=>$identity,':e'=>$identity]);$u=$q->fetch();
 if(!$u||!password_verify($pass,$u['password_hash']))out(['ok'=>false,'error'=>'INVALID_CREDENTIALS','message'=>'Identifiants incorrects.'],401);
 if(password_needs_rehash($u['password_hash'],PASSWORD_DEFAULT)){$q=api_db()->prepare('UPDATE users SET password_hash=? WHERE id=?');$q->execute([password_hash($pass,PASSWORD_DEFAULT),$u['id']]);}
 session_regenerate_id(true);$_SESSION['uid']=(int)$u['id'];$_SESSION['csrf']=bin2hex(random_bytes(32));out(['ok'=>true,'message'=>'Connexion réussie.','redirect'=>'/']);
}
if($route==='auth/logout'){
 need_method('POST');$d=data_in();need_csrf($d);$_SESSION=[];if(ini_get('session.use_cookies')){$p=session_get_cookie_params();setcookie(session_name(),'', ['expires'=>time()-42000,'path'=>$p['path'],'domain'=>$p['domain'],'secure'=>$p['secure'],'httponly'=>$p['httponly'],'samesite'=>'Lax']);}session_destroy();out(['ok'=>true,'message'=>'Session fermée.','redirect'=>'/']);
}
if($route==='account/settings'){
 need_method('PATCH');$d=data_in();need_csrf($d);$u=api_user();if(!$u)out(['ok'=>false,'error'=>'UNAUTHENTICATED','message'=>'Connecte-toi pour modifier ton compte.'],401);
 $name=trim((string)($d['username']??''));$email=strtolower(trim((string)($d['email']??'')));$model=trim((string)($d['preferred_model']??''));$memoryEnabled=isset($d['memory_enabled'])?(!empty($d['memory_enabled'])?1:0):(int)$u['memory_enabled'];
 if(!valid_name($name))out(['ok'=>false,'error'=>'INVALID_USERNAME','message'=>'Nom d’utilisateur invalide.'],422);
 if(!filter_var($email,FILTER_VALIDATE_EMAIL)||strlen($email)>254)out(['ok'=>false,'error'=>'INVALID_EMAIL','message'=>'Adresse e-mail invalide.'],422);
 if($model!==''&&!in_array($model,array_column(api_models(),'id'),true))out(['ok'=>false,'error'=>'UNKNOWN_MODEL','message'=>'Ce modèle ne figure pas dans models.txt.'],422);
 try{$q=api_db()->prepare('UPDATE users SET username=?,email=?,preferred_model=?,memory_enabled=? WHERE id=?');$q->execute([$name,$email,$model!==''?$model:null,$memoryEnabled,$u['id']]);out(['ok'=>true,'message'=>'Paramètres enregistrés.']);}
 catch(PDOException $e){if(str_contains(strtolower($e->getMessage()),'unique'))out(['ok'=>false,'error'=>'ACCOUNT_EXISTS','message'=>'Ce nom ou cet e-mail est déjà utilisé.'],409);error_log($e->getMessage());out(['ok'=>false,'error'=>'SERVER_ERROR','message'=>'Impossible d’enregistrer les paramètres.'],500);}
}
if($route==='chat'){
 need_method('POST');$d=data_in();need_csrf($d);if(!api_user())out(['ok'=>false,'error'=>'UNAUTHENTICATED','message'=>'Connecte-toi pour utiliser le chat.'],401);
 $prompt=trim((string)($d['message']??''));$model=trim((string)($d['model']??''));if($prompt===''||strlen($prompt)>20000)out(['ok'=>false,'error'=>'INVALID_MESSAGE','message'=>'Le message doit contenir entre 1 et 20 000 caractères.'],422);
 if($model!==''&&!in_array($model,array_column(api_models(),'id'),true))out(['ok'=>false,'error'=>'UNKNOWN_MODEL','message'=>'Le modèle demandé n’est pas disponible.'],422);
 $apiUrl=trim((string)(mindcode_setting('MINDCODE_MODEL_API_URL', 'https://87.237.53.97:6473/v1/chat/completions')));
 $apiKey=mindcode_setting('MINDCODE_MODEL_API_KEY');
 $urlParts=$apiUrl!==''?parse_url($apiUrl):false;
 $isLocalHost=is_array($urlParts)&&in_array(strtolower((string)($urlParts['host']??'')),['localhost','127.0.0.1','::1'],true);
 if($apiKey===''||!is_array($urlParts)||!isset($urlParts['host'])||(!isset($urlParts['scheme']))||($urlParts['scheme']!=='https'&&!($urlParts['scheme']==='http'&&$isLocalHost))||isset($urlParts['user'])||isset($urlParts['pass'])||isset($urlParts['fragment']))out(['ok'=>false,'error'=>'MODEL_NOT_CONFIGURED','message'=>'Configure une URL HTTPS Seria et une clé API sur le serveur MindCode. HTTP est accepté uniquement pour localhost.'],503);
 $currentUser=api_user();
 $payload=['model'=>$model!==''?$model:((($currentUser['preferred_model']??'seria')?:'seria')),'messages'=>[['role'=>'user','content'=>$prompt]],'max_tokens'=>256,'temperature'=>0.7,'memory'=>(bool)($currentUser['memory_enabled']??false),'user_id'=>(int)($currentUser['id']??0)];
 $body=json_encode($payload,JSON_UNESCAPED_UNICODE|JSON_UNESCAPED_SLASHES);
 $headers="Content-Type: application/json\r\nAccept: application/json\r\nAuthorization: Bearer ".$apiKey."\r\n";
 $caInfo=trim((string)(mindcode_setting('MINDCODE_MODEL_CAINFO')));
 $raw=false;$status=0;
 if(function_exists('curl_init')){
  $ch=curl_init($apiUrl);
  curl_setopt_array($ch,[CURLOPT_RETURNTRANSFER=>true,CURLOPT_POST=>true,CURLOPT_POSTFIELDS=>$body,CURLOPT_HTTPHEADER=>['Content-Type: application/json','Accept: application/json','Authorization: Bearer '.$apiKey],CURLOPT_CONNECTTIMEOUT=>5,CURLOPT_TIMEOUT=>120,CURLOPT_FOLLOWLOCATION=>false,CURLOPT_SSL_VERIFYPEER=>true,CURLOPT_SSL_VERIFYHOST=>2]);
  if($caInfo!=='')curl_setopt($ch,CURLOPT_CAINFO,$caInfo);
  $responseBody=curl_exec($ch);$status=(int)curl_getinfo($ch,CURLINFO_HTTP_CODE);curl_close($ch);
  if(is_string($responseBody))$raw=$responseBody;
 }else{
  $sslOptions=['verify_peer'=>true,'verify_peer_name'=>true];if($caInfo!=='')$sslOptions['cafile']=$caInfo;
  $ctx=stream_context_create(['http'=>['method'=>'POST','header'=>$headers,'content'=>$body,'timeout'=>120,'ignore_errors'=>true,'follow_location'=>0],'ssl'=>$sslOptions]);
  $responseBody=@file_get_contents($apiUrl,false,$ctx);
  foreach(($http_response_header??[]) as $h){if(preg_match('/^HTTP\\/\\S+\\s+(\\d{3})/',$h,$m))$status=(int)$m[1];}
  if(is_string($responseBody))$raw=$responseBody;
 }
 if(!is_string($raw))out(['ok'=>false,'error'=>'MODEL_UNAVAILABLE','message'=>'Impossible de joindre le serveur Seria. Vérifie son adresse, son port et le pare-feu.'],502);
 $answer=json_decode($raw,true);
 if(!is_array($answer))out(['ok'=>false,'error'=>'MODEL_BAD_RESPONSE','message'=>'Le serveur Seria a renvoyé une réponse JSON invalide.'],502);
 if($status<200||$status>=300){$code=(string)($answer['error']??'MODEL_ERROR');$message=(string)($answer['message']??'Le moteur Seria a refusé la requête.');out(['ok'=>false,'error'=>$code,'message'=>$message],$status>=400&&$status<=599?$status:502);}
 $text=(string)($answer['message']??$answer['choices'][0]['message']['content']??'');
 if($text==='')out(['ok'=>false,'error'=>'MODEL_EMPTY_RESPONSE','message'=>'Seria a renvoyé une réponse vide.'],502);
 out(['ok'=>true,'message'=>$text,'model'=>(string)($answer['model']??$payload['model']),'usage'=>$answer['usage']??null]);
}
out(['ok'=>false,'error'=>'NOT_FOUND','message'=>'Route API inconnue.'],404);
