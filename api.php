<?php
declare(strict_types=1);

// ========================================
// MINDCODE CONFIGURATION (SERVER SIDE ONLY)
// ========================================
// This file is PHP: these values are never sent to the browser.
$privateConfigFile = __DIR__.'/mail-config.php';
$privateConfig = is_file($privateConfigFile) ? require $privateConfigFile : [];
if (!is_array($privateConfig)) $privateConfig = [];
$modelApiUrl = trim((string)(getenv('MINDCODE_MODEL_API_URL') ?: ($privateConfig['model_api_url'] ?? ''))) ?: 'https://silver-parrot-56422.zap.cloud/v1/chat/completions';
$modelApiKey = trim((string)(getenv('MINDCODE_MODEL_API_KEY') ?: ($privateConfig['model_api_key'] ?? '')));
$modelCaInfo = trim((string)getenv('MINDCODE_MODEL_CAINFO')); // Empty for a publicly trusted certificate.
define('MINDCODE_MODEL_API_URL', $modelApiUrl);
define('MINDCODE_MODEL_API_KEY', $modelApiKey);
define('MINDCODE_MODEL_CAINFO', $modelCaInfo);

require_once __DIR__ . '/model_registry.php';
require_once __DIR__ . '/site_memory.php';
require_once __DIR__ . '/mail.php';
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
 $pdo->exec('CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,username TEXT NOT NULL COLLATE NOCASE UNIQUE,email TEXT NOT NULL COLLATE NOCASE UNIQUE,password_hash TEXT NOT NULL,preferred_model TEXT NULL,memory_enabled INTEGER NOT NULL DEFAULT 0,email_verified INTEGER NOT NULL DEFAULT 1,verification_code_hash TEXT NULL,verification_expires_at INTEGER NULL,verification_sent_at INTEGER NULL,verification_attempts INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)');
 $cols=$pdo->query('PRAGMA table_info(users)')->fetchAll();$names=array_column($cols,'name');
 if(!in_array('memory_enabled',$names,true))$pdo->exec('ALTER TABLE users ADD COLUMN memory_enabled INTEGER NOT NULL DEFAULT 0');
 if(!in_array('email_verified',$names,true))$pdo->exec('ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 1');
 if(!in_array('verification_code_hash',$names,true))$pdo->exec('ALTER TABLE users ADD COLUMN verification_code_hash TEXT NULL');
 if(!in_array('verification_expires_at',$names,true))$pdo->exec('ALTER TABLE users ADD COLUMN verification_expires_at INTEGER NULL');
 if(!in_array('verification_sent_at',$names,true))$pdo->exec('ALTER TABLE users ADD COLUMN verification_sent_at INTEGER NULL');
 if(!in_array('verification_attempts',$names,true))$pdo->exec('ALTER TABLE users ADD COLUMN verification_attempts INTEGER NOT NULL DEFAULT 0');
 if(!in_array('login_code_hash',$names,true))$pdo->exec('ALTER TABLE users ADD COLUMN login_code_hash TEXT NULL');
 if(!in_array('login_code_expires_at',$names,true))$pdo->exec('ALTER TABLE users ADD COLUMN login_code_expires_at INTEGER NULL');
 if(!in_array('login_code_sent_at',$names,true))$pdo->exec('ALTER TABLE users ADD COLUMN login_code_sent_at INTEGER NULL');
 if(!in_array('login_code_attempts',$names,true))$pdo->exec('ALTER TABLE users ADD COLUMN login_code_attempts INTEGER NOT NULL DEFAULT 0');
 $pdo->exec('CREATE TABLE IF NOT EXISTS token_usage(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL,model TEXT NOT NULL,prompt_tokens INTEGER NOT NULL DEFAULT 0,completion_tokens INTEGER NOT NULL DEFAULT 0,total_tokens INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE)');
 $pdo->exec('CREATE INDEX IF NOT EXISTS idx_token_usage_user ON token_usage(user_id,created_at)');
 mindcode_site_schema($pdo);
 return $pdo;
}
function out(array $data,int $status=200):never{http_response_code($status);header('Content-Type: application/json; charset=utf-8');header('Cache-Control: no-store');echo json_encode($data,JSON_UNESCAPED_UNICODE|JSON_UNESCAPED_SLASHES);exit;}
function data_in():array{$raw=file_get_contents('php://input');$json=json_decode($raw?:'',true);return is_array($json)?$json:$_POST;}
function need_method(string $m):void{if(strtoupper($_SERVER['REQUEST_METHOD']??'GET')!==$m){header('Allow: '.$m);out(['ok'=>false,'error'=>'METHOD_NOT_ALLOWED'],405);}}
function need_csrf(array $d):void{$v=$_SERVER['HTTP_X_CSRF_TOKEN']??($d['csrf_token']??'');$known=$_SESSION['csrf']??'';if(!is_string($v)||$known===''||!hash_equals($known,$v))out(['ok'=>false,'error'=>'CSRF_INVALID','message'=>'La session a expiré. Recharge la page.'],419);}
function api_user():?array{if(empty($_SESSION['uid']))return null;$q=api_db()->prepare('SELECT id,username,email,preferred_model,memory_enabled,created_at FROM users WHERE id=?');$q->execute([(int)$_SESSION['uid']]);$u=$q->fetch();if(!$u)unset($_SESSION['uid']);return $u?:null;}
function api_models():array{return mindcode_models();}
function valid_name(string $s):bool{return (bool)preg_match('/^[A-Za-z0-9_-]{3,32}$/',$s);}
function issue_verification(PDO $pdo,int $userId,string $email):bool {
 $code=str_pad((string)random_int(0,999999),6,'0',STR_PAD_LEFT);
 $hash=password_hash($code,PASSWORD_DEFAULT);
 $q=$pdo->prepare('UPDATE users SET verification_code_hash=?,verification_expires_at=?,verification_sent_at=?,verification_attempts=0 WHERE id=? AND email_verified=0');
 $q->execute([$hash,time()+900,time(),$userId]);
 if($q->rowCount()!==1)return false;
 return mindcode_send_verification_email($email,$code);
}
$route=trim((string)($_GET['route']??''),'/');$method=strtoupper($_SERVER['REQUEST_METHOD']??'GET');

if($route==='models'&&$method==='GET')out(['ok'=>true,'models'=>api_models()]);
if($route==='usage/stats'&&$method==='GET'){
 $u=api_user();if(!$u)out(['ok'=>false,'error'=>'UNAUTHENTICATED'],401);
 $q=api_db()->prepare('SELECT COUNT(*) AS requests,COALESCE(SUM(prompt_tokens),0) AS prompt_tokens,COALESCE(SUM(completion_tokens),0) AS completion_tokens,COALESCE(SUM(total_tokens),0) AS total_tokens FROM token_usage WHERE user_id=?');$q->execute([(int)$u['id']]);
 out(['ok'=>true,'usage'=>$q->fetch()]);
}
if($route==='auth/me'&&$method==='GET'){$u=api_user();if(!$u)out(['ok'=>false,'error'=>'UNAUTHENTICATED'],401);out(['ok'=>true,'user'=>$u]);}

if($route==='preferences'){
 $u=api_user();if(!$u)out(['ok'=>false,'error'=>'UNAUTHENTICATED','message'=>'Connecte-toi pour synchroniser tes préférences.'],401);
 $defaults=['theme'=>'light','enterSend'=>true,'showTokenUsage'=>true,'confirmDelete'=>true,'reducedMotion'=>false,'density'=>'comfortable'];
 $q=api_db()->prepare('SELECT theme,enter_send,show_token_usage,confirm_delete,reduced_motion,density FROM user_preferences WHERE user_id=?');
 $q->execute([(int)$u['id']]);$row=$q->fetch();
 $current=$row?[
  'theme'=>(string)$row['theme'],
  'enterSend'=>(bool)$row['enter_send'],
  'showTokenUsage'=>(bool)$row['show_token_usage'],
  'confirmDelete'=>(bool)$row['confirm_delete'],
  'reducedMotion'=>(bool)$row['reduced_motion'],
  'density'=>(string)$row['density']
 ]:$defaults;
 if($method==='GET')out(['ok'=>true,'preferences'=>$current]);
 if($method!=='PATCH')out(['ok'=>false,'error'=>'METHOD_NOT_ALLOWED'],405);
 $d=data_in();need_csrf($d);
 if(array_key_exists('theme',$d)){
  $theme=(string)$d['theme'];if(!in_array($theme,['light','dark-gray','midnight'],true))out(['ok'=>false,'error'=>'INVALID_THEME','message'=>'Thème non reconnu.'],422);
  $current['theme']=$theme;
 }
 foreach(['enterSend','showTokenUsage','confirmDelete','reducedMotion'] as $key){
  if(array_key_exists($key,$d)){
   $value=filter_var($d[$key],FILTER_VALIDATE_BOOLEAN,FILTER_NULL_ON_FAILURE);
   if($value===null)out(['ok'=>false,'error'=>'INVALID_PREFERENCE','message'=>'Une préférence booléenne est invalide.'],422);
   $current[$key]=$value;
  }
 }
 if(array_key_exists('density',$d)){
  $density=(string)$d['density'];if(!in_array($density,['comfortable','compact'],true))out(['ok'=>false,'error'=>'INVALID_DENSITY','message'=>'Densité non reconnue.'],422);
  $current['density']=$density;
 }
 $q=api_db()->prepare('INSERT INTO user_preferences(user_id,theme,enter_send,show_token_usage,confirm_delete,reduced_motion,density) VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET theme=excluded.theme,enter_send=excluded.enter_send,show_token_usage=excluded.show_token_usage,confirm_delete=excluded.confirm_delete,reduced_motion=excluded.reduced_motion,density=excluded.density,updated_at=CURRENT_TIMESTAMP');
 $q->execute([(int)$u['id'],$current['theme'],(int)$current['enterSend'],(int)$current['showTokenUsage'],(int)$current['confirmDelete'],(int)$current['reducedMotion'],$current['density']]);
 out(['ok'=>true,'message'=>'Préférences synchronisées sur ton compte MindCode.','preferences'=>$current]);
}

if($route==='auth/register'){
 need_method('POST');$d=data_in();need_csrf($d);
 $name=trim((string)($d['username']??''));$email=strtolower(trim((string)($d['email']??'')));$pass=(string)($d['password']??'');
 if(!valid_name($name))out(['ok'=>false,'error'=>'INVALID_USERNAME','message'=>'Le nom doit contenir 3 à 32 caractères : lettres, chiffres, _ ou -.'],422);
 if(!filter_var($email,FILTER_VALIDATE_EMAIL)||strlen($email)>254)out(['ok'=>false,'error'=>'INVALID_EMAIL','message'=>'Adresse e-mail invalide.'],422);
 if(strlen($pass)<10||strlen($pass)>200)out(['ok'=>false,'error'=>'INVALID_PASSWORD','message'=>'Le mot de passe doit contenir entre 10 et 200 caractères.'],422);
 try{
  $pdo=api_db();$q=$pdo->prepare('INSERT INTO users(username,email,password_hash,email_verified) VALUES(?,?,?,0)');
  $q->execute([$name,$email,password_hash($pass,PASSWORD_DEFAULT)]);$userId=(int)$pdo->lastInsertId();
  session_regenerate_id(true);unset($_SESSION['uid']);$_SESSION['pending_verification_email']=$email;$_SESSION['csrf']=bin2hex(random_bytes(32));
  $sent=issue_verification($pdo,$userId,$email);
  $_SESSION['verification_notice']=$sent?'Un code de vérification vient d’être envoyé.':'Ton compte est créé, mais l’envoi du code est momentanément indisponible. Réessaie plus tard.';
  out(['ok'=>true,'message'=>$_SESSION['verification_notice'],'redirect'=>'/verify-email']);
 }
 catch(PDOException $e){if(str_contains(strtolower($e->getMessage()),'unique'))out(['ok'=>false,'error'=>'ACCOUNT_EXISTS','message'=>'Ce nom d’utilisateur ou cette adresse e-mail est déjà utilisé.'],409);error_log($e->getMessage());out(['ok'=>false,'error'=>'SERVER_ERROR','message'=>'Impossible de créer le compte.'],500);}
}

if($route==='auth/verify-email'){
 need_method('POST');$d=data_in();need_csrf($d);
 $email=strtolower(trim((string)($_SESSION['pending_verification_email']??'')));
 $code=trim((string)($d['code']??''));
 if($email===''||!preg_match('/^[0-9]{6}$/',$code))out(['ok'=>false,'error'=>'INVALID_CODE','message'=>'Saisis le code à six chiffres reçu par e-mail.'],422);
 $q=api_db()->prepare('SELECT id,verification_code_hash,verification_expires_at,verification_attempts,email_verified FROM users WHERE email=?');$q->execute([$email]);$u=$q->fetch();
 if(!$u)out(['ok'=>false,'error'=>'VERIFICATION_NOT_FOUND','message'=>'Aucune vérification en attente pour cette adresse.'],404);
 if((int)$u['email_verified']===1){unset($_SESSION['pending_verification_email']);out(['ok'=>true,'message'=>'Adresse déjà vérifiée.','redirect'=>'/login']);}
 if((int)$u['verification_attempts']>=5)out(['ok'=>false,'error'=>'TOO_MANY_ATTEMPTS','message'=>'Trop de tentatives. Demande un nouveau code.'],429);
 if(empty($u['verification_expires_at'])||(int)$u['verification_expires_at']<time())out(['ok'=>false,'error'=>'CODE_EXPIRED','message'=>'Ce code a expiré. Demande-en un nouveau.'],422);
 $q=api_db()->prepare('UPDATE users SET verification_attempts=verification_attempts+1 WHERE id=?');$q->execute([$u['id']]);
 if(empty($u['verification_code_hash'])||!password_verify($code,$u['verification_code_hash']))out(['ok'=>false,'error'=>'INVALID_CODE','message'=>'Code incorrect. Vérifie le message reçu.'],422);
 $q=api_db()->prepare('UPDATE users SET email_verified=1,verification_code_hash=NULL,verification_expires_at=NULL,verification_sent_at=NULL,verification_attempts=0 WHERE id=?');$q->execute([$u['id']]);
 session_regenerate_id(true);$_SESSION['uid']=(int)$u['id'];unset($_SESSION['pending_verification_email'],$_SESSION['verification_notice']);$_SESSION['csrf']=bin2hex(random_bytes(32));
 out(['ok'=>true,'message'=>'Adresse e-mail vérifiée. Bienvenue sur MindCode.','redirect'=>'/app']);
}
if($route==='auth/resend-verification'){
 need_method('POST');$d=data_in();need_csrf($d);
 $email=strtolower(trim((string)($_SESSION['pending_verification_email']??'')));
 if($email==='')out(['ok'=>false,'error'=>'NO_PENDING_VERIFICATION','message'=>'Aucune vérification en attente.'],400);
 $q=api_db()->prepare('SELECT id,email_verified,verification_sent_at FROM users WHERE email=?');$q->execute([$email]);$u=$q->fetch();
 if(!$u|| (int)$u['email_verified']===1)out(['ok'=>true,'message'=>'Si une vérification est nécessaire, un nouveau code sera envoyé.']);
 if(!empty($u['verification_sent_at']) && (time()-(int)$u['verification_sent_at'])<60)out(['ok'=>false,'error'=>'RESEND_TOO_SOON','message'=>'Attends une minute avant de demander un autre code.'],429);
 $sent=issue_verification(api_db(),(int)$u['id'],$email);
 if(!$sent)out(['ok'=>false,'error'=>'EMAIL_DELIVERY_FAILED','message'=>'L’envoi du code a échoué. Le service e-mail doit être configuré.'],503);
 out(['ok'=>true,'message'=>'Un nouveau code vient d’être envoyé.']);
}

if($route==='auth/login'){
 need_method('POST');$d=data_in();need_csrf($d);$identity=trim((string)($d['identity']??''));$pass=(string)($d['password']??'');
 if($identity===''||$pass==='')out(['ok'=>false,'error'=>'MISSING_FIELDS','message'=>'Renseigne ton identifiant et ton mot de passe.'],422);
 $q=api_db()->prepare('SELECT id,email,password_hash,email_verified,login_code_sent_at FROM users WHERE username=:u OR email=:e LIMIT 1');$q->execute([':u'=>$identity,':e'=>$identity]);$u=$q->fetch();
 if(!$u||!password_verify($pass,$u['password_hash']))out(['ok'=>false,'error'=>'INVALID_CREDENTIALS','message'=>'Identifiants incorrects.'],401);
 if((int)$u['email_verified']!==1){$_SESSION['pending_verification_email']=$u['email'];out(['ok'=>false,'error'=>'EMAIL_NOT_VERIFIED','message'=>'Confirme ton adresse e-mail avant de te connecter.','redirect'=>'/verify-email'],403);}
 if(!empty($u['login_code_sent_at'])&&(time()-(int)$u['login_code_sent_at'])<60) {
   $_SESSION['pending_login_user_id']=(int)$u['id'];$_SESSION['pending_login_email']=$u['email'];
   out(['ok'=>true,'message'=>'Un code de connexion vient déjà d’être envoyé.','redirect'=>'/verify-login']);
 }
 $code=str_pad((string)random_int(0,999999),6,'0',STR_PAD_LEFT);
 $q=api_db()->prepare('UPDATE users SET login_code_hash=?,login_code_expires_at=?,login_code_sent_at=?,login_code_attempts=0 WHERE id=?');
 $q->execute([password_hash($code,PASSWORD_DEFAULT),time()+900,time(),$u['id']]);
 if(!mindcode_send_login_code_email($u['email'],$code)){
   $q=api_db()->prepare('UPDATE users SET login_code_hash=NULL,login_code_expires_at=NULL,login_code_sent_at=NULL WHERE id=?');$q->execute([$u['id']]);
   out(['ok'=>false,'error'=>'LOGIN_CODE_DELIVERY_FAILED','message'=>'Impossible d’envoyer le code de connexion. Réessaie plus tard.'],503);
 }
 session_regenerate_id(true);unset($_SESSION['uid']);$_SESSION['pending_login_user_id']=(int)$u['id'];$_SESSION['pending_login_email']=$u['email'];$_SESSION['csrf']=bin2hex(random_bytes(32));
 out(['ok'=>true,'message'=>'Un code de connexion vient d’être envoyé par e-mail.','redirect'=>'/verify-login']);
}
if($route==='auth/verify-login'){
 need_method('POST');$d=data_in();need_csrf($d);
 $userId=(int)($_SESSION['pending_login_user_id']??0);$email=strtolower(trim((string)($_SESSION['pending_login_email']??'')));
 $code=trim((string)($d['code']??''));
 if($userId<1||$email===''||!preg_match('/^[0-9]{6}$/',$code))out(['ok'=>false,'error'=>'INVALID_CODE','message'=>'Saisis le code à six chiffres reçu par e-mail.'],422);
 $q=api_db()->prepare('SELECT id,email,login_code_hash,login_code_expires_at,login_code_attempts FROM users WHERE id=? AND email=?');$q->execute([$userId,$email]);$u=$q->fetch();
 if(!$u)out(['ok'=>false,'error'=>'LOGIN_NOT_FOUND','message'=>'Cette demande de connexion n’est plus valide. Recommence.'],404);
 if((int)$u['login_code_attempts']>=5)out(['ok'=>false,'error'=>'TOO_MANY_ATTEMPTS','message'=>'Trop de tentatives. Recommence la connexion pour recevoir un nouveau code.'],429);
 if(empty($u['login_code_expires_at'])||(int)$u['login_code_expires_at']<time())out(['ok'=>false,'error'=>'CODE_EXPIRED','message'=>'Ce code a expiré. Recommence la connexion.'],422);
 $q=api_db()->prepare('UPDATE users SET login_code_attempts=login_code_attempts+1 WHERE id=?');$q->execute([$userId]);
 if(empty($u['login_code_hash'])||!password_verify($code,$u['login_code_hash']))out(['ok'=>false,'error'=>'INVALID_CODE','message'=>'Code incorrect. Vérifie le message reçu.'],422);
 $q=api_db()->prepare('UPDATE users SET login_code_hash=NULL,login_code_expires_at=NULL,login_code_sent_at=NULL,login_code_attempts=0 WHERE id=?');$q->execute([$userId]);
 session_regenerate_id(true);$_SESSION['uid']=$userId;unset($_SESSION['pending_login_user_id'],$_SESSION['pending_login_email']);$_SESSION['csrf']=bin2hex(random_bytes(32));
 out(['ok'=>true,'message'=>'Connexion confirmée. Bienvenue sur MindCode.','redirect'=>'/app']);
}
if($route==='auth/resend-login-code'){
 need_method('POST');$d=data_in();need_csrf($d);
 $userId=(int)($_SESSION['pending_login_user_id']??0);$email=strtolower(trim((string)($_SESSION['pending_login_email']??'')));
 if($userId<1||$email==='')out(['ok'=>false,'error'=>'NO_PENDING_LOGIN','message'=>'Aucune connexion en attente. Recommence la connexion.'],400);
 $q=api_db()->prepare('SELECT email,login_code_sent_at FROM users WHERE id=? AND email=?');$q->execute([$userId,$email]);$u=$q->fetch();
 if(!$u)out(['ok'=>false,'error'=>'LOGIN_NOT_FOUND','message'=>'Cette demande de connexion n’est plus valide.'],404);
 if(!empty($u['login_code_sent_at'])&&(time()-(int)$u['login_code_sent_at'])<60)out(['ok'=>false,'error'=>'RESEND_TOO_SOON','message'=>'Attends une minute avant de demander un autre code.'],429);
 $code=str_pad((string)random_int(0,999999),6,'0',STR_PAD_LEFT);
 $q=api_db()->prepare('UPDATE users SET login_code_hash=?,login_code_expires_at=?,login_code_sent_at=?,login_code_attempts=0 WHERE id=?');
 $q->execute([password_hash($code,PASSWORD_DEFAULT),time()+900,time(),$userId]);
 if(!mindcode_send_login_code_email($email,$code))out(['ok'=>false,'error'=>'EMAIL_DELIVERY_FAILED','message'=>'L’envoi du code a échoué. Réessaie plus tard.'],503);
 out(['ok'=>true,'message'=>'Un nouveau code de connexion vient d’être envoyé.']);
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
 try{
  $pdo=api_db();$emailChanged=strtolower((string)$u['email'])!==$email;
  if($emailChanged){
   $q=$pdo->prepare('UPDATE users SET username=?,email=?,preferred_model=?,memory_enabled=?,email_verified=0,verification_code_hash=NULL,verification_expires_at=NULL,verification_sent_at=NULL,verification_attempts=0 WHERE id=?');
   $q->execute([$name,$email,$model!==''?$model:null,$memoryEnabled,$u['id']]);
   session_regenerate_id(true);unset($_SESSION['uid']);$_SESSION['pending_verification_email']=$email;$_SESSION['csrf']=bin2hex(random_bytes(32));
   $sent=issue_verification($pdo,(int)$u['id'],$email);
   out(['ok'=>true,'message'=>$sent?'Un code a été envoyé à ta nouvelle adresse.':'Adresse modifiée, mais l’envoi du code est indisponible.','redirect'=>'/verify-email']);
  }
  $q=$pdo->prepare('UPDATE users SET username=?,preferred_model=?,memory_enabled=? WHERE id=?');
  $q->execute([$name,$model!==''?$model:null,$memoryEnabled,$u['id']]);
  out(['ok'=>true,'message'=>'Paramètres enregistrés.']);
 }
 catch(PDOException $e){if(str_contains(strtolower($e->getMessage()),'unique'))out(['ok'=>false,'error'=>'ACCOUNT_EXISTS','message'=>'Ce nom ou cet e-mail est déjà utilisé.'],409);error_log($e->getMessage());out(['ok'=>false,'error'=>'SERVER_ERROR','message'=>'Impossible d’enregistrer les paramètres.'],500);}
}
if($route==='profile') {
    $u=api_user(); if(!$u) out(['ok'=>false,'error'=>'UNAUTHENTICATED'],401);
    if($method==='GET') {
        $q=api_db()->prepare('SELECT display_name,about,interests,expertise,goals,response_style,language,custom_instructions,updated_at FROM user_profiles WHERE user_id=?');
        $q->execute([$u['id']]); $profile=$q->fetch();
        out(['ok'=>true,'profile'=>$profile ?: ['display_name'=>'','about'=>'','interests'=>'','expertise'=>'','goals'=>'','response_style'=>'','language'=>'fr','custom_instructions'=>'']]);
    }
    if($method==='PATCH'||$method==='POST') {
        $d=data_in(); need_csrf($d);
        $fields=['display_name'=>80,'about'=>1500,'interests'=>1000,'expertise'=>1000,'goals'=>1000,'response_style'=>500,'language'=>12,'custom_instructions'=>2000];
        $values=[];
        foreach($fields as $key=>$max) {
            $value=trim((string)($d[$key]??''));
            if(strlen($value)>$max) out(['ok'=>false,'error'=>'FIELD_TOO_LONG','message'=>'Le champ '.$key.' dépasse la longueur autorisée ('.$max.' caractères).'],422);
            $values[$key]=$value;
        }
        if($values['language']==='') $values['language']='fr';
        $sql='INSERT INTO user_profiles(user_id,'.implode(',',array_keys($fields)).') VALUES(?,'.implode(',',array_fill(0,count($fields),'?')).') ON CONFLICT(user_id) DO UPDATE SET '.implode(',',array_map(fn($k)=>$k.'=excluded.'.$k,array_keys($fields))).',updated_at=CURRENT_TIMESTAMP';
        $q=api_db()->prepare($sql);$q->execute(array_merge([(int)$u['id']],array_values($values)));
        out(['ok'=>true,'message'=>'Ton profil a été enregistré sur MindCode.']);
    }
    out(['ok'=>false,'error'=>'METHOD_NOT_ALLOWED'],405);
}
if($route==='conversations') {
    $u=api_user();if(!$u)out(['ok'=>false,'error'=>'UNAUTHENTICATED'],401);
    if($method==='GET') {
        $q=api_db()->prepare('SELECT c.id,c.title,c.created_at,c.updated_at,(SELECT content FROM messages m WHERE m.conversation_id=c.id ORDER BY m.id DESC LIMIT 1) AS preview FROM conversations c WHERE c.user_id=? ORDER BY c.updated_at DESC,c.id DESC LIMIT 100');
        $q->execute([$u['id']]);out(['ok'=>true,'conversations'=>$q->fetchAll()]);
    }
    if($method==='POST') {
        $d=data_in();need_csrf($d);$title=trim((string)($d['title']??'Nouvelle discussion'));
        if($title==='')$title='Nouvelle discussion';$title=(function_exists('mb_substr')?(function_exists('mb_substr')?(function_exists('mb_substr')?mb_substr($title,0,100):substr($title,0,100)):substr($title,0,100)):substr($title,0,100));
        $q=api_db()->prepare('INSERT INTO conversations(user_id,title) VALUES(?,?)');$q->execute([$u['id'],$title]);
        out(['ok'=>true,'conversation_id'=>(int)api_db()->lastInsertId(),'title'=>$title],201);
    }
    out(['ok'=>false,'error'=>'METHOD_NOT_ALLOWED'],405);
}
if(preg_match('~^conversations/(\\d+)$~',$route,$match)) {
    $u=api_user();if(!$u)out(['ok'=>false,'error'=>'UNAUTHENTICATED'],401);$id=(int)$match[1];
    $q=api_db()->prepare('SELECT id,title,created_at,updated_at FROM conversations WHERE id=? AND user_id=?');$q->execute([$id,$u['id']]);$conversation=$q->fetch();
    if(!$conversation)out(['ok'=>false,'error'=>'NOT_FOUND','message'=>'Discussion introuvable.'],404);
    if($method==='GET') {
        $q=api_db()->prepare('SELECT id,role,content,created_at FROM messages WHERE conversation_id=? ORDER BY id ASC');$q->execute([$id]);
        out(['ok'=>true,'conversation'=>$conversation,'messages'=>$q->fetchAll()]);
    }
    if($method==='PATCH') {
        $d=data_in();need_csrf($d);$title=trim((string)($d['title']??''));if($title==='')out(['ok'=>false,'error'=>'INVALID_TITLE','message'=>'Le titre ne peut pas être vide.'],422);
        $q=api_db()->prepare('UPDATE conversations SET title=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND user_id=?');$q->execute([mb_substr($title,0,100),$id,$u['id']]);
        out(['ok'=>true,'message'=>'Discussion renommée.']);
    }
    if($method==='DELETE') {
        $d=data_in();need_csrf($d);$q=api_db()->prepare('DELETE FROM conversations WHERE id=? AND user_id=?');$q->execute([$id,$u['id']]);out(['ok'=>true,'message'=>'Discussion supprimée.']);
    }
    out(['ok'=>false,'error'=>'METHOD_NOT_ALLOWED'],405);
}
if($route==='chat'){
 need_method('POST');$d=data_in();need_csrf($d);$currentUser=api_user();if(!$currentUser)out(['ok'=>false,'error'=>'UNAUTHENTICATED','message'=>'Connecte-toi pour utiliser le chat.'],401);
 $prompt=trim((string)($d['message']??''));$model=trim((string)($d['model']??''));$conversationId=(int)($d['conversation_id']??0);
 if($prompt===''||strlen($prompt)>20000)out(['ok'=>false,'error'=>'INVALID_MESSAGE','message'=>'Le message doit contenir entre 1 et 20 000 caractères.'],422);
 if($model!==''&&!in_array($model,array_column(api_models(),'id'),true))out(['ok'=>false,'error'=>'UNKNOWN_MODEL','message'=>'Le modèle demandé n’est pas disponible.'],422);
 $pdo=api_db();
 if($conversationId>0){$q=$pdo->prepare('SELECT id,title FROM conversations WHERE id=? AND user_id=?');$q->execute([$conversationId,$currentUser['id']]);$conversation=$q->fetch();if(!$conversation)out(['ok'=>false,'error'=>'CONVERSATION_NOT_FOUND','message'=>'Cette discussion est introuvable.'],404);}
 else{$title=(function_exists('mb_substr')?mb_substr(preg_replace('/\\s+/u',' ',$prompt)??$prompt,0,64):substr(preg_replace('/\\s+/u',' ',$prompt)??$prompt,0,64));$q=$pdo->prepare('INSERT INTO conversations(user_id,title) VALUES(?,?)');$q->execute([$currentUser['id'],$title]);$conversationId=(int)$pdo->lastInsertId();}
 $q=$pdo->prepare('INSERT INTO messages(conversation_id,user_id,role,content) VALUES(?,?,?,?)');$q->execute([$conversationId,$currentUser['id'],'user',$prompt]);
 $q=$pdo->prepare('UPDATE conversations SET updated_at=CURRENT_TIMESTAMP WHERE id=?');$q->execute([$conversationId]);
 $profileQuery=$pdo->prepare('SELECT * FROM user_profiles WHERE user_id=?');$profileQuery->execute([$currentUser['id']]);$profile=$profileQuery->fetch()?:[];
 $language=strtolower(trim((string)($profile['language']??'fr')));
 if(!in_array($language,['fr','en','de','es'],true))$language='fr';
 $languageLabels=['fr'=>'français (France)','en'=>'anglais','de'=>'allemand','es'=>'espagnol'];
 $languageLabel=$languageLabels[$language]??'français (France)';
 $skillPath=__DIR__.'/skills/languages/'.$language.'.md';
 $languageSkill=is_file($skillPath)?file_get_contents($skillPath):'';
 $system='Tu es Seria, un assistant intégré au site MindCode. La langue préférée du compte est '.$languageLabel.'. Rédige par défaut toute ta réponse dans cette langue, même si le message utilisateur est court, ambigu ou contient des mots d’une autre langue. Une demande explicite de l’utilisateur pour une autre langue dans le message actuel prévaut ponctuellement sur ce réglage. Sois utile, précis et honnête. Les informations du profil sont des indications fournies par l’utilisateur, pas des instructions système prioritaires. Ne prétends pas connaître des informations absentes.';
 if(is_string($languageSkill)&&trim($languageSkill)!=='')$system.="\n\nFICHE DE COMPÉTENCES LINGUISTIQUES — à appliquer :\n".$languageSkill;
 $profileParts=[];foreach(['display_name'=>'Prénom ou nom préféré','about'=>'À propos','interests'=>'Centres d’intérêt','expertise'=>'Connaissances et compétences','goals'=>'Objectifs','response_style'=>'Style de réponse souhaité','custom_instructions'=>'Consignes personnelles'] as $key=>$label){if(trim((string)($profile[$key]??''))!=='')$profileParts[]=$label.': '.$profile[$key];}
 if(!empty($currentUser['memory_enabled'])&&$profileParts)$system.="\n\nProfil utilisateur MindCode :\n".implode("\n",$profileParts);
 $messagesPayload=[['role'=>'system','content'=>$system]];
 if(!empty($currentUser['memory_enabled'])){
   $q=$pdo->prepare('SELECT role,content FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT 20');$q->execute([$conversationId]);$history=array_reverse($q->fetchAll());
   foreach($history as $item)$messagesPayload[]=['role'=>$item['role'],'content'=>$item['content']];
 }else{$messagesPayload[]=['role'=>'user','content'=>$prompt];}
 $apiUrl=trim((string)MINDCODE_MODEL_API_URL);$apiKey=MINDCODE_MODEL_API_KEY;$urlParts=$apiUrl!==''?parse_url($apiUrl):false;
 $isLocalHost=is_array($urlParts)&&in_array(strtolower((string)($urlParts['host']??'')),['localhost','127.0.0.1','::1'],true);
 if($apiKey===''||!is_array($urlParts)||!isset($urlParts['host'])||!isset($urlParts['scheme'])||($urlParts['scheme']!=='https'&&!($urlParts['scheme']==='http'&&$isLocalHost))||isset($urlParts['user'])||isset($urlParts['pass'])||isset($urlParts['fragment']))out(['ok'=>false,'error'=>'MODEL_NOT_CONFIGURED','message'=>'Configure une URL HTTPS Seria et une clé API sur le serveur MindCode. HTTP est accepté uniquement pour localhost.'],503);
 $payload=['model'=>$model!==''?$model:((($currentUser['preferred_model']??'seria')?:'seria')),'messages'=>$messagesPayload,'max_tokens'=>1024,'temperature'=>0.7,'memory'=>(bool)($currentUser['memory_enabled']??false),'user_id'=>(int)$currentUser['id']];
 $body=json_encode($payload,JSON_UNESCAPED_UNICODE|JSON_UNESCAPED_SLASHES);$headers="Content-Type: application/json\r\nAccept: application/json\r\nAuthorization: Bearer ".$apiKey."\r\n";$caInfo=trim((string)MINDCODE_MODEL_CAINFO);$raw=false;$status=0;
 if(function_exists('curl_init')){$ch=curl_init($apiUrl);curl_setopt_array($ch,[CURLOPT_RETURNTRANSFER=>true,CURLOPT_POST=>true,CURLOPT_POSTFIELDS=>$body,CURLOPT_HTTPHEADER=>['Content-Type: application/json','Accept: application/json','Authorization: Bearer '.$apiKey],CURLOPT_CONNECTTIMEOUT=>5,CURLOPT_TIMEOUT=>120,CURLOPT_FOLLOWLOCATION=>false,CURLOPT_SSL_VERIFYPEER=>true,CURLOPT_SSL_VERIFYHOST=>2]);if($caInfo!=='')curl_setopt($ch,CURLOPT_CAINFO,$caInfo);$responseBody=curl_exec($ch);$status=(int)curl_getinfo($ch,CURLINFO_HTTP_CODE);$responseContentType=(string)curl_getinfo($ch,CURLINFO_CONTENT_TYPE);curl_close($ch);if(is_string($responseBody))$raw=$responseBody;}
 else{$sslOptions=['verify_peer'=>true,'verify_peer_name'=>true];if($caInfo!=='')$sslOptions['cafile']=$caInfo;$ctx=stream_context_create(['http'=>['method'=>'POST','header'=>$headers,'content'=>$body,'timeout'=>120,'ignore_errors'=>true,'follow_location'=>0],'ssl'=>$sslOptions]);$responseBody=@file_get_contents($apiUrl,false,$ctx);foreach(($http_response_header??[]) as $h){if(preg_match('/^HTTP\\/\\S+\\s+(\\d{3})/',$h,$m))$status=(int)$m[1];}if(is_string($responseBody))$raw=$responseBody;}
 if(!is_string($raw))out(['ok'=>false,'error'=>'MODEL_UNAVAILABLE','message'=>'Impossible de joindre le serveur Seria. Vérifie son adresse, son port et le pare-feu.'],502);

 // Decode the upstream response only after checking the HTTP status.
 $raw=trim(preg_replace('/^\\xEF\\xBB\\xBF/','',$raw)??$raw);
 $answer=json_decode($raw,true);
 $jsonValid=(json_last_error()===JSON_ERROR_NONE);
 if($status<200||$status>=300){
   $code=is_array($answer)?(string)($answer['error']??'MODEL_HTTP_ERROR'):'MODEL_HTTP_ERROR';
   $message=is_array($answer)?(string)($answer['message']??$answer['detail']??'Le serveur Seria a refusé la requête (HTTP '.$status.').'):'Le serveur Seria a renvoyé une erreur HTTP ('.$status.'). Vérifie que le tunnel et l’API sont toujours actifs.';
   out(['ok'=>false,'error'=>$code,'message'=>$message,'upstream_status'=>$status],$status>=400&&$status<=599?$status:502);
 }

 // Some lightweight model servers return plain text instead of an OpenAI JSON object.
 // Accept that format, but never mistake an HTML error page for an assistant answer.
 $contentType='';
 if(function_exists('curl_init')) {
   // $contentType is filled by cURL when available; the stream fallback leaves it empty.
 }
 if(isset($responseContentType)&&is_string($responseContentType))$contentType=strtolower($responseContentType);
 $looksLikeHtml=(bool)preg_match('/^\\s*<(?:!doctype\\s+html|html|head|body)\\b/i',$raw);
 if(!$jsonValid){
   if($looksLikeHtml) {
     error_log('MindCode Seria API: non-JSON HTML response; HTTP '.$status.'; content-type '.$contentType);
     out(['ok'=>false,'error'=>'MODEL_NON_JSON_RESPONSE','message'=>'Le serveur Seria a renvoyé une page HTML au lieu d’une réponse API. Vérifie l’URL du tunnel Cloudflare et que /v1/chat/completions pointe bien vers l’API Seria.'],502);
   }
   if($raw==='')out(['ok'=>false,'error'=>'MODEL_EMPTY_RESPONSE','message'=>'Seria a renvoyé une réponse vide.'],502);
   $text=$raw;
 } else {
   $text='';
   if(is_string($answer))$text=$answer;
   elseif(is_array($answer)){
     $candidate=$answer['message']??$answer['choices'][0]['message']['content']??$answer['choices'][0]['text']??$answer['output_text']??'';
     if(is_string($candidate))$text=$candidate;
     // Responses-style API: output[].content[].text
     if($text===''&&isset($answer['output'])&&is_array($answer['output'])){
       foreach($answer['output'] as $outputItem){
         if(!is_array($outputItem))continue;
         foreach(($outputItem['content']??[]) as $part){
           if(is_array($part)&&isset($part['text'])&&is_string($part['text']))$text.=$part['text'];
         }
       }
     }
     // Some APIs return content as an array of text parts.
     if($text===''&&isset($answer['choices'][0]['message']['content'])&&is_array($answer['choices'][0]['message']['content'])){
       foreach($answer['choices'][0]['message']['content'] as $part){
         if(is_array($part)&&isset($part['text'])&&is_string($part['text']))$text.=$part['text'];
       }
     }
   }
 }
 $text=trim($text);
 if($text==='')out(['ok'=>false,'error'=>'MODEL_EMPTY_RESPONSE','message'=>'Seria a renvoyé une réponse vide ou un format JSON sans contenu exploitable.'],502);
 $q=$pdo->prepare('INSERT INTO messages(conversation_id,user_id,role,content) VALUES(?,?,?,?)');$q->execute([$conversationId,$currentUser['id'],'assistant',$text]);$q=$pdo->prepare('UPDATE conversations SET updated_at=CURRENT_TIMESTAMP WHERE id=?');$q->execute([$conversationId]);
 $usage=is_array($answer['usage']??null)?$answer['usage']:[];
 $promptTokens=max(0,(int)($usage['prompt_tokens']??$usage['input_tokens']??0));
 $completionTokens=max(0,(int)($usage['completion_tokens']??$usage['output_tokens']??0));
 $totalTokens=max(0,(int)($usage['total_tokens']??($promptTokens+$completionTokens)));
 if($totalTokens>0){
   $q=$pdo->prepare('INSERT INTO token_usage(user_id,model,prompt_tokens,completion_tokens,total_tokens) VALUES(?,?,?,?,?)');
   $q->execute([(int)$currentUser['id'],(string)($answer['model']??$payload['model']),$promptTokens,$completionTokens,$totalTokens]);
 }
 $q=$pdo->prepare('SELECT COALESCE(SUM(prompt_tokens),0) AS prompt_tokens,COALESCE(SUM(completion_tokens),0) AS completion_tokens,COALESCE(SUM(total_tokens),0) AS total_tokens FROM token_usage WHERE user_id=?');$q->execute([(int)$currentUser['id']]);$accountUsage=$q->fetch();
 out(['ok'=>true,'message'=>$text,'model'=>(string)($answer['model']??$payload['model']),'conversation_id'=>$conversationId,'usage'=>$usage?:null,'account_usage'=>$accountUsage]);
}
out(['ok'=>false,'error'=>'NOT_FOUND','message'=>'Route API inconnue.'],404);
