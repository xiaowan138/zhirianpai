<?php
declare(strict_types=1);

/*
 * 值日安排网站站长后台：无输出、无会话启动的纯函数库。
 *
 * 备份与待处理更新只写入站点根目录下的 storage/（public 之外）。
 * 数据库结构按本站 schema.sql 设计（MySQL/MariaDB，PDO）。
 */

const ADMIN_LIB_BACKUP_FORMAT = 'classduty-site-backup-v1';
const ADMIN_LIB_UPDATE_FORMAT = 'classduty-site-update-v1';
const ADMIN_LIB_UPDATE_ARCHIVE_BYTES = 20971520;
const ADMIN_LIB_UPDATE_ENTRY_BYTES = 5242880;
const ADMIN_LIB_UPDATE_EXTRACTED_BYTES = 20971520;
const ADMIN_LIB_UPDATE_MAX_FILES = 500;
const ADMIN_LIB_HISTORY_LIMIT = 50;
const ADMIN_LIB_AUTO_BACKUP_KEEP = 10;

final class AdminError extends RuntimeException
{
    private int $httpStatus;
    private ?array $details;
    private ?string $errorCode;

    public function __construct(
        string $message,
        int $httpStatus = 400,
        ?array $details = null,
        ?string $errorCode = null
    ) {
        parent::__construct($message, 0);
        $this->httpStatus = ($httpStatus >= 400 && $httpStatus <= 599) ? $httpStatus : 400;
        $this->details = $details;
        $this->errorCode = $errorCode;
    }

    public function getHttpStatus(): int
    {
        return $this->httpStatus;
    }

    public function getDetails(): ?array
    {
        return $this->details;
    }

    public function getErrorCode(): ?string
    {
        return $this->errorCode;
    }
}

function admin_json_encode(mixed $value): string
{
    try {
        return json_encode(
            $value,
            JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR
        );
    } catch (JsonException $e) {
        error_log('ClassDuty admin json encode failed: ' . $e->getMessage());
        throw new AdminError('生成数据失败：内容包含无法编码的字符', 500, null, 'json_encode_failed');
    }
}

function admin_is_valid_version(mixed $version): bool
{
    return is_string($version)
        && strlen($version) <= 40
        && preg_match('/^\d+\.\d+\.\d+(?:\.\d+)?$/D', $version) === 1;
}

function admin_is_valid_date(mixed $date): bool
{
    if (!is_string($date) || preg_match('/^(\d{4})-(\d{2})-(\d{2})$/D', $date, $m) !== 1) {
        return false;
    }
    return checkdate((int)$m[2], (int)$m[3], (int)$m[1]);
}

/**
 * 严格 base64（标准字母表、完整四字节分组、标准填充），并验证可逆。
 */
function admin_base64_decode_strict(string $encoded, string $label = '数据'): string
{
    if (preg_match('/^(?:[A-Za-z0-9+\/]{4})*(?:[A-Za-z0-9+\/]{2}==|[A-Za-z0-9+\/]{3}=)?$/D', $encoded) !== 1) {
        throw new AdminError($label . '不是有效的 base64 编码', 400, null, 'invalid_base64');
    }
    $decoded = base64_decode($encoded, true);
    if ($decoded === false || base64_encode($decoded) !== $encoded) {
        throw new AdminError($label . '不是有效的 base64 编码', 400, null, 'invalid_base64');
    }
    return $decoded;
}

function admin_ini_bytes(string $value): int
{
    $value = trim($value);
    if ($value === '' || preg_match('/^(\d+)\s*([kKmMgG]?)$/D', $value, $m) !== 1) {
        return 0; // 0 表示未限制或无法识别
    }
    $number = (int)$m[1];
    $multiplier = match (strtolower($m[2])) {
        'k' => 1024,
        'm' => 1048576,
        'g' => 1073741824,
        default => 1,
    };
    if ($number > intdiv(PHP_INT_MAX, $multiplier)) {
        return PHP_INT_MAX;
    }
    return $number * $multiplier;
}

/**
 * 实际单个上传文件上限：20 MiB 与 php.ini 的 upload_max_filesize/post_max_size 取较小值。
 * 返回值始终大于 0；post_max_size 还包含 multipart 开销，由 HTTP 层另行检查。
 */
function admin_upload_limit_bytes(): int
{
    $limit = ADMIN_LIB_UPDATE_ARCHIVE_BYTES;
    $uploadMax = admin_ini_bytes((string)ini_get('upload_max_filesize'));
    if ($uploadMax > 0) {
        $limit = min($limit, $uploadMax);
    }
    $postMax = admin_ini_bytes((string)ini_get('post_max_size'));
    if ($postMax > 0) {
        $limit = min($limit, $postMax);
    }
    return max(1, $limit);
}

function admin_max_upload_mb(): int
{
    return intdiv(admin_upload_limit_bytes(), 1048576);
}

function admin_text_length(string $value): int
{
    if (function_exists('mb_strlen')) {
        return mb_strlen($value, 'UTF-8');
    }
    if (preg_match('//u', $value) === 1) {
        $parts = preg_split('//u', $value, -1, PREG_SPLIT_NO_EMPTY);
        return is_array($parts) ? count($parts) : strlen($value);
    }
    return strlen($value);
}

function admin_text_slice(string $value, int $max): string
{
    if (function_exists('mb_substr')) {
        return mb_substr($value, 0, $max, 'UTF-8');
    }
    if (preg_match('//u', $value) === 1) {
        $parts = preg_split('//u', $value, -1, PREG_SPLIT_NO_EMPTY);
        return implode('', array_slice(is_array($parts) ? $parts : [], 0, $max));
    }
    return substr($value, 0, $max);
}

function admin_path_join(string $base, string $relative = ''): string
{
    if ($relative === '') {
        return $base;
    }
    return rtrim($base, '/\\') . DIRECTORY_SEPARATOR . str_replace('/', DIRECTORY_SEPARATOR, $relative);
}

function admin_path_is_inside(string $path, string $root): bool
{
    $prefix = rtrim($root, '/\\') . DIRECTORY_SEPARATOR;
    return $path === $root || str_starts_with($path, $prefix);
}

function admin_is_safe_identifier(string $name): bool
{
    return $name !== ''
        && strlen($name) <= 64
        && preg_match('/^[A-Za-z0-9_]+$/D', $name) === 1;
}

function admin_site_root(string $siteRoot): string
{
    $root = realpath($siteRoot);
    if ($root === false || !is_dir($root)) {
        throw new AdminError('站点目录不可用，请检查部署路径', 500, null, 'site_root_invalid');
    }
    return $root;
}

/**
 * 创建并收紧 storage 及其子目录。任何一级是符号链接或真实路径逃出站点根目录都拒绝。
 */
function admin_storage_ensure_private_dir(string $path, string $root): string
{
    if (is_link($path)) {
        throw new AdminError('后台存储目录不安全，请联系服务器管理员', 500, null, 'unsafe_storage');
    }
    if (!file_exists($path)) {
        if (!@mkdir($path, 0700) && !is_dir($path)) {
            throw new AdminError('无法创建后台存储目录，请检查站点目录权限', 500, null, 'storage_unavailable');
        }
    }
    if (is_link($path) || !is_dir($path)) {
        throw new AdminError('后台存储目录不安全，请联系服务器管理员', 500, null, 'unsafe_storage');
    }
    $real = realpath($path);
    // realpath 必须与词法路径完全一致，避免 Windows junction 等 is_link 不一定识别的重解析点
    // 把 storage 指到站点根内的其它目录（尤其 public/）。
    if ($real === false || $real !== $path || !admin_path_is_inside($real, $root) || $real === $root) {
        throw new AdminError('后台存储目录不安全，请联系服务器管理员', 500, null, 'unsafe_storage');
    }
    @chmod($real, 0700);
    return $real;
}

/**
 * @return array{root:string,storage:string,backups:string,updates:string,pending:string,staging:string}
 */
function admin_storage_prepare(string $siteRoot): array
{
    $root = admin_site_root($siteRoot);
    $storage = admin_storage_ensure_private_dir(admin_path_join($root, 'storage'), $root);
    $backups = admin_storage_ensure_private_dir(admin_path_join($storage, 'backups'), $root);
    $updates = admin_storage_ensure_private_dir(admin_path_join($storage, 'updates'), $root);
    $pending = admin_storage_ensure_private_dir(admin_path_join($updates, 'pending'), $root);
    $staging = admin_storage_ensure_private_dir(admin_path_join($storage, 'staging'), $root);
    return [
        'root' => $root,
        'storage' => $storage,
        'backups' => $backups,
        'updates' => $updates,
        'pending' => $pending,
        'staging' => $staging,
    ];
}

function admin_storage_is_writable(array $paths): bool
{
    foreach (['storage', 'backups', 'updates', 'pending', 'staging'] as $key) {
        if (!isset($paths[$key]) || !is_dir($paths[$key]) || !is_writable($paths[$key])) {
            return false;
        }
    }
    $lock = admin_path_join($paths['storage'], 'admin.lock');
    if (is_link($lock)) {
        return false;
    }
    return !file_exists($lock) || (is_file($lock) && is_writable($lock));
}

/**
 * 用 storage/admin.lock 的非阻塞排他锁串行化写操作；忙时直接报 423。
 */
function admin_with_lock(string $siteRoot, callable $callback): mixed
{
    $paths = admin_storage_prepare($siteRoot);
    $lockPath = admin_path_join($paths['storage'], 'admin.lock');
    if (is_link($lockPath)) {
        throw new AdminError('后台存储目录不安全，请联系服务器管理员', 500, null, 'unsafe_storage');
    }
    $handle = @fopen($lockPath, 'c+');
    if ($handle === false) {
        throw new AdminError('无法创建后台任务锁，请检查 storage 目录权限', 500, null, 'lock_unavailable');
    }
    @chmod($lockPath, 0600);
    try {
        if (!@flock($handle, LOCK_EX | LOCK_NB)) {
            throw new AdminError('另一个后台任务正在运行', 423, null, 'busy');
        }
        try {
            return $callback($paths);
        } finally {
            @flock($handle, LOCK_UN);
        }
    } finally {
        @fclose($handle);
    }
}

/**
 * 临时文件写入 $tmpDir，再 rename 到目标。给站点代码/配置写文件时，$tmpDir 必须位于 storage，
 * 这样公开目录中不会出现备份、更新包或临时文件。
 */
function admin_atomic_write(string $target, string $bytes, int $mode = 0600, ?string $tmpDir = null): void
{
    $dir = $tmpDir ?? dirname($target);
    if (is_link($dir) || !is_dir($dir) || !is_writable($dir)) {
        throw new AdminError('写入文件失败，请检查目录权限', 500, null, 'write_failed');
    }
    $tmp = rtrim($dir, '/\\') . DIRECTORY_SEPARATOR . '.tmp-' . bin2hex(random_bytes(12));
    $handle = @fopen($tmp, 'xb');
    if ($handle === false) {
        throw new AdminError('写入文件失败，请检查目录权限与磁盘空间', 500, null, 'write_failed');
    }
    $done = false;
    try {
        @chmod($tmp, 0600);
        $length = strlen($bytes);
        $offset = 0;
        while ($offset < $length) {
            $n = @fwrite($handle, substr($bytes, $offset));
            if ($n === false || $n === 0) {
                throw new AdminError('写入文件失败，请检查磁盘空间', 500, null, 'write_failed');
            }
            $offset += $n;
        }
        if (!@fflush($handle)) {
            throw new AdminError('写入文件失败，请检查磁盘空间', 500, null, 'write_failed');
        }
        if (function_exists('fsync')) {
            @fsync($handle);
        }
        @fclose($handle);
        $handle = null;
        @chmod($tmp, $mode & 0777);
        if (is_link($target)) {
            throw new AdminError('写入目标不安全，已拒绝覆盖', 500, null, 'write_failed');
        }
        if (!@rename($tmp, $target)) {
            // Windows 上正在执行的入口脚本不能 .tmp rename 覆盖；仅对这一种情况
            // 退回到直接写入当前脚本（仍保留内存中的旧内容用于更新失败回滚）。
            $selfScript = isset($_SERVER['SCRIPT_FILENAME']) && is_string($_SERVER['SCRIPT_FILENAME'])
                ? @realpath($_SERVER['SCRIPT_FILENAME']) : false;
            $targetReal = @realpath($target);
            $runningSelf = PHP_OS_FAMILY === 'Windows' && $selfScript !== false
                && $targetReal !== false && $selfScript === $targetReal;
            $direct = $runningSelf ? @file_put_contents($target, $bytes, LOCK_EX) : false;
            if (!$runningSelf || $direct !== strlen($bytes)) {
                throw new AdminError('写入文件失败，请检查目录权限与磁盘空间', 500, null, 'write_failed');
            }
            @unlink($tmp);
        }
        $done = true;
    } finally {
        if (is_resource($handle)) {
            @fclose($handle);
        }
        if (!$done && (file_exists($tmp) || is_link($tmp))) {
            @unlink($tmp);
        }
    }
}

function admin_site_release(string $siteRoot): array
{
    $root = admin_site_root($siteRoot);
    $file = admin_path_join($root, 'site_release.php');
    if (is_link($file) || !is_file($file)) {
        throw new AdminError('站点版本文件不可用，请检查 site_release.php', 500, null, 'site_release_invalid');
    }
    try {
        $release = (static function (string $__releaseFile): mixed {
            return include $__releaseFile;
        })($file);
    } catch (Throwable $e) {
        error_log('ClassDuty admin site_release include failed: ' . get_class($e) . ' at ' . basename($e->getFile()) . ':' . $e->getLine());
        throw new AdminError('站点版本文件不可用，请检查 site_release.php', 500, null, 'site_release_invalid');
    }
    if (!is_array($release) || !isset($release['version']) || !admin_is_valid_version($release['version'])) {
        throw new AdminError('站点版本文件内容无效，请检查 site_release.php', 500, null, 'site_release_invalid');
    }
    return [
        'version' => $release['version'],
        'released' => (isset($release['released']) && is_string($release['released'])) ? $release['released'] : '',
        'notes' => (isset($release['notes']) && is_string($release['notes'])) ? $release['notes'] : '',
    ];
}

function admin_backup_assert_name(string $name): void
{
    if (preg_match('/^(manual|auto-pre-update|auto-pre-restore)-\d{8}-\d{6}-[a-f0-9]{6}\.cdbackup$/D', $name) !== 1) {
        throw new AdminError('备份文件名不合法', 400, null, 'invalid_backup_name');
    }
}

function admin_backup_resolve_path(array $paths, string $name): string
{
    admin_backup_assert_name($name);
    $file = admin_path_join($paths['backups'], $name);
    if (is_link($file) || !is_file($file)) {
        throw new AdminError('备份不存在或已被删除', 400, null, 'backup_not_found');
    }
    $real = realpath($file);
    $base = realpath($paths['backups']);
    if ($real === false || $base === false || dirname($real) !== $base) {
        throw new AdminError('备份文件路径不安全', 500, null, 'unsafe_backup_path');
    }
    return $real;
}

/**
 * 校验 .cdbackup 文档；返回规范化表数据和已解码文件内容。
 */
function admin_backup_validate_document(array $data): array
{
    if (($data['format'] ?? null) !== ADMIN_LIB_BACKUP_FORMAT) {
        throw new AdminError('备份格式不正确或版本不受支持', 400, null, 'invalid_backup');
    }
    $kind = $data['kind'] ?? null;
    if (!is_string($kind) || !in_array($kind, ['manual', 'auto-pre-update', 'auto-pre-restore'], true)) {
        throw new AdminError('备份类型无效', 400, null, 'invalid_backup');
    }
    $created = $data['created'] ?? null;
    if (
        !is_string($created)
        || preg_match('/^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})$/D', $created, $m) !== 1
        || !checkdate((int)$m[2], (int)$m[3], (int)$m[1])
        || (int)$m[4] > 23 || (int)$m[5] > 59 || (int)$m[6] > 59
    ) {
        throw new AdminError('备份创建时间格式无效', 400, null, 'invalid_backup');
    }
    $siteVersion = $data['site_version'] ?? null;
    if (!admin_is_valid_version($siteVersion)) {
        throw new AdminError('备份中的站点版本无效', 400, null, 'invalid_backup');
    }
    if (!isset($data['database']) || !is_array($data['database']) || !isset($data['database']['tables']) || !is_array($data['database']['tables'])) {
        throw new AdminError('备份缺少数据库内容', 400, null, 'invalid_backup');
    }

    $tables = [];
    foreach ($data['database']['tables'] as $table => $definition) {
        if (!is_string($table) || !admin_is_safe_identifier($table)) {
            throw new AdminError('备份包含不合法的数据库表名', 400, null, 'invalid_backup');
        }
        if (
            !is_array($definition)
            || !isset($definition['columns'], $definition['rows'])
            || !is_array($definition['columns'])
            || !is_array($definition['rows'])
            || !array_is_list($definition['columns'])
            || !array_is_list($definition['rows'])
        ) {
            throw new AdminError('备份中的数据库表结构无效', 400, null, 'invalid_backup');
        }
        $columns = $definition['columns'];
        if ($columns === []) {
            throw new AdminError('备份中的数据库表缺少列定义', 400, null, 'invalid_backup');
        }
        $seenColumns = [];
        foreach ($columns as $column) {
            if (!is_string($column) || !admin_is_safe_identifier($column)) {
                throw new AdminError('备份包含不合法的列名', 400, null, 'invalid_backup');
            }
            if (isset($seenColumns[$column])) {
                throw new AdminError('备份中的列名重复', 400, null, 'invalid_backup');
            }
            $seenColumns[$column] = true;
        }
        $columnCount = count($columns);
        $rows = [];
        foreach ($definition['rows'] as $row) {
            if (!is_array($row) || !array_is_list($row) || count($row) !== $columnCount) {
                throw new AdminError('备份中的数据库行与列数不匹配', 400, null, 'invalid_backup');
            }
            $normalizedRow = [];
            foreach ($row as $value) {
                if ($value !== null && !is_string($value) && !is_int($value) && !is_float($value) && !is_bool($value)) {
                    throw new AdminError('备份中的数据库值类型不受支持', 400, null, 'invalid_backup');
                }
                $normalizedRow[] = $value;
            }
            $rows[] = $normalizedRow;
        }
        $tables[$table] = ['columns' => array_values($columns), 'rows' => $rows];
    }

    if (!isset($data['files']) || !is_array($data['files'])) {
        throw new AdminError('备份缺少站点文件内容', 400, null, 'invalid_backup');
    }
    $files = [];
    foreach ($data['files'] as $relative => $encoded) {
        if (!is_string($relative) || !in_array($relative, ['config.php', 'homepage.json'], true)) {
            throw new AdminError('备份包含不允许恢复的文件路径', 400, null, 'invalid_backup');
        }
        if (!is_string($encoded)) {
            throw new AdminError('备份中的文件内容格式无效', 400, null, 'invalid_backup');
        }
        try {
            $files[$relative] = admin_base64_decode_strict($encoded, '备份文件 ' . $relative);
        } catch (AdminError $e) {
            throw new AdminError('备份中的文件内容不是有效的 base64 编码', 400, null, 'invalid_backup');
        }
    }

    return [
        'format' => ADMIN_LIB_BACKUP_FORMAT,
        'created' => $created,
        'site_version' => $siteVersion,
        'kind' => $kind,
        'tables' => $tables,
        'files' => $files,
    ];
}

function admin_backup_metadata(string $name, array $validated, int $size): array
{
    return [
        'name' => $name,
        'kind' => $validated['kind'],
        'created' => $validated['created'],
        'size' => $size,
        'site_version' => $validated['site_version'],
        'tables' => count($validated['tables']),
        'has_config' => array_key_exists('config.php', $validated['files']),
        'has_homepage' => array_key_exists('homepage.json', $validated['files']),
    ];
}

function admin_backup_decode_file(string $file): array
{
    $raw = @file_get_contents($file);
    if ($raw === false) {
        throw new AdminError('无法读取备份文件', 500, null, 'backup_read_failed');
    }
    try {
        $data = json_decode($raw, true, 64, JSON_THROW_ON_ERROR);
    } catch (JsonException $e) {
        throw new AdminError('备份文件已损坏或不是有效的 JSON', 400, null, 'invalid_backup');
    }
    if (!is_array($data) || ($data !== [] && array_is_list($data))) {
        throw new AdminError('备份文件结构不正确', 400, null, 'invalid_backup');
    }
    return admin_backup_validate_document($data);
}

function admin_db_table_names(PDO $db): array
{
    try {
        $rows = $db->query('SHOW TABLES')->fetchAll(PDO::FETCH_NUM);
    } catch (PDOException $e) {
        error_log('ClassDuty admin SHOW TABLES failed: ' . basename($e->getFile()) . ':' . $e->getLine());
        throw new AdminError('读取当前数据库表失败', 500, null, 'database_read_failed');
    }
    $tables = [];
    foreach ($rows as $row) {
        if (isset($row[0]) && is_string($row[0])) {
            $tables[] = $row[0];
        }
    }
    return $tables;
}

function admin_db_columns(PDO $db, string $table): array
{
    if (!admin_is_safe_identifier($table)) {
        throw new AdminError('数据库表名不受支持', 500, null, 'database_read_failed');
    }
    try {
        $rows = $db->query('SHOW COLUMNS FROM `' . $table . '`')->fetchAll(PDO::FETCH_ASSOC);
    } catch (PDOException $e) {
        error_log('ClassDuty admin SHOW COLUMNS failed: ' . basename($e->getFile()) . ':' . $e->getLine());
        throw new AdminError('读取当前数据库表结构失败', 500, null, 'database_read_failed');
    }
    $columns = [];
    foreach ($rows as $row) {
        $field = $row['Field'] ?? null;
        if (is_string($field)) {
            $columns[] = $field;
        }
    }
    return $columns;
}

/**
 * 创建备份（调用方必须已持有 admin.lock 并传入 admin_storage_prepare 的结果）。
 */
function admin_backup_create_unlocked(string $siteRoot, PDO $db, string $kind, array $paths): array
{
    if (!in_array($kind, ['manual', 'auto-pre-update', 'auto-pre-restore'], true)) {
        throw new AdminError('备份类型不正确', 400, null, 'invalid_backup_kind');
    }
    $root = admin_site_root($siteRoot);
    $release = admin_site_release($root);
    $db->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);

    try {
        $tableNames = admin_db_table_names($db);
        $tables = [];
        foreach ($tableNames as $table) {
            if (!admin_is_safe_identifier($table)) {
                throw new AdminError('数据库中存在不受支持的表名，无法备份', 500, null, 'unsupported_table_name');
            }
            $columns = admin_db_columns($db, $table);
            if ($columns === []) {
                throw new AdminError('数据库表结构为空，无法备份', 500, null, 'backup_database_read_failed');
            }
            foreach ($columns as $column) {
                if (!admin_is_safe_identifier($column)) {
                    throw new AdminError('数据库表包含不受支持的列名，无法备份', 500, null, 'unsupported_column_name');
                }
            }
            $rows = [];
            $statement = $db->query('SELECT * FROM `' . $table . '`');
            $columnCount = count($columns);
            while (($row = $statement->fetch(PDO::FETCH_NUM)) !== false) {
                if (count($row) !== $columnCount) {
                    throw new AdminError('读取数据库行时列数异常，无法备份', 500, null, 'backup_database_read_failed');
                }
                $normalized = [];
                foreach ($row as $value) {
                    if ($value === null) {
                        $normalized[] = null;
                    } elseif (is_string($value)) {
                        $normalized[] = $value;
                    } elseif (is_int($value) || is_float($value)) {
                        $normalized[] = (string)$value;
                    } elseif (is_bool($value)) {
                        $normalized[] = $value ? '1' : '0';
                    } else {
                        throw new AdminError('数据库内容包含无法备份的数据类型', 500, null, 'backup_database_read_failed');
                    }
                }
                $rows[] = $normalized;
            }
            $tables[$table] = ['columns' => $columns, 'rows' => $rows];
        }
    } catch (AdminError $e) {
        throw $e;
    } catch (PDOException $e) {
        error_log('ClassDuty admin backup database read failed: ' . basename($e->getFile()) . ':' . $e->getLine());
        throw new AdminError('读取数据库内容失败，未创建备份', 500, null, 'backup_database_read_failed');
    }

    $files = [];
    $filesForJson = [];
    foreach (['config.php', 'homepage.json'] as $relative) {
        $file = admin_path_join($root, $relative);
        if (is_file($file)) {
            $bytes = @file_get_contents($file);
            if ($bytes === false) {
                throw new AdminError('读取站点文件失败，未创建备份', 500, null, 'backup_file_read_failed');
            }
            $files[$relative] = $bytes;
            $filesForJson[$relative] = base64_encode($bytes);
        }
    }

    $now = time();
    $created = date('Y-m-d H:i:s', $now);
    $timestamp = date('Ymd-His', $now);
    $data = [
        'format' => ADMIN_LIB_BACKUP_FORMAT,
        'created' => $created,
        'site_version' => $release['version'],
        'kind' => $kind,
        'database' => ['tables' => (object)$tables],
        'files' => (object)$filesForJson,
    ];
    try {
        $json = json_encode(
            $data,
            JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR
        );
    } catch (JsonException $e) {
        throw new AdminError('生成备份数据失败，数据库内容可能包含无法编码的字符', 500, null, 'backup_encode_failed');
    }

    $name = null;
    $backupPath = null;
    for ($attempt = 0; $attempt < 10; $attempt++) {
        $candidate = $kind . '-' . $timestamp . '-' . bin2hex(random_bytes(3)) . '.cdbackup';
        $candidatePath = admin_path_join($paths['backups'], $candidate);
        if (!file_exists($candidatePath) && !is_link($candidatePath)) {
            $name = $candidate;
            $backupPath = $candidatePath;
            break;
        }
    }
    if ($name === null || $backupPath === null) {
        throw new AdminError('无法生成唯一备份文件名，请重试', 500, null, 'backup_create_failed');
    }
    admin_atomic_write($backupPath, $json, 0600, $paths['backups']);

    $metadata = admin_backup_metadata(
        $name,
        [
            'kind' => $kind,
            'created' => $created,
            'site_version' => $release['version'],
            'tables' => $tables,
            'files' => $files,
        ],
        strlen($json)
    );
    if ($kind !== 'manual') {
        admin_backup_prune_auto($paths, $name);
    }
    return $metadata;
}

function admin_backup_create(string $siteRoot, PDO $db, string $kind = 'manual'): array
{
    if (!in_array($kind, ['manual', 'auto-pre-update', 'auto-pre-restore'], true)) {
        throw new AdminError('备份类型不正确', 400, null, 'invalid_backup_kind');
    }
    return admin_with_lock($siteRoot, static function (array $paths) use ($siteRoot, $db, $kind): array {
        return admin_backup_create_unlocked($siteRoot, $db, $kind, $paths);
    });
}

/**
 * 自动备份只保留最新 10 个；手动的永不自动删除。清理失败不影响新备份已经生成的事实。
 * $protectName 确保刚生成的备份不会因同一秒内时间戳相同、排序随机后缀而误删。
 */
function admin_backup_prune_auto(array $paths, ?string $protectName = null): void
{
    $entries = @scandir($paths['backups']);
    if (!is_array($entries)) {
        error_log('ClassDuty admin: unable to scan backups for pruning');
        return;
    }
    $auto = [];
    foreach ($entries as $entry) {
        if (preg_match('/^auto-pre-(?:update|restore)-(\d{8})-(\d{6})-[a-f0-9]{6}\.cdbackup$/D', $entry, $m) !== 1) {
            continue;
        }
        $file = admin_path_join($paths['backups'], $entry);
        if (is_link($file) || !is_file($file)) {
            continue;
        }
        $auto[] = ['name' => $entry, 'key' => $m[1] . $m[2]];
    }
    usort($auto, static function (array $a, array $b): int {
        return strcmp($b['key'], $a['key']) ?: strcmp($b['name'], $a['name']);
    });
    $keep = [];
    if ($protectName !== null) {
        $keep[$protectName] = true;
    }
    foreach ($auto as $candidate) {
        if (count($keep) >= ADMIN_LIB_AUTO_BACKUP_KEEP) {
            break;
        }
        $keep[$candidate['name']] = true;
    }
    foreach ($auto as $old) {
        if (isset($keep[$old['name']])) {
            continue;
        }
        $file = admin_path_join($paths['backups'], $old['name']);
        if (is_link($file) || is_file($file)) {
            if (!@unlink($file)) {
                error_log('ClassDuty admin: unable to prune old auto backup ' . $old['name']);
            }
        }
    }
}

function admin_backup_list(string $siteRoot): array
{
    $writable = false;
    $dir = null;
    try {
        $paths = admin_storage_prepare($siteRoot);
        $writable = admin_storage_is_writable($paths);
        $dir = $paths['backups'];
    } catch (AdminError $e) {
        // 只读/不可创建 storage 时仍尽量列出已有备份。
        $root = @realpath($siteRoot);
        if ($root !== false) {
            $storage = admin_path_join($root, 'storage');
            $candidate = admin_path_join($storage, 'backups');
            if (!is_link($storage) && is_dir($storage) && !is_link($candidate) && is_dir($candidate)) {
                $dir = $candidate;
            }
        }
    }

    $backups = [];
    if ($dir !== null) {
        $entries = @scandir($dir);
        if (is_array($entries)) {
            foreach ($entries as $name) {
                try {
                    admin_backup_assert_name($name);
                } catch (AdminError $e) {
                    continue;
                }
                $file = admin_path_join($dir, $name);
                if (is_link($file) || !is_file($file)) {
                    continue;
                }
                $size = @filesize($file);
                if ($size === false) {
                    continue;
                }
                try {
                    $validated = admin_backup_decode_file($file);
                } catch (Throwable $e) {
                    error_log('ClassDuty admin: skip invalid backup ' . $name);
                    continue;
                }
                $backups[] = admin_backup_metadata($name, $validated, $size);
            }
        }
    }
    usort($backups, static function (array $a, array $b): int {
        $keyA = preg_replace('/^.*-(\d{8})-(\d{6})-[a-f0-9]{6}\.cdbackup$/D', '$1$2', $a['name']);
        $keyB = preg_replace('/^.*-(\d{8})-(\d{6})-[a-f0-9]{6}\.cdbackup$/D', '$1$2', $b['name']);
        return strcmp((string)$keyB, (string)$keyA) ?: strcmp($a['name'], $b['name']);
    });
    return ['backups' => $backups, 'storage_writable' => $writable];
}

function admin_backup_delete(string $siteRoot, string $name): void
{
    admin_backup_assert_name($name);
    admin_with_lock($siteRoot, static function (array $paths) use ($name): void {
        $file = admin_backup_resolve_path($paths, $name);
        if (!@unlink($file)) {
            throw new AdminError('删除备份失败，请检查存储目录权限', 500, null, 'backup_delete_failed');
        }
    });
}

function admin_backup_path(string $siteRoot, string $name): array
{
    $paths = admin_storage_prepare($siteRoot);
    $file = admin_backup_resolve_path($paths, $name);
    $size = @filesize($file);
    if ($size === false) {
        throw new AdminError('无法读取备份文件', 500, null, 'backup_read_failed');
    }
    return ['name' => $name, 'path' => $file, 'size' => $size];
}

/**
 * 记录恢复前站点文件的状态（存在与否、旧字节、权限），供文件写失败/提交失败时回滚。
 */
function admin_capture_site_file_state(string $path): array
{
    if (is_link($path)) {
        throw new AdminError('站点文件路径不安全，无法恢复', 409, null, 'unsafe_target');
    }
    if (!file_exists($path)) {
        return ['exists' => false, 'bytes' => null, 'mode' => null];
    }
    if (!is_file($path)) {
        throw new AdminError('站点文件路径被目录占用，无法恢复', 409, null, 'unsafe_target');
    }
    $bytes = @file_get_contents($path);
    if ($bytes === false) {
        throw new AdminError('读取现有站点文件失败，未执行恢复', 500, null, 'restore_failed');
    }
    $perms = @fileperms($path);
    $mode = $perms !== false ? ($perms & 0777) : 0600;
    return ['exists' => true, 'bytes' => $bytes, 'mode' => $mode];
}

function admin_restore_site_file_state(string $path, array $state, string $stagingDir): void
{
    if (!empty($state['exists'])) {
        admin_atomic_write(
            $path,
            (string)($state['bytes'] ?? ''),
            isset($state['mode']) ? ((int)$state['mode'] & 0777) : 0600,
            $stagingDir
        );
        return;
    }
    if (is_link($path)) {
        throw new AdminError('回滚目标路径不安全', 500, null, 'rollback_failed');
    }
    if (file_exists($path)) {
        if (!is_file($path) || !@unlink($path)) {
            throw new AdminError('回滚删除新文件失败', 500, null, 'rollback_failed');
        }
    }
}

function admin_rollback_backup_files(array $fileStates, array $writtenFiles, string $stagingDir): bool
{
    $ok = true;
    foreach (array_reverse($writtenFiles) as $relative) {
        if (!isset($fileStates[$relative])) {
            $ok = false;
            continue;
        }
        try {
            // 由调用方设置好的 $fileStates[$relative]['path'] 提供绝对目标路径。
            $target = $fileStates[$relative]['path'] ?? null;
            if (!is_string($target) || $target === '') {
                $ok = false;
                continue;
            }
            admin_restore_site_file_state($target, $fileStates[$relative], $stagingDir);
        } catch (Throwable $e) {
            $ok = false;
            error_log('ClassDuty admin: rollback of site file failed: ' . get_class($e));
        }
    }
    return $ok;
}

/**
 * 在持有 admin.lock 的前提下恢复备份。$createSafety=false 供更新失败回滚使用，
 * 避免回滚过程中再生成一个 auto-pre-restore 备份。
 */
function admin_backup_restore_internal(
    string $siteRoot,
    PDO $db,
    array $paths,
    string $name,
    bool $createSafety
): array {
    $root = admin_site_root($siteRoot);
    $db->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);

    $backupFile = admin_backup_resolve_path($paths, $name);
    $validated = admin_backup_decode_file($backupFile);
    $tables = $validated['tables'];

    // 先只校验、不修改：备份中的每个表/列必须存在于当前库；不 DROP/TRUNCATE 未涉及的表。
    $currentTables = array_fill_keys(admin_db_table_names($db), true);
    foreach ($tables as $table => $definition) {
        if (!isset($currentTables[$table])) {
            throw new AdminError('备份包含当前数据库不存在的表，无法恢复', 400, ['table' => $table], 'backup_table_missing');
        }
        $currentColumns = array_fill_keys(admin_db_columns($db, $table), true);
        foreach ($definition['columns'] as $column) {
            if (!isset($currentColumns[$column])) {
                throw new AdminError('备份包含当前数据库表中不存在的列，无法恢复', 400, ['table' => $table, 'column' => $column], 'backup_column_missing');
            }
        }
    }

    $fileStates = [];
    foreach ($validated['files'] as $relative => $bytes) {
        $target = admin_path_join($root, $relative);
        $state = admin_capture_site_file_state($target);
        $state['path'] = $target;
        $fileStates[$relative] = $state;
    }

    $safetyName = null;
    if ($createSafety) {
        $safety = admin_backup_create_unlocked($root, $db, 'auto-pre-restore', $paths);
        $safetyName = $safety['name'];
    }

    $transactionStarted = false;
    $commitAttempted = false;
    $committed = false;
    $fkDisabled = false;
    $writtenFiles = [];
    $rowsRestored = 0;

    try {
        $db->beginTransaction();
        $transactionStarted = true;
        $db->exec('SET FOREIGN_KEY_CHECKS=0');
        $fkDisabled = true;

        foreach ($tables as $table => $definition) {
            $deleted = $db->exec('DELETE FROM `' . $table . '`');
            if ($deleted === false) {
                throw new AdminError('清空待恢复数据表失败', 500, null, 'restore_failed');
            }
            if ($definition['rows'] !== []) {
                $columnSql = implode(', ', array_map(
                    static fn(string $column): string => '`' . $column . '`',
                    $definition['columns']
                ));
                $placeholders = implode(', ', array_fill(0, count($definition['columns']), '?'));
                $statement = $db->prepare(
                    'INSERT INTO `' . $table . '` (' . $columnSql . ') VALUES (' . $placeholders . ')'
                );
                if ($statement === false) {
                    throw new AdminError('准备恢复数据表失败', 500, null, 'restore_failed');
                }
                foreach ($definition['rows'] as $row) {
                    foreach ($row as $index => $value) {
                        if ($value === null) {
                            $statement->bindValue($index + 1, null, PDO::PARAM_NULL);
                        } else {
                            if (is_bool($value)) {
                                $value = $value ? '1' : '0';
                            } else {
                                $value = (string)$value;
                            }
                            $statement->bindValue($index + 1, $value, PDO::PARAM_STR);
                        }
                    }
                    if (!$statement->execute()) {
                        throw new AdminError('恢复数据行失败', 500, null, 'restore_failed');
                    }
                    $rowsRestored++;
                }
                $statement->closeCursor();
            }
        }

        // 先临时恢复文件，再提交数据库；提交失败时文件仍可被恢复成旧内容。
        foreach ($validated['files'] as $relative => $bytes) {
            $target = $root . DIRECTORY_SEPARATOR . str_replace('/', DIRECTORY_SEPARATOR, $relative);
            $mode = (!empty($fileStates[$relative]['exists']) && $fileStates[$relative]['mode'] !== null)
                ? ((int)$fileStates[$relative]['mode'] & 0777)
                : ($relative === 'config.php' ? 0600 : 0644);
            admin_atomic_write($target, $bytes, $mode, $paths['staging']);
            $writtenFiles[] = $relative;
        }

        $commitAttempted = true;
        $db->commit();
        $committed = true;
    } catch (Throwable $e) {
        $dbRollbackOk = true;
        if ($transactionStarted && !$committed) {
            if ($db->inTransaction()) {
                try {
                    $db->rollBack();
                } catch (Throwable $rollbackError) {
                    $dbRollbackOk = false;
                    error_log('ClassDuty admin restore DB rollback failed: ' . get_class($rollbackError) . ' at ' . basename($rollbackError->getFile()) . ':' . $rollbackError->getLine());
                }
            } elseif ($commitAttempted) {
                // commit 抛错且事务已不活跃，无法确认数据库状态。
                $dbRollbackOk = false;
            }
        }
        $fileRollbackOk = admin_rollback_backup_files($fileStates, $writtenFiles, $paths['staging']);
        if (!($e instanceof AdminError)) {
            error_log('ClassDuty admin backup restore failed: ' . get_class($e) . ' at ' . basename($e->getFile()) . ':' . $e->getLine() . ' ' . $e->getMessage());
        } elseif ($e->getHttpStatus() >= 500) {
            error_log('ClassDuty admin backup restore failed: ' . $e->getMessage());
        }
        $rolledBack = $dbRollbackOk && $fileRollbackOk;
        $message = $rolledBack
            ? '恢复备份失败，本次数据库与站点文件更改已撤销'
            : '恢复备份失败，且未能完整撤销本次更改，请立即检查服务器日志并人工恢复';
        $details = ['rolled_back' => $rolledBack, 'stage' => 'restore'];
        if ($e instanceof AdminError) {
            $details['cause'] = $e->getMessage();
        }
        throw new AdminError($message, 500, $details, 'backup_restore_failed');
    } finally {
        if ($fkDisabled) {
            try {
                $db->exec('SET FOREIGN_KEY_CHECKS=1');
            } catch (Throwable $e) {
                error_log('ClassDuty admin: failed to re-enable FOREIGN_KEY_CHECKS: ' . get_class($e));
            }
        }
    }

    $fileNames = array_keys($validated['files']);
    $tableNames = array_keys($tables);
    $restored = [
        'tables' => count($tables),
        'rows' => $rowsRestored,
        'files' => count($fileNames),
        'file_names' => $fileNames,
        'table_names' => $tableNames,
        'safety_backup' => $safetyName,
        'name' => $name,
    ];
    $note = '已恢复数据库、config.php 与 homepage.json（存在才恢复）。恢复 config.php 可能改变站点域名、密钥、admin_ids 或数据库连接信息；当前或之后的登录会话可能失效，请重新登录。若站点无法访问，请检查 config.php 与数据库连接。';
    return ['restored' => $restored, 'note' => $note];
}

function admin_backup_restore(string $siteRoot, PDO $db, string $name, string $confirm): array
{
    admin_backup_assert_name($name);
    if ($confirm !== '恢复') {
        throw new AdminError('请输入“恢复”确认恢复备份', 400, null, 'confirmation_required');
    }
    return admin_with_lock($siteRoot, static function (array $paths) use ($siteRoot, $db, $name): array {
        return admin_backup_restore_internal($siteRoot, $db, $paths, $name, true);
    });
}

function admin_update_assert_id(string $id): void
{
    if (preg_match('/^[a-f0-9]{16}$/D', $id) !== 1) {
        throw new AdminError('待处理更新包标识不合法', 400, null, 'invalid_update_id');
    }
}

function admin_update_sanitize_filename(string $name): string
{
    $name = str_replace('\\', '/', $name);
    $slash = strrpos($name, '/');
    if ($slash !== false) {
        $name = substr($name, $slash + 1);
    }
    if (preg_match('//u', $name) !== 1) {
        $name = 'update-package.zip';
    }
    $clean = preg_replace('/[\x00-\x1F\x7F]/u', '', $name);
    if (is_string($clean)) {
        $name = $clean;
    }
    $name = trim(admin_text_slice(trim($name), 120));
    if ($name === '' || $name === '.' || $name === '..') {
        $name = 'update-package.zip';
    }
    return $name;
}

/**
 * 更新包路径白名单；$type 为 file 或 migration。
 */
function admin_update_path_allowed(string $path, string $type): bool
{
    if ($path === '' || strlen($path) > 1024) {
        return false;
    }
    if (preg_match('/^[A-Za-z0-9._\/-]+$/D', $path) !== 1) {
        return false;
    }
    if ($path[0] === '/' || str_contains($path, '\\')) {
        return false;
    }
    $segments = explode('/', $path);
    foreach ($segments as $segment) {
        if ($segment === '' || $segment === '.' || $segment === '..') {
            return false;
        }
        if (strtolower($segment) === 'config.php') {
            return false; // 任何位置都不允许 config.php
        }
    }

    if ($type === 'migration') {
        return preg_match('/^migrations\/[A-Za-z0-9._-]+\.sql$/D', $path) === 1;
    }
    if ($type !== 'file') {
        return false;
    }

    if (str_starts_with($path, 'public/')) {
        $rest = substr($path, 7);
        if ($rest === '') {
            return false;
        }
        foreach (explode('/', $rest) as $segment) {
            if ($segment[0] === '.') {
                return false; // public 下禁止 dotfile / 隐藏目录
            }
        }
        if (strtolower(basename($path)) === '.htaccess') {
            return false;
        }
        if (preg_match('/\.([a-z0-9]+)$/D', $path, $m) !== 1) {
            return false;
        }
        return in_array($m[1], [
            'php', 'html', 'css', 'js', 'svg', 'png', 'jpg', 'jpeg',
            'webp', 'ico', 'woff2', 'json', 'txt',
        ], true);
    }

    if (str_starts_with($path, 'migrations/')) {
        return false;
    }
    $rootFiles = [
        'admin.php', 'admin_lib.php', 'devices.php', 'verify.php', 'homepage.json',
        'site_release.php', 'update_pubkey.php', 'config.example.php', 'schema.sql',
    ];
    if (in_array($path, $rootFiles, true)) {
        return true;
    }
    return preg_match('/^upgrade-[A-Za-z0-9._-]+\.sql$/D', $path) === 1;
}

function admin_update_public_key(string $siteRoot): string
{
    $root = admin_site_root($siteRoot);
    $file = admin_path_join($root, 'update_pubkey.php');
    if (is_link($file) || !is_file($file)) {
        throw new AdminError('站点缺少更新验签公钥，无法校验更新包', 500, null, 'public_key_missing');
    }
    try {
        $encoded = (static function (string $__pubKeyFile): mixed {
            return include $__pubKeyFile;
        })($file);
    } catch (Throwable $e) {
        error_log('ClassDuty admin update_pubkey include failed: ' . get_class($e) . ' at ' . basename($e->getFile()) . ':' . $e->getLine());
        throw new AdminError('更新验签公钥不可用，无法校验更新包', 500, null, 'public_key_invalid');
    }
    if (!is_string($encoded)) {
        throw new AdminError('更新验签公钥格式不正确，无法校验更新包', 500, null, 'public_key_invalid');
    }
    try {
        $raw = admin_base64_decode_strict(trim($encoded), '更新公钥');
    } catch (AdminError $e) {
        throw new AdminError('更新验签公钥格式不正确，无法校验更新包', 500, null, 'public_key_invalid');
    }
    if (strlen($raw) !== 32) {
        throw new AdminError('更新验签公钥长度不正确，无法校验更新包', 500, null, 'public_key_invalid');
    }
    return $raw;
}

/**
 * 读出 ZIP 的所有非目录条目，并在解压前应用大小、数量和总量上限。
 * 绝对上限（单文件 5 MiB、总解压 20 MiB、包 20 MiB）使压缩比炸弹无法造成超限解压。
 */
function admin_zip_read_entries(string $zipPath): array
{
    if (!class_exists('ZipArchive')) {
        throw new AdminError('服务器未启用 PHP Zip 扩展，暂时无法校验更新包', 500, null, 'zip_unavailable');
    }
    $fileSize = @filesize($zipPath);
    if ($fileSize === false) {
        throw new AdminError('无法读取更新包文件', 400, null, 'invalid_zip');
    }
    if ($fileSize > ADMIN_LIB_UPDATE_ARCHIVE_BYTES) {
        throw new AdminError('更新包不能超过 20 MiB', 413, null, 'package_too_large');
    }

    $zip = new ZipArchive();
    $opened = $zip->open($zipPath, ZipArchive::CHECKCONS);
    if ($opened !== true) {
        throw new AdminError('更新包不是有效的 ZIP 文件', 400, null, 'invalid_zip');
    }

    $entries = [];
    $totalUncompressed = 0;
    try {
        $numFiles = $zip->numFiles;
        if (!is_int($numFiles) || $numFiles < 0) {
            throw new AdminError('更新包目录无法读取', 400, null, 'invalid_zip');
        }
        if ($numFiles > 2000) {
            throw new AdminError('更新包内的 ZIP 条目数量过多', 400, null, 'too_many_zip_entries');
        }
        for ($i = 0; $i < $numFiles; $i++) {
            $stat = $zip->statIndex($i, ZipArchive::FL_UNCHANGED);
            if (!is_array($stat) || !isset($stat['name']) || !is_string($stat['name'])) {
                throw new AdminError('更新包目录条目损坏', 400, null, 'invalid_zip');
            }
            $name = $stat['name'];
            if ($name !== '' && str_ends_with($name, '/')) {
                continue; // 忽略目录条目；本程序从不直接解压 ZIP 到磁盘
            }
            if ($name === '') {
                throw new AdminError('更新包包含空文件名条目', 400, null, 'invalid_zip');
            }
            if (isset($entries[$name])) {
                throw new AdminError('更新包内存在重复条目', 400, null, 'duplicate_zip_entry');
            }
            $entrySize = $stat['size'] ?? null;
            if (!is_int($entrySize) || $entrySize < 0) {
                throw new AdminError('更新包条目大小信息损坏', 400, null, 'invalid_zip');
            }
            if ($entrySize > ADMIN_LIB_UPDATE_ENTRY_BYTES) {
                throw new AdminError('更新包内单个文件不能超过 5 MiB', 413, null, 'package_entry_too_large');
            }
            $totalUncompressed += $entrySize;
            if ($totalUncompressed > ADMIN_LIB_UPDATE_EXTRACTED_BYTES) {
                throw new AdminError('更新包解压后的总大小超过 20 MiB 上限', 413, null, 'package_uncompressed_too_large');
            }
            if (count($entries) >= ADMIN_LIB_UPDATE_MAX_FILES + 1) {
                throw new AdminError('更新包内文件数量超过上限', 400, null, 'too_many_zip_entries');
            }
            $content = $zip->getFromIndex($i, $entrySize + 1, ZipArchive::FL_UNCHANGED);
            if ($content === false) {
                throw new AdminError('更新包内存在无法读取或已加密的条目', 400, null, 'zip_read_failed');
            }
            if (strlen($content) !== $entrySize) {
                throw new AdminError('更新包条目大小异常，文件可能已损坏', 400, null, 'zip_size_mismatch');
            }
            $entries[$name] = ['name' => $name, 'size' => $entrySize, 'content' => $content];
        }
    } finally {
        $zip->close();
    }
    return $entries;
}

/**
 * 完整读取并校验更新 ZIP：ZIP 条目集合、manifest 封装、Ed25519 签名、payload、
 * 路径白名单、文件哈希/大小、site_release.php 版本声明。不访问数据库，不写站点。
 */
function admin_update_inspect(string $zipPath, string $siteRoot): array
{
    $root = admin_site_root($siteRoot);
    $entries = admin_zip_read_entries($zipPath);
    if (!isset($entries['manifest.json'])) {
        throw new AdminError('更新包缺少 manifest.json', 400, null, 'manifest_missing');
    }
    try {
        $wrapper = json_decode($entries['manifest.json']['content'], true, 8, JSON_THROW_ON_ERROR);
    } catch (JsonException $e) {
        throw new AdminError('更新包 manifest.json 不是有效的 JSON', 400, null, 'invalid_manifest');
    }
    if (
        !is_array($wrapper)
        || array_is_list($wrapper)
        || count($wrapper) !== 2
        || !isset($wrapper['payload'], $wrapper['signature'])
        || !is_string($wrapper['payload'])
        || !is_string($wrapper['signature'])
    ) {
        throw new AdminError('更新包 manifest.json 格式不正确', 400, null, 'invalid_manifest');
    }
    try {
        $payloadBytes = admin_base64_decode_strict($wrapper['payload'], '更新包 payload');
        $signature = admin_base64_decode_strict($wrapper['signature'], '更新包签名');
    } catch (AdminError $e) {
        throw new AdminError('更新包 manifest.json 的 base64 数据不正确', 400, null, 'invalid_manifest');
    }
    if (strlen($signature) !== 64) {
        throw new AdminError('更新包签名长度不正确', 400, null, 'invalid_signature');
    }
    if (!function_exists('sodium_crypto_sign_verify_detached')) {
        throw new AdminError('服务器未启用 Sodium 扩展，无法校验更新包签名', 500, null, 'sodium_unavailable');
    }
    $publicKey = admin_update_public_key($root);
    try {
        $signatureValid = sodium_crypto_sign_verify_detached($signature, $payloadBytes, $publicKey);
    } catch (Throwable $e) {
        error_log('ClassDuty admin signature verify failed: ' . get_class($e) . ' at ' . basename($e->getFile()) . ':' . $e->getLine());
        $signatureValid = false;
    }
    if ($signatureValid !== true) {
        throw new AdminError('更新包签名校验失败，请确认更新包来自可信发布者', 400, null, 'invalid_signature');
    }

    try {
        $payload = json_decode($payloadBytes, true, 64, JSON_THROW_ON_ERROR);
    } catch (JsonException $e) {
        throw new AdminError('更新包 payload 不是有效的 JSON', 400, null, 'invalid_payload');
    }
    if (!is_array($payload) || array_is_list($payload)) {
        throw new AdminError('更新包 payload 结构不正确', 400, null, 'invalid_payload');
    }
    if (($payload['format'] ?? null) !== ADMIN_LIB_UPDATE_FORMAT) {
        throw new AdminError('更新包格式不受支持', 400, null, 'unsupported_update_format');
    }
    $version = $payload['version'] ?? null;
    if (!admin_is_valid_version($version)) {
        throw new AdminError('更新包版本号格式不正确', 400, null, 'invalid_version');
    }
    $released = $payload['released'] ?? null;
    if (!admin_is_valid_date($released)) {
        throw new AdminError('更新包发布日期格式不正确', 400, null, 'invalid_released');
    }
    $minVersion = $payload['min_version'] ?? null;
    if (!is_string($minVersion) || ($minVersion !== '' && !admin_is_valid_version($minVersion))) {
        throw new AdminError('更新包最低版本要求格式不正确', 400, null, 'invalid_min_version');
    }
    $notes = $payload['notes'] ?? null;
    if (!is_string($notes) || admin_text_length($notes) > 4000) {
        throw new AdminError('更新说明不能超过 4000 个字符', 400, null, 'notes_too_long');
    }
    $fileList = $payload['files'] ?? null;
    $migrationList = $payload['migrations'] ?? null;
    if (
        !is_array($fileList) || !array_is_list($fileList)
        || !is_array($migrationList) || !array_is_list($migrationList)
    ) {
        throw new AdminError('更新包文件清单格式不正确', 400, null, 'invalid_payload');
    }
    if (count($fileList) === 0) {
        throw new AdminError('更新包缺少文件清单', 400, null, 'invalid_payload');
    }
    if (count($fileList) > ADMIN_LIB_UPDATE_MAX_FILES) {
        throw new AdminError('更新包最多只能包含 500 个文件', 400, null, 'too_many_files');
    }
    if (count($migrationList) > ADMIN_LIB_UPDATE_MAX_FILES || count($fileList) + count($migrationList) > ADMIN_LIB_UPDATE_MAX_FILES) {
        throw new AdminError('更新包文件总数不能超过 500', 400, null, 'too_many_files');
    }

    $seenPaths = [];
    $fileSpecs = [];
    $hasSiteRelease = false;
    foreach ($fileList as $item) {
        if (!is_array($item) || array_is_list($item)) {
            throw new AdminError('更新包文件清单条目格式不正确', 400, null, 'invalid_payload');
        }
        $path = $item['path'] ?? null;
        $hash = $item['sha256'] ?? null;
        $size = $item['size'] ?? null;
        if (!is_string($path) || !is_string($hash) || !is_int($size)) {
            throw new AdminError('更新包文件清单条目格式不正确', 400, null, 'invalid_payload');
        }
        if (!admin_update_path_allowed($path, 'file')) {
            throw new AdminError('更新包包含不允许的文件路径', 400, null, 'path_not_allowed');
        }
        if (preg_match('/^[a-fA-F0-9]{64}$/D', $hash) !== 1) {
            throw new AdminError('更新包文件的 sha256 格式不正确：' . $path, 400, null, 'invalid_payload');
        }
        if ($size < 0) {
            throw new AdminError('更新包文件大小不合法：' . $path, 400, null, 'invalid_payload');
        }
        if ($size > ADMIN_LIB_UPDATE_ENTRY_BYTES) {
            throw new AdminError('更新包内单个文件不能超过 5 MiB：' . $path, 413, null, 'package_entry_too_large');
        }
        if (isset($seenPaths[$path])) {
            throw new AdminError('更新包包含重复路径：' . $path, 400, null, 'duplicate_path');
        }
        $seenPaths[$path] = true;
        if ($path === 'site_release.php') {
            $hasSiteRelease = true;
        }
        $fileSpecs[] = ['path' => $path, 'sha256' => strtolower($hash), 'size' => $size];
    }
    if (!$hasSiteRelease) {
        throw new AdminError('更新包 files 必须包含 site_release.php', 400, null, 'missing_site_release');
    }

    $migrationSpecs = [];
    foreach ($migrationList as $item) {
        if (!is_array($item) || array_is_list($item)) {
            throw new AdminError('更新包迁移清单条目格式不正确', 400, null, 'invalid_payload');
        }
        $path = $item['path'] ?? null;
        $hash = $item['sha256'] ?? null;
        $size = $item['size'] ?? null;
        if (!is_string($path) || !is_string($hash) || !is_int($size)) {
            throw new AdminError('更新包迁移清单条目格式不正确', 400, null, 'invalid_payload');
        }
        if (!admin_update_path_allowed($path, 'migration')) {
            throw new AdminError('更新包包含不允许的迁移路径', 400, null, 'path_not_allowed');
        }
        if (preg_match('/^[a-fA-F0-9]{64}$/D', $hash) !== 1) {
            throw new AdminError('更新包迁移文件的 sha256 格式不正确：' . $path, 400, null, 'invalid_payload');
        }
        if ($size < 0) {
            throw new AdminError('更新包迁移文件大小不合法：' . $path, 400, null, 'invalid_payload');
        }
        if ($size > ADMIN_LIB_UPDATE_ENTRY_BYTES) {
            throw new AdminError('更新包内单个迁移文件不能超过 5 MiB：' . $path, 413, null, 'package_entry_too_large');
        }
        if (isset($seenPaths[$path])) {
            throw new AdminError('更新包包含重复路径：' . $path, 400, null, 'duplicate_path');
        }
        $seenPaths[$path] = true;
        $migrationSpecs[] = ['path' => $path, 'sha256' => strtolower($hash), 'size' => $size];
    }

    $expected = ['manifest.json' => true];
    foreach ($fileSpecs as $spec) {
        $expected[$spec['path']] = true;
    }
    foreach ($migrationSpecs as $spec) {
        $expected[$spec['path']] = true;
    }
    foreach ($expected as $entryName => $_) {
        if (!isset($entries[$entryName])) {
            throw new AdminError('更新包缺少清单列出的文件：' . $entryName, 400, null, 'package_incomplete');
        }
    }
    foreach ($entries as $entryName => $_) {
        if (!isset($expected[$entryName])) {
            throw new AdminError('更新包包含清单之外的条目', 400, null, 'unexpected_entry');
        }
    }

    $fileContents = [];
    foreach ($fileSpecs as $spec) {
        $content = $entries[$spec['path']]['content'];
        if (strlen($content) !== $spec['size']) {
            throw new AdminError('更新包文件大小与清单不一致：' . $spec['path'], 400, null, 'package_size_mismatch');
        }
        if (!hash_equals($spec['sha256'], hash('sha256', $content))) {
            throw new AdminError('更新包文件哈希校验失败：' . $spec['path'], 400, null, 'package_hash_mismatch');
        }
        $fileContents[$spec['path']] = $content;
    }
    $migrationContents = [];
    foreach ($migrationSpecs as $spec) {
        $content = $entries[$spec['path']]['content'];
        if (strlen($content) !== $spec['size']) {
            throw new AdminError('更新包迁移文件大小与清单不一致：' . $spec['path'], 400, null, 'package_size_mismatch');
        }
        if (!hash_equals($spec['sha256'], hash('sha256', $content))) {
            throw new AdminError('更新包迁移文件哈希校验失败：' . $spec['path'], 400, null, 'package_hash_mismatch');
        }
        $migrationContents[$spec['path']] = $content;
    }

    $releaseContent = $fileContents['site_release.php'];
    if (!str_starts_with($releaseContent, '<?php')) {
        throw new AdminError('site_release.php 不是以 <?php 开头的 PHP 文件', 400, null, 'invalid_site_release');
    }
    if (preg_match("/'version'\\s*=>\\s*'([^']+)'/", $releaseContent, $matches) !== 1) {
        throw new AdminError('site_release.php 未声明有效的 version', 400, null, 'invalid_site_release');
    }
    if (trim($matches[1]) !== $version) {
        throw new AdminError('更新包版本与 site_release.php 声明的版本不一致', 400, null, 'release_version_mismatch');
    }

    $previewFiles = [];
    foreach ($fileSpecs as $spec) {
        $previewFiles[] = ['path' => $spec['path'], 'size' => $spec['size'], 'sha256' => $spec['sha256']];
    }
    $previewMigrations = [];
    foreach ($migrationSpecs as $spec) {
        $previewMigrations[] = ['path' => $spec['path'], 'size' => $spec['size']];
    }
    $preview = [
        'version' => $version,
        'released' => $released,
        'min_version' => $minVersion,
        'notes' => $notes,
        'files' => $previewFiles,
        'migrations' => $previewMigrations,
        'file_count' => count($fileSpecs),
        'migration_count' => count($migrationSpecs),
        'signature_valid' => true,
    ];
    return [
        'preview' => $preview,
        'payload' => $payload,
        'files' => $fileSpecs,
        'migrations' => $migrationSpecs,
        'file_contents' => $fileContents,
        'migration_contents' => $migrationContents,
    ];
}

function admin_update_assert_eligible(array $preview, string $currentVersion): void
{
    $version = $preview['version'] ?? null;
    $minVersion = $preview['min_version'] ?? null;
    if (
        !admin_is_valid_version($version)
        || !is_string($minVersion)
        || ($minVersion !== '' && !admin_is_valid_version($minVersion))
    ) {
        throw new AdminError('更新包版本信息无效', 400, null, 'invalid_version');
    }
    if (version_compare($version, $currentVersion, '<=')) {
        throw new AdminError(
            '更新包版本必须高于当前版本（当前 ' . $currentVersion . '，更新包 ' . $version . '）',
            409,
            ['current_version' => $currentVersion, 'version' => $version],
            'version_not_newer'
        );
    }
    if ($minVersion !== '' && version_compare($currentVersion, $minVersion, '<')) {
        throw new AdminError(
            '当前版本 ' . $currentVersion . ' 低于更新包要求的最低版本 ' . $minVersion . '，请先升级到该版本',
            409,
            ['current_version' => $currentVersion, 'version' => $version, 'min_version' => $minVersion],
            'min_version_required'
        );
    }
}

/**
 * 纯校验入口：返回 preview（不含 pending 的 id / 文件名 / 上传时间）。不写任何文件。
 */
function admin_update_validate(string $zipPath, string $siteRoot): array
{
    $inspect = admin_update_inspect($zipPath, $siteRoot);
    $current = admin_site_release($siteRoot)['version'];
    admin_update_assert_eligible($inspect['preview'], $current);
    return $inspect['preview'];
}

/**
 * 校验并只保存到 storage/updates/pending/<id>.zip 与 <id>.json，不写入任何站点文件。
 * HTTP 层负责确认这是 PHP 上传文件并检查 upload_max_filesize/post_max_size。
 */
function admin_update_upload(string $siteRoot, string $uploadedTmpPath, string $originalFilename): array
{
    return admin_with_lock($siteRoot, static function (array $paths) use ($siteRoot, $uploadedTmpPath, $originalFilename): array {
        $root = admin_site_root($siteRoot);
        if ($uploadedTmpPath === '' || is_link($uploadedTmpPath) || !is_file($uploadedTmpPath)) {
            throw new AdminError('没有收到待上传的更新包文件', 400, null, 'upload_missing');
        }
        $size = @filesize($uploadedTmpPath);
        if ($size === false) {
            throw new AdminError('无法读取上传的更新包文件', 400, null, 'upload_missing');
        }
        if ($size === 0) {
            throw new AdminError('更新包文件为空', 400, null, 'empty_package');
        }
        if ($size > ADMIN_LIB_UPDATE_ARCHIVE_BYTES) {
            throw new AdminError('更新包不能超过 20 MiB', 413, null, 'package_too_large');
        }
        $bytes = @file_get_contents($uploadedTmpPath);
        if ($bytes === false) {
            throw new AdminError('无法读取上传的更新包文件', 400, null, 'upload_missing');
        }
        if (strlen($bytes) > ADMIN_LIB_UPDATE_ARCHIVE_BYTES) {
            throw new AdminError('更新包不能超过 20 MiB', 413, null, 'package_too_large');
        }

        $inspect = admin_update_inspect($uploadedTmpPath, $root);
        $current = admin_site_release($root)['version'];
        admin_update_assert_eligible($inspect['preview'], $current);

        $id = null;
        $zipPath = '';
        $jsonPath = '';
        for ($attempt = 0; $attempt < 10; $attempt++) {
            $candidate = bin2hex(random_bytes(8));
            $candidateZip = admin_path_join($paths['pending'], $candidate . '.zip');
            $candidateJson = admin_path_join($paths['pending'], $candidate . '.json');
            if (
                !file_exists($candidateZip) && !is_link($candidateZip)
                && !file_exists($candidateJson) && !is_link($candidateJson)
            ) {
                $id = $candidate;
                $zipPath = $candidateZip;
                $jsonPath = $candidateJson;
                break;
            }
        }
        if ($id === null) {
            throw new AdminError('无法生成唯一待处理更新标识，请重试', 500, null, 'pending_save_failed');
        }

        $preview = [
            'id' => $id,
            'filename' => admin_update_sanitize_filename($originalFilename),
            'size' => strlen($bytes),
            'uploaded_at' => date('Y-m-d H:i:s'),
        ] + $inspect['preview'];

        $zipSaved = false;
        $jsonSaved = false;
        try {
            admin_atomic_write($zipPath, $bytes, 0600, $paths['pending']);
            $zipSaved = true;
            admin_atomic_write($jsonPath, admin_json_encode($preview), 0600, $paths['pending']);
            $jsonSaved = true;
        } catch (Throwable $e) {
            if ($zipSaved && (file_exists($zipPath) || is_link($zipPath))) {
                @unlink($zipPath);
            }
            if ($jsonSaved && (file_exists($jsonPath) || is_link($jsonPath))) {
                @unlink($jsonPath);
            }
            if ($e instanceof AdminError) {
                throw $e;
            }
            error_log('ClassDuty admin pending save failed: ' . get_class($e) . ' at ' . basename($e->getFile()) . ':' . $e->getLine());
            throw new AdminError('保存待处理更新包失败，请检查存储目录权限与磁盘空间', 500, null, 'pending_save_failed');
        }
        return $preview;
    });
}

function admin_update_discard(string $siteRoot, string $id): void
{
    admin_update_assert_id($id);
    admin_with_lock($siteRoot, static function (array $paths) use ($id): void {
        foreach (['zip', 'json'] as $extension) {
            $file = admin_path_join($paths['pending'], $id . '.' . $extension);
            if (is_link($file) || file_exists($file)) {
                if (is_dir($file) && !is_link($file)) {
                    throw new AdminError('删除待处理更新包失败', 500, null, 'pending_delete_failed');
                }
                if (!@unlink($file)) {
                    throw new AdminError('删除待处理更新包失败，请检查存储目录权限', 500, null, 'pending_delete_failed');
                }
            }
        }
    });
}

function admin_update_history_read(array $paths): array
{
    $file = admin_path_join($paths['updates'], 'history.json');
    if (is_link($file)) {
        error_log('ClassDuty admin: history.json is a symlink; ignored');
        return [];
    }
    if (!file_exists($file)) {
        return [];
    }
    if (!is_file($file)) {
        error_log('ClassDuty admin: history.json is not a regular file; ignored');
        return [];
    }
    $raw = @file_get_contents($file);
    if ($raw === false) {
        error_log('ClassDuty admin: unable to read history.json');
        return [];
    }
    try {
        $data = json_decode($raw, true, 32, JSON_THROW_ON_ERROR);
    } catch (JsonException $e) {
        error_log('ClassDuty admin: history.json is invalid JSON; ignored');
        return [];
    }
    if (!is_array($data) || !array_is_list($data)) {
        error_log('ClassDuty admin: history.json is not a list; ignored');
        return [];
    }
    $history = [];
    foreach ($data as $entry) {
        if (is_array($entry) && !array_is_list($entry)) {
            $history[] = $entry;
        }
    }
    return array_slice($history, 0, ADMIN_LIB_HISTORY_LIMIT);
}

function admin_update_history_append(array $paths, array $entry): void
{
    $history = admin_update_history_read($paths);
    array_unshift($history, $entry);
    $history = array_slice($history, 0, ADMIN_LIB_HISTORY_LIMIT);
    $file = admin_path_join($paths['updates'], 'history.json');
    if (is_link($file)) {
        throw new AdminError('写入更新历史失败', 500, null, 'history_write_failed');
    }
    try {
        $json = admin_json_encode($history);
        admin_atomic_write($file, $json, 0600, $paths['updates']);
    } catch (AdminError $e) {
        throw new AdminError('写入更新历史失败，请检查存储目录权限与磁盘空间', 500, null, 'history_write_failed');
    }
}

function admin_update_history_record_failure(
    array $paths,
    array $context,
    string $message,
    bool $rolledBack,
    string $stage,
    ?string $backupName,
    array $extra = []
): void {
    $entry = [
        'time' => date('Y-m-d H:i:s'),
        'version' => (string)($context['version'] ?? ''),
        'previous_version' => (string)($context['previous_version'] ?? ''),
        'backup' => $backupName,
        'status' => $rolledBack ? 'rolled_back' : 'failed',
        'success' => false,
        'error' => admin_text_slice($message, 500),
        'rolled_back' => $rolledBack,
        'stage' => $stage,
        'notes' => (string)($context['notes'] ?? ''),
        'file_count' => (int)($context['file_count'] ?? 0),
        'migration_count' => (int)($context['migration_count'] ?? 0),
        'by_email' => (string)($context['by_email'] ?? ''),
    ];
    if ($extra !== []) {
        $entry = array_merge($entry, $extra);
    }
    try {
        admin_update_history_append($paths, $entry);
    } catch (Throwable $e) {
        error_log('ClassDuty admin: failed to record failed update history: ' . get_class($e) . ' at ' . basename($e->getFile()) . ':' . $e->getLine());
    }
}

function admin_updates_list(string $siteRoot): array
{
    $root = admin_site_root($siteRoot);
    $release = admin_site_release($root);
    $paths = admin_storage_prepare($root);
    $pending = [];
    $names = @scandir($paths['pending']);
    if (is_array($names)) {
        foreach ($names as $name) {
            if (preg_match('/^([a-f0-9]{16})\.json$/D', $name, $m) !== 1) {
                continue;
            }
            $file = admin_path_join($paths['pending'], $name);
            if (is_link($file) || !is_file($file)) {
                continue;
            }
            $raw = @file_get_contents($file);
            if ($raw === false) {
                continue;
            }
            try {
                $preview = json_decode($raw, true, 32, JSON_THROW_ON_ERROR);
            } catch (JsonException $e) {
                continue;
            }
            if (
                !is_array($preview) || array_is_list($preview)
                || ($preview['id'] ?? null) !== $m[1]
                || !isset($preview['version']) || !is_string($preview['version'])
                || !isset($preview['files'], $preview['migrations'])
                || !is_array($preview['files']) || !is_array($preview['migrations'])
            ) {
                continue;
            }
            $pending[] = $preview;
        }
    }
    usort($pending, static function (array $a, array $b): int {
        $byTime = strcmp((string)($b['uploaded_at'] ?? ''), (string)($a['uploaded_at'] ?? ''));
        return $byTime !== 0 ? $byTime : strcmp((string)($b['id'] ?? ''), (string)($a['id'] ?? ''));
    });
    return [
        'current_version' => $release['version'],
        'pending' => $pending,
        'history' => admin_update_history_read($paths),
    ];
}

/**
 * 迁移 SQL 按分号切分：识别单引号/双引号/反引号字符串，跳过 --、#、普通块注释与空语句；
 * 不支持存储过程、函数、触发器、事件和 DELIMITER。
 */
function admin_split_sql(string $sql): array
{
    if (str_starts_with($sql, "\xEF\xBB\xBF")) {
        $sql = substr($sql, 3);
    }
    $length = strlen($sql);
    $statements = [];
    $buffer = '';
    $state = 'normal';
    for ($i = 0; $i < $length; $i++) {
        $ch = $sql[$i];
        $next = ($i + 1 < $length) ? $sql[$i + 1] : '';

        if ($state === 'line_comment') {
            if ($ch === "\n") {
                $state = 'normal';
                $buffer .= "\n";
            }
            continue;
        }
        if ($state === 'block_comment') {
            if ($ch === '*' && $next === '/') {
                $state = 'normal';
                $buffer .= ' ';
                $i++;
            }
            continue;
        }
        if ($state === 'single' || $state === 'double' || $state === 'backtick') {
            $buffer .= $ch;
            $quote = $state === 'single' ? "'" : ($state === 'double' ? '"' : '`');
            if ($state !== 'backtick' && $ch === '\\') {
                if ($i + 1 < $length) {
                    $buffer .= $sql[$i + 1];
                    $i++;
                }
                continue;
            }
            if ($ch === $quote) {
                if ($i + 1 < $length && $sql[$i + 1] === $quote) {
                    $buffer .= $sql[$i + 1];
                    $i++;
                    continue;
                }
                $state = 'normal';
            }
            continue;
        }

        if ($ch === "'") {
            $state = 'single';
            $buffer .= $ch;
            continue;
        }
        if ($ch === '"') {
            $state = 'double';
            $buffer .= $ch;
            continue;
        }
        if ($ch === '`') {
            $state = 'backtick';
            $buffer .= $ch;
            continue;
        }
        if ($ch === '-' && $next === '-') {
            $state = 'line_comment';
            $i++;
            continue;
        }
        if ($ch === '#') {
            $state = 'line_comment';
            continue;
        }
        if ($ch === '/' && $next === '*') {
            if ($i + 2 < $length && $sql[$i + 2] === '!') {
                throw new AdminError('迁移 SQL 不支持 MySQL 可执行注释', 400, null, 'invalid_migration_sql');
            }
            $state = 'block_comment';
            $i++;
            continue;
        }
        if ($ch === ';') {
            $statement = trim($buffer);
            if ($statement !== '') {
                $statements[] = $statement;
            }
            $buffer = '';
            continue;
        }
        $buffer .= $ch;
    }
    if (in_array($state, ['single', 'double', 'backtick', 'block_comment'], true)) {
        throw new AdminError('迁移 SQL 格式不完整，存在未闭合的引号或注释', 400, null, 'invalid_migration_sql');
    }
    $statement = trim($buffer);
    if ($statement !== '') {
        $statements[] = $statement;
    }
    foreach ($statements as $statement) {
        if (
            preg_match(
                '/\A(?:DELIMITER\b|CREATE\s+(?:OR\s+REPLACE\s+)?(?:DEFINER\b.*?)?(?:PROCEDURE|FUNCTION|TRIGGER|EVENT)\b)/is',
                $statement
            ) === 1
        ) {
            throw new AdminError('迁移 SQL 不支持存储过程、函数、触发器、事件或 DELIMITER', 400, null, 'unsupported_migration');
        }
    }
    return $statements;
}

/**
 * 为单个更新文件计算安全目标路径；拒绝任何现有路径分量为符号链接或逃出站点根。
 *
 * @return array{target:string,exists:bool,missing_dirs:array<int,string>}
 */
function admin_update_plan_target(string $root, string $relative): array
{
    if (!admin_update_path_allowed($relative, 'file')) {
        throw new AdminError('更新目标路径不在允许的白名单内', 400, ['path' => $relative], 'path_not_allowed');
    }
    $segments = explode('/', $relative);
    $last = count($segments) - 1;
    $current = $root;

    for ($i = 0; $i <= $last; $i++) {
        $segment = $segments[$i];
        $next = $current . DIRECTORY_SEPARATOR . $segment;
        if (is_link($next)) {
            throw new AdminError('更新目标路径包含符号链接，已拒绝应用', 409, ['path' => $relative], 'unsafe_target');
        }
        if (file_exists($next)) {
            $real = realpath($next);
            // 解析结果必须与词法路径完全一致：任何符号链接/junction 都不跟随，
            // 即使是解析后仍落在站点根内的链接也拒绝。
            if ($real === false || $real !== $next || !admin_path_is_inside($real, $root)) {
                throw new AdminError('更新目标路径逃出站点根目录或经过链接，已拒绝应用', 409, ['path' => $relative], 'unsafe_target');
            }
            if ($i < $last) {
                if (!is_dir($real)) {
                    throw new AdminError('更新目标路径与现有文件冲突：' . $relative, 409, ['path' => $relative], 'target_conflict');
                }
                $current = $real;
                continue;
            }
            if (!is_file($real)) {
                throw new AdminError('更新目标已存在且不是普通文件：' . $relative, 409, ['path' => $relative], 'target_conflict');
            }
            return ['target' => $real, 'exists' => true, 'missing_dirs' => []];
        }

        $missingDirs = [];
        for ($j = $i; $j < $last; $j++) {
            $dir = $current . DIRECTORY_SEPARATOR . $segments[$j];
            $missingDirs[] = $dir;
            $current = $dir;
        }
        $target = $current . DIRECTORY_SEPARATOR . $segments[$last];
        if (!admin_path_is_inside($target, $root)) {
            throw new AdminError('更新目标路径逃出站点根目录，已拒绝应用', 409, ['path' => $relative], 'unsafe_target');
        }
        return ['target' => $target, 'exists' => false, 'missing_dirs' => $missingDirs];
    }
    throw new AdminError('无法规划更新目标路径：' . $relative, 500, ['path' => $relative], 'unsafe_target');
}

/**
 * 回滚本次更新写过的代码文件，并删除本次新建且已空的目录。
 */
function admin_update_rollback_files(array $written, array $createdDirs, string $stagingDir): bool
{
    $ok = true;
    foreach (array_reverse($written) as $entry) {
        $target = (string)($entry['target'] ?? '');
        if ($target === '') {
            $ok = false;
            continue;
        }
        try {
            if (!empty($entry['existed'])) {
                admin_atomic_write(
                    $target,
                    (string)($entry['old_bytes'] ?? ''),
                    (int)($entry['old_mode'] ?? 0644) & 0777,
                    $stagingDir
                );
            } elseif (is_link($target)) {
                if (!@unlink($target)) {
                    $ok = false;
                }
            } elseif (file_exists($target)) {
                if (!is_file($target) || !@unlink($target)) {
                    $ok = false;
                }
            }
        } catch (Throwable $e) {
            $ok = false;
            error_log('ClassDuty admin: rollback of update file failed: ' . get_class($e) . ' ' . (string)($entry['relative'] ?? ''));
        }
    }
    foreach (array_reverse($createdDirs) as $dir) {
        if (is_dir($dir) && !is_link($dir)) {
            if (!@rmdir($dir)) {
                $ok = false;
            }
        }
    }
    return $ok;
}

/**
 * 重新校验 pending 包 → 自动备份 → 写文件（site_release.php 最后）→ 执行迁移 → 写历史 → 清理 pending。
 * 任一阶段失败均尝试回滚；失败一定抛 AdminError，并尽量写入失败历史（历史写失败不会掩盖回滚结论）。
 */
function admin_update_apply(
    string $siteRoot,
    PDO $db,
    string $id,
    string $confirm,
    string $byEmail = ''
): array {
    admin_update_assert_id($id);
    if ($confirm !== '应用更新') {
        throw new AdminError('请输入“应用更新”确认应用更新', 400, null, 'confirmation_required');
    }
    $byEmail = admin_text_slice(trim($byEmail), 254);

    return admin_with_lock($siteRoot, static function (array $paths) use ($siteRoot, $db, $id, $byEmail): array {
        $db->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
        $root = admin_site_root($siteRoot);
        $current = admin_site_release($root)['version'];
        $pendingJsonPath = admin_path_join($paths['pending'], $id . '.json');
        $pendingZipPath = admin_path_join($paths['pending'], $id . '.zip');

        $context = [
            'version' => '',
            'previous_version' => $current,
            'backup' => null,
            'notes' => '',
            'file_count' => 0,
            'migration_count' => 0,
            'by_email' => $byEmail,
        ];
        $pendingMeta = null;
        if (!is_link($pendingJsonPath) && is_file($pendingJsonPath)) {
            $rawMeta = @file_get_contents($pendingJsonPath);
            if (is_string($rawMeta)) {
                try {
                    $decodedMeta = json_decode($rawMeta, true, 32, JSON_THROW_ON_ERROR);
                } catch (JsonException $e) {
                    $decodedMeta = null;
                }
                if (is_array($decodedMeta) && !array_is_list($decodedMeta) && ($decodedMeta['id'] ?? null) === $id) {
                    $pendingMeta = $decodedMeta;
                    if (isset($decodedMeta['version']) && is_string($decodedMeta['version'])) {
                        $context['version'] = $decodedMeta['version'];
                    }
                    if (isset($decodedMeta['notes']) && is_string($decodedMeta['notes'])) {
                        $context['notes'] = $decodedMeta['notes'];
                    }
                    if (isset($decodedMeta['file_count']) && is_int($decodedMeta['file_count'])) {
                        $context['file_count'] = $decodedMeta['file_count'];
                    }
                    if (isset($decodedMeta['migration_count']) && is_int($decodedMeta['migration_count'])) {
                        $context['migration_count'] = $decodedMeta['migration_count'];
                    }
                }
            }
        }

        $stage = 'pending';
        $backupName = null;
        $inspect = null;
        $migrationMap = [];
        $written = [];
        $writtenPaths = [];
        $createdDirs = [];
        $migrationRuns = [];
        $migrationAttempted = false;

        try {
            if (
                is_link($pendingJsonPath) || is_link($pendingZipPath)
                || !is_file($pendingZipPath) || !is_file($pendingJsonPath)
            ) {
                throw new AdminError('待应用的更新包不存在或已被处理', 400, null, 'update_pending_missing');
            }

            $stage = 'validate';
            $inspect = admin_update_inspect($pendingZipPath, $root);
            $context['version'] = $inspect['preview']['version'];
            $context['notes'] = $inspect['preview']['notes'];
            $context['file_count'] = $inspect['preview']['file_count'];
            $context['migration_count'] = $inspect['preview']['migration_count'];
            if (
                $pendingMeta === null
                || ($pendingMeta['version'] ?? null) !== $inspect['preview']['version']
            ) {
                throw new AdminError('待处理更新包的预览元数据与更新包不一致，请重新上传', 400, null, 'pending_metadata_invalid');
            }

            $stage = 'eligibility';
            admin_update_assert_eligible($inspect['preview'], $current);

            $stage = 'backup';
            $backup = admin_backup_create_unlocked($root, $db, 'auto-pre-update', $paths);
            $backupName = $backup['name'];
            $context['backup'] = $backupName;

            $stage = 'prepare';
            foreach ($inspect['migrations'] as $migration) {
                $migrationMap[$migration['path']] = admin_split_sql(
                    $inspect['migration_contents'][$migration['path']]
                );
            }

            // 确定性写入顺序：路径字典序，site_release.php 永远最后。
            $fileSpecs = $inspect['files'];
            usort($fileSpecs, static function (array $a, array $b): int {
                if ($a['path'] === 'site_release.php') {
                    return $b['path'] === 'site_release.php' ? 0 : 1;
                }
                if ($b['path'] === 'site_release.php') {
                    return -1;
                }
                return strcmp($a['path'], $b['path']);
            });

            $plans = [];
            foreach ($fileSpecs as $spec) {
                $relative = $spec['path'];
                $plan = admin_update_plan_target($root, $relative);
                if ($plan['exists']) {
                    $oldBytes = @file_get_contents($plan['target']);
                    if ($oldBytes === false) {
                        throw new AdminError('无法读取待替换的现有站点文件：' . $relative, 500, ['path' => $relative], 'target_unreadable');
                    }
                    $perms = @fileperms($plan['target']);
                    $plan['old_bytes'] = $oldBytes;
                    $plan['old_mode'] = $perms !== false ? ($perms & 0777) : 0644;
                } else {
                    $plan['old_bytes'] = null;
                    $plan['old_mode'] = 0644;
                }
                $plans[$relative] = $plan;
            }

            foreach ($fileSpecs as $spec) {
                $relative = $spec['path'];
                foreach ($plans[$relative]['missing_dirs'] as $dir) {
                    if (is_link($dir)) {
                        throw new AdminError('更新目标目录包含符号链接，已拒绝应用', 409, ['path' => $relative], 'unsafe_target');
                    }
                    if (is_dir($dir)) {
                        continue;
                    }
                    if (file_exists($dir)) {
                        throw new AdminError('更新目标目录与现有文件冲突：' . $relative, 409, ['path' => $relative], 'target_conflict');
                    }
                    if (!@mkdir($dir, 0755)) {
                        if (is_dir($dir) && !is_link($dir)) {
                            continue;
                        }
                        throw new AdminError('无法创建更新目标目录：' . $relative, 500, ['path' => $relative], 'mkdir_failed');
                    }
                    @chmod($dir, 0755);
                    $createdDirs[] = $dir;
                }
            }

            // 创建目录后、写入前再次确认目标状态（避免出现链接/目录替换）。
            foreach ($fileSpecs as $spec) {
                $relative = $spec['path'];
                $plan = $plans[$relative];
                if (is_link($plan['target'])) {
                    throw new AdminError('更新目标路径包含符号链接，已拒绝应用', 409, ['path' => $relative], 'unsafe_target');
                }
                if ($plan['exists']) {
                    if (!is_file($plan['target'])) {
                        throw new AdminError('更新目标不再是普通文件：' . $relative, 409, ['path' => $relative], 'target_conflict');
                    }
                } elseif (file_exists($plan['target'])) {
                    throw new AdminError('更新目标在应用前出现了新的文件：' . $relative, 409, ['path' => $relative], 'target_conflict');
                }
            }

            $stage = 'files';
            foreach ($fileSpecs as $spec) {
                $relative = $spec['path'];
                $plan = $plans[$relative];
                try {
                    admin_atomic_write(
                        $plan['target'],
                        $inspect['file_contents'][$relative],
                        $plan['exists'] ? (int)$plan['old_mode'] : 0644,
                        $paths['staging']
                    );
                } catch (AdminError $writeError) {
                    throw new AdminError(
                        $writeError->getMessage() . '：' . $relative,
                        $writeError->getHttpStatus(),
                        array_merge($writeError->getDetails() ?? [], ['path' => $relative]),
                        $writeError->getErrorCode() ?? 'write_failed'
                    );
                }
                $written[] = [
                    'relative' => $relative,
                    'target' => $plan['target'],
                    'existed' => $plan['exists'],
                    'old_bytes' => $plan['old_bytes'],
                    'old_mode' => $plan['old_mode'],
                ];
                $writtenPaths[] = $relative;
            }

            $stage = 'migrations';
            foreach ($inspect['migrations'] as $migration) {
                $migrationAttempted = true;
                foreach ($migrationMap[$migration['path']] as $statement) {
                    try {
                        $result = $db->exec($statement);
                    } catch (PDOException $e) {
                        error_log('ClassDuty admin migration SQL failed: ' . basename($e->getFile()) . ':' . $e->getLine() . ' (' . $migration['path'] . ')');
                        throw new AdminError(
                            '执行数据库迁移失败：' . $migration['path'],
                            500,
                            ['migration' => $migration['path']],
                            'migration_failed'
                        );
                    }
                    if ($result === false) {
                        throw new AdminError('执行数据库迁移失败：' . $migration['path'], 500, ['migration' => $migration['path']], 'migration_failed');
                    }
                }
                $migrationRuns[] = $migration['path'];
            }

            $stage = 'history';
            $entry = [
                'time' => date('Y-m-d H:i:s'),
                'version' => $inspect['preview']['version'],
                'previous_version' => $current,
                'backup' => $backupName,
                'status' => 'applied',
                'success' => true,
                'notes' => $inspect['preview']['notes'],
                'file_count' => $inspect['preview']['file_count'],
                'migration_count' => $inspect['preview']['migration_count'],
                'by_email' => $byEmail,
            ];
            admin_update_history_append($paths, $entry);

            // 更新已应用且成功历史已写入。待处理文件清理失败只记录日志，不回滚已成功的站点。
            foreach ([$pendingZipPath, $pendingJsonPath] as $pendingFile) {
                if (is_link($pendingFile) || file_exists($pendingFile)) {
                    if (!@unlink($pendingFile)) {
                        error_log('ClassDuty admin: unable to clean pending update file for ' . $id);
                    }
                }
            }

            return [
                'version' => $inspect['preview']['version'],
                'previous_version' => $current,
                'backup' => $backupName,
                'files_written' => $writtenPaths,
                'migrations_run' => $migrationRuns,
                'notes' => $inspect['preview']['notes'],
            ];
        } catch (Throwable $e) {
            $rollbackOk = true;

            // 迁移只要开始执行，就可能已经产生隐式提交；用 pre-update 备份恢复数据库、配置和首页文件。
            if ($migrationAttempted) {
                if ($backupName === null) {
                    $rollbackOk = false;
                } else {
                    try {
                        admin_backup_restore_internal($root, $db, $paths, $backupName, false);
                    } catch (Throwable $rollbackError) {
                        $rollbackOk = false;
                        error_log('ClassDuty admin update rollback (backup restore) failed: ' . get_class($rollbackError) . ' at ' . basename($rollbackError->getFile()) . ':' . $rollbackError->getLine());
                    }
                }
            }

            // 无论备份恢复是否成功，都继续撤销本次更新的代码文件（新建文件删除）。
            if (!admin_update_rollback_files($written, $createdDirs, $paths['staging'])) {
                $rollbackOk = false;
            }

            if (!($e instanceof AdminError)) {
                error_log('ClassDuty admin update apply failed: ' . get_class($e) . ' at ' . basename($e->getFile()) . ':' . $e->getLine() . ' ' . $e->getMessage());
            }
            $message = $e instanceof AdminError ? $e->getMessage() : '应用更新失败，请稍后重试或查看服务器日志';
            if (!$rollbackOk) {
                $message .= '；自动回滚未完整完成，请立即检查服务器日志并使用备份恢复';
            }
            $innerDetails = $e instanceof AdminError ? ($e->getDetails() ?? []) : [];
            $details = array_merge($innerDetails, [
                'rolled_back' => $rollbackOk,
                'backup' => $backupName,
                'stage' => $stage,
                'version' => (string)$context['version'],
                'previous_version' => $current,
            ]);
            if ($migrationRuns !== []) {
                $details['migrations_run'] = $migrationRuns;
            }
            $status = $e instanceof AdminError ? $e->getHttpStatus() : 500;
            if (!$rollbackOk) {
                $status = 500;
            }
            $code = $e instanceof AdminError ? ($e->getErrorCode() ?? 'update_failed') : 'update_failed';
            $wrapped = new AdminError($message, $status, $details, $code);
            $extra = $migrationRuns !== [] ? ['migrations_run' => $migrationRuns] : [];
            admin_update_history_record_failure($paths, $context, $message, $rollbackOk, $stage, $backupName, $extra);
            throw $wrapped;
        }
    });
}
