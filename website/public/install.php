<?php
declare(strict_types=1);
/**
 * 值日安排 · 网站安装向导
 *
 * 首次部署：上传完整网站包，创建好空数据库和专用账号，访问
 * https://你的域名/install.php，按提示填写即可。
 * 安装成功会写入 config.php、导入 schema.sql 并写入 storage/install.lock；
 * 只要 config.php 或 install.lock 存在，本页面立即锁定，绝不覆盖已有站点。
 */
@ini_set('display_errors', '0');
header('Content-Type: text/html; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
header('X-Frame-Options: DENY');
header('Referrer-Policy: no-referrer');

$root = dirname(__DIR__);
$configFile = $root . '/config.php';
$storageDir = $root . '/storage';
$installLock = $storageDir . '/install.lock';
$runLock = $storageDir . '/install-run.lock';
$schemaFile = $root . '/schema.sql';
$siteRelease = $root . '/site_release.php';

$isHttps = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off')
    || (($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') === 'https');
if (session_status() !== PHP_SESSION_ACTIVE) {
    session_name('duty_install');
    session_set_cookie_params([
        'lifetime' => 0,
        'path' => '/',
        'secure' => $isHttps,
        'httponly' => true,
        'samesite' => 'Strict',
    ]);
    ini_set('session.use_strict_mode', '1');
    ini_set('session.use_only_cookies', '1');
    session_start();
}
if (empty($_SESSION['install_csrf']) || !is_string($_SESSION['install_csrf'])) {
    $_SESSION['install_csrf'] = bin2hex(random_bytes(32));
}
$csrf = $_SESSION['install_csrf'];

function h(mixed $value): string
{
    return htmlspecialchars((string)$value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

function isPost(): bool
{
    return ($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'POST';
}

function postString(string $key): string
{
    $value = $_POST[$key] ?? '';
    return is_string($value) ? trim($value) : '';
}

function rawPostString(string $key): string
{
    $value = $_POST[$key] ?? '';
    return is_string($value) ? $value : '';
}

function releaseVersion(): string
{
    global $siteRelease;
    try {
        $value = @include $siteRelease;
        if (is_array($value) && is_string($value['version'] ?? null) && preg_match('/^\d+\.\d+\.\d+(?:\.\d+)?$/', $value['version'])) {
            return $value['version'];
        }
    } catch (Throwable) {
    }
    return '2.0.4.1';
}

function pageHead(string $title, string $step = ''): void
{
    $steps = [
        'check' => '1 · 环境检查',
        'form' => '2 · 填写配置',
        'done' => '3 · 完成',
    ];
    ?>
<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'">
<title><?= h($title) ?> · 值日安排 网站安装向导</title>
<style>
:root{--bg:#f3f3f3;--surface:#fff;--surface-2:#fafafa;--line:#e0e0e0;--line-strong:#c8c8c8;--ink:#1f1f1f;--muted:#616161;--blue:#0f6cbd;--blue-hover:#115ea3;--blue-soft:#ebf3fc;--ok:#107c41;--ok-soft:#e7f4ec;--bad:#b42318;--bad-soft:#fdecea;--warn:#8a5a00;--warn-soft:#fff4ce;--radius:6px;--radius-sm:4px}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.6 "Segoe UI","Microsoft YaHei UI","Microsoft YaHei",sans-serif;}
a{color:var(--blue);text-decoration:none}a:hover{text-decoration:underline}
.topbar{background:var(--surface);border-bottom:1px solid var(--line);}
.topbar-inner{max-width:980px;margin:0 auto;padding:14px 24px;display:flex;align-items:center;justify-content:space-between;gap:16px}
.brand{display:flex;align-items:center;gap:10px;color:var(--ink);text-decoration:none}
.brand-mark{width:30px;height:30px;display:grid;place-items:center;border-radius:5px;background:var(--blue);color:#fff;font-weight:700;font-size:16px}
.brand strong{display:block;font-size:15px;line-height:1.2}
.brand small{display:block;margin-top:3px;color:var(--muted);font-size:11px}
.top-link{font-size:12px;color:var(--muted)}
.steps{display:flex;gap:8px;flex-wrap:wrap}
.step{padding:3px 9px;border:1px solid var(--line);border-radius:4px;font-size:11px;color:var(--muted);background:var(--surface)}
.step.is-current{border-color:var(--blue);color:var(--blue);background:var(--blue-soft);font-weight:600}
main{max-width:980px;margin:0 auto;padding:28px 24px 48px}
.page-title{margin:0 0 4px;font-size:24px;font-weight:600;letter-spacing:-.02em;line-height:1.35}
.page-sub{margin:0;color:var(--muted);font-size:13px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);margin-top:16px;overflow:hidden}
.card-head{padding:14px 18px 12px;border-bottom:1px solid var(--line);display:flex;align-items:flex-start;justify-content:space-between;gap:12px;flex-wrap:wrap}
.card-head h2{margin:0;font-size:15px;font-weight:600;line-height:1.45}
.card-head p{margin:2px 0 0;color:var(--muted);font-size:12px}
.card-body{padding:14px 18px 18px}
.check-list{list-style:none;margin:0;padding:0}
.check-row{display:flex;align-items:flex-start;justify-content:space-between;gap:16px;padding:9px 0;border-bottom:1px solid var(--line)}
.check-row:last-child{border-bottom:0}
.check-row strong{display:block;font-size:13px;font-weight:500}
.check-row small{display:block;color:var(--muted);font-size:11px;line-height:1.6;margin-top:1px}
.check-state{flex:0 0 auto;margin-top:2px;font-size:11px;border-radius:4px;padding:2px 7px;border:1px solid var(--line);color:var(--muted);white-space:nowrap}
.check-state.ok{color:var(--ok);border-color:#b8dcc5;background:var(--ok-soft)}
.check-state.bad{color:var(--bad);border-color:#f0c1bc;background:var(--bad-soft)}
.check-state.warn{color:var(--warn);border-color:#ead28f;background:var(--warn-soft)}
.alert{padding:10px 12px;border-radius:var(--radius-sm);margin:12px 0;border:1px solid var(--line);background:var(--surface-2);font-size:12px;line-height:1.7}
.alert-bad{border-color:#f0c1bc;background:var(--bad-soft);color:var(--bad)}
.alert-warn{border-color:#ead28f;background:var(--warn-soft);color:var(--warn)}
.alert-ok{border-color:#b8dcc5;background:var(--ok-soft);color:var(--ok)}
.alert-info{border-color:#bbd6f1;background:var(--blue-soft);color:#0b538f}
form{margin:0}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px 16px}
.field{display:flex;flex-direction:column;gap:4px;min-width:0}
.field.is-wide{grid-column:1/-1}
.field label{font-size:12px;font-weight:500;color:var(--ink)}
.field .req{color:var(--bad);margin-left:2px}
.field small{color:var(--muted);font-size:11px;line-height:1.6}
.field input,.field select{width:100%;min-height:34px;border:1px solid var(--line-strong);border-radius:var(--radius-sm);background:var(--surface);color:var(--ink);padding:5px 9px;font:13px/1.5 "Segoe UI","Microsoft YaHei UI",sans-serif}
.field input:focus,.field select:focus{outline:2px solid var(--blue);outline-offset:-2px;border-color:var(--blue)}
.field input[readonly]{background:var(--surface-2);color:var(--muted)}
.card-actions{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-top:16px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:36px;padding:0 15px;border-radius:var(--radius-sm);border:1px solid transparent;font:600 13px/1 "Segoe UI","Microsoft YaHei UI",sans-serif;cursor:pointer;text-decoration:none}
.btn-primary{background:var(--blue);color:#fff;border-color:var(--blue)}
.btn-primary:hover{background:var(--blue-hover);color:#fff;text-decoration:none}
.btn-primary[disabled]{opacity:.5;cursor:not-allowed}
.btn-outline{background:var(--surface);color:var(--ink);border-color:var(--line-strong);font-weight:500}
.btn-outline:hover{background:var(--surface-2);text-decoration:none}
.btn-small{min-height:30px;padding:0 10px;font-size:12px;font-weight:500}
.muted{color:var(--muted)}
.small-note{font-size:11px;line-height:1.7;color:var(--muted);margin:10px 0 0}
details{border:1px solid var(--line);border-radius:var(--radius);margin-top:14px;background:var(--surface-2)}
summary{cursor:pointer;padding:10px 13px;font-size:13px;font-weight:500}
details[open] summary{border-bottom:1px solid var(--line)}
.details-body{padding:13px}
.kv{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;font-size:12px;margin:10px 0 0}
.kv dt{color:var(--muted)}.kv dd{margin:0;word-break:break-word}
.footer{max-width:980px;margin:0 auto;padding:0 24px 32px;color:var(--muted);font-size:11px;line-height:1.8}
.done-list{list-style:none;margin:0;padding:0}
.done-list li{display:flex;gap:8px;align-items:flex-start;padding:6px 0;font-size:13px}
.done-list li::before{content:"✓";color:var(--ok);font-weight:700;flex:0 0 auto}
.link-row{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}
hr{border:0;border-top:1px solid var(--line);margin:16px 0}
@media(max-width:700px){.topbar-inner{padding:12px 16px;align-items:flex-start;flex-direction:column;gap:8px;min-width:0}.steps{width:100%;min-width:0;gap:4px;flex-wrap:nowrap}main{padding:20px 14px 36px}.page-title{font-size:21px}.card-head,.card-body{padding-left:13px;padding-right:13px}.grid{grid-template-columns:1fr}.field.is-wide{grid-column:auto}.check-row{gap:10px}.steps .step{flex:1 1 0;min-width:0;text-align:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding-left:4px;padding-right:4px;font-size:10px}.top-link{display:none}.card-actions{align-items:stretch;flex-direction:column}.card-actions .btn{width:100%}}
</style>
</head>
<body>
<header class="topbar"><div class="topbar-inner">
  <a class="brand" href="./"><span class="brand-mark" aria-hidden="true">值</span><span><strong>值日安排 · 网站安装向导</strong><small>ClassDuty Web Installer · 网站代码 <?= h(releaseVersion()) ?></small></span></a>
  <?php if ($step !== ''): ?><div class="steps"><?php foreach ($steps as $key => $label): ?><span class="step<?= $key === $step ? ' is-current' : '' ?>"><?= h($label) ?></span><?php endforeach; ?></div><?php else: ?><span class="top-link">安装完成后自动锁定</span><?php endif; ?>
</div></header>
<main>
<?php
}

function pageFoot(): void
{
    ?>
</main>
<footer class="footer">值日安排 · 网站安装向导。安装向导不读取桌面端数据；桌面端值日安排、自动换组等仍保存在教室电脑本机。不要将包含真实密码、密钥的页面截图发到公开网络。</footer>
</body></html>
<?php
}

function renderLocked(bool $hasConfig, bool $hasLock): void
{
    http_response_code(403);
    pageHead('安装程序已锁定', '');
    ?>
    <h1 class="page-title">安装程序已锁定</h1>
    <p class="page-sub">检测到本站点已经安装过，安装向导不会覆盖现有配置和数据库。</p>
    <section class="card"><div class="card-body">
      <div class="alert alert-info">
        <?php if ($hasConfig && $hasLock): ?>站点已有 <code>config.php</code> 与 <code>storage/install.lock</code>。
        <?php elseif ($hasConfig): ?>站点已有 <code>config.php</code>（可能由手动部署或旧版本生成）。
        <?php else: ?>站点已有 <code>storage/install.lock</code>。<?php endif; ?>
        为保护登录密钥、站长账号与在线数据，安装入口不会再次运行。
      </div>
      <ul class="done-list">
        <li>日常管理请登录网站首页，然后打开 <code>/admin.html</code> 进入站长后台。</li>
        <li>如需从旧版本接入站长后台，请按《部署教程》手动部署新版网站 ZIP，保留线上 <code>config.php</code> 和密钥。</li>
        <li>如你确认这是一个全新的空站点却看到本页面，请先与主机管理员核对现有文件，不要直接删除线上配置或安装锁。</li>
      </ul>
      <div class="link-row"><a class="btn btn-primary" href="./">返回网站首页</a><a class="btn btn-outline" href="./admin.html">站长后台（需登录）</a></div>
      <p class="small-note">安装完成后建议在服务器删除 <code>public/install.php</code>（本页面已由配置/安装锁自动禁用）。</p>
    </div></section>
    <?php
    pageFoot();
}

function ensureStorage(string $storageDir): bool
{
    if (!is_dir($storageDir)) {
        @mkdir($storageDir, 0700, true);
    }
    return is_dir($storageDir) && is_writable($storageDir);
}

function environmentChecks(string $root, string $configFile, string $installLock, string $schemaFile): array
{
    $checks = [];
    $phpOk = version_compare(PHP_VERSION, '8.1.0', '>=');
    $phpRecommended = version_compare(PHP_VERSION, '8.4.0', '>=');
    $checks[] = [
        'label' => 'PHP 版本', 'value' => PHP_VERSION,
        'state' => $phpOk ? ($phpRecommended ? 'ok' : 'warn') : 'bad',
        'note' => $phpOk
            ? ($phpRecommended ? '满足要求。' : '可以运行；推荐 PHP 8.4（教程验证版本 8.4.29），如条件允许请升级。')
            : '至少需要 PHP 8.1；推荐 PHP 8.4。',
        'block' => !$phpOk,
    ];
    $extensions = [
        'PDO' => '数据库访问基础', 'pdo_mysql' => '连接 MySQL/MariaDB',
        'mbstring' => '中文与字符串处理', 'openssl' => 'HTTPS 与加密',
        'sodium' => '站长后台更新包验签', 'zip' => '备份与更新包处理',
        'curl' => '极验服务端验证与 HTTPS 请求', 'session' => '登录会话',
    ];
    foreach ($extensions as $ext => $desc) {
        $ok = extension_loaded($ext);
        $checks[] = [
            'label' => '扩展 ' . $ext, 'value' => $desc,
            'state' => $ok ? 'ok' : 'bad',
            'note' => $ok ? '已启用。' : '缺少该 PHP 扩展，请在主机面板或 php.ini 中启用后刷新。',
            'block' => !$ok,
        ];
    }
    $schemaOk = is_file($schemaFile) && is_readable($schemaFile) && filesize($schemaFile) > 0;
    $checks[] = ['label' => '数据库结构文件 schema.sql', 'value' => $schemaOk ? '可读取' : '缺失或不可读', 'state' => $schemaOk ? 'ok' : 'bad', 'note' => $schemaOk ? '将用于创建数据表。' : '请上传完整的网站部署包，确认 schema.sql 位于网站根目录。', 'block' => !$schemaOk];
    $rootWritable = is_writable($root);
    $checks[] = ['label' => '网站根目录可写', 'value' => $rootWritable ? '可写' : '不可写', 'state' => $rootWritable ? 'ok' : 'bad', 'note' => $rootWritable ? '用于写入 config.php。' : '请授予 PHP-FPM 对站点根目录的写权限，安装完成后可收紧。', 'block' => !$rootWritable];
    $storageOk = ensureStorage(dirname($installLock));
    $checks[] = ['label' => 'storage/ 私有目录可写', 'value' => $storageOk ? '可写' : '不可写', 'state' => $storageOk ? 'ok' : 'bad', 'note' => $storageOk ? '位于 public 之外，用于安装锁、备份与更新包。' : '请让 PHP-FPM 能在站点根目录创建并写入 storage/。', 'block' => !$storageOk];
    $checks[] = ['label' => '已有配置与安装锁', 'value' => (!is_file($configFile) && !is_file($installLock)) ? '未安装（空站点）' : '已存在', 'state' => (!is_file($configFile) && !is_file($installLock)) ? 'ok' : 'bad', 'note' => '只允许在全新站点运行；已有配置或安装锁时安装器会直接锁定。', 'block' => is_file($configFile) || is_file($installLock)];
    return $checks;
}

function sqlStatements(string $sql): array
{
    $sql = preg_replace('/^\xEF\xBB\xBF/', '', $sql) ?? $sql;
    $lines = preg_split('/\r\n|\r|\n/', $sql) ?: [];
    $clean = [];
    foreach ($lines as $line) {
        if (preg_match('/^\s*--/D', $line)) {
            continue;
        }
        $clean[] = $line;
    }
    $joined = implode("\n", $clean);
    $parts = explode(';', $joined);
    $statements = [];
    foreach ($parts as $part) {
        $part = trim($part);
        if ($part !== '') {
            $statements[] = $part;
        }
    }
    return $statements;
}

function defaultFormValues(): array
{
    global $isHttps;
    $host = (string)($_SERVER['HTTP_HOST'] ?? '');
    $scheme = $isHttps ? 'https' : 'http';
    $origin = ($host !== '' && preg_match('/^[A-Za-z0-9.\-:\[\]]+$/D', $host)) ? "$scheme://$host" : '';
    return [
        'origin' => $origin,
        'timezone' => 'Asia/Shanghai',
        'admin_email' => '', 'db_host' => '127.0.0.1', 'db_port' => '3306',
        'db_name' => '', 'db_user' => '', 'domains' => '',
        'captcha_id' => '', 'captcha_key' => '', 'smtp_host' => '',
        'smtp_port' => '465', 'smtp_user' => '', 'smtp_pass' => '', 'smtp_from' => '',
    ];
}

function renderForm(array $values, string $error = ''): void
{
    pageHead('填写安装信息', 'form');
    ?>
    <h1 class="page-title">填写安装信息</h1>
    <p class="page-sub">一次完成配置、建表与创建站长账号。带 <span style="color:#b42318">*</span> 的为必填项，可选服务可稍后在 config.php 补齐。</p>
    <?php if ($error !== ''): ?><div class="alert alert-bad" role="alert" aria-live="assertive"><strong>安装未完成：</strong><?= h($error) ?></div><?php endif; ?>
    <div class="alert alert-info">安装前请先准备好一个<strong>空的 MySQL/MariaDB 数据库</strong>及专用账号。安装器会创建值日安排的数据表，不会连接或读取桌面端本机数据。安装程序写入配置后会自动锁定。</div>
    <form method="post" action="install.php" autocomplete="off" novalidate>
      <input type="hidden" name="csrf" value="<?= h($_SESSION['install_csrf']) ?>">
      <input type="hidden" name="do" value="install">
      <section class="card">
        <div class="card-head"><div><h2>站点信息</h2><p>用于登录会话、跨站校验和备份时间。</p></div></div>
        <div class="card-body"><div class="grid">
          <div class="field is-wide"><label for="origin">站点地址<span class="req">*</span></label><input id="origin" name="origin" type="url" required maxlength="255" value="<?= h($values['origin']) ?>" placeholder="https://duty.example.org" inputmode="url" spellcheck="false"><small>必须与实际访问的 HTTPS 地址完全一致，不带末尾斜杠；建议启用 HTTPS 后再安装。若刚刚更换域名，请填写新地址。</small></div>
          <div class="field"><label for="timezone">时区</label><input id="timezone" name="timezone" type="text" maxlength="64" value="<?= h($values['timezone']) ?>" placeholder="Asia/Shanghai"><small>用于站长后台备份/更新时间，默认 Asia/Shanghai。</small></div>
        </div></div>
      </section>
      <section class="card">
        <div class="card-head"><div><h2>数据库</h2><p>请先在主机面板创建空数据库与专用数据库账号；不需要与桌面端共用数据库。</p></div></div>
        <div class="card-body"><div class="grid">
          <div class="field"><label for="db_host">数据库主机<span class="req">*</span></label><input id="db_host" name="db_host" type="text" required maxlength="255" value="<?= h($values['db_host']) ?>" spellcheck="false"></div>
          <div class="field"><label for="db_port">端口<span class="req">*</span></label><input id="db_port" name="db_port" type="number" required min="1" max="65535" value="<?= h($values['db_port']) ?>"></div>
          <div class="field"><label for="db_name">数据库名<span class="req">*</span></label><input id="db_name" name="db_name" type="text" required maxlength="64" value="<?= h($values['db_name']) ?>" placeholder="classduty" spellcheck="false"></div>
          <div class="field"><label for="db_user">数据库账号<span class="req">*</span></label><input id="db_user" name="db_user" type="text" required maxlength="128" value="<?= h($values['db_user']) ?>" spellcheck="false"></div>
          <div class="field is-wide"><label for="db_pass">数据库密码<span class="req">*</span></label><input id="db_pass" name="db_pass" type="password" required maxlength="512" value="" autocomplete="new-password"><small>仅本次提交使用，写入 config.php 后不会再显示。数据库为空才能安装；已有值日安排数据表会被拒绝。</small></div>
        </div></div>
      </section>
      <section class="card">
        <div class="card-head"><div><h2>站长账号</h2><p>创建后可登录首页并进入站长后台 /admin.html，也可以处理全部工单。</p></div></div>
        <div class="card-body"><div class="grid">
          <div class="field is-wide"><label for="admin_email">站长邮箱<span class="req">*</span></label><input id="admin_email" name="admin_email" type="email" required maxlength="254" value="<?= h($values['admin_email']) ?>" autocomplete="off" spellcheck="false"><small>请使用你能长期管理、且后续有需要时可补充 SMTP 的真实邮箱；安装时不发验证码。</small></div>
          <div class="field"><label for="admin_password">站长密码<span class="req">*</span></label><input id="admin_password" name="admin_password" type="password" required minlength="10" maxlength="72" autocomplete="new-password"><small>至少 10 个字符，不超过 72 字节。</small></div>
          <div class="field"><label for="admin_password2">重复密码<span class="req">*</span></label><input id="admin_password2" name="admin_password2" type="password" required minlength="10" maxlength="72" autocomplete="new-password"><small>两次输入必须一致。</small></div>
        </div></div>
      </section>
      <details>
        <summary>可选服务：极验、SMTP 邮件、注册邮箱域名（可稍后填写）</summary>
        <div class="details-body">
          <p class="small-note" style="margin-top:0">不填写也能完成安装和使用站长后台，但注册新账号所需的极验与邮箱验证码将不可用；请准备好后编辑服务器上的 config.php。站长账号已经创建，可先用它登录。</p>
          <div class="grid">
            <div class="field"><label for="captcha_id">极验 captcha_id</label><input id="captcha_id" name="captcha_id" type="text" maxlength="255" value="<?= h($values['captcha_id']) ?>" spellcheck="false"></div>
            <div class="field"><label for="captcha_key">极验 captcha_key</label><input id="captcha_key" name="captcha_key" type="password" maxlength="255" value="" autocomplete="new-password"></div>
            <div class="field"><label for="smtp_host">SMTP 服务器</label><input id="smtp_host" name="smtp_host" type="text" maxlength="255" value="<?= h($values['smtp_host']) ?>" placeholder="smtp.example.org" spellcheck="false"></div>
            <div class="field"><label for="smtp_port">SMTP 端口</label><input id="smtp_port" name="smtp_port" type="number" min="1" max="65535" value="<?= h($values['smtp_port']) ?>"><small>使用隐式 TLS（如 465），不要填 587 STARTTLS。</small></div>
            <div class="field"><label for="smtp_user">SMTP 账号</label><input id="smtp_user" name="smtp_user" type="text" maxlength="255" value="<?= h($values['smtp_user']) ?>" spellcheck="false"></div>
            <div class="field"><label for="smtp_pass">SMTP 密码/授权码</label><input id="smtp_pass" name="smtp_pass" type="password" maxlength="512" value="" autocomplete="new-password"></div>
            <div class="field"><label for="smtp_from">发件地址</label><input id="smtp_from" name="smtp_from" type="email" maxlength="254" value="<?= h($values['smtp_from']) ?>" spellcheck="false"></div>
            <div class="field"><label for="domains">允许注册的邮箱域名</label><input id="domains" name="domains" type="text" maxlength="512" value="<?= h($values['domains']) ?>" placeholder="school.edu.cn, qq.com"><small>用逗号分隔；留空表示允许全部邮箱域名。</small></div>
          </div>
        </div>
      </details>
      <div class="card-actions">
        <a class="btn btn-outline" href="install.php">返回环境检查</a>
        <button class="btn btn-primary" type="submit">安装并创建站点</button>
      </div>
      <p class="small-note">点击安装即表示确认数据库为空、填写的信息正确。安装成功后会自动写入 config.php 与 storage/install.lock，安装入口随即锁定。若中途失败，安装器会尝试清理本次创建的内容；仍失败时请检查数据库权限与服务器日志。</p>
    </form>
    <?php
    pageFoot();
}

function renderDone(string $origin, int $adminUid, array $warnings): void
{
    pageHead('安装完成', 'done');
    ?>
    <h1 class="page-title">网站安装完成</h1>
    <p class="page-sub">配置、数据表和站长账号已经创建，安装入口已自动锁定。</p>
    <section class="card"><div class="card-body">
      <div class="alert alert-ok"><strong>安装成功。</strong>请使用刚刚填写的站长邮箱和密码登录网站。</div>
      <ul class="done-list">
        <li>站点配置已写入 <code>config.php</code>（含随机站点密钥，请妥善保管）。</li>
        <li>已导入数据表并创建站长账号（UID <?= h($adminUid) ?>；已加入 admin_ids 与 support_ids）。</li>
        <li><code>storage/install.lock</code> 已写入，再次访问安装入口会被拒绝。</li>
      </ul>
      <?php if ($warnings !== []): ?><div class="alert alert-warn"><strong>还需要补齐：</strong><ul style="margin:6px 0 0;padding-left:18px"><?php foreach ($warnings as $warning): ?><li><?= h($warning) ?></li><?php endforeach; ?></ul></div><?php endif; ?>
      <div class="link-row"><a class="btn btn-primary" href="./">打开网站首页并登录</a><a class="btn btn-outline" href="./admin.html">站长后台（登录后访问）</a></div>
      <dl class="kv"><dt>站点地址</dt><dd><?= h($origin) ?></dd><dt>建议下一步</dt><dd>登录后打开站长后台 → 立即备份一次；随后在服务器删除 <code>public/install.php</code>（即使保留也会被安装锁禁用）。</dd></dl>
      <p class="small-note">若整站使用 CDN 或反向代理，请确认 https 源站地址与 config.php 的 origin 一致，否则登录/后台会提示“请从本站操作”。如果填写的可选项不完整，请在服务器编辑 config.php 补齐极验与 SMTP 配置。</p>
    </div></section>
    <?php
    pageFoot();
}

/* ---------- 路由 ---------- */

if (is_file($configFile) || is_file($installLock)) {
    renderLocked(is_file($configFile), is_file($installLock));
    exit;
}

if (isPost() && postString('do') === 'install') {
    $preChecks = environmentChecks($root, $configFile, $installLock, $schemaFile);
    $preBlocked = false;
    foreach ($preChecks as $preCheck) {
        if (!empty($preCheck['block'])) {
            $preBlocked = true;
            break;
        }
    }
    if ($preBlocked) {
        http_response_code(409);
        renderForm(defaultFormValues(), '环境检查未通过，请返回环境检查页按提示修复后再安装。');
        exit;
    }
    $values = defaultFormValues();
    $keys = ['origin', 'timezone', 'admin_email', 'db_host', 'db_port', 'db_name', 'db_user', 'domains', 'captcha_id', 'smtp_host', 'smtp_port', 'smtp_user', 'smtp_from'];
    foreach ($keys as $key) {
        $values[$key] = postString($key);
    }
    $csrfPosted = postString('csrf');
    if ($csrfPosted === '' || !hash_equals($csrf, $csrfPosted)) {
        renderForm($values, '页面已过期，请刷新后重新提交。');
        exit;
    }
    $error = '';
    $origin = strtolower(rtrim($values['origin'], '/'));
    $parts = parse_url($origin);
    if ($origin === '' || !is_array($parts) || ($parts['scheme'] ?? '') !== 'https' || empty($parts['host']) || !preg_match('/^[A-Za-z0-9.\-]+$/D', (string)$parts['host']) || (isset($parts['port']) && ((int)$parts['port'] < 1 || (int)$parts['port'] > 65535)) || (isset($parts['path']) && $parts['path'] !== '') || isset($parts['query']) || isset($parts['fragment']) || isset($parts['user']) || isset($parts['pass'])) {
        $error = '站点地址必须是 HTTPS 网址（如 https://duty.example.org），不能带路径、查询参数或末尾斜杠。';
    } elseif (!in_array($values['timezone'], timezone_identifiers_list(), true)) {
        $error = '时区不合法，请填写如 Asia/Shanghai 的 IANA 时区名。';
    }
    $adminEmail = strtolower(trim($values['admin_email']));
    $adminPassword = rawPostString('admin_password');
    $adminPassword2 = rawPostString('admin_password2');
    if ($error === '' && !filter_var($adminEmail, FILTER_VALIDATE_EMAIL)) {
        $error = '站长邮箱格式不正确。';
    }
    if ($error === '' && (strlen($adminPassword) < 10 || strlen($adminPassword) > 72 || str_contains($adminPassword, "\0"))) {
        $error = '站长密码至少 10 个字符、不超过 72 字节，且不能包含空字符。';
    }
    if ($error === '' && !hash_equals($adminPassword, $adminPassword2)) {
        $error = '两次输入的站长密码不一致。';
    }
    $dbHost = $values['db_host'];
    $dbPort = (int)$values['db_port'];
    $dbName = $values['db_name'];
    $dbUser = $values['db_user'];
    $dbPass = rawPostString('db_pass');
    if ($error === '' && (!preg_match('/^[A-Za-z0-9._:\-\[\]]{1,255}$/D', $dbHost) || $dbPort < 1 || $dbPort > 65535)) {
        $error = '数据库主机或端口格式不正确。';
    }
    if ($error === '' && !preg_match('/^[A-Za-z0-9_$-]{1,64}$/D', $dbName)) {
        $error = '数据库名只允许字母、数字、下划线、美元符号和连字符，且不超过 64 个字符。';
    }
    if ($error === '' && ($dbUser === '' || strlen($dbUser) > 128 || str_contains($dbUser, "\0"))) {
        $error = '请填写有效的数据库账号。';
    }
    if ($error === '' && (strlen($dbPass) > 512 || str_contains($dbPass, "\0"))) {
        $error = '数据库密码格式不正确。';
    }
    $domains = [];
    if ($error === '' && trim($values['domains']) !== '') {
        foreach (preg_split('/[\s,，、;；]+/u', trim($values['domains'])) ?: [] as $domain) {
            $domain = strtolower(trim($domain));
            if ($domain === '') {
                continue;
            }
            if (!preg_match('/^[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?)+$/D', $domain)) {
                $error = '允许注册的邮箱域名格式不正确：' . $domain;
                break;
            }
            $domains[] = $domain;
        }
        $domains = array_values(array_unique($domains));
    }
    $captchaId = $values['captcha_id'];
    $captchaKey = rawPostString('captcha_key');
    $smtpHost = $values['smtp_host'];
    $smtpPort = (int)($values['smtp_port'] !== '' ? $values['smtp_port'] : 465);
    $smtpUser = $values['smtp_user'];
    $smtpPass = rawPostString('smtp_pass');
    $smtpFrom = $values['smtp_from'];
    if ($error === '' && (strlen($captchaId) > 255 || strlen($captchaKey) > 255 || str_contains($captchaKey, "\0"))) {
        $error = '极验配置长度超出限制。';
    }
    if ($error === '' && $smtpHost !== '' && (!preg_match('/^[A-Za-z0-9._\-\[\]:]{1,255}$/D', $smtpHost) || $smtpPort < 1 || $smtpPort > 65535)) {
        $error = 'SMTP 服务器或端口格式不正确。';
    }
    if ($error === '' && $smtpFrom !== '' && !filter_var($smtpFrom, FILTER_VALIDATE_EMAIL)) {
        $error = '发件地址格式不正确。';
    }
    if ($error === '' && (strlen($smtpUser) > 255 || strlen($smtpPass) > 512 || str_contains($smtpPass, "\0"))) {
        $error = 'SMTP 账号或密码格式不正确。';
    }
    if ($error !== '') {
        renderForm($values, $error);
        exit;
    }

    $pdo = null;
    $lockHandle = null;
    $configWritten = false;
    $tablesCreated = false;
    $adminUid = 0;
    try {
        if (!ensureStorage($storageDir)) {
            throw new RuntimeException('storage/ 目录不可写，请检查网站根目录权限。');
        }
        $lockHandle = @fopen($runLock, 'cb');
        if ($lockHandle === false || !@flock($lockHandle, LOCK_EX | LOCK_NB)) {
            throw new RuntimeException('另一个安装任务正在进行，请稍后刷新重试。');
        }
        if (is_file($configFile) || is_file($installLock)) {
            throw new RuntimeException('检测到站点已安装，安装程序已自动锁定，没有修改任何内容。');
        }
        $dsn = "mysql:host={$dbHost};port={$dbPort};dbname={$dbName};charset=utf8mb4";
        try {
            $pdo = new PDO($dsn, $dbUser, $dbPass, [
                PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
                PDO::ATTR_EMULATE_PREPARES => false,
                PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
                PDO::ATTR_TIMEOUT => 8,
            ]);
        } catch (Throwable $e) {
            error_log('ClassDuty installer database connect failed: ' . $e->getMessage());
            throw new RuntimeException('数据库连接失败，请核对主机、端口、数据库名、账号和密码，并确认数据库已经创建且账号有权限。');
        }
        $existingTables = $pdo->query('SHOW TABLES')->fetchAll(PDO::FETCH_COLUMN);
        $ourTables = ['users', 'devices', 'pairs', 'limits_web', 'reports', 'connects'];
        $conflicts = array_values(array_intersect($ourTables, array_map('strval', $existingTables)));
        if ($conflicts !== []) {
            throw new RuntimeException('数据库中已经存在值日安排的数据表（' . implode('、', $conflicts) . '）。安装器不会覆盖已有站点数据，请换一个空数据库或改用已有站点升级流程。');
        }
        $schemaSql = @file_get_contents($schemaFile);
        if ($schemaSql === false || trim($schemaSql) === '') {
            throw new RuntimeException('无法读取数据库结构文件 schema.sql。');
        }
        $statements = sqlStatements($schemaSql);
        if ($statements === []) {
            throw new RuntimeException('数据库结构文件为空，无法创建数据表。');
        }
        $tablesCreated = true;
        foreach ($statements as $statement) {
            $pdo->exec($statement);
        }
        $stmt = $pdo->prepare('INSERT INTO users(email,nickname,pass) VALUES(?,?,?)');
        $stmt->execute([$adminEmail, '站长', password_hash($adminPassword, PASSWORD_DEFAULT)]);
        $adminUid = (int)$pdo->lastInsertId();
        if ($adminUid <= 0) {
            throw new RuntimeException('创建站长账号失败，请检查数据库写入权限。');
        }
        $config = [
            'origin' => $origin,
            'dsn' => $dsn,
            'user' => $dbUser,
            'password' => $dbPass,
            'key' => bin2hex(random_bytes(32)),
            'captcha_id' => $captchaId,
            'captcha_key' => $captchaKey,
            'support_ids' => [$adminUid],
            'admin_ids' => [$adminUid],
            'domains' => $domains,
            'smtp_host' => $smtpHost,
            'smtp_port' => $smtpPort,
            'smtp_user' => $smtpUser,
            'smtp_pass' => $smtpPass,
            'from' => $smtpFrom,
            'timezone' => $values['timezone'],
        ];
        $configText = "<?php\n// 由 public/install.php 生成。请勿将本文件提交到公开仓库或发给他人。\nreturn " . var_export($config, true) . ";\n";
        $tmpConfig = $root . '/.config.php.tmp-' . bin2hex(random_bytes(8));
        if (@file_put_contents($tmpConfig, $configText, LOCK_EX) === false) {
            @unlink($tmpConfig);
            throw new RuntimeException('无法写入 config.php，请检查网站根目录权限与磁盘空间。');
        }
        @chmod($tmpConfig, 0600);
        if (is_file($configFile) || !@rename($tmpConfig, $configFile)) {
            @unlink($tmpConfig);
            throw new RuntimeException('无法保存 config.php，请检查网站根目录权限。');
        }
        $configWritten = true;
        @chmod($configFile, 0600);
        $lockPayload = [
            'installed_at' => date('Y-m-d H:i:s'),
            'site_version' => releaseVersion(),
            'admin_uid' => $adminUid,
        ];
        @file_put_contents($installLock, json_encode($lockPayload, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT) . "\n", LOCK_EX);
        @chmod($installLock, 0600);
        $pdo = null;
        if (is_resource($lockHandle)) {
            @flock($lockHandle, LOCK_UN);
            @fclose($lockHandle);
            $lockHandle = null;
        }
        $warnings = [];
        if ($captchaId === '' || $captchaKey === '') {
            $warnings[] = '极验 captcha_id / captcha_key 尚未填写：新用户注册暂时不可用；填写服务器 config.php 后生效。';
        }
        if ($smtpHost === '' || $smtpUser === '' || $smtpPass === '' || $smtpFrom === '') {
            $warnings[] = 'SMTP 发信配置尚未填写完整：邮箱验证码无法发送；填写服务器 config.php 后生效。';
        }
        unset($_SESSION['install_csrf']);
        renderDone($origin, $adminUid, $warnings);
        exit;
    } catch (Throwable $e) {
        if ($pdo instanceof PDO) {
            try {
                if ($tablesCreated) {
                    $pdo->exec('SET FOREIGN_KEY_CHECKS=0');
                    foreach (['connects', 'reports', 'pairs', 'devices', 'limits_web', 'users'] as $table) {
                        $pdo->exec('DROP TABLE IF EXISTS `' . $table . '`');
                    }
                    $pdo->exec('SET FOREIGN_KEY_CHECKS=1');
                }
            } catch (Throwable $cleanupError) {
                error_log('ClassDuty installer cleanup failed: ' . $cleanupError->getMessage());
            }
        }
        $pdo = null;
        if ($configWritten) {
            @unlink($configFile);
            @unlink($installLock);
        }
        if (is_resource($lockHandle)) {
            @flock($lockHandle, LOCK_UN);
            @fclose($lockHandle);
        }
        $message = $e instanceof RuntimeException ? $e->getMessage() : '安装过程中出现服务器错误，请查看 PHP 错误日志后重试。';
        if (!$e instanceof RuntimeException) {
            error_log('ClassDuty installer failed: ' . get_class($e) . ' at ' . basename($e->getFile()) . ':' . $e->getLine());
        }
        renderForm($values, $message);
        exit;
    }
}

if (isPost() && postString('do') !== 'install') {
    // POST 只接受安装表单，其它 POST 转为环境检查页。
    header('Location: install.php', true, 303);
    exit;
}

if (!isPost() && (($_GET['step'] ?? '') === '2')) {
    $preChecks = environmentChecks($root, $configFile, $installLock, $schemaFile);
    foreach ($preChecks as $preCheck) {
        if (!empty($preCheck['block'])) {
            header('Location: install.php', true, 303);
            exit;
        }
    }
    renderForm(defaultFormValues(), '');
    exit;
}

$checks = environmentChecks($root, $configFile, $installLock, $schemaFile);
$blocked = false;
foreach ($checks as $check) {
    if (!empty($check['block'])) {
        $blocked = true;
        break;
    }
}
pageHead('环境检查', 'check');
?>
<h1 class="page-title">环境检查</h1>
<p class="page-sub">先确认主机满足要求，再填写站点、数据库与站长账号。整个安装只需访问本页面，不需要命令行。</p>
<div class="alert alert-info">安装地址为 <code><?= h($isHttps ? 'https' : 'http') ?>://<?= h($_SERVER['HTTP_HOST'] ?? '你的域名') ?>/install.php</code>。正式访问必须使用 HTTPS；如果地址栏显示 http，请先为域名申请证书并强制 HTTPS 后再安装。</div>
<section class="card">
  <div class="card-head"><div><h2>环境检查</h2><p>全部必需项通过后才能进入下一步；若修改了 php.ini，请刷新本页。</p></div><a class="btn btn-outline btn-small" href="install.php">重新检查</a></div>
  <div class="card-body">
    <ul class="check-list">
    <?php foreach ($checks as $check): ?>
      <li class="check-row"><div><strong><?= h($check['label']) ?></strong><small><?= h($check['note']) ?> <span class="muted">（<?= h($check['value']) ?>）</span></small></div><span class="check-state <?= h($check['state']) ?>"><?= $check['state'] === 'ok' ? '通过' : ($check['state'] === 'warn' ? '可用 · 建议升级' : '未通过') ?></span></li>
    <?php endforeach; ?>
    </ul>
    <?php if ($blocked): ?><div class="alert alert-bad">有必需项未通过，请按上方说明修复后刷新。常见原因：缺少 PHP 扩展、网站根目录或 storage 不可写、schema.sql 缺失，或站点已安装（此时应使用站长后台更新）。</div><?php endif; ?>
    <div class="card-actions">
      <span class="muted" style="font-size:12px">安装不会修改桌面端数据；安装完成后请立即在服务器删除 public/install.php。</span>
      <?php if ($blocked): ?><button class="btn btn-primary" type="button" disabled>填写安装信息</button><?php else: ?><a class="btn btn-primary" href="install.php?step=2">开始填写</a><?php endif; ?>
    </div>
  </div>
</section>
<section class="card">
  <div class="card-head"><div><h2>安装会做什么</h2><p>安装前请确认数据库为空，并保留一份数据库备份。</p></div></div>
  <div class="card-body">
    <ul class="done-list">
      <li>连接你填写的 MySQL/MariaDB，导入站点根目录的 <code>schema.sql</code> 创建必要的数据表；不会覆盖已有值日安排表。</li>
      <li>创建第一个站长账号，写入 <code>config.php</code>（包含随机生成的站点密钥）并自动配置 <code>admin_ids</code>。</li>
      <li>写入 <code>storage/install.lock</code>，之后再次访问 <code>/install.php</code> 会自动锁定，不会重复安装。</li>
      <li>安装完成后登录网站，再打开 <code>/admin.html</code> 进入站长后台创建备份；极验、SMTP 可稍后在 config.php 补齐。</li>
    </ul>
  </div>
</section>
<?php
pageFoot();
