/**
 * PersianPod Admin API — isolated Cloudflare Worker.
 * Required secrets: ADMIN_PASSWORD, SESSION_SECRET, GITHUB_TOKEN.
 * Required binding: DB (D1). Never expose GITHUB_TOKEN to the browser.
 */
const OWNER = "noysdc", REPO = "persianpod", BRANCH = "master";
const SESSION_TTL = 60 * 60 * 8;
const enc = new TextEncoder();
const json = (data, status=200, headers={}) => new Response(JSON.stringify(data), {status, headers:{"content-type":"application/json; charset=utf-8","cache-control":"no-store",...headers}});
const b64u = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/=/g,"").replace(/\+/g,"-").replace(/\//g,"_");
const unb64u = s => Uint8Array.from(atob(s.replace(/-/g,"+").replace(/_/g,"/")+"=".repeat((4-s.length%4)%4)),c=>c.charCodeAt(0));
async function hmac(secret, value) { const k=await crypto.subtle.importKey("raw",enc.encode(secret),{name:"HMAC",hash:"SHA-256"},false,["sign","verify"]); return new Uint8Array(await crypto.subtle.sign("HMAC",k,enc.encode(value))); }
async function issue(env, ua="") { const p=b64u(enc.encode(JSON.stringify({exp:Math.floor(Date.now()/1000)+SESSION_TTL,nonce:crypto.randomUUID(),ua:ua.slice(0,80)}))); return p+"."+b64u(await hmac(env.SESSION_SECRET,p)); }
async function session(req,env) { const c=req.headers.get("Cookie")||"", m=c.match(/(?:^|; )pp_admin=([^;]+)/); if(!m)return false; const [p,s]=m[1].split("."); if(!p||!s)return false; try {const sig=await hmac(env.SESSION_SECRET,p);const got=unb64u(s);if(got.length!==sig.length||!got.every((v,i)=>v===sig[i]))return false;const data=JSON.parse(new TextDecoder().decode(unb64u(p)));return data.exp>Math.floor(Date.now()/1000);}catch{return false;} }
const cookie = v => `pp_admin=${v}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=${SESSION_TTL}`;
const clearCookie = "pp_admin=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0";
async function gh(env,path,opts={}) {
  const r=await fetch("https://api.github.com"+path,{...opts,headers:{"User-Agent":"PersianPod-Admin-Worker",Accept:"application/vnd.github+json",Authorization:"Bearer "+env.GITHUB_TOKEN,"X-GitHub-Api-Version":"2022-11-28",...(opts.headers||{})}});
  const body=await r.text();let data;try{data=JSON.parse(body)}catch{data={message:body.slice(0,500)}}
  if(!r.ok)throw new Error("GitHub "+r.status+": "+(data.message||"request failed"));
  return data;
}
function decode64(s){const bin=atob(s.replace(/\n/g,""));const bytes=Uint8Array.from(bin,c=>c.charCodeAt(0));return new TextDecoder().decode(bytes);}
function encode64(s){const bytes=enc.encode(s);let bin="";for(let i=0;i<bytes.length;i+=0x8000)bin+=String.fromCharCode(...bytes.subarray(i,i+0x8000));return btoa(bin);}
function fm(text){const m=text.match(/^---\s*\r?\n([\s\S]*?)\r?\n---/);const v={};if(!m)return v;for(const line of m[1].split(/\r?\n/)){const x=line.match(/^([\w-]+):\s*(.*)$/);if(x)v[x[1]]=x[2].replace(/^["']|["']$/g,"");}return v;}
function setFrontMatterValue(text,key,value){const m=text.match(/^(---\s*\r?\n)([\s\S]*?)(\r?\n---[\s\S]*)$/);if(!m)return text;const re=new RegExp("^"+key+":.*$","m");const line=key+": "+(value?"true":"false");const body=re.test(m[2])?m[2].replace(re,line):m[2]+"\n"+line;return m[1]+body+m[3];}
const safeSlug=s=>String(s||"").toLowerCase().normalize("NFKD").replace(/[^a-z0-9\u0600-\u06ff]+/g,"-").replace(/^-|-$/g,"").slice(0,90);
async function contents(env,path,ref=BRANCH){return gh(env,`/repos/${OWNER}/${REPO}/contents/${path}?ref=${encodeURIComponent(ref)}`);}
async function listDir(env,path){try{return await gh(env,`/repos/${OWNER}/${REPO}/contents/${path}?ref=${BRANCH}&per_page=1000`)}catch(e){if(String(e).includes("404"))return [];throw e;}}
async function readText(env,path){const f=await contents(env,path);return {text:decode64(f.content),sha:f.sha};}
async function saveText(env,path,content,message,sha=null){return gh(env,`/repos/${OWNER}/${REPO}/contents/${path}`,{method:"PUT",headers:{"content-type":"application/json"},body:JSON.stringify({message,content:encode64(content),branch:BRANCH,...(sha?{sha}:{})})});}
async function deletePath(env,path,sha,message){return gh(env,`/repos/${OWNER}/${REPO}/contents/${path}`,{method:"DELETE",headers:{"content-type":"application/json"},body:JSON.stringify({message,sha,branch:BRANCH})});}
async function movePath(env,from,to,content,message){
  const ref=await gh(env,`/repos/${OWNER}/${REPO}/git/ref/heads/${BRANCH}`);const parent=ref.object.sha;
  const commit=await gh(env,`/repos/${OWNER}/${REPO}/git/commits/${parent}`);
  const blob=await gh(env,`/repos/${OWNER}/${REPO}/git/blobs`,{method:"POST",headers:{"content-type":"application/json"},body:JSON.stringify({content,encoding:"utf-8"})});
  const tree=await gh(env,`/repos/${OWNER}/${REPO}/git/trees`,{method:"POST",headers:{"content-type":"application/json"},body:JSON.stringify({base_tree:commit.tree.sha,tree:[{path:from,mode:"100644",type:"blob",sha:null},{path:to,mode:"100644",type:"blob",sha:blob.sha}]})});
  const next=await gh(env,`/repos/${OWNER}/${REPO}/git/commits`,{method:"POST",headers:{"content-type":"application/json"},body:JSON.stringify({message,tree:tree.sha,parents:[parent]})});
  await gh(env,`/repos/${OWNER}/${REPO}/git/refs/heads/${BRANCH}`,{method:"PATCH",headers:{"content-type":"application/json"},body:JSON.stringify({sha:next.sha,force:false})});return next.sha;
}
function allowedContentPath(path){return /^(_podcasts|_blocked|_learn|_posts)\/[a-z0-9][a-z0-9_-]{0,110}\.md$/.test(path)||/^[a-z0-9][a-z0-9_-]{0,80}\.md$/.test(path);}
async function listCollection(env,folder){
  // Read only the requested collection subtree. A recursive tree of the whole
  // PersianPod repository is truncated by GitHub because the repo is large.
  const commit=await gh(env,`/repos/${OWNER}/${REPO}/commits/${BRANCH}`);
  const root=await gh(env,`/repos/${OWNER}/${REPO}/git/trees/${commit.commit.tree.sha}`);
  const entry=(root.tree||[]).find(x=>x.type==="tree"&&x.path===folder);
  if(!entry)return [];
  const tree=await gh(env,`/repos/${OWNER}/${REPO}/git/trees/${entry.sha}?recursive=1`);
  if(tree.truncated)throw new Error("Collection tree is truncated: "+folder);
  return (tree.tree||[]).filter(x=>x.type==="blob"&&x.path.endsWith(".md")).map(x=>({name:x.path.split("/").pop(),path:folder+"/"+x.path,sha:x.sha}));
}
async function overview(env){
  const [pods,blocked,learn,blog,tg]=await Promise.all([listCollection(env,"_podcasts"),listCollection(env,"_blocked"),listCollection(env,"_learn"),listCollection(env,"_posts"),readText(env,"_data/tg_posts.json").catch(()=>({text:"{}"}))]);
  const sent=JSON.parse(tg.text||"{}");const published=Object.keys(sent).filter(k=>Number(sent[k])>0).length;const registered=Object.keys(sent).length-published;
  return {counts:{podcasts:pods.length,blocked:blocked.length,learn:learn.length,blog:blog.length,telegramSent:published,telegramRegistered:registered,telegramPending:Math.max(0,pods.length-Object.keys(sent).length)},recent:pods.slice(-8).reverse().map(x=>x.name.replace(/\.md$/,""))};
}
async function api(req,env,url){
  if(url.pathname==="/api/health"&&req.method==="GET")return json({ok:true,service:"persianpod-admin",time:new Date().toISOString()});
  if(url.pathname==="/api/login"&&req.method==="POST"){
    const data=await req.json().catch(()=>({}));const supplied=String(data.password||"");
    const ip=req.headers.get("CF-Connecting-IP")||"unknown";const digest=await crypto.subtle.digest("SHA-256",enc.encode(ip));const ipHash=Array.from(new Uint8Array(digest)).map(x=>x.toString(16).padStart(2,"0")).join("");
    await env.DB.prepare("DELETE FROM login_attempts WHERE created_at<?").bind(Date.now()-15*60*1000).run();
    const since=Date.now()-15*60*1000;const attempts=await env.DB.prepare("SELECT COUNT(*) n FROM login_attempts WHERE ip_hash=? AND created_at>?").bind(ipHash,since).first();
    if((attempts?.n||0)>=10)return json({error:"تعداد تلاش‌های ورود زیاد است؛ ۱۵ دقیقه دیگر دوباره تلاش کن."},429);
    if(!env.ADMIN_PASSWORD||!env.SESSION_SECRET||!env.GITHUB_TOKEN)return json({error:"تنظیمات Worker کامل نیست."},503);
    const a=enc.encode(supplied),b=enc.encode(env.ADMIN_PASSWORD);let diff=a.length^b.length;for(let i=0;i<Math.max(a.length,b.length);i++)diff|=(a[i]||0)^(b[i]||0);
    if(diff!==0){await env.DB.prepare("INSERT INTO login_attempts(ip_hash,created_at) VALUES(?,?)").bind(ipHash,Date.now()).run();await env.DB.prepare("INSERT INTO admin_events(kind,detail,created_at) VALUES('login_failed','invalid password',?)").bind(Date.now()).run().catch(()=>{});return json({error:"رمز عبور درست نیست."},401);}
    const token=await issue(env,req.headers.get("user-agent")||"");await env.DB.prepare("DELETE FROM login_attempts WHERE ip_hash=?").bind(ipHash).run();
    return json({ok:true},200,{"set-cookie":cookie(token)});
  }
  if(url.pathname==="/api/logout"&&req.method==="POST")return json({ok:true},200,{"set-cookie":clearCookie});
  if(url.pathname==="/api/track"&&req.method==="POST"){
    const d=await req.json().catch(()=>({}));const path=String(d.path||"/").slice(0,300);const sid=String(d.sid||"").slice(0,80);
    if(!/^\/[\w\-\u0600-\u06ff/%?=&.]*$/.test(path)||!sid)return json({ok:false},400);
    const day=new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Tehran",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
    await env.DB.prepare("INSERT INTO pageviews(day,path,views,unique_sessions) VALUES(?,?,1,1) ON CONFLICT(day,path) DO UPDATE SET views=views+1").bind(day,path).run();
    await env.DB.prepare("INSERT OR IGNORE INTO visitors(day,sid) VALUES(?,?)").bind(day,sid).run();
    return new Response(null,{status:204,headers:{"cache-control":"no-store"}});
  }
  if(!(await session(req,env)))return json({error:"نیاز به ورود مجدد"},401);
  if(url.pathname==="/api/overview")return json(await overview(env));
  if(url.pathname==="/api/nav"&&req.method==="GET"){const f=await readText(env,"_data/nav.yml").catch(()=>({text:"",sha:null}));return json({content:f.text,sha:f.sha||null});}
  if(url.pathname==="/api/nav"&&req.method==="POST"){
    const d=await req.json();const items=Array.isArray(d.items)?d.items:[];const icons=["grid","phones","spark","scale","cap","plus","info"];
    if(items.length<1||items.length>20||items.some(x=>!String(x.path||"").startsWith("/")||String(x.path).startsWith("//")||String(x.path).split("").some(ch=>!"/abcdefghijklmnopqrstuvwxyz0123456789-".includes(ch))||String(x.path).length>100||!String(x.title||"").trim()||String(x.title).length>40||!icons.includes(x.icon)))return json({error:"ساختار منو معتبر نیست."},400);
    const content=items.map(x=>"- path: "+JSON.stringify(x.path)+"\n  title: "+JSON.stringify(x.title)+"\n  icon: "+JSON.stringify(x.icon)).join("\n")+"\n";
    const old=await readText(env,"_data/nav.yml").catch(()=>null);if(old&&d.sha!==old.sha)return json({error:"منو در مخزن تغییر کرده؛ دوباره بارگذاری کن."},409);
    const saved=await saveText(env,"_data/nav.yml",content,"admin: update navigation",old?.sha||null);return json({ok:true,sha:saved.content?.sha||null});
  }
  if(url.pathname==="/api/podcasts"){
    const folder=url.searchParams.get("blocked")==="1"?"_blocked":"_podcasts";const files=await listCollection(env,folder);
    const q=(url.searchParams.get("q")||"").toLowerCase();const filtered=files.filter(x=>!q||x.name.toLowerCase().includes(q));const page=Math.max(1,Number(url.searchParams.get("page")||1));const pageSize=30;const slice=filtered.slice((page-1)*pageSize,page*pageSize);const items=await Promise.all(slice.map(async f=>{try{const v=await readText(env,f.path);const m=fm(v.text);const slug=m.slug||f.name.replace(/\.md$/,"");return {path:f.path,sha:v.sha,slug,title:m.title||f.name.replace(/\.md$/,""),category:m.category||"",status:m.status||"",description:m.description||"",logo:m.logo||("/assets/img/podcasts/"+slug+".webp"),rss:m.rss||""};}catch{return {path:f.path,title:f.name,sha:f.sha};}}));
    return json({items,total:filtered.length,page,pages:Math.max(1,Math.ceil(filtered.length/pageSize)),pageSize});
  }
  if(url.pathname==="/api/content-list"){const kind=url.searchParams.get("collection")||"learn";const folder=kind==="podcasts"?"_podcasts":kind==="blog"?"_posts":kind==="learn"?"_learn":null;const files=folder?await listCollection(env,folder):(await listDir(env,"")).filter(x=>x.type==="file"&&x.name.endsWith(".md")&&!["README.md","404.md"].includes(x.name));if(kind==="learn"){const items=await Promise.all(files.map(async x=>{try{const f=await readText(env,x.path);const m=fm(f.text);const slug=x.name.replace(/\.md$/,"");return {name:x.name,path:x.path,sha:f.sha,title:m.title||slug,description:m.description||"",image:m.image||"",date:m.date||"",permalink:m.permalink||("/learn/"+slug+"/")};}catch{return {name:x.name,path:x.path,sha:x.sha,title:x.name.replace(/\.md$/,"")};}}));return json({items});}return json({items:files.map(x=>({name:x.name,path:x.path,sha:x.sha}))});}
  if(url.pathname==="/api/content"&&req.method==="GET"){
    const path=url.searchParams.get("path")||"";if(!allowedContentPath(path))return json({error:"مسیر فایل مجاز نیست."},400);const f=await readText(env,path);return json({path,sha:f.sha,content:f.text});
  }
  if(url.pathname==="/api/content"&&req.method==="POST"){
    const d=await req.json();const path=String(d.path||"");if(!allowedContentPath(path))return json({error:"مسیر فایل مجاز نیست."},400);
    const content=String(d.content||"");if(content.length>500000)return json({error:"حجم متن بیش از حد مجاز است."},413);
    if(!/^---\s*\r?\n/.test(content))return json({error:"فایل Markdown باید Front Matter داشته باشد."},400);
    const exists=await readText(env,path).catch(()=>null);if(exists&&d.sha!==exists.sha)return json({error:"فایل در مخزن تغییر کرده؛ صفحه را تازه‌سازی کن."},409);
    if(!exists&&d.sha)return json({error:"فایل پیدا نشد یا تغییر کرده است."},409);
    const r=await saveText(env,path,content,"admin: update "+path,exists?.sha||null);
    await env.DB.prepare("INSERT INTO admin_events(kind,detail,created_at) VALUES('content_saved',?,?)").bind(path,Date.now()).run();
    return json({ok:true,commit:r.commit?.sha||null});
  }
  if(url.pathname==="/api/block"&&req.method==="POST"){
    const d=await req.json();const from=String(d.path||"");if(!/^_podcasts\/[a-z0-9][a-z0-9_-]{0,100}\.md$/.test(from))return json({error:"مسیر پادکست معتبر نیست."},400);
    const f=await readText(env,from);if(d.sha!==f.sha)return json({error:"اطلاعات پادکست تغییر کرده؛ دوباره بارگذاری کن."},409);
    const to=from.replace(/^_podcasts\//,"_blocked/");
    const blockedText=setFrontMatterValue(setFrontMatterValue(f.text,"published",false),"reviewed",false);
    const movedSha=await movePath(env,from,to,blockedText,"admin: block "+to);
    await env.DB.prepare("INSERT INTO admin_events(kind,detail,created_at) VALUES('podcast_blocked',?,?)").bind(to,Date.now()).run();
    return json({ok:true,path:to,sha:movedSha});
  }
  if(url.pathname==="/api/unblock"&&req.method==="POST"){
    const d=await req.json();const from=String(d.path||"");if(!/^_blocked\/[a-z0-9][a-z0-9_-]{0,100}\.md$/.test(from))return json({error:"مسیر پادکست معتبر نیست."},400);
    const f=await readText(env,from);if(d.sha!==f.sha)return json({error:"اطلاعات پادکست تغییر کرده؛ دوباره بارگذاری کن."},409);
    const to=from.replace(/^_blocked\//,"_podcasts/");
    const movedSha=await movePath(env,from,to,f.text,"admin: unblock "+from);
    await env.DB.prepare("INSERT INTO admin_events(kind,detail,created_at) VALUES('podcast_unblocked',?,?)").bind(to,Date.now()).run();
    return json({ok:true,path:to,sha:movedSha});
  }
  if(url.pathname==="/api/telegram"){
    const [tg,pods,hist]=await Promise.all([readText(env,"_data/tg_posts.json"),listCollection(env,"_podcasts"),readText(env,"_data/tg_post_history.json").catch(()=>({text:"{}"}))]);const state=JSON.parse(tg.text||"{}");const history=JSON.parse(hist.text||"{}");
    const items=pods.map(p=>{const slug=p.name.replace(/\.md$/,"");const val=state[slug];const h=history[slug]||{};return {slug,status:val===undefined?"pending":Number(val)>0?"sent":"registered",messageId:Number(val)||null,sentAt:h.sent_at||null};});
    const counts={sent:items.filter(x=>x.status==="sent").length,registered:items.filter(x=>x.status==="registered").length,pending:items.filter(x=>x.status==="pending").length};
    return json({items,counts,warning:"زمان ارسال برای پست‌های قدیمی در داده‌های قبلی ثبت نشده بود؛ ارسال‌های جدید از این پس با تاریخ و ساعت دقیق ثبت می‌شوند."});
  }
  if(url.pathname==="/api/analytics"){
    const days=Math.max(1,Math.min(365,Number(url.searchParams.get("days")||30)));
    const today=new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Tehran",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
    const offset="-"+days+" days";
    const rows=await env.DB.prepare("SELECT day,SUM(views) views FROM pageviews WHERE day>=date(?,?) GROUP BY day ORDER BY day").bind(today,offset).all();
    const top=await env.DB.prepare("SELECT path,SUM(views) views FROM pageviews WHERE day>=date(?,?) GROUP BY path ORDER BY views DESC LIMIT 12").bind(today,offset).all();
    const unique=await env.DB.prepare("SELECT COUNT(*) n FROM visitors WHERE day>=date(?,?)").bind(today,offset).first();
    const total=await env.DB.prepare("SELECT COALESCE(SUM(views),0) n FROM pageviews WHERE day>=date(?,?)").bind(today,offset).first();
    return json({days,series:rows.results||[],top:top.results||[],unique:unique?.n||0,total:total?.n||0});
  }

  if(url.pathname==="/api/site-data"&&req.method==="GET"){
    const path=url.searchParams.get("file")||"";
    const allowed=["_data/categories.yml","_data/cities.yml","_data/links.yml","_data/fields.yml","_data/learn.yml","_data/nav.yml"];
    if(!allowed.includes(path))return json({error:"این فایل برای ویرایش از پنل مجاز نیست."},400);
    const f=await readText(env,path);return json({path,sha:f.sha,content:f.text});
  }
  if(url.pathname==="/api/site-data"&&req.method==="POST"){
    const d=await req.json();const path=String(d.path||"");
    const allowed=["_data/categories.yml","_data/cities.yml","_data/links.yml","_data/fields.yml","_data/learn.yml","_data/nav.yml"];
    if(!allowed.includes(path))return json({error:"این فایل برای ویرایش از پنل مجاز نیست."},400);
    const content=String(d.content||"");
    if(!content.trim()||content.length>300000)return json({error:"محتوا خالی یا بیش از حد مجاز است."},400);
    const old=await readText(env,path);
    if(d.sha!==old.sha)return json({error:"این فایل در مخزن تغییر کرده؛ دوباره بارگذاری کن."},409);
    const saved=await saveText(env,path,content,"admin: update "+path,old.sha);
    await env.DB.prepare("INSERT INTO admin_events(kind,detail,created_at) VALUES('site_data_saved',?,?)").bind(path,Date.now()).run();
    return json({ok:true,path,sha:saved.content?.sha||null});
  }

  if(url.pathname==="/api/events"){
    const rows=await env.DB.prepare("SELECT kind,detail,created_at FROM admin_events ORDER BY id DESC LIMIT 50").all();return json({items:rows.results||[]});
  }
  if(url.pathname==="/api/upload"&&req.method==="POST"){
    const d=await req.json();const path=String(d.path||"");const data=String(d.base64||"");if(!/^assets\/img\/(podcasts|learn|uploads)\/[a-z0-9][a-z0-9_-]{0,100}\.webp$/.test(path))return json({error:"مسیر تصویر مجاز نیست."},400);
    if(data.length>5_000_000)return json({error:"تصویر بیش از 3.5 مگابایت است."},413);
    const raw=data.replace("data:image/webp;base64,","");const old=await contents(env,path).catch(()=>null);const r=await gh(env,`/repos/${OWNER}/${REPO}/contents/${path}`,{method:"PUT",headers:{"content-type":"application/json"},body:JSON.stringify({message:"admin: upload "+path,content:raw,branch:BRANCH,...(old?{sha:old.sha}:{})})});
    await env.DB.prepare("INSERT INTO admin_events(kind,detail,created_at) VALUES('image_uploaded',?,?)").bind(path,Date.now()).run();return json({ok:true,path,sha:r.content?.sha});
  }
  return json({error:"مسیر پیدا نشد."},404);
}
export default {
 async fetch(req,env){
  const url=new URL(req.url);
  if(req.method==="OPTIONS"){
    const origin=req.headers.get("Origin")||"";
    const allowed=["https://desk.persianpod.ir","https://persianpod.ir"];
    if(!allowed.includes(origin))return new Response(null,{status:403});
    return new Response(null,{status:204,headers:{
      "access-control-allow-origin":origin,
      "access-control-allow-credentials":"true",
      "access-control-allow-methods":"GET,POST,OPTIONS",
      "access-control-allow-headers":"Content-Type",
      "vary":"Origin"
    }});
  }
  if(url.pathname.startsWith("/api/")){
   const origin=req.headers.get("Origin");const expected=url.pathname==="/api/track"?"https://persianpod.ir":"https://desk.persianpod.ir";if(origin&&origin!==expected)return json({error:"درخواست از مبدأ غیرمجاز رد شد."},403);
   try{return await api(req,env,url);}catch(e){return json({error:"خطای سرویس: "+String(e.message||e).slice(0,350)},500);}
  }
  return env.ASSETS.fetch(req);
 }
};
