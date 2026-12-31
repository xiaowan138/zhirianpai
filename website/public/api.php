<?php
declare(strict_types=1);
ini_set('display_errors','0');
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
function respond(array $data): never {
    echo json_encode($data, JSON_THROW_ON_ERROR|JSON_UNESCAPED_UNICODE); exit;
}
function fail(string $message, int $status=400): never {
    global $db;
    if (isset($db) && $db->inTransaction()) $db->rollBack();
    http_response_code($status); respond(['error'=>$message]);
}
set_exception_handler(function(Throwable $e) {
    error_log('ClassDuty '.get_class($e).' at '.basename($e->getFile()).':'.$e->getLine());
    fail('服务暂不可用，请联系站点管理员',503);
});
function query(string $sql, array $args=[]): PDOStatement {
    global $db;
    $s=$db->prepare($sql); $s->execute($args); return $s;
}
function digest(string $value): string {
    global $c; return hash_hmac('sha256',$value,$c['key']);
}
function limit(string $key, int $max, int $seconds): void {
    $key=digest($key);
    query('INSERT INTO limits_web VALUES (?,1,UNIX_TIMESTAMP()+?) ON DUPLICATE KEY UPDATE hits=IF(expires<=UNIX_TIMESTAMP(),1,hits+1),expires=IF(expires<=UNIX_TIMESTAMP(),UNIX_TIMESTAMP()+?,expires)',[$key,$seconds,$seconds]);
    if (query('SELECT hits FROM limits_web WHERE bucket=?',[$key])->fetchColumn()>$max) fail('操作过于频繁，请稍后重试',429);
}
function text(string $key,int $max=100): string {
    global $in;
    $v=$in[$key]??'';
    if (!is_string($v) || strlen($v)>$max) fail('输入格式不正确');
    return $v;
}
function secret(): string {return bin2hex(random_bytes(32));}
if ($_SERVER['REQUEST_METHOD']!=='POST' || !str_starts_with($_SERVER['CONTENT_TYPE']??'', 'application/json')) fail('请求格式不正确',415);
$raw=file_get_contents('php://input',false,null,0,262145);
if (strlen($raw)>262144) fail('内容过长',413);
$in=json_decode($raw,true,16);
if (!is_array($in)) fail('数据不完整');
$c=require dirname(__DIR__).'/config.php';
if (strlen($c['key'])<32 || !str_starts_with($c['origin'],'https://')) fail('请完成站点配置',503);
$db=new PDO($c['dsn'],$c['user'],$c['password'],[PDO::ATTR_EMULATE_PREPARES=>false,PDO::ATTR_DEFAULT_FETCH_MODE=>PDO::FETCH_ASSOC]);
$action=text('action'); $ip=$_SERVER['REMOTE_ADDR'];
if (random_int(1,100)===1) {
    query('DELETE FROM limits_web WHERE expires<UNIX_TIMESTAMP() LIMIT 500');
    query('DELETE FROM pairs WHERE expires<UNIX_TIMESTAMP() LIMIT 500');
    try { query('DELETE FROM connects WHERE expires<UNIX_TIMESTAMP() LIMIT 500'); } catch (Throwable $e) {}
}
require dirname(__DIR__).'/devices.php';
if (in_array($action,['connect_start','connect_poll'],true)) connectRequest();
if (in_array($action,['bind','sync','detach'],true)) deviceRequest();
if (($_SERVER['HTTP_ORIGIN']??'')!==$c['origin']) fail('请从本站操作',403);
ini_set('session.use_strict_mode','1');
ini_set('session.use_only_cookies','1');
session_name('__Host-duty');
session_set_cookie_params(['secure'=>true,'httponly'=>true,'samesite'=>'Strict','path'=>'/']);
session_start();
if (isset($_SESSION['last']) && time()-$_SESSION['last']>1800) {$_SESSION=[];session_regenerate_id(true);}
$_SESSION['last']=time();
$_SESSION['csrf']??=secret();
$profile=null;
if (isset($_SESSION['uid'])) {
    $profile=query('SELECT nickname,created,pass FROM users WHERE id=?',[$_SESSION['uid']])->fetch();
    if (!$profile || !hash_equals(digest($profile['pass']),$_SESSION['stamp']??'')) {
        $_SESSION=[];session_destroy();fail('登录已失效，请重新登录',401);
    }
}
$support=isset($_SESSION['uid']) && in_array((int)$_SESSION['uid'],$c['support_ids']??[],true);
if ($action==='session') respond(['support'=>$support,'uid'=>$_SESSION['uid']??0,'csrf'=>$_SESSION['csrf'],'email'=>$_SESSION['email']??null,'captcha'=>$c['captcha_id'],'nickname'=>$profile['nickname']??'','created'=>$profile['created']??'']);
if (!hash_equals($_SESSION['csrf'],$_SERVER['HTTP_X_CSRF_TOKEN']??'')) fail('页面已过期，请刷新',403);
if ($action==='logout') {$_SESSION=[];session_destroy();respond(['ok'=>true]);}
if (in_array($action,['send','register','login'],true)) {
    $email=strtolower(trim(text('email',254)));
    if (!filter_var($email,FILTER_VALIDATE_EMAIL) || !preg_match('/^[a-z0-9._+\-]+@[a-z0-9.\-]+$/D',$email)) fail('请输入有效邮箱');
    limit("auth:$ip",40,900);
    if ($action!=='login' && $c['domains'] && !in_array(explode('@',$email)[1],$c['domains'],true)) fail('该邮箱域名未开放注册');
    if ($action==='send') {
        require dirname(__DIR__).'/verify.php';
        limit('send:'.$ip,10,3600);
        captcha($c,is_array($in['proof']??null)?$in['proof']:[]);
        limit('mail:'.$email,1,60); limit('daily:'.$email,10,86400);
        $code=(string)random_int(100000,999999);
        mailCode($c,$email,$code);
        $_SESSION['verify']=[digest($email.':'.$code),time()+600,5];
        respond(['ok'=>true]);
    }
    $pass=text('password',72);
    if ($action==='register') {
        if (mb_strlen($pass)<10 || str_contains($pass,"\0")) fail('密码至少 10 个字符，最多 72 字节');
        $v=$_SESSION['verify']??null;
        if (!$v || $v[1]<time() || $v[2]<=0) fail('请重新获取验证码');
        $_SESSION['verify'][2]--;
        if (!hash_equals($v[0],digest($email.':'.text('code',6)))) fail('验证码错误');
        unset($_SESSION['verify']);
        try {query('INSERT INTO users(email,pass) VALUES(?,?)',[$email,password_hash($pass,PASSWORD_DEFAULT)]);}
        catch(PDOException $e){if($e->getCode()==='23000')fail('邮箱已注册，请登录'); throw $e;}
    } else limit('login:'.$email,12,900);
    $user=query('SELECT * FROM users WHERE email=?',[$email])->fetch();
    if (!$user || !password_verify($pass,$user['pass'])) fail('邮箱或密码错误',401);
    session_regenerate_id(true);
    $_SESSION=['stamp'=>digest($user['pass']),'uid'=>$user['id'],'email'=>$email,'last'=>time(),'csrf'=>secret()];
    respond(['ok'=>true]);
}
$uid=$_SESSION['uid']??0;
if (!$uid) fail('请重新登录',401);
if ($action==='reports') {
    $sql='SELECT id,title,version,body,reply,status,created FROM reports';
    $where=$support?'':' WHERE owner=?';
    $offset=max(0,min(1000000,(int)($in['offset']??0)));
    $records=query($sql.$where.' ORDER BY id DESC LIMIT 21 OFFSET '.$offset,$support?[]:[$uid])->fetchAll();
    respond(['items'=>array_slice($records,0,20),'next'=>count($records)>20]);
}
if ($action==='report') {
    limit('report:'.$uid,10,3600);
    $title=trim(text('title',400));$body=trim(text('body',12000));$ver=trim(text('version',160));
    if (!$title || !$body || mb_strlen($title)>100 || mb_strlen($body)>3000 || mb_strlen($ver)>40) fail('请检查标题和问题描述');
    query('INSERT INTO reports(owner,title,version,body) VALUES(?,?,?,?)',[$uid,$title,$ver,$body]);
    respond(['id'=>$db->lastInsertId()]);
}
if ($action==='reply') {
    if (!$support) fail('无处理权限',403);
    $status=text('status');$reply=trim(text('reply',8000));
    if (!in_array($status,['待处理','处理中','已解决','需补充'],true) || mb_strlen($reply)>2000) fail('请检查状态和回复');
    query('UPDATE reports SET reply=?,status=? WHERE id=?',[$reply,$status,(int)($in['id']??0)]);
    respond(['ok'=>true]);
}
if ($action==='profile') {
    $name=trim(text('nickname',160));
    if (mb_strlen($name)>40) fail('昵称最多 40 字');
    query('UPDATE users SET nickname=? WHERE id=?',[$name,$uid]);respond(['ok'=>true]);
}
if ($action==='password') {
    limit('password:'.$uid,8,900);
    if (!password_verify(text('old',72),$profile['pass'])) fail('原密码不正确');
    $next=text('password',72);
    if (mb_strlen($next)<10 || str_contains($next,"\0")) fail('新密码至少 10 个字符，最多 72 字节');
    $newHash=password_hash($next,PASSWORD_DEFAULT);
    query('UPDATE users SET pass=? WHERE id=?',[$newHash,$uid]);
    query('DELETE FROM pairs WHERE owner=?',[$uid]);
    session_regenerate_id(true);$_SESSION['stamp']=digest($newHash);$_SESSION['csrf']=secret();
    respond(['ok'=>true]);
}
manage($uid);
