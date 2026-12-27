<?php
declare(strict_types=1);
function deviceRequest(): never {
    global $ip,$action,$in,$db;
    $key=text('token',64);
    if (!preg_match('/^[a-f0-9]{64}$/D',$key)) fail('设备凭证无效',401);
    if ($action==='bind') {
        limit('bind:'.$ip,30,600);
        $db->beginTransaction();
        $pair=query('SELECT owner,device_id FROM pairs WHERE digest=? AND expires>UNIX_TIMESTAMP() FOR UPDATE',[digest($key)])->fetch();
        if (!$pair) fail('配对码已使用或已过期',403);
        query('DELETE FROM pairs WHERE owner=?',[$pair['owner']]);
        $token=secret();
        if ($pair['device_id']) {
            if (!query('UPDATE devices SET token=?,result=? WHERE id=? AND owner=? AND seen=0 AND result=?',
                [digest($token),'等待首次同步',$pair['device_id'],$pair['owner'],'待安装'])->rowCount()) fail('预创建设备已失效');
        } else {
            query('INSERT INTO devices(owner,label,token) VALUES (?,?,?)',[$pair['owner'],text('label',80),digest($token)]);
        }
        $db->commit();respond(['token'=>$token]);
    }
    $db->beginTransaction();
    $device=query('SELECT * FROM devices WHERE token=? FOR UPDATE',[digest($key)])->fetch();
    if (!$device) fail('设备已解绑',401);
    $id=$device['id'];
    if ($action==='detach') {
        query('DELETE FROM devices WHERE id=?',[$id]);$db->commit();respond(['ok'=>true]);
    }
    $state=$in['snapshot']??null;
    if (!is_array($state) || !is_array($state['groups']??null) || !is_string($state['rev']??null)) fail('状态不完整');
    $cmd=json_decode($device['pending']??'null',true);
    $result=$device['result'];
    if ($cmd && $cmd['id']===text('ack')) {
        $cmd=null; $result=($in['success']??false)===true?'已应用':'未应用，请刷新后重试';
    } elseif ($cmd && $cmd['expires']<time()) {
        $cmd=null;$result='操作已过期';
    }
    query('UPDATE devices SET snapshot=?,seen=UNIX_TIMESTAMP(),pending=?,result=? WHERE id=?',
        [json_encode($state),$cmd?json_encode($cmd):null,$result,$id]);
    $db->commit();respond(['command'=>$cmd]);
}
function manage(int $uid): never {
    global $db,$action,$c,$in;
    if ($action==='list') {
        $devices=query('SELECT id,label,seen,snapshot,result, pending IS NOT NULL AS waiting FROM devices WHERE owner=? ORDER BY id',[$uid])->fetchAll();
        foreach($devices as &$d) $d['snapshot']=json_decode($d['snapshot']??'null',true);
        respond(['devices'=>$devices,'time'=>time()]);
    }
    limit('write:'.$uid,80,600);
    if ($action==='pair' || $action==='reserve') {
        $token=secret();
        $db->beginTransaction();
        query('SELECT id FROM users WHERE id=? FOR UPDATE',[$uid]);
        $target=null;
        if ($action==='reserve') {
            $label=trim(text('label',80));
            if ($label==='' || mb_strlen($label)>20) fail('请输入 1 至 20 字的设备名称');
            if (query('SELECT COUNT(*) FROM devices WHERE owner=? AND result=?',[$uid,'待安装'])->fetchColumn()>=20) fail('请先清理待安装设备');
            query('INSERT INTO devices(owner,label,token,result) VALUES (?,?,?,?)',[$uid,$label,digest(secret()),'待安装']);
            $target=(int)$db->lastInsertId();
        } elseif (isset($in['device'])) {
            $target=$in['device'];
            if (!is_int($target) || !query('SELECT id FROM devices WHERE id=? AND owner=? AND seen=0 AND result=? FOR UPDATE',
                [$target,$uid,'待安装'])->fetch()) fail('设备不可配对');
        }
        query('DELETE FROM pairs WHERE owner=?',[$uid]);
        query('INSERT INTO pairs(digest,owner,device_id,expires) VALUES(?,?,?,UNIX_TIMESTAMP()+300)',[digest($token),$uid,$target]);
        $db->commit();respond(['code'=>$c['origin'].'#'.$token,'device'=>$target]);
    }
    $id=$in['device']??0;
    if (!is_int($id)) fail('请选择设备');
    $db->beginTransaction();
    $dev=query('SELECT * FROM devices WHERE owner=? AND id=? FOR UPDATE',[$uid,$id])->fetch();
    if (!$dev) fail('设备不存在',404);
    if ($action==='revoke') {
        query('DELETE FROM devices WHERE owner=? AND id=?',[$uid,$id]);$db->commit();respond(['ok'=>true]);
    }
    if ($action!=='command') fail('未知操作');
    $old=json_decode($dev['pending']??'null',true);
    if ($old && $old['expires']>=time()) fail('请等待上次操作完成',409);
    $snap=json_decode($dev['snapshot']??'null',true);
    if (!$snap || $snap['rev']!==text('rev') || $dev['seen']<time()-60) fail('状态已变化或设备离线，请刷新',409);
    $op=text('op');$value=text('value',4000);
    $cmd=['id'=>secret(),'op'=>$op,'rev'=>$snap['rev'],'expires'=>time()+90,'value'=>$value];
    switch($op) {
        case 'preferences':
            $changes=$in['changes']??null;
            if (!$changes || !is_array($changes) || !isset($snap['options']) || !is_array($snap['options'])) fail('设备不支持此操作');
            foreach ($changes as $key=>$v) {
                if (!array_key_exists($key,$snap['options'])) fail('设备不支持该选项');
                $valid=match($key) {
                    'skin'=>in_array($v,['glass','teal','warm','chalk','paper','exercise','sticky','kraft','linen','contrast','berry','blueprint'],true),
                    'cleaning_direction'=>in_array($v,['forward','reverse'],true),
                    'classroom_layout'=>in_array($v,['single','side','stack','current_next','paired'],true),
                    'float_scale'=>is_numeric($v) && in_array((float)$v,[0.75,0.9,1.0,1.1,1.25,1.5],true),
                    'opacity'=>is_numeric($v) && $v>=0.3 && $v<=1 && round((float)$v,2)==$v,
                    'remind_times'=>is_string($v) && strlen($v)<=240 && ($v==='' || preg_match('/^(?:[01]\d|2[0-3]):[0-5]\d(?:,(?:[01]\d|2[0-3]):[0-5]\d)*$/D',$v)),
                    'remind_silent'=>is_string($v) && ($v==='' || preg_match('/^(?:[01]\d|2[0-3]):[0-5]\d-(?:[01]\d|2[0-3]):[0-5]\d$/D',$v)),
                    'position_locked','click_through','always_on_top','show_date','show_weekday','show_elapsed','show_members',
                    'cleaning_paired','float_switch_locked','web_only_switch','anim_enabled','anim_splash','anim_entrance','anim_switch',
                    'anim_low_power','remind_native','remind_classisland','remind_skip_weekend'=>is_bool($v),
                    default=>false
                };
                if (!$valid) fail('设置格式有误，请检查时间和选项');
                if ($key==='float_scale'||$key==='opacity') $changes[$key]=(float)$v;
            }
            $cmd['changes']=$changes;break;
        case 'member_move':
            $pool=text('pool');$groups=$snap['roster'][$pool]??[];
            foreach(['index','destination','member'] as $field) {
                if(!is_int($in[$field]??null)||$in[$field]<0)fail('请选择成员和小组');
                $cmd[$field]=$in[$field];
            }
            if (!isset($groups[$cmd['index']],$groups[$cmd['destination']]) || $cmd['index']===$cmd['destination']) fail('目标小组无效');
            $cmd['pool']=$pool;break;
        case 'advance': case 'scope':
            if (!in_array($value,['classroom','cleaning','both'],true)) fail('请选择范围');break;
        case 'temporary': case 'restore':
            $index=$in['index']??null;
            if (!is_int($index) || !isset($snap['groups'][$index]) || mb_strlen($value)>1000 || strpbrk($value,'<>')!==false) fail('名单格式不正确');
            $cmd['index']=$index;break;
        case 'group_add': case 'group_edit': case 'group_delete': case 'group_up': case 'group_down':
            $pool=text('pool');$idx=$in['index']??null;
            $groups=$snap['roster'][$pool]??null;
            if (!is_array($groups) || !is_int($idx) || !in_array($pool,['shared','classroom','cleaning'],true)) fail('无效的名单');
            if ($op!=='group_add' && !isset($groups[$idx])) fail('小组已变化');
            if ($op==='group_delete' && count($groups)<2) fail('至少保留一个小组');
            if ($op==='group_add' && count($groups)>=100) fail('已达 100 个小组');
            $cmd['index']=$idx;$cmd['pool']=$pool;
            if ($op==='group_add' || $op==='group_edit') {
                $name=trim(text('name',240));
                if ($name==='' || mb_strlen($name)>60 || mb_strlen($value)>1000 || strpbrk($name.$value,'<>')!==false) fail('请检查组名和成员内容');
                $cmd['name']=$name;
            }
            break;
        case 'policy':
            if (!in_array($value,['local','blocked','password'],true)) fail('请选择设置权限');
            if ($value==='password') {
                $pin=text('pin',128);if (mb_strlen($pin)<8) fail('管理密码至少 8 个字符');
                $cmd['salt']=bin2hex(random_bytes(16));
                $cmd['hash']=hash_pbkdf2('sha256',$pin,$cmd['salt'],600000,64);
            }
            break;
        default:fail('不支持此操作');
    }
    query('UPDATE devices SET pending=?,result=? WHERE id=? AND owner=?',[json_encode($cmd),'等待设备确认',$id,$uid]);
    $db->commit();respond(['ok'=>true]);
}
