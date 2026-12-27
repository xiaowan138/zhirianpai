<?php
return [
 'origin' => 'https://duty.example.org',
 'dsn' => 'mysql:host=127.0.0.1;port=3306;dbname=classduty;charset=utf8mb4',
 'user' => 'duty_app', 'password' => '',
 'key' => '', // php -r "echo bin2hex(random_bytes(32));"
 'timezone' => 'Asia/Shanghai', // 备份/更新时间与备份文件名使用的时区；不填默认 Asia/Shanghai
 'captcha_id' => '', 'captcha_key' => '',
 'support_ids' => [], // 仅填写已核实的站长用户数字 ID
 'admin_ids' => [1], // 只填站长用户数字 UID；不填则无人可进
 'domains' => ['example.org'], // [] 允许所有邮箱域名
 'smtp_host' => 'smtp.example.org', 'smtp_port' => 465,
 'smtp_user' => 'duty@example.org', 'smtp_pass' => '', 'from' => 'duty@example.org',
];
