const host=document.createElement("div")
document.body.append(host)
const root=host.attachShadow({mode:"open"})
root.innerHTML=`<dialog id="market">
<style>
#market{--a:#76ebce;color-scheme:dark;background:#101318;color:#edf1f6;border:none;padding:0;width:100vw;height:100dvh;max-width:none;max-height:none;font:14px/1.6 "Microsoft YaHei",sans-serif;overflow:auto}
*{box-sizing:border-box}
main{width:min(1180px,92%);margin:auto;padding-bottom:50px}
header,nav,footer,.row{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header{padding:16px 4%;background:#171b22;border-bottom:1px solid #303640}
strong{font-size:16px}small,p{color:#9faabc}small{font-size:12px}
button,input,select,textarea{font:inherit;color:inherit;background:#1b2029;border:1px solid #303743;border-radius:8px;padding:8px 14px}
button,select{cursor:pointer}button:hover,article:hover{border-color:var(--a)}
.push{margin-left:auto}button.active,.primary{background:var(--a);color:#10151a;font-weight:700}
h1{font-size:32px;line-height:1.3;margin:5px 0}h2{font-size:19px;margin:10px 0}
b{color:var(--a);letter-spacing:2px;font-size:11px}
.hero{margin:32px 0 22px}nav{border-bottom:1px solid #303743;margin-bottom:18px}
nav button{font-size:17px;padding:12px 3px;margin-right:14px;background:none;border:0;border-bottom:3px solid transparent;border-radius:0}
nav button.on{border-color:var(--a);color:var(--a)}
#search{width:min(380px,100%)}#cats{flex:1;min-width:230px;display:flex;flex-wrap:wrap;gap:6px}
#cats button{padding:5px 13px;border-radius:18px}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,310px),1fr));gap:20px;margin-top:15px}
article{border-radius:14px;overflow:hidden;background:#1a1f27;border:1px solid #303742;transition:.2s;max-width:570px}
.cover{display:block;width:100%;padding:0;border:0;border-radius:0}
svg{display:block;width:100%;height:auto}
.body{padding:14px 18px 18px}article p{margin:4px 0 16px;font-size:13px}
footer{border-top:1px solid #303743;padding-top:12px}footer button{padding:4px 10px}
#panel{background:#191f28;color:inherit;border:1px solid #404957;border-radius:16px;width:min(480px,94%);padding:24px}
#panel::backdrop{background:#05070bcc}label{display:block;margin:12px 0;color:#adb9c8}label>*{display:block;width:100%;margin-top:4px}textarea{resize:vertical}button:disabled{opacity:.5;cursor:default}
@media(max-width:700px){.push{margin-left:0}.hero{margin-top:20px}header{gap:8px}button{padding:7px 9px}}
#market{--ink:var(--st-paper);--line:var(--st-line);--accent:light-dark(#086c60,#9af1d9);--tint:color-mix(in srgb,var(--accent) 12%,transparent);--motion:var(--st-spring-lift,ease-out);color-scheme:dark;color:var(--ink);font-family:var(--st-body);background:radial-gradient(ellipse at 75% -25%,var(--st-trace-glow),transparent 57%),var(--st-deep);overscroll-behavior:contain}
:host-context([data-theme=light]) #market{color-scheme:light}
#market.plugin{--accent:light-dark(#6944a5,#c9b6ff)}
header{background:linear-gradient(var(--st-panel-2),var(--st-panel));border-color:var(--line);box-shadow:0 4px 20px #08051c1a;padding:10px 4%}
strong,b{font-family:var(--st-display)}
small,p,label{color:var(--st-muted)}
b{color:var(--accent)}
button,input,textarea,select{background:var(--st-panel-2);border-color:var(--st-line-strong);box-shadow:inset 0 1px #ffffff0d;transition:transform .3s var(--motion),background .2s,border-color .2s,box-shadow .2s}
button{border-radius:20px;padding:6px 15px}
button:hover:not(:disabled),article:hover{border-color:var(--accent);box-shadow:0 5px 24px var(--tint)}
button:active:not(:disabled){transform:scale(.96);transition:transform .12s var(--st-sink)}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
button.active,.primary{background:linear-gradient(#ffffff40,transparent),var(--accent);color:light-dark(white,#171328);border-color:transparent}
.hero{margin:24px 0 14px;position:relative;isolation:isolate;padding:22px 28px;border:1px solid var(--line);border-radius:16px;background:linear-gradient(112deg,var(--st-panel),var(--tint),var(--st-panel));overflow:hidden}
.hero:before{content:"";position:absolute;inset:0;background:radial-gradient(var(--st-line-strong) .8px,transparent 1px) 0 0/16px 16px;mask-image:linear-gradient(90deg,transparent 14%,black 45%,transparent 92%);z-index:-1}
.orbit{position:absolute;left:44%;top:50%;transform:translate(-50%,-50%);width:380px;color:var(--accent);z-index:-1}
.orbit g{transform-origin:center;animation:spin 36s linear infinite}
.orbit path{filter:drop-shadow(0 0 9px currentColor)}
#search{background:var(--st-deep);border-radius:24px;padding:10px 19px;width:min(325px,100%)}
nav,footer{border-color:var(--line)}
nav{position:relative;gap:0;margin-bottom:16px}
nav button{width:116px;background:transparent;border-radius:0;margin:0;border:0;box-shadow:none;color:var(--st-muted)}
nav button.on{color:var(--accent)}
nav:after{content:"";position:absolute;bottom:-1px;left:12px;width:92px;height:3px;background:var(--accent);border-radius:4px;box-shadow:0 0 14px var(--accent);transition:transform .43s var(--motion)}
.plugin nav:after{transform:translateX(116px)}
#cats .active{background:var(--tint);border-color:var(--accent);color:var(--accent)}
article{background:linear-gradient(145deg,var(--st-panel-2),var(--st-panel));border-color:var(--line);transition:transform .35s var(--motion),border-color .3s,box-shadow .3s}
article:hover{transform:translateY(-4px)}
.cover{overflow:hidden;border-radius:0;position:relative}
.cover svg{transition:transform .65s var(--motion)}
.cover:after{content:"";position:absolute;inset:0;background:linear-gradient(110deg,transparent 30%,#fff2,transparent 70%);transform:translateX(-110%)}
article:hover .cover:after{transform:translateX(110%);transition:transform .85s ease}
article:hover svg{transform:scale(1.055)}
article:hover svg g>path{animation:pulse 1.6s ease-in-out infinite alternate}
footer .primary{background:var(--tint);color:var(--accent);border-color:var(--line);min-width:65px}
footer .starred{color:var(--accent);border-color:var(--accent)}
#panel{background:linear-gradient(155deg,var(--st-panel-2),var(--st-panel));border-color:var(--st-line-strong);box-shadow:0 22px 90px #07031d77}
#panel::backdrop{background:#09051e88;backdrop-filter:blur(7px)}
#panel[open],#market[open] main{animation:rise .38s var(--motion) backwards}
.flow article{animation:rise .45s var(--motion) calc(var(--i)*45ms) backwards}
@keyframes rise{from{opacity:0;transform:translateY(13px) scale(.99)}}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes pulse{to{stroke-width:2;filter:drop-shadow(0 0 4px currentColor)}}
@media(max-width:980px){.orbit{display:none}}
@media(max-width:700px){.hero{padding:16px;margin-top:14px}header small{display:none}header{gap:6px}header button{font-size:12px;padding:6px 10px}.hero .push{margin:0}footer .push{margin-left:auto}}
@media(prefers-reduced-motion:reduce){*,*:before,*:after{transition:none!important;animation:none!important}article:hover,article:hover svg,button:active{transform:none!important}.cover:after{display:none}}
section{grid-template-columns:repeat(auto-fill,minmax(min(100%,310px),1fr))}
#account{padding:0;border:1px solid var(--st-line-strong);border-radius:22px;width:min(830px,94vw);max-height:94dvh;background:var(--st-panel);color:inherit;box-shadow:0 28px 110px #06041e88;overscroll-behavior:contain}
#account::backdrop{background:#08061a99;backdrop-filter:blur(9px)}
#account[open],#fields{animation:rise .38s var(--motion) backwards}
.authgrid{display:grid;grid-template-columns:42% 58%;min-height:504px}
.authart{padding:32px 26px;background:radial-gradient(ellipse at center,#544585,#292148 62%,#18142f);color:white;display:flex;flex-direction:column;justify-content:space-between;overflow:hidden}
.authart svg{width:118%;margin:0 -9%;color:#cec1ff}
.authart strong{letter-spacing:1px}.authart small{color:#d1caef}.authart h2{font-size:23px;margin:0 0 6px}
.canvas{background:radial-gradient(#cac1ff45 .8px,transparent 1px) 0 0/14px 14px}.canvas svg{width:100%;margin:0}.trace{animation:flowline 5s linear infinite}@keyframes flowline{to{stroke-dashoffset:-344}}
#fields{padding:42px 43px 30px;min-width:0;align-self:center}
#fields h2{font-size:25px;margin:0 0 6px}
#fields label{font-size:13px;margin:15px 0}
#fields input{background:var(--st-deep);padding:11px 14px;font-size:14px}
#fields .wide{width:100%;border-radius:11px;margin-top:14px;padding:11px}
#fields .link{border:0;background:none;box-shadow:none;color:var(--accent);padding:2px 0;font-size:13px}
#fields .row{justify-content:space-between}
#fields .note{font-size:12px;display:block;margin-top:17px;line-height:1.7}
#fields .sample{border:1px dashed var(--st-line-strong);padding:12px;border-radius:10px;margin:18px 0;background:var(--tint)}
#fields .pw{position:relative}
#fields .pw input{padding-right:60px}
#fields .pw button{position:absolute;right:13px;bottom:10px;width:auto}
#dismiss{position:absolute;top:12px;right:14px;z-index:2;font-size:18px;padding:1px 10px}
#user{display:flex;align-items:center;gap:7px}
#user svg{width:16px}
@media(max-width:730px){.authgrid{display:block;min-height:0}.authart{padding:17px 22px}.authart>svg,.authart>div{display:none}#fields{padding:24px}#dismiss{top:10px}}
@media(prefers-reduced-motion:reduce){#account[open],#fields,.trace{animation:none!important}}
#account{overflow-x:hidden}#authheading:focus{outline:none}
.privacy{font-size:13px;line-height:1.75;padding:12px 14px;color:var(--st-muted);margin-top:12px;background:var(--tint);border-radius:10px;border-left:3px solid var(--accent)}.privacy strong{font:600 14px var(--st-body);color:var(--accent)}.emptyMarket{grid-column:1/-1;text-align:center;margin:14vh 0;color:var(--st-dim);font-size:16px}#social,#sheet{color:var(--st-paper);background:var(--st-deep);border:1px solid var(--st-line-strong);box-shadow:0 24px 110px #04021688;border-radius:18px;padding:0}
#social{width:min(1040px,96vw);height:min(760px,93dvh);overflow:hidden}
#social::backdrop,#sheet::backdrop{background:#05031799;backdrop-filter:blur(8px)}
#social[open],#sheet[open]{animation:rise .3s var(--motion)}
#social [hidden]{display:none!important}
.imhead,#mycard,.contact{display:flex;align-items:center;gap:12px;min-width:0}
.imhead{height:58px;padding:0 19px;border-bottom:1px solid var(--line);background:linear-gradient(160deg,var(--st-panel-2),var(--st-panel))}
.imhead button:last-child{margin-left:auto}
.imhead strong,#signal,.contact span,#mycard span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#signal{color:var(--accent)}
.imbody{display:grid;grid-template-columns:290px minmax(0,1fr);height:calc(100% - 58px)}
#friends,#thread{min-height:0;display:flex;flex-direction:column}
#friends{border-right:1px solid var(--line);background:var(--st-panel);padding:12px}
#mycard,.contact{width:100%;border:1px solid transparent;background:none;box-shadow:none;text-align:left;padding:12px;border-radius:12px}
#social .contact:hover,#social #mycard:hover,.contact.selected{background:var(--tint);border-color:var(--line)}
#social canvas,.imavatar{border-radius:50%;width:42px;height:42px;background:#544585;color:white;display:grid;place-items:center;font-size:19px;flex:none}
.contact small,#mycard small{display:block;text-overflow:ellipsis;overflow:hidden}
#imtabs{display:flex;gap:4px;margin:10px 0;padding:4px;background:var(--st-deep);border-radius:12px}
#imtabs button{flex:1;padding:6px 2px;border:0;background:transparent;color:var(--st-muted);border-radius:9px}
#imtabs button.selected,#addfriend{background:var(--tint);color:var(--accent)}
#roster,#stream{flex:1;min-height:0;overflow:auto;overscroll-behavior:contain}
#roster{margin-top:12px}
#roster>p{text-align:center;padding:18px 4px}
#thread{background:radial-gradient(ellipse at top,var(--st-trace-glow),transparent 76%),var(--st-deep)}
#stream{padding:20px;overflow-wrap:anywhere}
.imempty{text-align:center;display:grid;justify-items:center;align-content:center;height:100%;min-height:190px}
.imempty svg{width:120px;color:var(--accent);margin-bottom:14px}
.imempty p{margin:0 0 20px}
#compose{padding:14px;border-top:1px solid var(--line);background:var(--st-panel)}
#message{width:100%;border:none;background:none;resize:none;padding:8px}
#compose .row{justify-content:space-between}
.bubble{display:flex;flex-direction:column;align-items:flex-start;margin-bottom:15px}
.bubble.mine{align-items:flex-end}
.bubble div{background:var(--st-panel-2);border:1px solid var(--line);padding:10px 15px;border-radius:6px 16px 16px;max-width:82%;white-space:pre-wrap;user-select:text}
.mine div{background:var(--tint);border-radius:16px 6px 16px 16px}
.bubble button{border:none;padding:2px 8px;background:transparent;color:var(--accent)}
#sheet{background:var(--st-panel);width:min(420px,90vw);max-height:80dvh;overflow:auto}
#sbody{padding:19px;overflow-wrap:anywhere}
#sbody input:not([type=checkbox]),#sbody textarea{width:100%;min-width:0}
#sbody input[type=checkbox]{display:inline;width:auto;margin-right:8px;accent-color:var(--accent)}
#sbody .row{margin-top:12px}
#serror{margin:0 19px 14px;color:var(--st-err)}
#imback{display:none}
#social .badgeNum{margin-left:auto;background:var(--accent);color:var(--st-night);padding:1px 7px;border-radius:14px;font-size:12px}
@media(max-width:720px){.imbody{grid-template-columns:1fr}#social:not(.reading) #thread,#social.reading #friends{display:none}#imback{display:block}#stream{padding:12px}#compose small{display:none}#compose .row{justify-content:end}#social .imhead{padding:0 12px}}
@media(prefers-reduced-motion:reduce){#social[open],#sheet[open]{animation:none}}
</style>
<header><button id="back">← 返回工作台</button><strong>HelloNeko Studio</strong><small> / 社区市场</small><button class="push" id="saved">我的收藏</button><button id="draft">本地草稿</button><button class="primary" id="share">＋ 分享作品</button><button id="imopen">消息</button><button id="user"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0116 0"/></svg><span id="username">登录</span></button></header>
<main>
<div class="hero row"><svg class="orbit" aria-hidden="true" viewBox="0 0 380 160" stroke="currentColor" fill="none">
<g transform="rotate(0)"><circle cx="190" cy="80" r="65" stroke-dasharray="2 7"/><circle cx="255" cy="80" r="4" fill="currentColor"/></g>
<ellipse cx="190" cy="80" rx="169" ry="38" transform="rotate(-14 190 80)" opacity=".6"/><ellipse cx="190" cy="80" rx="132" ry="49" transform="rotate(17 190 80)" opacity=".35"/>
<path stroke-width="2" stroke-linejoin="round" d="M190 38l36 21v42l-36 21-36-21V59Z M154 59l36 21 36-21 M190 80v42 M172 49l36 20v15"/>
<path fill="currentColor" opacity=".17" d="M154 59l36 21v42l-36-21Z M154 59l36-21 36 21-36 21Z"/></svg><div><b>NEKO MARKET</b><h1>社区市场</h1><small>知识市场 · 暂无发布内容</small></div><input class="push" type="search" placeholder="搜索名称、作者或关键词" aria-label="搜索资源" id="search"></div>
<nav><button>知识市场</button><button>插件市场</button></nav>
<div class="row"><div id="cats"></div><small id="count"></small><select aria-label="排序" id="sort"><option>社区精选</option><option>下载最多</option><option>评分最高</option></select></div>
<section></section>
</main>
<dialog id="panel"><div class="row"><strong id="title"></strong><button class="push" aria-label="关闭" id="close">×</button></div><div id="content"></div></dialog>
<dialog id="account" aria-labelledby="authheading">
<button id="dismiss" aria-label="关闭账号窗口">×</button>
<div class="authgrid">
<aside class="authart">
<strong>HelloNeko Studio</strong>
<div class="canvas" aria-hidden="true"><svg viewBox="0 0 300 220" fill="none" stroke="#b8acf8" stroke-width="1.5">
<path d="M-10 115H44C102 115 72 52 133 52H174C222 52 196 120 246 120H320M44 115C108 115 80 170 142 170H172C213 170 214 120 246 120" opacity=".75"/>
<path class="trace" d="M-10 115H44C102 115 72 52 133 52H174C222 52 196 120 246 120H320" stroke="#a1ffe2" stroke-dasharray="14 330" stroke-width="3"/>
<g fill="#292248"><rect x="7" y="97" width="49" height="36" rx="8"/><rect x="119" y="32" width="64" height="40" rx="8"/><rect x="119" y="150" width="64" height="40" rx="8"/><rect x="244" y="102" width="49" height="36" rx="8"/></g>
<path stroke="#c8c0ef" d="M18 111h26m-26 8h15m99-71h37m-37 8h22m-22 110h37m-37 8h22m101-58h26m-26 8h15"/>
<g fill="#a1ffe2" stroke="none"><circle cx="56" cy="115" r="4"/><circle cx="119" cy="52" r="4"/><circle cx="183" cy="52" r="4"/><circle cx="244" cy="120" r="4"/></g>
</svg></div>
<div><h2>一个账号，两个市场</h2><small>分享制作经验，发现社区开发的工具。</small></div>
</aside>
<div id="fields"></div>
</div></dialog>
<dialog id="social" aria-label="社区通讯">
<div class="imhead"><strong>社区通讯</strong><small id="signal" role="status"></small><button id="imclose" aria-label="关闭通讯">×</button></div>
<div class="imbody">
<aside id="friends">
<button id="mycard"></button>
<div id="imtabs"><button data-tab="chat">消息</button><button data-tab="friends">好友</button><button data-tab="requests">通知</button></div>
<button id="addfriend">＋ 添加好友</button>
<div id="roster"></div>
</aside>
<div id="thread"><div class="imhead"><button id="imback">‹</button><strong id="peer"></strong><button id="details">资料</button></div>
<div id="stream"></div>
<form id="compose"><textarea id="message" rows="3" maxlength="1200" aria-label="输入消息" placeholder="输入消息…"></textarea><div class="row"><small>Enter 发送 · Shift + Enter 换行</small><button class="primary push">发送</button></div></form>
</div></div>
<dialog id="sheet"><div class="imhead"><strong id="stitle"></strong><button id="sclose" aria-label="关闭面板">×</button></div><div id="sbody"></div><p role="alert" id="serror"></p></dialog>
</dialog>
</dialog>
`
const $=s=>root.querySelector(s), market=$("#market"),panel=$("#panel"),content=$("#content")
const open=document.createElement("button")
open.className="btn btn-primary"
open.textContent="社区市场"
open.style.cssText="flex:none;white-space:nowrap;padding:6px 10px"

document.querySelector(".brand").after(open)
open.onclick=()=>{render(true);market.showModal()}
$("#back").onclick=()=>market.close()
$("#close").onclick=()=>panel.close()
market.onkeydown=e=>e.stopPropagation()
const items=[]
let type=0,cat="全部",only=false
const fav=new Set(JSON.parse(localStorage.nekoMarketStars||"[]").filter(i=>items[i]))
function modal(title,html){
 $("#title").textContent=title
 content.innerHTML=html
 panel.showModal()
}
function render(flow=false){
 $("section").classList.toggle("flow",flow===true)
 const list=items.map((_,i)=>i).filter(i=>Math.floor(i/6)===type)
 market.classList.toggle("plugin",!!type)
 root.querySelectorAll("nav button").forEach((b,j)=>{
 b.classList.toggle("on",type===j)
 b.onclick=()=>{type=j;cat="全部";$("#search").value="";render(true)}
 })
 $("#saved").classList.toggle("active",only)
 $("#cats").replaceChildren()
 for(const name of ["全部",...new Set(list.map(i=>items[i][1]))]){
 const b=document.createElement("button")
 b.textContent=name
 if(name===cat)b.className="active"
 b.onclick=()=>{cat=name;render(true)}
 $("#cats").append(b)
 }
 const rating=i=>[4.8,4.9,4.6,4.7,4.9,4.5][i%6], downloads=i=>[1284,2316,536,912,1050,816][i%6]
 const ids=list.filter(i=>(!only||fav.has(i))&&(cat==="全部"||items[i][1]===cat)&&items[i].join(" ").toLowerCase().includes($("#search").value.trim().toLowerCase()))
 const s=$("#sort").selectedIndex
 if(s)ids.sort((a,b)=>s===1?downloads(b)-downloads(a):rating(b)-rating(a))
 $("#count").textContent=ids.length+" 项"
 $(".hero small").textContent=type?"插件市场 · 暂无发布内容":"知识市场 · 暂无发布内容"
 $("#sort").disabled=!list.length
 $("section").innerHTML=!list.length?'<p class="emptyMarket">'+(type?"暂无插件":"暂无知识包")+'</p>':ids.length?"":"<p>没有匹配的资源，请调整筛选条件。</p>"
}
$("#saved").onclick=()=>{only=!only;render()}
$("#sort").onchange=$("#search").oninput=render
function edit(existing){
 const drafts=JSON.parse(localStorage.nekoMarketDrafts||"[]")
 if(existing&&!drafts.length){modal("本地草稿","<p>暂无草稿。点击「分享作品」开始编辑。</p>");return}
 modal(existing?"本地草稿":"分享作品",'<form><label>类型<select name="kind"><option>知识包</option><option>插件</option></select></label><label>作品名称<input name="name" maxlength="80" required></label><label>版本<input name="version" value="1.0.0" required></label><label>授权协议<select name="license"><option>待确定</option><option>CC BY 4.0</option><option>MIT</option><option>Apache-2.0</option></select></label><label>作品介绍<textarea name="description" maxlength="4000" rows="3"></textarea></label><label>资源文件<input type="file"></label><p>只在本浏览器保存文字，文件不会保存或上传。</p><button class="primary">保存草稿</button> <button disabled>提交审核</button></form>')
 const f=$("form"),kind=f.elements.kind,file=$("[type=file]")
 kind.selectedIndex=type
 kind.onchange=()=>{file.value="";file.accept=kind.selectedIndex?".nekoplugin":".nekoknowledge"}
 if(existing){
 const select=document.createElement("select")
 select.style.width="100%"
 drafts.forEach(d=>select.add(new Option(d.name)))
 select.onchange=()=>{Object.entries(drafts[select.selectedIndex]).forEach(([k,v])=>f.elements.namedItem(k).value=v);kind.onchange()}
 content.prepend(select)
 select.onchange()
 }
 kind.onchange()
 f.onsubmit=e=>{
 e.preventDefault()
 const d=Object.fromEntries(new FormData(f))
 if(existing)drafts[content.firstChild.selectedIndex]=d
 else drafts.unshift(d)
 localStorage.nekoMarketDrafts=JSON.stringify(drafts)
 panel.close()
 $("#draft").textContent="本地草稿 ("+drafts.length+")"
 }
}
$("#draft").onclick=()=>edit(true)
$("#share").onclick=()=>edit(false)
render()
if(location.hash==="#market")open.click()

const account=$("#account"),fields=$("#fields"),user=$("#user")
let session={}
async function api(path,data){
 const res=await fetch("/neko/"+path,{credentials:"include",signal:AbortSignal.timeout(16000),...(path==="avatar"?{method:"POST",headers:{"Content-Type":"application/octet-stream","X-CSRFToken":session.csrf},body:data}:data?{method:"POST",headers:{"Content-Type":"application/json","X-CSRFToken":session.csrf},body:JSON.stringify(data)}:{})})
 if(res.status===403)throw Error("请刷新页面更新会话")
 session=await res.json()
 if((session.nekoId||0)!==owner)clearChat()
 if(!res.ok)throw Error(session.error||"请求失败")
 syncIcon()
 $("#username").textContent=session.name?"个人中心":"登录"
}
function display(reg=false,reset=false){
 const profile=!!session.name
 fields.innerHTML='<b>NEKO ID　/　离线版</b><h2 id="authheading">'+(profile?"个人中心":reg?"创建社区账号":reset?"找回密码":"登录社区")+'</h2>'+(profile?
 '<div class="sample"><div class="row"><canvas width="96" height="96" id="portrait" style="border-radius:50%;width:78px;height:78px"></canvas><input hidden type="file" accept="image/png,image/jpeg,image/webp" id="avatarFile"><button id="chooseIcon">选择头像</button><button class="link" id="removeIcon">移除</button></div><small>自动居中裁剪 · 仅上传头像像素，请勿使用真实照片</small><button class="wide" id="saveIcon" disabled>保存头像</button><br><strong id="displayName"></strong><br><span id="mail"></span></div><p>'+(session.verified?'邮箱已验证':'邮箱未验证')+' · 收藏和草稿仅保存在本机</p>'+(session.verified?'':'<form method="dialog" id="verify">'+codeRow()+'<button class="primary wide">验证邮箱</button></form>')+'<p></p><button id="stars" class="wide">我的收藏</button><button id="drafts" class="wide">本地草稿</button><button id="logout" class="primary wide">退出登录</button>':
 '<form id="credentials" method="dialog">'+(reg?'<div class="privacy"><strong>请勿使用 QQ 邮箱注册</strong><br>建议使用不含真实姓名的专用 Gmail 邮箱。请用化名，不要填写真实姓名、手机号、住址或证件号码。<br>注册无需实名。服务器会保存昵称、邮箱和密码哈希，不保存明文密码。</div><label>社区昵称<input placeholder="请使用化名" name="nickname" maxlength="30" required></label>':'')+'<label>邮箱<input type="email" name="email" maxlength="150" autocomplete="username" required></label>'+(reg||reset?codeRow():'')+'<div class="pw"><label>'+(reset?'新密码':'密码')+'<input type="password" name="password" autocomplete="'+(reg||reset?'new':'current')+'-password" minlength="12" maxlength="128" placeholder="至少 12 位" required></label><button type="button" class="link" id="reveal">显示</button></div><button class="primary wide" type="submit">'+(reg?'注册并登录':reset?'重置密码':'登录社区')+'</button></form><button id="switch" class="link">'+(reg||reset?'返回登录':'注册账号')+'</button>'+(reg||reset?'':'<button id="forgot" class="link" style="float:right">忘记密码？</button>')+'<small class="note">'+(reg||reset?'验证码由 noreply@helloneko.cn 发送，10 分钟内有效。':'在线账号服务未连接。')+'</small>')+'<p role="alert" id="notice"></p>'
 if(!account.open)account.showModal()
 async function send(action,data){
 const notice=$("#notice")
 notice.textContent="正在连接…"
 const buttons=Array.from(fields.querySelectorAll("button:enabled"));buttons.forEach(b=>b.disabled=true)
 try{
 if(!session.csrf)await api("me")
 await api(action,data)
 if(account.open){display();if(action==="reset")$("#notice").textContent="密码已重置，请重新登录。";if(action==="avatar")$("#notice").textContent=data.length?"头像已保存":"头像已移除"}
 }catch(e){notice.textContent=e.name==="Error"?e.message:"连接失败，请检查本机 SSH 隧道"}
 finally{if(notice.isConnected)buttons.forEach(b=>b.disabled=false)}
 }
 if(profile){
 editIcon(send)
 if(!session.verified){
 const email=session.email
 wireCode("verify",()=>email)
 $("#verify").onsubmit=e=>{e.preventDefault();send("verify",{email,code:e.target.elements.code.value})}
 }
 $("#displayName").textContent=session.name+" · Neko ID "+session.nekoId
 $("#mail").textContent=session.email
 $("#logout").onclick=()=>send("logout",{})
 $("#drafts").onclick=()=>{account.close();edit(true)}
 $("#stars").onclick=()=>{account.close();only=true;cat="全部";$("#search").value="";if(fav.size&&![...fav].some(i=>Math.floor(i/6)===type))type=1-type;render(true)}
 }else{
 const f=$("#credentials")
 $("#switch").onclick=()=>display(!reg&&!reset)
 if(reg||reset)wireCode(reg?"register":"reset",()=>f.elements.email.value.trim().toLowerCase(),f.elements.email)
 else $("#forgot").onclick=()=>display(false,true)
 $("#reveal").onclick=e=>{const p=f.elements.password;p.type=p.type==="password"?"text":"password";e.target.textContent=p.type==="password"?"显示":"隐藏"}
 f.onsubmit=e=>{e.preventDefault();send(reg?"register":reset?"reset":"login",Object.fromEntries(new FormData(f)))}
 }
}
account.onclose=()=>fields.replaceChildren()
// The public portable build never sends credentials to a local development service.
function offlineInfo(){
 modal("社区服务尚未开放","<p>这是 V0.41 本地版。账号、好友与私聊需要连接社区服务器，当前版本不收集登录资料。</p><p>你仍可以导入 GLB、使用创作记忆和整理本地草稿。</p>")
}
$("#username").textContent="离线版"
user.onclick=offlineInfo
$("#dismiss").onclick=()=>account.close()
function routeLogin(){if(location.hash==="#login"){if(!market.open)open.click();user.click()}}
window.addEventListener("hashchange",routeLogin)

function paint(canvas){
 const ctx=canvas.getContext("2d")
 if(session.avatar){
 const pixels=Uint8ClampedArray.from(atob(session.avatar),s=>s.charCodeAt(0))
 ctx.putImageData(new ImageData(pixels,96,96),0,0)
 }else{
 ctx.fillStyle="#544585";ctx.fillRect(0,0,96,96)
 ctx.fillStyle="white";ctx.font="42px sans-serif";ctx.textAlign="center"
 ctx.fillText(Array.from(session.name||"N")[0],48,63)
 }
}
function syncIcon(){
 user.querySelector("canvas")?.remove()
 user.querySelector("svg").style.display=session.name?"none":""
 if(session.name){
 const c=document.createElement("canvas");c.width=c.height=96;c.style.cssText="width:24px;height:24px;border-radius:50%";paint(c);user.prepend(c)
 }
}
function editIcon(send){
 const canvas=$("#portrait"),file=$("#avatarFile"),save=$("#saveIcon"),notice=$("#notice")
 paint(canvas)
 $("#chooseIcon").onclick=()=>file.click()
 $("#removeIcon").disabled=!session.avatar
 $("#removeIcon").onclick=()=>send("avatar",new Uint8Array(0))
 save.onclick=()=>send("avatar",new Uint8Array(canvas.getContext("2d").getImageData(0,0,96,96).data))
 file.onchange=async()=>{
 const img=file.files[0];if(!img)return
 save.disabled=true
 try{
 if(!["image/jpeg","image/png","image/webp"].includes(img.type)||img.size>5242880)throw Error()
 const bitmap=await createImageBitmap(img)
 const w=Math.min(bitmap.width,bitmap.height)
 const ctx=canvas.getContext("2d")
 ctx.clearRect(0,0,96,96)
 ctx.imageSmoothingQuality="high"
 ctx.drawImage(bitmap,(bitmap.width-w)/2,(bitmap.height-w)/2,w,w,0,0,96,96)
 bitmap.close();save.disabled=false;notice.textContent="预览中，保存后同步到账号。"
 }catch{notice.textContent="请选择 5 MB 以内的 PNG、JPEG 或 WebP 图片。"}
 }
}

function codeRow(){
 return '<label>邮箱验证码<div style="display:flex;gap:8px"><input style="flex:1;min-width:0" name="code" inputmode="numeric" autocomplete="one-time-code" required pattern="[0-9]{6}" maxlength="6" placeholder="六位数字"><button type="button" id="getCode">发送验证码</button></div></label>'
}
const cooldown=new Map()
function wireCode(purpose,address,field){
 const btn=$("#getCode"),notice=$("#notice")
 const tick=()=>{
 if(!btn.isConnected)return
 const left=Math.ceil(((cooldown.get(address())||0)-Date.now())/1000)
 btn.disabled=left>0
 btn.textContent=left>0?left+" 秒":"发送验证码"
 if(left>0)setTimeout(tick,1000)
 }
 tick()
 btn.onclick=async()=>{
 if(field&&!field.reportValidity())return
 const email=address()
 btn.disabled=true
 notice.textContent="正在请求验证码…"
 try{
 if(!session.csrf)await api("me")
 await api("code",{email,purpose})
 cooldown.set(email,Date.now()+60000)
 notice.textContent="验证码已发送，10 分钟内有效。请检查收件箱和垃圾邮件。"
 }catch(e){notice.textContent=e.name==="Error"?e.message:"邮件请求未完成，请稍后再试"}
 tick()
 }
}

const im=$("#social"),sheet=$("#sheet"),side=$("#sbody"),stream=$("#stream"),input=$("#message")
const entry=open.cloneNode(false)
entry.textContent="消息"
open.after(entry)
let mode="chat",active=0,limit=40,read=0,model=null,version=0,owner=0,posting=false,lastStream="",avatars=new Map(),drafts=new Map()
const esc=x=>String(x??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;")
const nameOf=p=>esc(p.alias||p.name)
const friend=id=>model?.people.find(p=>p.id===id)
function face(p){
 return '<span class="imavatar" data-face="'+p.id+'">'+esc(Array.from(p.name)[0])+'</span>'
}
function paintFriends(){
 for(const el of im.querySelectorAll('[data-face]')){
 const id=Number(el.dataset.face)
 if(id===owner){
 const c=document.createElement('canvas');c.width=c.height=96;paint(c);el.replaceChildren(c);continue
 }
 if(friend(id)?.state!=='friend')continue
 if(!avatars.has(id))avatars.set(id,socialCall("avatar",{peer:id}).then(r=>r.image).catch(()=>null))
 avatars.get(id).then(data=>{
 if(!data||!el.isConnected)return
 const c=document.createElement("canvas");c.width=c.height=96
 c.getContext("2d").putImageData(new ImageData(Uint8ClampedArray.from(atob(data),v=>v.charCodeAt(0)),96,96),0,0)
 el.replaceChildren(c)
 })
 }
}
function clearChat(){
 owner=session.nekoId||0;version++;active=read=0;model=null;avatars.clear();drafts.clear();input.value="";lastStream=""
 sheet.close();im.close()
 for(const id of ['#roster','#mycard','#peer','#stream','#sbody'])$(id).replaceChildren()
 $("#imopen").textContent=entry.textContent="消息"
}
async function socialCall(op,data={}){
 const res=await fetch("/neko/social",{method:"POST",credentials:"include",cache:"no-store",signal:AbortSignal.timeout(12000),headers:{"Content-Type":"application/json","X-CSRFToken":session.csrf},body:JSON.stringify({me:owner,op,...data})})
 if(res.status===401||res.status===403&&res.headers.get('content-type')?.includes("text/html")){
 session={};syncIcon();$("#username").textContent="登录";clearChat();throw Error("请重新登录")
 }
 const body=await res.json()
 if(!res.ok)throw Error(body.error||"请求未完成")
 return body
}
function warn(e){
 const msg=e.name==="Error"?e.message:"连接中断，请检查账号隧道"
 $(sheet.open?"#serror":"#signal").textContent=msg
}
function notify(){
 const count=model.people.reduce((a,p)=>a+(p.state==='received'?1:(!p.muted&&p.unread||0)),0)
 entry.textContent=$("#imopen").textContent=count?'消息 ('+count+')':'消息'
}
async function sync(op='sync',data={}){
 if(!owner)return
 const rev=++version,focus=active
 const body=await socialCall(op,{active:focus,limit,read:im.open&&!sheet.open&&!document.hidden&&document.hasFocus()&&stream.scrollHeight-stream.scrollTop-stream.clientHeight<70?read:0,...data})
 if(rev!==version||owner!==body.me.id)return
 model=body;notify()
 if(!im.open)return
 $("#signal").textContent="已连接"
 renderChat()
}
async function action(op,data={}){
 try{await sync(op,data);sheet.close();if(op==='report')$("#signal").textContent="举报已记录"}catch(e){warn(e)}
}
function selectChat(id){
 if(active)drafts.set(active,input.value)
 active=id;read=0;limit=40;lastStream=""
 input.value=drafts.get(id)||""
 im.classList.toggle("reading",!!id)
 stream.replaceChildren()
 $("#compose").hidden=true
 $("#peer").textContent=id?"正在加载…":"社区通讯"
 $("#details").hidden=true
 if(model)model.messages=[]
 sync().catch(warn)
}
function row(p,sub){
 return '<button class="contact '+(p.id===active?'selected':'')+'" data-id="'+p.id+'">'+face(p)+'<span>'+nameOf(p)+'<small>'+esc(sub)+'</small></span>'+(!p.muted&&p.unread?'<span class="badgeNum">'+p.unread+'</span>':'')+'</button>'
}
function renderChat(){
 const {people,me,messages}=model
 const current=friend(active)
 $("#mycard").innerHTML=face(me)+'<span>'+nameOf(me)+'<small>Neko ID · '+me.id+'　设置</small></span>'
 const requests=people.filter(p=>p.state==='received').length
 for(const b of im.querySelectorAll("[data-tab]")){
 b.classList.toggle('selected',mode===b.dataset.tab)
 if(b.dataset.tab==='requests')b.textContent='通知'+(requests?' '+requests:'')
 }
 const items=people.filter(p=>mode==='requests'?['received','sent','blocked'].includes(p.state):p.state==='friend'&&(mode==='friends'||p.seq)).sort((a,b)=>(b.seq||0)-(a.seq||0))
 const names={received:"收到好友申请",sent:"等待对方同意",blocked:"已拉黑"}
 $("#roster").innerHTML=items.map(p=>row(p,names[p.state]||(p.muted?'免打扰 · ':'')+(mode==='chat'?p.last:(p.online?'在线':'离线')))).join('')||'<p>'+({chat:"还没有私聊消息",friends:"还没有好友",requests:"暂无申请或黑名单记录"})[mode]+'</p>'
 paintFriends()
 if(!current||current.state!=='friend'){
 active=read=0;im.classList.remove('reading')
 $("#compose").hidden=$("#details").hidden=true
 $("#peer").textContent="私聊"
 if(lastStream!=='empty')stream.innerHTML='<div class="imempty"><svg viewBox="0 0 144 108" fill="none" stroke="currentColor" stroke-width="2"><rect x="15" y="13" width="83" height="57" rx="16" opacity=".45"/><path fill="var(--st-panel)" d="M53 32h60q16 0 16 16v26q0 13-14 13h-4v14L91 87H53q-13 0-13-14V46q0-14 13-14Z"/><path stroke-linecap="round" stroke-width="6" d="M66 60h1m16 0h1m16 0h1"/></svg><h2>选择好友开始聊天</h2><p>双方成为好友后即可发送文字消息。</p><button class="primary" id="startFind">添加好友</button></div>'
 lastStream='empty';return
 }
 $("#peer").textContent=(current.alias||current.name)+(current.online?" · 在线":" · 离线")
 $("#compose").hidden=$("#details").hidden=false
 const key=JSON.stringify([active,messages])
 if(key===lastStream)return
 const prev=stream.scrollHeight,top=stream.scrollTop,bottom=!lastStream||prev-top-stream.clientHeight<70
 const more=messages.length===limit&&limit<500
 const showTime=m=>new Date(m.at*1000).toLocaleString("zh-CN",{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'})
 stream.innerHTML=(more?'<button id="older">加载更早消息</button>':'')+(messages.map(m=>'<div class="bubble '+(m.mine?'mine':'')+'"><div>'+(m.body?esc(m.body):'消息已撤回')+'</div><small>'+showTime(m)+(m.body&&m.mine&&Date.now()/1000-m.at<120?'<button data-undo="'+m.id+'">撤回</button>':'')+'</small></div>').join('')||'<p>还没有消息，打个招呼吧。</p>')
 stream.scrollTop=bottom?stream.scrollHeight:top+Math.max(0,stream.scrollHeight-prev)
 read=messages.at(-1)?.id||0;lastStream=key
}
function popup(title,html){
 $("#stitle").textContent=title;$("#serror").textContent=""
 side.innerHTML=html
 if(!sheet.open)sheet.showModal()
 paintFriends()
}
function profileCard(p){
 const id=p.id,ok=p.state==="friend"
 let controls={friend:'<button id="talk" class="primary">发消息</button><button data-op="remove">删除好友</button>',none:p.closed?'对方已关闭好友申请':'<input id="note" maxlength="100" placeholder="申请备注（可选）"><button data-op="invite" class="primary">发送申请</button>',received:'<button data-op="accept" class="primary">同意</button><button data-op="reject">拒绝</button>',sent:'<button data-op="cancel">撤销申请</button>',blocked:'<button data-op="unblock">解除拉黑</button>'}[p.state]
 popup('个人资料','<div class="row">'+face(p)+'<span>'+esc(p.name)+'<br><small>Neko ID · '+id+'</small></span></div><p>'+esc(p.bio||'暂无个性签名')+'</p>'+(p.note?'<p>申请备注 · '+esc(p.note)+'</p>':'')+(ok?'<label>好友备注<input id="alias" maxlength="24" value="'+esc(p.alias)+'"></label><label><input type="checkbox" id="mute" '+(p.muted?'checked':'')+'>消息免打扰</label><button data-op="pref">保存设置</button>':'')+'<div class="row">'+controls+(p.state!=='blocked'?'<button data-op="block">拉黑</button>':'')+(['friend','received','sent'].includes(p.state)?'<button id="report">举报</button>':'')+'</div>')
 if(ok)$("#talk").onclick=()=>{sheet.close();selectChat(id)}
 if($("#report"))$("#report").onclick=()=>{
 popup("举报用户",'<textarea id="reason" placeholder="请简述原因，勿填写私人信息" maxlength="300"></textarea><button id="submitReport">提交举报</button>')
 $("#submitReport").onclick=()=>action('report',{peer:id,reason:$("#reason").value})
 }
 for(const b of side.querySelectorAll('[data-op]'))b.onclick=()=>{
 const op=b.dataset.op
 if(['remove','block'].includes(op)){
 popup(op==='remove'?'删除好友':'拉黑用户','<p>将中断好友关系。历史消息保留，重新成为好友后可查看。</p><button id="confirmAction">确认'+b.textContent+'</button>')
 $("#confirmAction").onclick=()=>action(op,{peer:id})
 }else action(op,{peer:id,note:$("#note")?.value,alias:$("#alias")?.value,muted:$("#mute")?.checked})
 }
}
function findFriend(){
 popup('添加好友','<form id="lookup"><label>完整昵称或 Neko ID<input required maxlength="30" id="query" placeholder="输入昵称或编号"></label><button class="primary">查找</button></form><div id="results"></div>')
 $("#lookup").onsubmit=async e=>{
 e.preventDefault();const box=$("#results")
 try{
 const {results}=await socialCall("find",{query:$("#query").value.trim()})
 box.innerHTML=results.map(p=>row(p,'Neko ID · '+p.id)).join('')||'<p>未找到可添加的用户。</p>'
 box.onclick=e=>{const p=results.find(p=>p.id===Number(e.target.closest('[data-id]')?.dataset.id));if(p)profileCard(p)}
 }catch(e){warn(e)}
 }
}
$("#mycard").onclick=()=>{
 if(!model)return
 const p=model.me
 popup("我的资料",'<div class="row">'+face(p)+'<span>'+nameOf(p)+'<br>Neko ID · '+owner+'</span></div><label>公开签名<textarea id="bio" maxlength="80" placeholder="请勿填写私人信息">'+esc(p.bio)+'</textarea></label><label><input type="checkbox" id="hidden" '+(p.hidden?'checked':'')+'>隐藏在线状态</label><label><input type="checkbox" id="closed" '+(p.closed?'checked':'')+'>关闭好友申请</label><p>聊天记录保存在服务器，不会加入 Studio 记忆库。</p><button class="primary" id="saveMe">保存资料</button>')
 $("#saveMe").onclick=()=>action("settings",{hidden:$("#hidden").checked,closed:$("#closed").checked,bio:$("#bio").value})
}
$("#details").onclick=()=>{if(friend(active))profileCard(friend(active))}
$("#addfriend").onclick=findFriend
$("#imback").onclick=()=>selectChat(0)
$("#roster").onclick=e=>{
 const p=friend(Number(e.target.closest('[data-id]')?.dataset.id))
 if(p)p.state==="friend"&&mode==="chat"?selectChat(p.id):profileCard(p)
}
$("#imtabs").onclick=e=>{if(e.target.dataset.tab&&model){mode=e.target.dataset.tab;renderChat()}}
stream.onclick=e=>{
 if(e.target.id==='startFind')findFriend()
 if(e.target.id==='older'){limit+=40;sync().catch(warn)}
 if(e.target.dataset.undo)action("recall",{peer:active,mid:Number(e.target.dataset.undo)})
}
input.onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();$("#compose").requestSubmit()}}
$("#compose").onsubmit=async e=>{
 e.preventDefault()
 const peer=active,body=input.value
 if(posting||!peer||!body.trim())return
 posting=true
 try{
 await sync('send',{peer,body,nonce:crypto.randomUUID()})
 if(active===peer&&input.value===body){input.value="";stream.scrollTop=stream.scrollHeight}
 if(drafts.get(peer)===body)drafts.delete(peer)
 }catch(e){warn(e)}finally{posting=false}
}
$("#sclose").onclick=()=>sheet.close()
$("#imclose").onclick=()=>im.close()
let direct=false
im.onclose=()=>{if(direct)market.close();direct=false}
async function openSocial(){
 direct=!market.open
 if(direct)open.click()
 if(!owner){user.click();return}
 im.showModal();clearTimeout(pollTimer);pollTimer=setTimeout(poll,3000)
 $("#signal").textContent="正在连接…"
 avatars.clear()
 await sync().catch(warn)
}
$("#imopen").onclick=entry.onclick=()=>{if(!market.open)open.click();offlineInfo()}
let waiting=false
async function poll(){
 if(owner&&!waiting&&!posting&&!document.hidden){
 waiting=true
 try{await sync()}catch(e){warn(e)}finally{waiting=false}
 }
 clearTimeout(pollTimer);pollTimer=setTimeout(poll,im.open?3000:24000)
}
let pollTimer

routeLogin()
