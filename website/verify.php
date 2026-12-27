<?php
declare(strict_types=1);
function captcha(array $c, array $proof): void {
    if (!$c['captcha_id'] || !$c['captcha_key']) fail('尚未配置极验', 503);
    $fields = [];
    foreach (['lot_number','captcha_output','pass_token','gen_time'] as $key) {
        if (!is_string($proof[$key] ?? null) || !$proof[$key]) fail('请先完成人机验证');
        $fields[$key] = $proof[$key];
    }
    $fields['sign_token'] = hash_hmac('sha256', $fields['lot_number'], $c['captcha_key']);
    $ch = curl_init('https://gcaptcha4.geetest.com/validate?captcha_id='.rawurlencode($c['captcha_id']));
    curl_setopt_array($ch, [CURLOPT_POSTFIELDS => http_build_query($fields), CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CONNECTTIMEOUT => 4, CURLOPT_TIMEOUT => 10, CURLOPT_FAILONERROR => true]);
    $response = json_decode((string)curl_exec($ch), true);
    if (($response['result'] ?? '') !== 'success') fail('人机验证未通过，请刷新后重试');
    limit('captcha:'.$fields['lot_number'], 1, 3600);
}
function mailCode(array $c, string $to, string $code): void {
    if (!$c['smtp_pass'] || !filter_var($c['from'], FILTER_VALIDATE_EMAIL)) fail('尚未配置发信服务', 503);
    $msg = "From: {$c['from']}\r\nTo: $to\r\nDate: ".date(DATE_RFC2822)."\r\n".
        "Subject: ClassDuty verification code\r\nMIME-Version: 1.0\r\nContent-Type: text/plain; charset=UTF-8\r\n".
        "Content-Transfer-Encoding: base64\r\n\r\n".chunk_split(base64_encode("值日安排注册验证码为 $code ，10 分钟内有效。请勿转发。"));
    $file = fopen('php://temp','w+'); fwrite($file,$msg); rewind($file);
    $ch = curl_init('smtps://'.$c['smtp_host'].':'.(int)$c['smtp_port']);
    curl_setopt_array($ch, [CURLOPT_USERNAME=>$c['smtp_user'], CURLOPT_PASSWORD=>$c['smtp_pass'],
        CURLOPT_MAIL_FROM=>'<'.$c['from'].'>', CURLOPT_MAIL_RCPT=>['<'.$to.'>'], CURLOPT_UPLOAD=>true,
        CURLOPT_INFILE=>$file, CURLOPT_INFILESIZE=>strlen($msg), CURLOPT_RETURNTRANSFER=>true,
        CURLOPT_CONNECTTIMEOUT=>6, CURLOPT_TIMEOUT=>20]);
    if (curl_exec($ch) === false) fail('发送失败，请检查 SMTP 配置或稍后重试', 503);
}
