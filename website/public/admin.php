<?php
declare(strict_types=1);

/*
 * 值日安排网站站长后台 HTTP 入口。
 * 只负责安全响应头、会话/Origin/CSRF 校验、输入解析与 JSON/二进制输出；
 * 备份和更新的实际逻辑都在站点根目录的 admin_lib.php 中。
 */

ini_set('display_errors', '0');
ini_set('display_startup_errors', '0');
error_reporting(E_ALL);

header_remove('X-Powered-By');
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, no-cache, must-revalidate, max-age=0');
header('Pragma: no-cache');
header('Expires: 0');
header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: same-origin');
header('X-Frame-Options: DENY');

require_once dirname(__DIR__) . '/admin_lib.php';

function admin_http_emit(array $payload, int $status = 200): never
{
    http_response_code($status);
    try {
        $json = json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);
    } catch (JsonException $e) {
        error_log('ClassDuty admin response encode failed: ' . $e->getMessage());
        http_response_code(500);
        $json = '{"error":"响应生成失败，请查看服务器日志","code":"response_encode_failed"}';
    }
    echo $json;
    exit;
}

function admin_http_emit_error(string $message, int $status, array $extra = []): never
{
    admin_http_emit(array_merge(['error' => $message], $extra), $status);
}

function admin_http_input_string(array $input, string $key, int $maxLength = 4096): string
{
    $value = $input[$key] ?? null;
    if (!is_string($value) || strlen($value) > $maxLength) {
        throw new AdminError('请求参数不完整或格式不正确', 400, ['field' => $key], 'invalid_request');
    }
    return $value;
}

try {
    $method = strtoupper((string)($_SERVER['REQUEST_METHOD'] ?? ''));
    if ($method !== 'POST') {
        header('Allow: POST');
        admin_http_emit_error('仅支持 POST 请求', 405, ['code' => 'method_not_allowed']);
    }

    $siteRoot = dirname(__DIR__);
    $configPath = $siteRoot . '/config.php';
    if (!is_file($configPath)) {
        admin_http_emit_error('站点尚未完成配置，请检查 config.php', 503, ['code' => 'not_configured']);
    }
    $c = require $configPath;
    if (!is_array($c)) {
        admin_http_emit_error('站点配置尚未完成，请检查 config.php', 503, ['code' => 'not_configured']);
    }
    // 备份/更新时间与备份文件名使用站点本地时区；缺少或无效时默认 Asia/Shanghai。
    $timezone = (isset($c['timezone']) && is_string($c['timezone']) && $c['timezone'] !== '')
        ? $c['timezone']
        : 'Asia/Shanghai';
    if (!@date_default_timezone_set($timezone)) {
        date_default_timezone_set('Asia/Shanghai');
    }
    if (
        !isset($c['origin'], $c['key'], $c['dsn'], $c['user'], $c['password'])
        || !is_string($c['origin']) || $c['origin'] === ''
        || !is_string($c['key']) || $c['key'] === ''
        || !is_string($c['dsn']) || !is_string($c['user']) || !is_string($c['password'])
    ) {
        admin_http_emit_error('站点配置尚未完成，请检查 config.php', 503, ['code' => 'not_configured']);
    }

    $origin = $_SERVER['HTTP_ORIGIN'] ?? '';
    if (!is_string($origin) || $origin !== $c['origin']) {
        admin_http_emit_error('请从本站操作', 403, ['code' => 'origin_invalid']);
    }

    // 复用 api.php 建立的站点会话：相同 cookie 名与参数、相同的 uid/stamp 校验。
    $db = new PDO($c['dsn'], $c['user'], $c['password'], [
        PDO::ATTR_EMULATE_PREPARES => false,
        PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
    ]);

    ini_set('session.use_strict_mode', '1');
    ini_set('session.use_only_cookies', '1');
    session_cache_limiter('');
    session_name('__Host-duty');
    session_set_cookie_params([
        'secure' => true,
        'httponly' => true,
        'samesite' => 'Strict',
        'path' => '/',
    ]);
    if (!session_start()) {
        throw new RuntimeException('session_start failed');
    }
    $sessionCsrf = $_SESSION['csrf'] ?? null;

    // 先解析 action，再决定是否强制 CSRF：首次打开后台时，admin.js 还没拿到
    // session.csrf，所以 action=session 不能要求 CSRF 头（仍需本站 Origin 和登录会话）；
    // 其余所有动作都必须带每会话 CSRF。
    $contentTypeRaw = (string)($_SERVER['CONTENT_TYPE'] ?? '');
    $contentType = strtolower(trim(explode(';', $contentTypeRaw, 2)[0]));
    $isMultipart = false;
    $in = [];
    $action = '';

    if ($contentType === 'multipart/form-data') {
        $isMultipart = true;
        $postMax = admin_ini_bytes((string)ini_get('post_max_size'));
        $contentLength = isset($_SERVER['CONTENT_LENGTH']) ? (int)$_SERVER['CONTENT_LENGTH'] : 0;
        if ($postMax > 0 && $contentLength > $postMax) {
            admin_http_emit_error('上传内容超过服务器允许的大小', 413, ['code' => 'upload_too_large']);
        }
        $requestAction = $_POST['action'] ?? null;
        if (!is_string($requestAction) || $requestAction !== 'update_upload') {
            if ($contentLength > 0 && $_POST === [] && $_FILES === []) {
                if ($postMax <= 0 || $contentLength > $postMax) {
                    admin_http_emit_error('上传内容超过服务器允许的大小', 413, ['code' => 'upload_too_large']);
                }
            }
            admin_http_emit_error('不支持的请求格式', 415, ['code' => 'unsupported_media_type']);
        }
        $action = 'update_upload';
    } elseif ($contentType === 'application/json') {
        $rawBody = file_get_contents('php://input', false, null, 0, 1048577);
        if (!is_string($rawBody)) {
            $rawBody = '';
        }
        if (strlen($rawBody) > 1048576) {
            admin_http_emit_error('请求内容过大', 413, ['code' => 'request_too_large']);
        }
        try {
            $in = json_decode($rawBody, true, 32, JSON_THROW_ON_ERROR);
        } catch (JsonException $e) {
            admin_http_emit_error('请求数据不是有效的 JSON', 400, ['code' => 'invalid_json']);
        }
        if (!is_array($in) || ($in !== [] && array_is_list($in))) {
            admin_http_emit_error('请求数据格式不正确', 400, ['code' => 'invalid_request']);
        }
        $requestAction = $in['action'] ?? null;
        if (!is_string($requestAction) || $requestAction === '' || strlen($requestAction) > 64) {
            admin_http_emit_error('未知操作', 400, ['code' => 'unknown_action']);
        }
        $action = $requestAction;
        if ($action === 'update_upload') {
            admin_http_emit_error('请使用 multipart/form-data 上传更新包', 415, ['code' => 'unsupported_media_type']);
        }
    } else {
        admin_http_emit_error('请求格式不正确', 415, ['code' => 'unsupported_media_type']);
    }

    if ($action !== 'session') {
        $sentCsrf = $_SERVER['HTTP_X_CSRF_TOKEN'] ?? null;
        if (
            !is_string($sessionCsrf) || $sessionCsrf === ''
            || !is_string($sentCsrf)
            || !hash_equals($sessionCsrf, $sentCsrf)
        ) {
            admin_http_emit_error('页面已过期，请刷新后重试', 403, ['code' => 'csrf_invalid']);
        }
    }

    $sessionUid = $_SESSION['uid'] ?? null;
    $uid = 0;
    if (is_int($sessionUid) && $sessionUid > 0) {
        $uid = $sessionUid;
    } elseif (is_string($sessionUid) && ctype_digit($sessionUid) && (int)$sessionUid > 0) {
        $uid = (int)$sessionUid;
    }
    if ($uid <= 0) {
        admin_http_emit_error('请先登录', 401, ['login_required' => true, 'code' => 'login_required']);
    }

    $profileStmt = $db->prepare('SELECT id, email, nickname, pass FROM users WHERE id = ?');
    $profileStmt->execute([$uid]);
    $profile = $profileStmt->fetch(PDO::FETCH_ASSOC);
    $storedStamp = $_SESSION['stamp'] ?? null;
    if (
        !is_array($profile)
        || (int)($profile['id'] ?? 0) !== $uid
        || !array_key_exists('pass', $profile) || !is_string($profile['pass'])
        || !array_key_exists('email', $profile) || !is_string($profile['email'])
        || !array_key_exists('nickname', $profile) || !is_string($profile['nickname'])
        || !is_string($storedStamp)
    ) {
        admin_http_emit_error('请先登录', 401, ['login_required' => true, 'code' => 'login_required']);
    }
    $computedStamp = hash_hmac('sha256', $profile['pass'], $c['key']);
    if (!hash_equals($computedStamp, $storedStamp)) {
        admin_http_emit_error('请先登录', 401, ['login_required' => true, 'code' => 'login_required']);
    }

    // 严格的整数 UID 对比：admin_ids 中的数字字符串、布尔值等不会通过。
    $adminIds = (isset($c['admin_ids']) && is_array($c['admin_ids'])) ? $c['admin_ids'] : [];
    if (!in_array($uid, $adminIds, true)) {
        admin_http_emit_error(
            '当前账号没有站长权限，请把 UID 加入 config.php 的 admin_ids',
            403,
            [
                'uid' => $uid,
                'email' => $profile['email'],
                'not_admin' => true,
                'code' => 'not_admin',
            ]
        );
    }

    if ($action === 'session') {
        $release = admin_site_release($siteRoot);
        admin_http_emit([
            'ok' => true,
            'admin' => true,
            'uid' => $uid,
            'email' => $profile['email'],
            'nickname' => $profile['nickname'],
            'csrf' => $sessionCsrf,
            'current_version' => $release['version'],
            'released' => $release['released'],
            'published_on' => $release['released'],
            'php_version' => PHP_VERSION,
            'zip' => class_exists('ZipArchive'),
            'sodium' => function_exists('sodium_crypto_sign_verify_detached'),
            'max_upload_mb' => admin_max_upload_mb(),
            'origin' => $c['origin'],
        ]);
    }

    if ($isMultipart) {
        $file = $_FILES['package'] ?? null;
        if (
            !is_array($file)
            || !isset($file['error'], $file['tmp_name'], $file['name'])
            || is_array($file['error']) || is_array($file['tmp_name']) || is_array($file['name'])
        ) {
            admin_http_emit_error('请选择一个更新包文件', 400, ['code' => 'upload_missing']);
        }
        $uploadError = (int)$file['error'];
        if ($uploadError === UPLOAD_ERR_INI_SIZE || $uploadError === UPLOAD_ERR_FORM_SIZE) {
            admin_http_emit_error('更新包超过服务器允许的上传大小', 413, ['code' => 'upload_too_large']);
        }
        if ($uploadError === UPLOAD_ERR_NO_FILE) {
            admin_http_emit_error('请选择更新包文件', 400, ['code' => 'upload_missing']);
        }
        if ($uploadError === UPLOAD_ERR_PARTIAL) {
            admin_http_emit_error('更新包上传不完整，请重新上传', 400, ['code' => 'upload_partial']);
        }
        if ($uploadError !== UPLOAD_ERR_OK) {
            admin_http_emit_error('更新包上传失败，请重试或检查服务器上传限制', 400, ['code' => 'upload_failed']);
        }
        $tmpName = $file['tmp_name'];
        $originalName = $file['name'];
        if (!is_string($tmpName) || $tmpName === '' || !is_string($originalName) || !is_uploaded_file($tmpName)) {
            admin_http_emit_error('更新包上传失败，请重试', 400, ['code' => 'upload_failed']);
        }
        clearstatcache(true, $tmpName);
        $fileSize = @filesize($tmpName);
        if ($fileSize === false) {
            admin_http_emit_error('更新包上传失败，请重试', 400, ['code' => 'upload_failed']);
        }
        if ($fileSize > ADMIN_LIB_UPDATE_ARCHIVE_BYTES) {
            admin_http_emit_error('更新包不能超过 20 MiB', 413, ['code' => 'package_too_large']);
        }
        if ($fileSize > admin_upload_limit_bytes()) {
            admin_http_emit_error('更新包超过服务器允许的上传大小', 413, ['code' => 'upload_too_large']);
        }
        $package = admin_update_upload($siteRoot, $tmpName, $originalName);
        admin_http_emit(['ok' => true, 'package' => $package]);
    }

    switch ($action) {
        case 'backups_list':
            $result = admin_backup_list($siteRoot);
            admin_http_emit([
                'ok' => true,
                'backups' => $result['backups'],
                'storage_writable' => $result['storage_writable'],
            ]);

        case 'backup_create':
            $backup = admin_backup_create($siteRoot, $db, 'manual');
            admin_http_emit(['ok' => true, 'backup' => $backup]);

        case 'backup_download':
            $name = admin_http_input_string($in, 'name', 255);
            $resolved = admin_backup_path($siteRoot, $name);
            $handle = @fopen($resolved['path'], 'rb');
            if ($handle === false) {
                throw new AdminError('无法读取备份文件', 500, null, 'backup_read_failed');
            }
            $stat = fstat($handle);
            $length = (is_array($stat) && isset($stat['size'])) ? (int)$stat['size'] : $resolved['size'];
            while (ob_get_level() > 0) {
                @ob_end_clean();
            }
            if (session_status() === PHP_SESSION_ACTIVE) {
                session_write_close();
            }
            header('Content-Type: application/octet-stream');
            header('Content-Disposition: attachment; filename="' . $resolved['name'] . '"');
            header('Content-Length: ' . $length);
            header('Cache-Control: no-store, no-cache, must-revalidate, max-age=0');
            header('X-Content-Type-Options: nosniff');
            if (@fpassthru($handle) === false) {
                error_log('ClassDuty admin backup download stream interrupted');
            }
            @fclose($handle);
            exit;

        case 'backup_restore':
            $name = admin_http_input_string($in, 'name', 255);
            $confirm = admin_http_input_string($in, 'confirm', 64);
            $result = admin_backup_restore($siteRoot, $db, $name, $confirm);
            // 兼容前端同时从根对象或 restored 对象读取结果：两处都提供 safety_backup / note。
            $result['restored']['note'] = $result['note'];
            $payload = ['ok' => true] + $result;
            $payload['safety_backup'] = $result['restored']['safety_backup'];
            admin_http_emit($payload);

        case 'backup_delete':
            $name = admin_http_input_string($in, 'name', 255);
            admin_backup_delete($siteRoot, $name);
            admin_http_emit(['ok' => true]);

        case 'updates_list':
            $result = admin_updates_list($siteRoot);
            admin_http_emit(['ok' => true] + $result);

        case 'update_discard':
            $id = admin_http_input_string($in, 'id', 40);
            admin_update_discard($siteRoot, $id);
            admin_http_emit(['ok' => true]);

        case 'update_apply':
            $id = admin_http_input_string($in, 'id', 40);
            $confirm = admin_http_input_string($in, 'confirm', 64);
            $result = admin_update_apply($siteRoot, $db, $id, $confirm, $profile['email']);
            admin_http_emit(['ok' => true] + $result);

        default:
            throw new AdminError('未知操作', 400, null, 'unknown_action');
    }
} catch (AdminError $e) {
    if ($e->getHttpStatus() >= 500) {
        error_log('ClassDuty admin AdminError: ' . $e->getMessage() . ' at ' . basename($e->getFile()) . ':' . $e->getLine());
    }
    $payload = ['error' => $e->getMessage()];
    if ($e->getErrorCode() !== null) {
        $payload['code'] = $e->getErrorCode();
    }
    if ($e->getDetails() !== null) {
        $payload['details'] = $e->getDetails();
    }
    admin_http_emit($payload, $e->getHttpStatus());
} catch (Throwable $e) {
    error_log('ClassDuty admin unhandled: ' . get_class($e) . ' at ' . basename($e->getFile()) . ':' . $e->getLine() . ' ' . $e->getMessage());
    admin_http_emit(['error' => '服务暂时不可用，请稍后重试', 'code' => 'internal_error'], 500);
}
