import {ui,renderAll,onRender} from '/static/js/core/store.js';
import {StudioAPI} from '/static/js/core/api.js';
const $=id=>document.getElementById(id), esc=v=>String(v??'').replace(/[<>&"']/g,c=>'&#'+c.charCodeAt(0)+';');
const labels={craft:'工艺',rework:'返工',taste:'审美',desk:'工作台'};
const ranges={unit:'仅此单元',character:'相同资产',project:'当前工程同部件',style:'同风格同部件',profile:'本库同部件'};
const defaults={craft:['分叉起点','例如 78% · 仅示例工艺支持参数试做'],rework:['退回原因','记录问题、触发条件、如何检查'],taste:['造型偏好','例如 刘海上方留整，发梢略分开'],desk:['审稿顺序','例如 先看侧面再看正面']};
const brief=document.createElement("section");brief.id="nm-brief";
$("left-modeling-card").before(brief);
let state, tab='notes', layer='craft', editing=null, generation=0, stageKey='', busy=false, ticket='', proposal='', preview='';
const pane=document.createElement('section');
pane.id='nm';
document.querySelector('#studio-view .workspace').append(pane);

const memoryWorkspace=pane.parentElement;
const foldKey='neko.memory.folded';
const unfold=document.createElement('button');
unfold.id='nm-unfold';
unfold.type='button';
unfold.title='展开创作记忆';
unfold.setAttribute('aria-label',unfold.title);
unfold.setAttribute('aria-controls','nm');
unfold.setAttribute('aria-expanded','false');
unfold.innerHTML='<span aria-hidden="true">«</span><span>创作记忆</span>';
pane.after(unfold);
function setMemoryFold(folded,interactive=false){
 memoryWorkspace.classList.toggle('nm-folded',folded);
 if(!interactive)return;
 try{localStorage.setItem(foldKey,folded?'1':'0')}catch{}
 (folded?unfold:$('nm-fold'))?.focus({preventScroll:true});
 requestAnimationFrame(()=>window.dispatchEvent(new Event('resize')));
}
unfold.onclick=()=>setMemoryFold(false,true);
pane.addEventListener('click',e=>{if(e.target.closest('#nm-fold'))setMemoryFold(true,true)});
try{setMemoryFold(localStorage.getItem(foldKey)==='1')}catch{}
const launch=document.createElement('button');
launch.id='nm-open';launch.textContent='记忆沙盒';launch.className='btn';
document.querySelector('.ac-top-actions').prepend(launch);
function toggle(v){document.querySelector('.workspace').classList.toggle('nm-show',v);launch.textContent=v?'返回工单':'记忆沙盒';window.dispatchEvent(new Event('resize'))}
launch.onclick=()=>{toggle(!document.querySelector('.workspace').classList.contains('nm-show'));if(pane.offsetWidth)refresh()};
toggle(true);
const choose=(opts,selected)=>Object.entries(opts).map(([k,v])=>'<option value="'+esc(k)+'" '+(selected===k?'selected':'')+'>'+esc(v)+'</option>').join('');
const btn=(id,text,cls='')=>'<button data-act="'+id+'" class="'+cls+'">'+esc(text)+'</button>';
const input=(id,v='',placeholder='')=>'<input id="nm-'+id+'" value="'+esc(v)+'" placeholder="'+esc(placeholder)+'" maxlength="100">';
const txt=id=>$('nm-'+id).value.trim();
async function req(path, data){
 const res=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':data instanceof File?'model/gltf-binary':'application/json'},body:data instanceof File?data:JSON.stringify(data)});
 const obj=await res.json();if(!res.ok)throw Error(obj.error||'请求失败');return obj
}
const act=(op,data={})=>req('/local/action',{op,version:state.version,...data});
function note(msg,err=false){const n=$('nm-status');if(n){n.textContent=msg;n.classList.toggle('error',err)}}
function reset(){editing=null;ticket='';proposal='';preview=''}
async function refresh(message=''){
 const id=++generation;
 try{
 const prev=state, next=await req('/local/view');
 if(id!==generation)return;
 state=next;
 if(!prev||prev.version!==state.version)reset();
 draw();if(message)note(message);
 }catch(e){if(!state)pane.textContent=e.message;note(e.message,true)}
}
function draw(){
 const s=state, p=s.source;
 brief.innerHTML='<small>HELLO NEKO　/　LOCAL</small><h2>记忆沙盒</h2><p>模型和记录都留在这台电脑。仅开放本地试做与任务交接。</p>'+
 '<div id="nm-counts">'+Object.entries(labels).map(([key,name])=>'<button data-key="'+key+'">'+name+' <b>'+s.active.filter(r=>r.layer===key).length+'</b></button>').join('')+'</div>'+
 '<h4>当前进度</h4><p>'+esc(s.resume?.state.cursor??(s.resume?'没有完好的续接点，请检查备份':'还没有保存续接点'))+'</p>'+
 (s.resume?.checkpoint?'<p>下一步　'+esc(s.resume.state.next)+'</p>':'')+
 '<button id="nm-to-point">查看续接点</button><h4>第一次试做</h4><p>01　填入试做参数，保存记忆。<br>02　点击工艺记录上的「试做」。<br>03　切换原样与新节点，对照发梢。</p>';
 brief.querySelectorAll('[data-key]').forEach(b=>b.onclick=()=>{toggle(true);reset();layer=b.dataset.key;tab='notes';refresh()});
 $('nm-to-point').onclick=()=>{toggle(true);tab='point';refresh()};
 const stages=Object.fromEntries(Object.entries(ui.serverState?.stages||{}).map(([id,v])=>[id,id.toUpperCase()+' · '+v.title]));
 stages[p.stage]=p.stage.toUpperCase()+' · '+p.title;
 pane.innerHTML='<header><div class="nm-flex"><button id="nm-fold" type="button" aria-label="折叠创作记忆" aria-expanded="true" aria-controls="nm" title="折叠创作记忆">»</button><strong>创作记忆</strong><span class="nm-led">'+(s.stopped?'已暂停':'本机沙盒')+'</span><i></i>'+btn('refresh','刷新')+btn('hold',s.stopped?'恢复':'暂停')+'</div>'+
 '<div class="nm-flex"><select aria-label="节点" id="nm-stage">'+choose(stages,p.stage)+'</select>'+btn('import','导入 GLB')+'<input hidden id="nm-upload" type="file" accept=".glb"></div>'+
 '<details><summary>'+esc(s.ctx.part)+'　/　'+esc(s.ctx.style)+'　·　切换范围</summary><div class="nm-flex">'+input('part',s.ctx.part)+input('style',s.ctx.style)+btn('context','切换')+'</div><small>部件名相同才可共享。选择最小单元时取其名称。</small></details>'+
 '<div id="nm-status" role="status">'+(s.stopped?'暂停中 · 只读复核':s.active.length+' 条进入任务包 · '+p.tickets.length+' 张工单 · '+esc(p.asset.slice(0,9)))+'</div></header>'+
 '<nav>'+Object.entries({notes:'记忆',inbox:'待采纳 '+s.inbox.length,point:'续接',pack:'任务包'}).map(([k,t])=>btn('tab:'+k,t,k===tab?'on':'')).join('')+'</nav><div id="nm-main"></div>'+
 '<footer>'+btn('tickets','原生工单')+btn('backup','本机备份')+'<i></i>'+btn('quit','关闭服务')+'</footer>';
 $('nm-part').disabled=!!p.unit;
 $('nm-stage').onchange=()=>run(async()=>{await StudioAPI.selectStage(txt('stage'));await sync();await refresh()});
 $('nm-upload').onchange=e=>load(e.target.files[0]);
 const main=$('nm-main');
 if(tab==='notes')notes(main);
 if(tab==='inbox')main.innerHTML='<h3>Agent 建议</h3><p>建议不会直接写入。检查内容和适用范围后再保存。</p>'+s.inbox.map(proposalCard).join('')+
 '<h3>来自 Studio 的工单</h3>'+s.source.tickets.map(t=>'<article>'+esc(t.part+' · '+t.status)+'<p>'+esc(t.note)+'</p>'+btn('ticket:'+t.id,'整理为返工记忆')+'</article>').join('')+'<textarea id="nm-issue" placeholder="在当前节点创建一张真实工单"></textarea>'+btn('issue','新建工单','prime');
 if(tab==='point')points(main);
 if(tab==='pack')main.innerHTML='<h3>给下个 Agent 的参考</h3><p>只带入当前有效且未忽略的条目。任务包在本机生成，未向任何服务发送。</p>'+s.active.map(x=>'<article>'+esc(labels[x.layer]+' / '+x.feature)+'<p>'+esc(x.body)+'</p></article>').join('')+btn('pack','生成任务包','prime')+'<div id="nm-packet"></div>';
}
function proposalCard(a){
 const origin=a.context?esc(a.context.style+' · '+ranges[a.scope]):'缺少原始范围';
 const review=a.version===state.version?btn('accept:'+a.id,'审阅'):
   '<small>'+(a.version?'请返回原场景和风格，或重新提案。':'旧提案需重新提交。')+'</small>';
 return '<article>'+esc(labels[a.layer]+' · '+a.feature)+'<p>'+esc(a.body)+'</p><p>'+origin+'</p>'+
   review+btn('reject:'+a.id,'拒绝')+'</article>';
}
function notes(main){
 const e=editing||{},[feature,placeholder]=defaults[layer];
 main.innerHTML='<div class="nm-grid">'+Object.entries(labels).map(([k,t])=>btn('layer:'+k,t,k===layer?'on':'')).join('')+'</div>'+
 (layer==='desk'?'<div class="nm-flex">'+btn('side_first','侧视')+btn('front_first','正视')+btn('learning',state.learning?'关闭习惯学习':'开启习惯学习')+'</div><small>仅统计主动选择的首选视角，每单元一票。'+(state.suggestion?'建议：'+(state.suggestion.candidate==='side_first'?'先看侧面':'先看正面'):'')+'</small>':'')+
 '<div class="nm-flex">'+input('feature',e.feature||feature,'记忆主题')+'<select id="nm-scope" aria-label="适用范围">'+choose(ranges,e.scope||'unit')+'</select></div>'+
 '<textarea id="nm-body" maxlength="1000" placeholder="'+esc(placeholder)+'">'+esc(e.body||'')+'</textarea>'+
 (ticket?'<small>关联工单 '+esc(ticket)+'</small>':'')+
 '<div class="nm-flex">'+btn('write',proposal?'确认采纳':e.seq?'保存新版本':'保存记忆','prime')+btn('clear','清空')+(layer==='craft'&&!proposal?btn('example','填入试做参数'):'')+'</div>'+
 (layer==='craft'?'<p>先保存「分叉起点」20%–89%，再点记录上的「试做」，在独立节点生成对照发束。</p>':'')+
 '<h3>'+labels[layer]+'记录</h3>'+input('filter','','按主题或内容查找')+'<div id="nm-list"></div>';
 $('nm-scope').disabled=!!proposal;
 $('nm-filter').oninput=()=>records(txt('filter'));records('');
}
function records(q){
 const rows=state.heads.filter(r=>r.layer===layer&&(r.feature+' '+r.body).toLowerCase().includes(q.toLowerCase()));
 $('nm-list').innerHTML=rows.map(r=>{
 const id=r.seq, isLive=state.active.some(a=>a.seq===id), ignored=state.excluded.includes(id), gone=r.kind==='revoke';
 const label=gone?'已撤回':ignored?'本分支忽略':isLive?'生效':'未采用';
 return '<article><div class="nm-flex"><strong>'+esc(r.feature)+'</strong><i></i><small>'+label+' · #'+id+'</small></div><small>'+esc(ranges[r.scope])+'</small><p>'+esc(r.body)+'</p><div class="nm-actions">'+
 (isLive&&layer==='craft'&&r.feature==='分叉起点'?btn('study:'+id,'试做','prime'):'')+btn('history:'+id,'版本与依据')+(gone?'':btn('edit:'+id,'编辑')+btn('ignore:'+id,ignored?'取消忽略':'忽略')+btn('revoke:'+id,'撤回'))+'</div><div id="nm-h'+id+'"></div></article>'}).join('')||'<p>这个范围还没有相符的记录。</p>';
}
function points(main){
 const s=state,r=s.resume,d=r?.state||{};
 const holds={user_stop:'用户暂停',reconcile_effects:'先核账',damaged_tip:'发现损坏，已回到较早的续接点',
   no_intact_checkpoint:'没有完好的续接点，请检查备份或保存新进度',context_changed:'范围已变化，请复核',memory_changed:'记忆已变化，请复核'};
 main.innerHTML='<h3>工作分支 · '+(s.run.includes('.')?esc(s.run.split('.')[1]):'主线')+'</h3>'+
 (s.branches.length>1?'<select id="nm-branch">'+choose(Object.fromEntries(s.branches.map(b=>[b.run,(b.run.split('.')[1]||'主线')+' / #'+b.tip])),s.run)+'</select>'+btn('branch','切换分支'):'')+
 '<p>'+(r?(r.checkpoint?'当前 #'+r.checkpoint+' · ':'')+(r.holds.map(h=>holds[h]).join('，')||'仅恢复上下文，不重放工具'):'保存目标和下一步，重启后从这里接手。')+'</p>'+
 '目标'+input('goal',d.goal,'例如 检查发梢轮廓')+'做到哪里'+input('cursor',d.cursor,'例如 右侧视图已检查')+'下一步'+input('next',d.next,'例如 检查正面')+btn('pin','保存续接点','prime')+
 '<h3>历史续接点</h3>'+s.points.map(c=>'<article>#'+c.checkpoint+' · '+esc(new Date(c.recorded).toLocaleString())+' '+btn('fork:'+c.checkpoint,'从此分叉')+'</article>').join('');
}

let hist={};
async function sync(){ui.serverState=await StudioAPI.getState();renderAll()}
async function run(fn){
 if(busy)return;
 busy=true;
 try{await fn()}catch(e){note(e.message,true)}finally{busy=false}
}
async function load(file){
 if(!file)return;
 await run(async()=>{if(file.size>67108864)throw Error('文件超出 64 MiB');await req('/local/import',file);ui.mode='viewport3d';await sync();await refresh('已复制到新节点，原文件未改动')});
}
async function apply(op,data={},msg='已更新'){
 const next=await act(op,data);generation++;state=next;reset();draw();note(msg)
}
async function handle(code){
 const [op,arg]=code.split(':'),id=Number(arg),s=state;
 const row=s.heads.find(x=>x.seq===id);
 if(op==='tickets'){ui.rightTab='dispatch';renderAll();return toggle(false)};
 if(op==='refresh')return refresh('已读取最新版本');
 if(op==='tab'){tab=arg;reset();return refresh()}
 if(op==='layer'){layer=arg;reset();return draw()}
 if(op==='clear'){reset();return draw()}
 if(op==='import')return $('nm-upload').click();
 if(op==='example'){$('nm-feature').value='分叉起点';$('nm-body').value='78%';$('nm-scope').value='style';return}
 if(op==='hold')return apply('hold',{value:!s.stopped},s.stopped?'已恢复':'已暂停');
 if(op==='context')return apply('context',{part:txt('part'),style:txt('style')});
 if(op==='edit'){reset();editing=row;return draw()}
 if(op==='write'){
   const feature=txt('feature'),body=txt('body'),scope=txt('scope');
   if(!feature||!body)throw Error('请填写主题和内容');
   const old=s.heads.find(r=>r.layer===layer&&r.feature===feature&&r.scope===scope);
   if(old&&old.seq!==editing?.seq&&!confirm('此范围有同名记录。将它保留在历史中，并保存一个新版本？'))return;
   return apply('write',{event:crypto.randomUUID(),feature,body,scope,layer,expected:old?.seq,ticket,proposal,restored:editing?.restored},'已写入本机记忆库');
 }
 if(op==='history'){
   const rows=await act('history',{seq:id});
   for(const h of rows)hist[h.seq]={...h,head:id};
   $('nm-h'+id).innerHTML=rows.map(h=>'<div class="nm-version">#'+h.seq+' · '+esc(new Date(h.recorded).toLocaleString())+'<p>'+esc(h.body)+'</p>'+
    '<small>'+esc(h.proof.missing?'证据不可用':h.proof.ticket?.note||'资产 '+h.proof.asset?.slice(0,10))+'</small>'+
    (h.kind==='put'&&h.seq!==id&&!h.proof.missing?btn('restore:'+h.seq,'取回此版'):'')+'</div>').join('');return;
 }
 if(op==='restore'){
   const h=hist[id];if(!h)throw Error('请重新打开版本');
   reset();editing={...s.heads.find(x=>x.seq===h.head),body:h.body,restored:h.seq};draw();note('已取回至编辑框，保存后生效');return;
 }
 if(op==='revoke'&&confirm('撤回此条记忆？历史保留，今后任务包不再采用。'))
   return apply('revoke',{layer,feature:row.feature,scope:row.scope,expected:id,event:crypto.randomUUID(),body:'创作者撤回'});
 if(op==='ignore')return apply('ignore',{seqs:s.excluded.includes(id)?s.excluded.filter(a=>a!==id):s.excluded.concat(id)});
 if(op==='study'){await act('study',{seq:id});ui.mode='viewport3d';await sync();return refresh('已生成独立 GLB · 可在节点间切换对照')}
 if(op==='issue')return apply('create_ticket',{body:txt('issue')},'已同步至 Studio 工单');
 if(op==='ticket'){
   const tk=s.source.tickets.find(t=>t.id===arg);reset();ticket=tk.id;editing={feature:tk.part+' · '+tk.id,body:tk.note+(tk.resolution?' / '+tk.resolution:'')};tab='notes';layer='rework';return draw()
 }
 if(op==='accept'){reset();editing=s.inbox.find(a=>a.id===arg);layer=editing.layer;proposal=arg;ticket=editing.ticket||'';tab='notes';return draw()}
 if(op==='reject')return apply('discard',{id:arg});
 if(op==='pin')return apply('pin',{run:s.run,tip:s.tip,goal:txt('goal'),cursor:txt('cursor'),next:txt('next')},'续接点已保存');
 if(op==='fork')return apply('fork',{cp:id},'新分支已打开，模型未改动');
 if(op==='branch')return apply('branch',{run:txt('branch')});
 if(op==='pack'){
    const p=await act('packet');preview=JSON.stringify(p.payload,null,2);
    $('nm-packet').innerHTML='<textarea readonly id="nm-preview"></textarea>'+btn('copy','复制 JSON')+btn('save','下载 JSON');
    $('nm-preview').value=preview;return
 }
 if(op==='copy'){await navigator.clipboard.writeText(preview);return note('已复制')}
 if(op==='save'){
   const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([preview],{type:'application/json'}));a.download='neko-task.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);return
 }
 if(op==='learning')return apply('learn',{enabled:!s.learning});
 if(op==='side_first'||op==='front_first'){ui.mode='viewport3d';ui.targetYaw=op==='side_first'?90:0;ui.targetPitch=0;renderAll();if(s.learning)return apply('learn',{action:op},'已记下本单元的视角选择')}
 if(op==='backup'){const b=await act('backup');return note('已备份到 backups/'+b.backup)}
 if(op==='quit'&&confirm('停止这个本机沙盒？已保存的记录和模型下次仍可打开。')){
    await req('/local/quit',{});document.body.textContent='记忆沙盒已关闭。重新运行启动文件即可继续。'
 }
}
pane.addEventListener('click',ev=>{let b=ev.target.closest('[data-act]');if(b)run(()=>handle(b.dataset.act))});
pane.addEventListener('keydown',e=>e.stopPropagation());
document.addEventListener('change',e=>{if(e.target.id==='v3d-glb-file'){e.stopImmediatePropagation();load(e.target.files[0]);e.target.value=''}},true);
function observe(){
 const s=ui.serverState;if(!s)return;
 const st=s.stages[s.active_stage], next=JSON.stringify([s.workflow_preset,s.active_stage,st?.asset_revision,s.active_unit_id,st?.tickets,s.modular_units?.map(x=>x.name)]);
 if(next!==stageKey){stageKey=next;if(!busy)refresh()}
}
onRender(observe);
ui.mode='viewport3d';if(ui.serverState){renderAll();observe()}else refresh();
