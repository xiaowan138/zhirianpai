<?php
declare(strict_types=1);
function connectRequest(): never {
    global $ip,$action,$in,$db,$c;
    if ($action==='connect_start') {
        limit('connect_start:'.$ip,30,600);
        $label=trim(text('label',80));
        if ($label==='') $label='教室电脑';
        if (mb_strlen($label)>40) fail('设备名称最多 40 字');
        $secret=text('secret',128);
        if (!preg_match('/^[a-f0-9]{64}$/D',$secret)) fail('绑定请求格式不正确');
        $id=bin2hex(random_bytes(16));
        $now=time();
        $expires=$now+600;
        try { query('DELETE FROM connects WHERE expires<UNIX_TIMESTAMP() LIMIT 200'); }
        catch (Throwable $e) { fail('站点尚未升级到扫码绑定版本，请联系管理员执行 upgrade-205.sql',503); }
        query('INSERT INTO connects(id,secret_hash,label,created,expires,status) VALUES(?,?,?,?,?,?)',
            [$id,digest($secret),$label,$now,$expires,'pending']);
        respond(['id'=>$id,'expires'=>$expires,'origin'=>$c['origin'],'status'=>'pending']);
    }
    // connect_poll：桌面端凭 secret 领取已批准的一次性设备凭证。
    $id=text('id',64);
    $secret=text('secret',128);
    if (!preg_match('/^[a-f0-9]{32}$/D',$id) || !preg_match('/^[a-f0-9]{64}$/D',$secret)) fail('绑定请求格式不正确');
    $row=query('SELECT * FROM connects WHERE id=?',[$id])->fetch();
    if (!$row || !hash_equals($row['secret_hash'],digest($secret))) fail('绑定请求不存在或已失效，请重新生成',404);
    if ((int)$row['expires']<time()) {
        query('DELETE FROM connects WHERE id=?',[$id]);
        fail('绑定请求已过期，请在电脑上重新生成二维码',410);
    }
    if ($row['status']==='pending') respond(['status'=>'pending','expires'=>(int)$row['expires']]);
    if ($row['status']==='approved' && $row['claim_token']) {
        $db->beginTransaction();
        query('UPDATE connects SET status=?,claim_token=NULL WHERE id=? AND status=?',['claimed',$id,'approved']);
        $db->commit();
        respond(['status'=>'approved','token'=>$row['claim_token'],'origin'=>$c['origin']]);
    }
    fail('该绑定请求已完成或已取消，请在电脑上重新生成二维码',409);
}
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
    if ($action==='connect_approve') {
        // 只有扫描/打开电脑上二维码里的一次性链接（带 secret）的已登录用户才能确认绑定。
        $id=text('id',64);
        $key=text('key',128);
        if (!preg_match('/^[a-f0-9]{32}$/D',$id) || !preg_match('/^[a-f0-9]{64}$/D',$key)) fail('绑定请求格式不正确');
        limit('connect_approve:'.$uid,30,600);
        $db->beginTransaction();
        $row=query('SELECT * FROM connects WHERE id=? FOR UPDATE',[$id])->fetch();
        if (!$row || $row['status']!=='pending' || (int)$row['expires']<time()) { $db->rollBack(); fail('绑定请求已失效，请在电脑上重新生成二维码',410); }
        if (!hash_equals($row['secret_hash'],digest($key))) { $db->rollBack(); fail('绑定链接无效，请在电脑上重新生成二维码',403); }
        $label=trim($row['label'])?:'教室电脑';
        $token=secret();
        query('INSERT INTO devices(owner,label,token,result) VALUES (?,?,?,?)',[$uid,$label,digest($token),'等待首次同步']);
        $deviceId=(int)$db->lastInsertId();
        query('UPDATE connects SET owner=?,device_id=?,status=?,claim_token=? WHERE id=? AND status=?',[$uid,$deviceId,'approved',$token,$id,'pending']);
        $db->commit();
        respond(['ok'=>true,'device'=>$deviceId]);
    }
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
                    'skin'=>in_array($v,['glass','teal','warm','chalk','paper','exercise','sticky','kraft','linen','contrast','berry','blueprint','fluent'],true),
                    'cleaning_direction'=>in_array($v,['forward','reverse'],true),
                    'classroom_layout'=>in_array($v,['single','side','stack','current_next','paired'],true),
                    'float_scale'=>is_numeric($v) && in_array((float)$v,[0.75,0.9,1.0,1.1,1.25,1.5],true),
                    'opacity'=>is_numeric($v) && $v>=0.3 && $v<=1 && round((float)$v,2)==$v,
                    'remind_times'=>is_string($v) && strlen($v)<=240 && ($v==='' || preg_match('/^(?:[01]\d|2[0-3]):[0-5]\d(?:,(?:[01]\d|2[0-3]):[0-5]\d)*$/D',$v)),
                    'remind_silent'=>is_string($v) && ($v==='' || preg_match('/^(?:[01]\d|2[0-3]):[0-5]\d-(?:[01]\d|2[0-3]):[0-5]\d$/D',$v)),
                    'position_locked','click_through','always_on_top','show_date','show_weekday','show_elapsed','show_members',
                    'cleaning_paired','float_switch_locked','web_only_switch','anim_enabled','anim_splash','anim_entrance','anim_switch',
                    'anim_low_power','remind_native','remind_classisland','remind_skip_weekend','float_resize_locked'=>is_bool($v),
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
        case 'select':
            // 远程直接选中某个正式小组（仅限当前显示范围；gid 必须是该区域正式名单里的小组）
            if (!in_array($value,['classroom','cleaning'],true)) fail('请选择范围');
            if (!in_array($value,$snap['scope']==='both' ? ['classroom','cleaning'] : [$snap['scope']],true)) fail('该区域当前未显示');
            $gid=trim(text('gid',40));
            $roster=$snap['roster']??[];
            $poolList=isset($roster[$value]) ? [$value] : (isset($roster['shared']) ? ['shared'] : []);
            $validGids=[];
            foreach($poolList as $rp) foreach($roster[$rp] as $gg) if(isset($gg['id'])) $validGids[]=$gg['id'];
            if ($gid==='' || !in_array($gid,$validGids,true)) fail('小组已变化，请刷新');
            $cmd['gid']=$gid;break;
        case 'temporary': case 'restore':
            $index=$in['index']??null;
            if (!is_int($index) || !isset($snap['groups'][$index]) || mb_strlen($value)>1000 || strpbrk($value,'<>')!==false) fail('名单格式不正确');
            $cmd['index']=$index;break;
        case 'penalty_undo':
            // 远程撤销最近一次被罚相关操作（由设备端判断是否有可撤销记录）
            break;
        case 'penalty_duty':
            // 远程：让被罚小组接管教室/清洁区当前值日（一键切换）
            if (!in_array($value,['classroom','cleaning'],true)) fail('请选择教室或清洁区');
            if (!in_array($value,$snap['scope']==='both' ? ['classroom','cleaning'] : [$snap['scope']],true)) fail('该区域当前未显示');
            if (empty($snap['penalty_group'])) fail('电脑上还没有被罚同学，请先选择被罚同学');
            break;
        case 'penalty_add':
            // 远程把被罚同学加入教室或清洁区本轮值日名单，或加入独立的被罚小组
            if (!in_array($value,['classroom','cleaning','group'],true)) fail('请选择加入教室、清洁区或新建被罚小组');
            if ($value!=='group' && !in_array($value,$snap['scope']==='both' ? ['classroom','cleaning'] : [$snap['scope']],true)) fail('该区域当前未显示');
            $namesIn=$in['names']??null;
            if (!is_array($namesIn) || !$namesIn || count($namesIn)>60) fail('请选择被罚同学');
            $namesOut=[];
            foreach ($namesIn as $nm) {
                if (!is_string($nm)) fail('被罚同学姓名格式不正确');
                $nm=trim($nm);
                if ($nm==='' || mb_strlen($nm)>40 || strpbrk($nm,'<>')!==false) fail('被罚同学姓名格式不正确');
                if (!in_array($nm,$namesOut,true)) $namesOut[]=$nm;
            }
            if (!$namesOut) fail('请选择被罚同学');
            $cmd['names']=$namesOut;
            $pgName=trim(text('name',80));
            if ($pgName!=='') {
                if (mb_strlen($pgName)>30 || strpbrk($pgName,'<>')!==false) fail('被罚小组名称格式不正确');
                $cmd['name']=$pgName;
            }
            break;
        case 'penalty_set_duty':
            // 远程：选好被罚同学后直接切为教室/清洁区值日（无需先新建被罚小组）
            $kind=text('kind',20);
            if (!in_array($kind,['classroom','cleaning'],true)) fail('请选择教室或清洁区值日');
            if (!in_array($kind,$snap['scope']==='both' ? ['classroom','cleaning'] : [$snap['scope']],true)) fail('该区域当前未显示');
            $namesIn=$in['names']??null;
            if (!is_array($namesIn) || !$namesIn || count($namesIn)>60) fail('请选择被罚同学');
            $namesOut=[];
            foreach ($namesIn as $nm) {
                if (!is_string($nm)) fail('被罚同学姓名格式不正确');
                $nm=trim($nm);
                if ($nm==='' || mb_strlen($nm)>40 || strpbrk($nm,'<>')!==false) fail('被罚同学姓名格式不正确');
                if (!in_array($nm,$namesOut,true)) $namesOut[]=$nm;
            }
            if (!$namesOut) fail('请选择被罚同学');
            $cmd['kind']=$kind;$cmd['names']=$namesOut;
            $pgName=trim(text('name',80));
            if ($pgName!=='') {
                if (mb_strlen($pgName)>30 || strpbrk($pgName,'<>')!==false) fail('被罚小组名称格式不正确');
                $cmd['name']=$pgName;
            }
            break;
        case 'penalty_set':
            // 修改/删除独立的被罚小组名单（空数组 = 删除被罚小组）
            $namesIn=$in['names']??null;
            if (!is_array($namesIn) || count($namesIn)>60) fail('被罚小组名单格式不正确');
            $namesOut=[];
            foreach ($namesIn as $nm) {
                if (!is_string($nm)) fail('被罚同学姓名格式不正确');
                $nm=trim($nm);
                if ($nm==='') continue;
                if (mb_strlen($nm)>40 || strpbrk($nm,'<>')!==false) fail('被罚同学姓名格式不正确');
                if (!in_array($nm,$namesOut,true)) $namesOut[]=$nm;
            }
            $cmd['names']=$namesOut;
            $pgName=trim(text('name',80));
            if ($pgName!=='') {
                if (mb_strlen($pgName)>30 || strpbrk($pgName,'<>')!==false) fail('被罚小组名称格式不正确');
                $cmd['name']=$pgName;
            }
            break;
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
