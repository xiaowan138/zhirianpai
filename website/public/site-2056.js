'use strict';
const $ = id => document.getElementById(id);
let session, registration=false, proofWidget, timer, listVersion=0, deviceCount=0;

function note(message){
  const out=$('notice'); (document.querySelector('dialog[open]')||document.body).append(out);
  out.textContent=message;out.hidden=false;clearTimeout(timer);timer=setTimeout(()=>out.hidden=true,4500);
}
async function api(action,data={}){
  const res=await fetch('/api.php',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':session?.csrf||''},body:JSON.stringify({action,...data}),signal:AbortSignal.timeout(30000)});
  const body=await res.json();
  if(!res.ok){if(res.status===401 && session?.email)location.reload();throw new Error(body.error||'操作失败');}
  return body;
}
function run(fn){return async e=>{e?.preventDefault();try{await fn(e);}catch(err){note(err.message||'连接失败，请稍后再试');}};}
function add(parent,tag,text='',cls=''){
  const el=document.createElement(tag);el.className=cls;el.textContent=text;parent.append(el);return el;
}
function button(parent,title,action,cls='outline'){
  const el=add(parent,'button',title,cls);el.type='button';el.onclick=run(action);return el;
}
document.querySelectorAll('.x').forEach(el=>el.onclick=()=>el.closest('dialog').close());
document.querySelectorAll('dialog').forEach(dialog=>{
  dialog.addEventListener('click',e=>{
    if(e.target!==dialog||dialog.id==='auth')return;
    const r=dialog.getBoundingClientRect();
    const outside=e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom;
    if(outside)dialog.close();
  });
});
document.querySelectorAll('a[href^="#"]:not([href="#"])').forEach(link=>{
  link.addEventListener('click',e=>{
    const target=document.querySelector(link.getAttribute('href'));
    if(!target)return;e.preventDefault();
    const reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
    target.scrollIntoView({behavior:reduce?'auto':'smooth',block:'start'});
  });
});

function syncSessionUI(){
  const online=!!session?.email;
  $('home').hidden=online;$('desk').hidden=!online;
  $('center').hidden=!online;$('footerCenter').hidden=!online;
  $('account').textContent=session?.nickname||session?.email||'';
  $('access').textContent=online?'退出登录':'登录控制台';
  $('access').className=online?'btn btn-ghost btn-sm':'btn btn-primary btn-sm';
}

$('access').onclick=$('start').onclick=run(async()=>{
  if(session?.email){await api('logout');location.reload();return;}
  session=await api('session');$('auth').show();
});

$('toggle').onclick=()=>{
  registration=!registration;
  $('extra').hidden=!registration;$('code').required=registration;
  $('password').autocomplete=registration?'new-password':'current-password';
  $('password').placeholder=registration?'至少 10 个字符':'';
  $('heading').textContent=registration?'创建账号':'登录控制台';
  $('submit').textContent=registration?'验证并注册':'登录';$('toggle').textContent=registration?'已有账号，去登录':'注册新账号';
  if(!registration||proofWidget)return;
  if(!session.captcha){note('本站尚未配置极验，注册暂未开放');return;}
  if($('gt-script'))return;
  const script=add(document.head,'script');script.id='gt-script';script.src='https://static.geetest.com/v4/gt4.js';
  script.onload=()=>window.initGeetest4({captchaId:session.captcha,product:'float',language:'zho'},obj=>{
    proofWidget=obj;obj.appendTo('#captcha');obj.onError(()=>note('验证加载失败，请刷新'));
  });
  script.onerror=()=>{script.remove();note('极验加载失败，请刷新后重试');};
};
$('send').onclick=run(async()=>{
  if(!$('email').reportValidity())return;
  const proof=proofWidget?.getValidate();if(!proof){note('请先完成人机验证');return;}
  $('send').disabled=true;
  try{await api('send',{email:$('email').value,proof});note('验证码已发送，10 分钟内有效');}
  finally{proofWidget.reset();$('send').disabled=false;}
});
$('credentials').onsubmit=run(async()=>{
  $('submit').disabled=true;
  try{await api(registration?'register':'login',{email:$('email').value,password:$('password').value,code:$('code').value});
    if(registration){try{localStorage.removeItem('duty-tour-done');}catch{}}
    if(pendingBind()){session=await api('session');syncSessionUI();await confirmPendingBind();}
    location.reload();}
  finally{$('submit').disabled=false;}
});

async function pairing(action,data){
  const result=await api(action,data);
  $('paircode').value=result.code;
  $('quickInstall').hidden=!result.device;
  if(result.device){
    const hash='__INSTALLER_SHA256__';
    const setup='ClassDuty2-Setup-2.1.1-win-x64.exe';
    if(!/^[a-f0-9]{64}$/i.test(hash)||location.protocol!=='https:'){
      $('copyCmd').disabled=true;$('installCmd').value='请联系站长获取安装包；或下载安装后，在电脑的「设置 → 官网与远程管理」点「生成绑定二维码」扫码绑定。';
    }else{
      const autobind=encodeURIComponent(result.code);
      $('installCmd').value=`powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $f=Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString()+'.exe'); Invoke-WebRequest -UseBasicParsing -Uri '${location.origin}/${setup}' -OutFile $f; if((Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash -ne '${hash}'){throw 'Installer checksum mismatch'}; Start-Process -FilePath $f -ArgumentList '--connect','--autobind=${autobind}'"`;
    }
  }
  $('pairing').showModal();await refresh();
}
$('pair').onclick=run(()=>pairing('pair',{}));
$('copyCmd').onclick=run(async()=>{await navigator.clipboard.writeText($('installCmd').value);note('已复制安装命令，不含配对码');});
$('reserve').onclick=()=>deviceForm('预创建设备','创建并获取安装命令',fields=>{
  const input=add(add(fields,'label','设备名称','field'),'input');
  input.placeholder='例如 高一三班';input.maxLength=20;input.required=true;
  return ()=>pairing('reserve',{label:input.value.trim()});
});
$('pairing').onclose=()=>$('paircode').value='';
$('copy').onclick=run(async()=>{await navigator.clipboard.writeText($('paircode').value);note('已复制，请粘贴到桌面端');});

const labels={classroom:'教室',cleaning:'清洁区',both:'两处',local:'沿用本机设置',blocked:'禁止打开管理界面',password:'需要网页指定的管理密码'};
function editor(title,explain,initial,submit){
  const field=$('field');field.replaceChildren();$('editTitle').textContent=title;$('explain').textContent=explain;
  const input=add(field,initial===null?'input':'textarea');
  if(initial===null){input.type='password';input.required=true;input.minLength=8;input.autocomplete='new-password';input.placeholder='至少 8 个字符，与登录密码分开';}
  else {input.value=initial;input.maxLength=1000;}
  $('editor').showModal();$('editor').onclose=()=>{field.replaceChildren();$('editForm').onsubmit=null;};
  $('editForm').onsubmit=run(async()=>{const value=input.value;$('editor').close();await submit(value);});
}

function inlineEditor(host,title,explain,initial,submit){
  document.querySelectorAll('#devices .inline-editor').forEach(el=>el.remove());
  const form=add(host,'form','','inline-editor');host.after(form);
  const label=add(form,'label',title,'field');
  const input=add(label,'textarea');input.value=initial||'';input.maxLength=1000;input.rows=2;
  add(form,'p',explain,'hint');
  const bar=add(form,'div','','inline-editor-actions');
  const save=add(bar,'button','保存调整','btn btn-primary btn-sm');save.type='submit';
  const cancel=add(bar,'button','取消','btn btn-secondary btn-sm');cancel.type='button';
  cancel.onclick=()=>form.remove();
  form.onsubmit=run(async()=>{
    save.disabled=true;cancel.disabled=true;
    try{await submit(input.value);form.remove();}
    finally{if(form.isConnected){save.disabled=false;cancel.disabled=false;}}
  });
  input.focus();
}

function render(d,now){
  const card=add($('devices'),'article','','device-card'), head=add(card,'div','','device-head'),snap=d.snapshot;
  const title=add(head,'div','','device-title');
  add(title,'h2',d.label);
  const online=d.seen&&now-d.seen<60;
  const status=add(head,'span','','device-status');
  status.classList.add(online?'is-online':d.seen?'is-off':'is-idle');
  add(status,'i');
  add(status,'span',`${online?'在线':d.seen?'离线':'等待首次连接'}${d.seen?'　'+new Date(d.seen*1000).toLocaleString():''}`);
  if(d.result)add(head,'p',d.result,'device-result');
  async function send(op,value,more={}){
    await api('command',{device:d.id,rev:snap.rev,op,value,...more});note('已提交，等待设备确认');await refresh();
  }
  if(!snap && d.result==='待安装'){
    button(add(card,'div','','row row-actions'),'安装命令与新配对码',()=>pairing('pair',{device:d.id}));
  }
  if(snap){
    const meta=add(card,'div','','device-meta');
    add(meta,'span',`显示范围　${labels[snap.scope]}`,'chip');
    add(meta,'span',`设置权限　${labels[snap.policy]}`,'chip');
    if(snap.options&&snap.options.web_only_switch===true)add(meta,'span','换组权限　仅网页','chip');
    if(snap.options&&!('web_only_switch' in snap.options))add(meta,'span','仅网页换组　需更新桌面端','chip');
    if(!online||d.waiting){
      const warn=add(card,'p',online?'正在等待电脑确认上一条操作，确认后才能继续操作。':'电脑当前离线，以下操作暂时不可用；等设备重新上线并同步后再试。','device-offline');
      warn.setAttribute('role','status');
    }
    const groups=add(card,'div','','device-groups');
    snap.groups.forEach((g,index)=>{
      const line=add(groups,'div','','group-row');
      line.classList.toggle('is-temporary',!!g.temporary);
      const info=add(line,'div','','group-info');
      const name=add(info,'strong',g.penalty?`${labels[g.kind]}值日`:`${labels[g.kind]} · ${g.name}`);
      if(g.penalty)add(name,'em','被罚','tag tag-warn');
      else if(g.temporary)add(name,'em','临时','tag tag-warn');
      add(info,'span',g.members||'暂无成员','group-members');
      const ops=add(line,'div','','group-ops');
      button(ops,'临时换人',()=>inlineEditor(line,'调整本轮成员','用顿号或换行分隔姓名，增删后提交。换组后自动恢复。',g.members,value=>send('temporary',value,{index})));
      if(g.penalty)button(ops,'编辑被罚名单',()=>editPenaltyDialog());
      else if(g.temporary)button(ops,'恢复名单',()=>send('restore','',{index}),'outline remove');
    });
    const moves=add(card,'div','','row row-actions');
    add(moves,'strong','换组','row-label');
    for(const key of (snap.scope==='both'?['both','classroom','cleaning']:[snap.scope])){
      button(moves,key==='both'?'两处一起换组':labels[key]+'换组',()=>{if(confirm(`确定为${labels[key]}换组？该区域临时调整将结束。`))return send('advance',key);},'');
    }
    for(const key of (snap.scope==='both'?['classroom','cleaning']:[snap.scope])){
      const picked=snap.groups.find(g=>g.kind===key);
      button(moves,`直接选${labels[key]}组`,()=>deviceForm('直接选择'+labels[key]+'值日组','切换到所选小组',fields=>{
        add(fields,'p','从正式名单里直接选中一组作为当前值日。会结束该区域本轮的临时调整，并记入更换记录。','hint');
        const pool=snap.roster&&snap.roster[key]?snap.roster[key]:(snap.roster?snap.roster.shared:null);
        const sel=add(add(fields,'label','选择'+labels[key]+'小组','field'),'select');
        (pool||[]).forEach(g=>{const op=add(sel,'option',`${g.name}　${g.members||'暂无成员'}`);op.value=g.id;});
        if(picked)sel.value=picked.id;
        return ()=>{if(!sel.value)return note('请选择小组');return send('select',key,{gid:sel.value});};
      }));
    }
    function penaltyPicker(key,label){
      const editingGroup=key==='group'&&!!snap.penalty_group;
      return ()=>deviceForm(editingGroup?'编辑被罚小组':('被罚加入'+label),editingGroup?'保存被罚小组':`加入${label}`,fields=>{
        add(fields,'p',key==='group'
          ? (editingGroup
            ? '已勾选当前被罚小组成员：取消勾选即可移出，也可以勾选或手填新同学加入。保存后整个被罚小组以本次选择为准；不进入教室/清洁区本轮名单，也不修改正式小组。'
            : '选择被罚同学（可多选，也可手动填写名单里没有的名字）。会建立独立的「被罚小组」，单独显示在悬浮窗和管理页，不进入教室/清洁区本轮名单，也不修改正式小组。')
          : '选择被罚同学（可多选，也可手动填写名单里没有的名字）。加入后会直接出现在'+label+'当前这一轮的值日名单里，不修改正式小组；该区域换组后自动恢复原名单。','hint');
        let nameInput=null;
        if(key==='group'){
          const nameLabel=add(fields,'label','被罚小组名称','field');
          nameInput=add(nameLabel,'input');nameInput.placeholder='被罚小组';nameInput.maxLength=30;nameInput.required=true;
          nameInput.value=(snap.penalty_group&&snap.penalty_group.name)||'被罚小组';
        }
        const names=[];
        const seen=new Set();
        const addName=n=>{const nm=String(n||'').trim();if(!nm||seen.has(nm))return;seen.add(nm);names.push(nm);};
        for(const pool of Object.values(snap.roster||{}))for(const g of pool)for(const n of String(g.members||'').split(/[\s、，,；;\/|｜]+/))addName(n);
        const groupMembers=(snap.penalty_group&&snap.penalty_group.members)||'';
        if(key==='group')for(const n of groupMembers.split(/[\s、，,；;\/|｜]+/))addName(n);
        const picker=add(fields,'div','','pen-picker');
        const status=add(picker,'div','','pen-status');
        const search=add(status,'input');search.type='search';search.placeholder='搜索姓名…';search.setAttribute('aria-label','搜索姓名');
        search.onkeydown=e=>{if(e.key==='Enter')e.preventDefault();};
        const counter=add(status,'span','已选 0 人','pen-count');
        counter.setAttribute('aria-live','polite');
        const list=add(picker,'div','','pen-list');
        list.setAttribute('role','group');list.setAttribute('aria-label','被罚同学名单');
        const pickedSet=new Set(groupMembers.split(/[\s、，,；;\/|｜]+/).map(x=>x.trim()).filter(Boolean));
        const rows=[];
        for(const nm of names){
          const row=add(list,'label','','pen-check');const cb=add(row,'input');cb.type='checkbox';cb.value=nm;
          if(key==='group'&&pickedSet.has(nm))cb.checked=true;
          add(row,'span',nm);rows.push(row);
        }
        if(!names.length)add(picker,'p','这个班级还没有正式名单里的姓名，可在下方手动填写。','hint');
        const refreshCount=()=>{counter.textContent=`已选 ${list.querySelectorAll('input:checked').length} 人`;};
        list.addEventListener('change',refreshCount);
        refreshCount();
        search.oninput=()=>{const q=search.value.trim().toLowerCase();for(const row of rows)row.hidden=!!q&&!row.textContent.toLowerCase().includes(q);};
        const extraLabel=add(fields,'label','名单里没有的名字（可选，用顿号或换行分隔）','field');
        const extra=add(extraLabel,'textarea');extra.rows=2;extra.placeholder='例如：外班借读生';
        return ()=>{
          const picked=[...list.querySelectorAll('input:checked')].map(x=>x.value);
          for(const n of String(extra.value||'').split(/[\s、，,；;\/|｜]+/)){const t=n.trim();if(t&&!picked.includes(t))picked.push(t);}
          if(!picked.length)return note('请至少选择或填写一位被罚同学');
          if(key==='group'){
            const name=String((nameInput&&nameInput.value)||'').trim()||'被罚小组';
            return confirmPenaltyChange('保存被罚小组「'+name+'」', (snap.penalty_group&&snap.penalty_group.members)||'', picked.join('、'), ()=>send('penalty_set','',{names:picked,name}));
          }
          return send('penalty_add',key,{names:picked});
        };
      });
    }
    function editPenaltyDialog(){
      const pg=snap.penalty_group||{name:'被罚小组',members:''};
      deviceForm('编辑被罚小组','保存被罚小组',fields=>{
        add(fields,'p','已勾选当前被罚小组成员：取消勾选即可移出，也可以勾选或手填新同学加入。保存后以本次选择为准；不影响正式小组与本轮值日。','hint');
        const nameLabel=add(fields,'label','被罚小组名称','field');
        const nameInput=add(nameLabel,'input');nameInput.maxLength=30;nameInput.required=true;nameInput.value=pg.name||'被罚小组';
        const members=String(pg.members||'').split(/[\s、，,；;\/|｜]+/).map(x=>x.trim()).filter(Boolean);
        const box=add(fields,'div','','pen-list');
        const rows=[];
        for(const nm of members){const row=add(box,'label','','pen-check');const cb=add(row,'input');cb.type='checkbox';cb.checked=true;cb.value=nm;add(row,'span',nm);rows.push(row);}
        const extraLabel=add(fields,'label','再加一些名字（可选，用顿号或换行分隔）','field');
        const extra=add(extraLabel,'textarea');extra.rows=2;extra.placeholder='例如：外班借读生';
        add(fields,'p','取消勾选的同学会被移出被罚小组；全不选保存将删除被罚小组。','hint');
        return ()=>{
          const names=[];
          for(const row of rows){const cb=row.querySelector('input');if(cb&&cb.checked)names.push(cb.value);}
          for(const n of String(extra.value||'').split(/[\s、，,；;\/|｜]+/)){const t=n.trim();if(t&&!names.includes(t))names.push(t);}
          if(!names.length&&!confirm('没有选中任何同学，保存将删除整个被罚小组。继续吗？'))return;
          return send('penalty_set','',{names,name:nameInput.value.trim()||'被罚小组'});
        };
      });
    }
    function confirmPenaltyChange(kindLabel, before, after, doSend){
      // 变更预览：显示「当前名单 → 变更后名单」再确认提交
      const body=add(document.createElement('div'),'div','','pen-diff');
      add(body,'p','请确认以下变更：','hint');
      const row=add(body,'div','','pen-diff-row');
      const left=add(row,'div','','pen-diff-col');add(left,'strong','当前','');add(left,'p',before||'（空）','');
      const arrow=add(row,'span','→','pen-diff-arrow');
      const right=add(row,'div','','pen-diff-col');add(right,'strong','变更后','');add(right,'p',after||'（空）','');
      const ok=confirm(`${kindLabel}\n\n当前：${before||'（空）'}\n→ 变更后：${after||'（空）'}`);
      if(!ok)return;
      return doSend();
    }
    function dutyPicker(key){
      return ()=>deviceForm('切为'+labels[key]+'值日','切为'+labels[key]+'值日',fields=>{
        add(fields,'p','选择被罚同学后，他们就直接成为'+labels[key]+'值日：设备端和官网只显示「'+labels[key]+'」这一张，不再单独显示被罚小组。不修改正式小组，换组或恢复后回到正常值日。','hint');
        const pg=snap.penalty_group;
        const nameLabel=add(fields,'label','被罚小组名称（可选）','field');
        const nameInput=add(nameLabel,'input');nameInput.maxLength=30;nameInput.value=(pg&&pg.name)||'被罚小组';
        const names=[];const seen=new Set();
        const addName=n=>{const nm=String(n||'').trim();if(!nm||seen.has(nm))return;seen.add(nm);names.push(nm);};
        for(const pool of Object.values(snap.roster||{}))for(const g of pool)for(const n of String(g.members||'').split(/[\s、，,；;\/|｜]+/))addName(n);
        const current=(pg&&pg.members)||'';
        for(const n of current.split(/[\s、，,；;\/|｜]+/))addName(n);
        const picker=add(fields,'div','','pen-picker');
        const status=add(picker,'div','','pen-status');
        const search=add(status,'input');search.type='search';search.placeholder='搜索姓名…';search.setAttribute('aria-label','搜索姓名');
        search.onkeydown=e=>{if(e.key==='Enter')e.preventDefault();};
        const counter=add(status,'span','已选 0 人','pen-count');
        const list=add(picker,'div','','pen-list');
        const pickedSet=new Set(current.split(/[\s、，,；;\/|｜]+/).map(x=>x.trim()).filter(Boolean));
        const rows=[];
        for(const nm of names){
          const row=add(list,'label','','pen-check');const cb=add(row,'input');cb.type='checkbox';cb.value=nm;
          if(pickedSet.has(nm))cb.checked=true;
          add(row,'span',nm);rows.push(row);
        }
        if(!names.length)add(picker,'p','这个班级还没有正式名单里的姓名，可在下方手动填写。','hint');
        const refreshCount=()=>{counter.textContent=`已选 ${list.querySelectorAll('input:checked').length} 人`;};
        list.addEventListener('change',refreshCount);refreshCount();
        search.oninput=()=>{const q=search.value.trim().toLowerCase();for(const row of rows)row.hidden=!!q&&!row.textContent.toLowerCase().includes(q);};
        const extraLabel=add(fields,'label','名单里没有的名字（可选，用顿号或换行分隔）','field');
        const extra=add(extraLabel,'textarea');extra.rows=2;extra.placeholder='例如：外班借读生';
        return ()=>{
          const picked=[...list.querySelectorAll('input:checked')].map(x=>x.value);
          for(const n of String(extra.value||'').split(/[\s、，,；;\/|｜]+/)){const t=n.trim();if(t&&!picked.includes(t))picked.push(t);}
          if(!picked.length)return note('请至少选择或填写一位被罚同学');
          const curNow=(snap.groups.find(g=>g.kind===key)||{}).members||'';
          return confirmPenaltyChange('把被罚同学切为'+labels[key]+'值日', curNow, picked.join('、'), ()=>send('penalty_set_duty','',{kind:key,names:picked,name:(nameInput.value||'').trim()||'被罚小组'}));
        };
      });
    }
    const pen=add(card,'div','','row row-actions');
    add(pen,'strong','被罚值日','row-label');
    for(const key of (snap.scope==='both'?['classroom','cleaning']:[snap.scope])){
      const active=snap.groups.some(g=>g.kind===key&&g.penalty);
      if(active)button(pen,`恢复${labels[key]}原小组`,()=>send('penalty_duty',key),'');
      else button(pen,`切为${labels[key]}值日`,dutyPicker(key));
    }
    if(snap.penalty_undo){
      button(pen,'撤销上一次被罚操作',()=>{if(confirm(`撤销最近一次被罚操作「${snap.penalty_undo}」，恢复到操作前的名单？`))return send('penalty_undo','');},'outline');
    }
    const penAdd=add(card,'div','','row row-actions');
    add(penAdd,'strong','被罚加入','row-label');
    for(const key of (snap.scope==='both'?['classroom','cleaning']:[snap.scope])){
      button(penAdd,`加入${labels[key]}本轮`,penaltyPicker(key,`${labels[key]}本轮`));
    }
    button(penAdd,snap.penalty_group?'编辑被罚小组':'保存为被罚小组',snap.penalty_group?editPenaltyDialog:penaltyPicker('group','被罚小组'));
    if(snap.penalty_group&&!snap.groups.some(g=>g.penalty)){
      const pg=snap.penalty_group;
      const block=add(card,'details','','device-set');block.open=true;
      add(block,'summary',`被罚小组 · ${(pg.members||'').split(/[\s、，,；;\/|｜]+/).filter(Boolean).length} 人`);
      const body=add(block,'div','','device-set-body');
      const info=add(body,'div','','') ; add(info,'strong',pg.name||'被罚小组');
      add(body,'span',pg.members||'暂无成员','group-members');
      add(body,'p','还没有切到值日。点上方「切为教室值日 / 切为清洁区值日」后，被罚小组就成为该区域当前值日，不再单独显示。','hint');
      const ops=add(body,'div','','group-ops');
      button(ops,'编辑名单',editPenaltyDialog);
      button(ops,'删除被罚小组',()=>{if(confirm('确定删除被罚小组？'))return send('penalty_set','',{names:[]});},'outline remove');
    }
    const scope=add(card,'div','','row row-actions');add(scope,'strong','显示范围','row-label');
    add(scope,'span','当前：'+labels[snap.scope],'row-current');
    for(const key of ['both','classroom','cleaning'])if(snap.scope!==key)button(scope,key==='both'?'同时显示两处':'只显示'+labels[key],()=>send('scope',key));
    const policy=add(card,'div','','row row-actions');add(policy,'strong','设置权限','row-label');
    add(policy,'span','当前：'+labels[snap.policy],'row-current');
    button(policy,'沿用本机',()=>send('policy','local'));
    button(policy,'设置管理密码',()=>editor('设置设备管理密码','打开管理界面需要此密码。如果本机已有密码，两项都需验证。',null,pin=>send('policy','password',{pin})));
    button(policy,'禁止打开',()=>{if(confirm('将关闭电脑管理窗口，未保存的更改可能丢失。可在此恢复或通过本机恢复码解绑。'))return send('policy','blocked');},'outline remove');
    if(snap.options)button(policy,'应用设置',()=>optionsForm(snap.options,send));
    if(snap.roster)renderRoster(card,snap,d,send);
    if(!online||d.waiting)card.querySelectorAll('button').forEach(b=>b.disabled=true);
  }
  button(add(card,'div','','row row-footer'),'移除设备',async()=>{if(confirm('确定解除绑定并删除该设备在本站保存的名单？')){await api('revoke',{device:d.id});await refresh();}},'outline remove');
}
async function refresh(){
  const version=++listVersion,data=await api('list');if(version!==listVersion)return;
  deviceCount=data.devices.length;
  $('stats').textContent=`用户编号 ${session.uid}　·　已绑定 ${data.devices.length} 台设备　·　注册于 ${session.created.slice(0,10)}`;
  $('devices').replaceChildren();data.devices.forEach(d=>render(d,data.time));
  if(!data.devices.length)add($('devices'),'div','还没有连接教室电脑。点「新建设备」获取安装命令，或让电脑打开「连接官网」后用扫码绑定。','empty');
}
$('refresh').onclick=run(refresh);
run(async()=>{
  session=await api('session');syncSessionUI();
  if(!session.email){await handleBindLink();return;}
  if(location.hash==='#feedback')await showReports();
  await refresh();setInterval(run(async()=>{if(!document.hidden&&!document.querySelector('dialog[open]'))await refresh();}),8000);
  try{await handleBindLink();}catch{}
  maybeAutoTour();
})();

function setTheme(dark){
  document.documentElement.dataset.theme=dark?'dark':'light';
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content',dark?'#1f1f1f':'#f3f3f3');
  $('themeLabel').textContent=dark?'浅色':'深色';
  $('profileThemeLabel').textContent=dark?'切换为浅色外观':'切换为深色外观';
  $('theme').setAttribute('aria-pressed',String(dark));
}
let savedTheme;
try{savedTheme=localStorage.getItem('duty-theme');}catch{}
setTheme(savedTheme?savedTheme==='dark':matchMedia('(prefers-color-scheme: dark)').matches);
$('theme').onclick=$('profileTheme').onclick=()=>{
  setTheme(document.documentElement.dataset.theme!=='dark');
  try{localStorage.setItem('duty-theme',document.documentElement.dataset.theme);}catch{}
};
function openCenter(){
  $('identity').textContent=session.email;$('nickname').value=session.nickname;
  $('stats').textContent=`用户编号 ${session.uid}　·　已绑定 ${deviceCount} 台设备　·　注册于 ${session.created.slice(0,10)}`;
  $('profile').showModal();
}
$('center').onclick=$('footerCenter').onclick=$('sideCenter').onclick=openCenter;
$('profile').onclose=()=>$('passForm').reset();
$('nameForm').onsubmit=run(async()=>{
  const nickname=$('nickname').value.trim();await api('profile',{nickname});session.nickname=nickname;
  $('account').textContent=nickname||session.email;note('昵称已保存');
});
$('passForm').onsubmit=run(async()=>{
  await api('password',{old:$('oldPass').value,password:$('newPass').value});location.reload();
});

const expanded=new Set();
function renderRoster(card,snap,device,send){
  const block=add(card,'details','','roster');add(block,'summary','小组管理　·　正式名单');
  block.open=expanded.has(device.id);
  block.ontoggle=()=>{if(block.isConnected)block.open?expanded.add(device.id):expanded.delete(device.id);};
  for(const [pool,groups] of Object.entries(snap.roster)){
    const label=pool==='shared'?'教室与清洁区共用':labels[pool];
    const section=add(block,'div','','roster-pool');
    const heading=add(section,'div','','row roster-head');add(heading,'strong',`${label}　${groups.length} 组`,'row-label');
    function edit(index,group){
      $('groupTitle').textContent=group?'编辑正式小组':'新增小组';
      $('groupName').value=group?.name||'';$('groupMembers').value=group?.members||'';
      $('groupEditor').showModal();
      $('groupForm').onsubmit=run(async()=>{
        const name=$('groupName').value.trim(),members=$('groupMembers').value;
        if(!name){note('请输入组名');return;}
        $('groupEditor').close();await send(group?'group_edit':'group_add',members,{pool,index,name});
      });
    }
    button(heading,'＋ 新增小组',()=>edit(-1));
    groups.forEach((group,index)=>{
      const line=add(section,'div','','group roster-row');
      const info=add(line,'div','','group-info');
      add(info,'strong',`${index+1}. ${group.name}`);add(info,'span',group.members||'暂无成员','group-members');
      const ops=add(line,'div','','group-ops');
      const change=op=>send(op,'',{pool,index});
      button(ops,'编辑',()=>edit(index,group));
      if(snap.options&&groups.length>1&&group.members.trim()){
        button(ops,'调组',()=>deviceForm('移动一名成员','确认调组',fields=>{
          const member=add(add(fields,'label','选择成员','field'),'select');
          group.members.split(/[\s、，,；;\/|｜]+/).filter(Boolean).forEach((name,i)=>add(member,'option',`${i+1}. ${name}`).value=i);
          const dest=add(add(fields,'label','移入小组','field'),'select');
          groups.forEach((g,i)=>{if(i!==index)add(dest,'option',`${i+1}. ${g.name}`).value=i;});
          return ()=>send('member_move','',{pool,index,destination:Number(dest.value),member:Number(member.value)});
        }));
      }
      if(index>0)button(ops,'上移',()=>change('group_up'));
      if(index<groups.length-1)button(ops,'下移',()=>change('group_down'));
      if(groups.length>1)button(ops,'删除',()=>{if(confirm(`确认从正式名单中删除「${group.name}」？`))return change('group_delete');},'outline remove');
    });
  }
}

async function loadTickets(offset=0){
  const data=await api('reports',{offset});const list=$('tickets');list.replaceChildren();
  if(!data.items.length)add(list,'p','暂无反馈','empty');
  for(const ticket of data.items){
    const entry=add(list,'details','','ticket');
    const summary=add(entry,'summary');
    add(summary,'span',`#${ticket.id} ${ticket.title}`,'ticket-title');
    add(summary,'span',ticket.status,'ticket-status');
    const meta=add(entry,'small',`${ticket.created}　${ticket.version}`,'ticket-meta');
    add(entry,'p',ticket.body,'ticket-body');
    if(ticket.reply)add(entry,'p','站点回复　'+ticket.reply,'ticket-reply');
    if(session.support){
      const reply=add(entry,'textarea');reply.value=ticket.reply||'';reply.maxLength=2000;
      const bar=add(entry,'div','','ticket-admin');
      const state=add(bar,'select');for(const name of ['待处理','处理中','已解决','需补充'])add(state,'option',name);
      state.value=ticket.status;
      button(bar,'更新处理结果',async()=>{await api('reply',{id:ticket.id,status:state.value,reply:reply.value});await loadTickets(offset);note('已更新');},'');
    }
  }
  if(offset||data.next){
    const pager=add(list,'div','','pager');
    if(offset)button(pager,'上一页',()=>loadTickets(offset-20));
    if(data.next)button(pager,'下一页',()=>loadTickets(offset+20));
  }
}
async function showReports(){
  if(!session?.email){location.hash='feedback';await $('access').onclick();note('请登录后提交反馈或查看进度');return;}
  $('profile').close();$('reportHeading').textContent=session.support?'反馈处理台':'我的反馈';
  $('reports').showModal();await loadTickets();
}
$('reports').onclose=()=>{if(location.hash==='#feedback')history.replaceState(null,'','/');};
$('feedback').onclick=$('profileFeedback').onclick=$('sideFeedback').onclick=run(showReports);
$('reportForm').onsubmit=run(async()=>{
  const form=$('reportForm'),submit=form.querySelector('button');submit.disabled=true;
  try{const result=await api('report',{title:$('bugTitle').value,version:$('bugVersion').value,body:$('bugText').value});form.reset();await loadTickets();note('反馈已提交，编号 #'+result.id);}
  finally{submit.disabled=false;}
});

function deviceForm(title,submit,build){
  const dialog=$('deviceForm'), fields=$('deviceFields');
  fields.replaceChildren();$('deviceTitle').textContent=title;$('deviceSave').textContent=submit;
  const save=build(fields);
  $('deviceEdit').onsubmit=run(async()=>{dialog.close();await save();});
  dialog.showModal();
}
function optionsForm(opts,send){
  deviceForm('应用设置','保存到电脑',fields=>{
    const read={};
    const sections=[['换组权限',{web_only_switch:'仅网页换组（禁用本机手动切换并暂停自动换组）'}],
      ['悬浮窗',{position_locked:'锁定位置',click_through:'鼠标穿透',always_on_top:'置顶',show_members:'成员姓名',show_date:'日期',show_weekday:'星期',show_elapsed:'换组间隔',float_switch_locked:'换组需要方向解锁',float_resize_locked:'锁定放大缩小'}],
      ['排班与外观',{cleaning_paired:'清洁区两组同时值日',cleaning_direction:'共用名单清洁区方向',classroom_layout:'教室显示',skin:'主题',opacity:'不透明度 (%)',float_scale:'姓名大小'}],
      ['提醒',{remind_native:'本机提醒',remind_skip_weekend:'周末不提醒',remind_classisland:'插件提醒',remind_times:'时间，如 07:40,16:20',remind_silent:'静音，如 12:00-13:30'}],
      ['动画',{anim_enabled:'启用动画',anim_splash:'开机动画',anim_switch:'换组淡入',anim_entrance:'入场动画',anim_low_power:'低性能模式'}]];
    const choices={cleaning_direction:{forward:'正序',reverse:'倒序'},classroom_layout:{single:'当前组',paired:'两组同时值日',side:'并排预览',stack:'上下预览',current_next:'下方预览'},skin:{glass:'雾面玻璃',teal:'墨绿磨砂',warm:'暖灯深灰',chalk:'黑板报',paper:'纸白值日册',exercise:'作业本',sticky:'便签墙',kraft:'牛皮纸档案',linen:'青瓷',contrast:'黑白投影',berry:'梅子紫',blueprint:'蓝图',fluent:'云白管理台'},float_scale:{0.75:'75%',0.9:'90%',1:'100%',1.1:'110%',1.25:'125%',1.5:'150%'}};
    for(const [title,items] of sections){
      add(fields,'h3',title);
      if(title==='换组权限'&&!('web_only_switch' in opts)){
        const warn=add(fields,'p','当前设备尚未上报「仅网页换组」能力，教室电脑上的桌面程序可能还是旧版。请先安装新版桌面安装包并重启程序，等设备同步后再打开本窗口；下面其他设置仍可保存。','hint');
        warn.setAttribute('role','note');
        continue;
      }
      for(const [key,label] of Object.entries(items)){
        if(!(key in opts))continue;
        const row=add(fields,'label',label,'pref-row'), value=opts[key];
        const input=add(row,choices[key]?'select':'input');
        if(typeof value==='boolean'){
          input.type='checkbox';input.checked=value;read[key]=()=>input.checked;
        }else if(choices[key]){
          for(const [id,name] of Object.entries(choices[key]))add(input,'option',name).value=id;
          input.value=value;read[key]=()=>key==='float_scale'?Number(input.value):input.value;
        }else if(key==='opacity'){
          input.type='number';input.min=30;input.max=100;input.required=true;input.value=Math.round(value*100);read[key]=()=>Number(input.value)/100;
        }else{input.value=value;input.maxLength=240;read[key]=()=>input.value.trim().replaceAll('，',',');}
      }
    }
    return ()=>{
      const changes={};for(const [key,get] of Object.entries(read))if(get()!==opts[key])changes[key]=get();
      if(!Object.keys(changes).length)return note('设置没有变化');
      if(changes.click_through&&!confirm('穿透后请在托盘菜单中恢复点击。确定开启？'))return;
      if(changes.web_only_switch===true&&!confirm('开启「仅网页换组」后，本机按钮、悬浮窗、下拉选组和自动换组都会暂停，只能在本网页控制台换组。确定开启？'))return;
      return send('preferences','',{changes});
    };
  });
}

/* ---------------------------------------------------------------------
   扫码 / 自动绑定：桌面端发起请求后，这里显示待确认列表。
   用户登录后在控制台确认，桌面端自动拿到设备凭证，不再手输配对码。
--------------------------------------------------------------------- */
/* ---------------------------------------------------------------------
   可视化新手引导：圈住页面元素 + 气泡说明 + 下一步
   教程内容按当前登录状态切换：首页/登录/控制台。
--------------------------------------------------------------------- */
const TOUR_HOME=[
  {sel:'.hero-cta a.btn-primary',title:'第一步：下载并安装桌面程序',text:'老师先在教室电脑上安装值日安排，打开后就能看到悬浮窗。日常排班、自动换组和提醒都在本机完成，不需要登录网站也能用。'},
  {sel:'#access',title:'第二步：登录或注册账号',text:'官网是官方统一部署的站点，所有学校共用同一个网站，不需要每个学校自己部署。点这里登录；第一次使用可以注册账号，并完成邮箱验证。'},
  {sel:'#guide',title:'第三步：用扫码绑定连接电脑',text:'在电脑的「值日安排 → 设置 → 官网与远程管理」点「生成绑定二维码」，再用手机扫码或打开官网，在控制台确认绑定即可，电脑会自动连上，不用手动输入配对码。'},
  {sel:'#download',title:'第四步：下载安装包',text:'也可以直接到下载区拿到 Windows 安装包；下载后请核对页面给出的 SHA-256 校验值。'}
];
const TOUR_CONSOLE=[
  {sel:'#reserve',title:'① 新建设备或安装软件',text:'点「新建设备」填写教室名称，网站会给出安装命令。也可以直接到官网下载安装桌面程序；装好后用扫码绑定连接官网。',prepare:()=>closeAllDialogs()},
  {sel:'#pair',title:'② 扫码绑定（推荐）',text:'在电脑上打开「值日安排 → 设置 → 官网与远程管理」，点「生成绑定二维码」；用手机扫一扫或打开链接，在官网确认后电脑会自动连接。不需要手动输入配对码，旧版配对码入口仍作为备用。',prepare:()=>{}},
  {sel:'#devices .device-card, #devices .empty',title:'③ 设备卡片',text:'已绑定的教室电脑显示在这里。在线时可以调整本轮成员、切换小组、设置显示范围和远程选项；看到「已应用」才算设备确认。'},
  {sel:'#sideFeedback',title:'问题反馈',text:'遇到问题时，在「问题反馈」里提交 Bug；处理进度只有你和站长能看到，请不要填写学生姓名或密码。'},
  {sel:'#sideCenter',title:'用户中心',text:'在用户中心可以修改昵称和密码、查看绑定设备数量。修改密码后其他会话与未用配对码会失效。'},
  {sel:'#tourStart',title:'随时重看新手引导',text:'以后想再看这份引导，点控制台顶部的「新手引导」按钮就行。'}
];
let tourState=null;

function closeAllDialogs(){
  document.querySelectorAll('dialog[open]').forEach(d=>{try{d.close();}catch{}});
}
function tourItems(){
  const online=!!session?.email;
  return (online?TOUR_CONSOLE:TOUR_HOME).map(item=>({...item}));
}
function tourPick(items){
  return items.find(item=>{
    if(item.optional)return true;
    if(item.hidden)return !session?.email;
    return document.querySelector(item.sel);
  });
}
function positionTour(){
  if(!tourState)return;
  const {item,items,index}=tourState;
  const ring=$('tourRing'),card=$('tourCard');
  if(item.hidden){ring.hidden=true;}
  else{
    const el=document.querySelector(item.sel);
    if(el){
      const r=el.getBoundingClientRect();
      const pad=6;
      ring.hidden=false;
      ring.style.left=Math.max(0,r.left-pad)+'px';
      ring.style.top=Math.max(0,r.top-pad)+'px';
      ring.style.width=Math.max(8,r.width+pad*2)+'px';
      ring.style.height=Math.max(8,r.height+pad*2)+'px';
      const vw=window.innerWidth,vh=window.innerHeight;
      const cw=Math.min(340,vw-24),ch=card.offsetHeight||170;
      let left=r.left+r.width+14;
      if(left+cw>vw-10)left=r.left-cw-14;
      if(left<10)left=Math.min(vw-cw-10,Math.max(10,r.left));
      let top=Math.min(vh-ch-10,Math.max(10,r.top));
      if(r.top+r.height+14+ch<vh-10)top=r.top+r.height+14;
      card.style.left=left+'px';card.style.top=top+'px';
    }else{ring.hidden=true;}
  }
  $('tourStep').textContent=String(index+1);
  $('tourTotal').textContent=String(items.length);
  $('tourTitle').textContent=item.title;
  $('tourText').textContent=item.text;
  $('tourPrev').disabled=index===0;
  $('tourNext').textContent=index===items.length-1?'完成':'下一步';
}
function showTourStep(index){
  if(!tourState)return;
  const items=tourState.items;
  index=Math.max(0,Math.min(items.length-1,index));
  const item=items[index];
  tourState.index=index;tourState.item=item;
  if(item.prepare)try{item.prepare();}catch{}
  if(item.hidden){
    // 未登录的首页没有控制台，用下载区/登录按钮作为讲解焦点
  }
  if(!item.hidden && item.sel){
    const el=document.querySelector(item.sel);
    if(el&&el.scrollIntoView){el.scrollIntoView({behavior:'smooth',block:'center'});}
  }
  $('tourNext').disabled=false;
  setTimeout(positionTour,260);
}
function startTour(force){
  closeAllDialogs();
  const items=tourItems();
  const root=$('tourRoot');
  if(!root||!items.length)return;
  root.hidden=false;
  tourState={items,index:0,item:items[0]};
  // 没有控制台时，首页第一项指向下载按钮
  showTourStep(0);
}
function endTour(mark){
  const root=$('tourRoot');
  if(root)root.hidden=true;
  tourState=null;
  try{if(mark)localStorage.setItem('duty-tour-done','1');}catch{}
}
function setupTour(){
  const root=$('tourRoot');
  if(!root)return;
  $('tourNext').onclick=()=>{
    if(!tourState)return;
    if(tourState.index>=tourState.items.length-1){endTour(true);return;}
    showTourStep(tourState.index+1);
  };
  $('tourPrev').onclick=()=>{if(tourState)showTourStep(tourState.index-1);};
  $('tourSkip').onclick=()=>endTour(true);
  $('tourMask').onclick=()=>endTour(true);
  document.addEventListener('keydown',e=>{
    if(!tourState)return;
    if(e.key==='Escape')endTour(true);
    if(e.key==='ArrowRight')$('tourNext').click();
    if(e.key==='ArrowLeft'&&!$('tourPrev').disabled)$('tourPrev').click();
  });
  window.addEventListener('resize',positionTour);
  window.addEventListener('scroll',positionTour,{passive:true});
  const start=$('tourStart');
  if(start)start.onclick=run(async()=>{startTour(true);});
}
function maybeAutoTour(){
  if(!session?.email)return;
  let done=false;
  try{done=localStorage.getItem('duty-tour-done')==='1';}catch{}
  if(done)return;
  const params=new URLSearchParams(location.search);
  if(params.get('tour')==='0')return;
  setTimeout(()=>{if(session?.email&&!tourState&&!document.querySelector('dialog[open]'))startTour(false);},700);
}
setupTour();

/* ---------------------------------------------------------------------
   扫码 / 绑定链接：桌面端生成的链接形如 /?bind=<id>&k=<secret>。
   已登录用户打开链接时自动确认；未登录先记下，登录后继续确认。
--------------------------------------------------------------------- */
function pendingBind(){
  try{return sessionStorage.getItem('duty-bind')||'';}catch{return '';}
}
function clearPendingBind(){
  try{sessionStorage.removeItem('duty-bind');}catch{}
}
async function handleBindLink(){
  const params=new URLSearchParams(location.search);
  const bind=params.get('bind'), key=params.get('k');
  if(!bind||!key)return false;
  try{sessionStorage.setItem('duty-bind',JSON.stringify({bind,key}));}catch{}
  history.replaceState(null,'',location.pathname);
  if(!session?.email){
    note('请先登录官网，登录后会自动确认这台电脑的绑定');
    return true;
  }
  return confirmPendingBind();
}
async function confirmPendingBind(){
  const raw=pendingBind();
  if(!raw)return false;
  if(!session?.email)return false;
  let data;
  try{data=JSON.parse(raw);}catch{clearPendingBind();return false;}
  try{
    await api('connect_approve',{id:data.bind,key:data.key});
    clearPendingBind();
    note('已确认绑定，电脑会自动完成连接');
    await refresh();
  }catch(err){
    clearPendingBind();
    note(err.message||'绑定请求已失效，请在电脑上重新生成二维码');
  }
  return true;
}
