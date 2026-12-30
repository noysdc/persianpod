const $=s=>document.querySelector(s);let currentTab="dashboard",selectedPodcast=null,selectedBlocked=null,selectedContent=null,navSha=null,podcastPage={podcasts:1,blocked:1};
async function api(path,opts={}){const r=await fetch("/api/"+path,{credentials:"include",headers:{"content-type":"application/json",...(opts.headers||{})},...opts});const d=await r.json().catch(()=>({}));if(r.status===401){showLogin();throw Error(d.error||"ورود مجدد لازم است")}if(!r.ok)throw Error(d.error||"خطا");return d}
function toast(t){const n=$("#toast");n.textContent=t;n.classList.add("show");setTimeout(()=>n.classList.remove("show"),3200)}
function showLogin(){$("#login").hidden=false;$("#app").hidden=true}
function showApp(){$("#login").hidden=true;$("#app").hidden=false;loadDashboard()}
function esc(s){return String(s||"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
async function login(e){e.preventDefault();try{const d=await api("login",{method:"POST",body:JSON.stringify({username:$("#username")?.value||"",password:$("#password").value,otp:$("#otp")?.value||""})});if(d.requiresOtp){$("#otp-field").hidden=false;$("#otp").focus();toast("کد ۶ رقمی برنامه احراز هویت را وارد کن.");return;}$("#username").value="";$("#password").value="";$("#otp").value="";$("#otp-field").hidden=true;showApp()}catch(x){toast(x.message)}}
async function loadDashboard(){try{const d=await api("overview");$("#stats").innerHTML=[["پادکست‌های فعال",d.counts.podcasts],["مسدودشده",d.counts.blocked],["مطالب آموزشی",d.counts.learn],["ارسال تلگرام",d.counts.telegramSent],["در انتظار انتشار",d.counts.telegramPending]].map(x=>'<article class="stat"><small>'+x[0]+'</small><strong>'+Number(x[1]).toLocaleString("fa-IR")+'</strong></article>').join("")}catch(e){toast(e.message)}}

let enrichmentPage=1,selectedEnrichmentSlugs=new Set(),enrichmentCurrentItems=[];
function updateEnrichmentSelection(){const n=selectedEnrichmentSlugs.size;$("#enrichment-selection-count").textContent="انتخاب‌شده: "+n.toLocaleString("fa-IR");["#enrichment-bulk-exclude","#enrichment-bulk-include","#enrichment-bulk-run","#enrichment-selection-clear"].forEach(s=>{const b=$(s);if(b)b.disabled=!n;});}
async function loadEnrichment(page=enrichmentPage){
 enrichmentPage=Math.max(1,page);const list=$("#enrichment-list");if(!list)return;list.innerHTML='<p class="muted">در حال دریافت وضعیت صفحات…</p>';
 try{
  const q=$("#enrichment-search")?.value||"",status=$("#enrichment-filter")?.value||"",creator=$("#enrichment-origin-filter")?.value||"",d=await api("enrichment?page="+enrichmentPage+"&pageSize=30&q="+encodeURIComponent(q)+"&status="+encodeURIComponent(status)+"&creator="+encodeURIComponent(creator)),t=d.totals||{};
  $("#enrichment-summary").innerHTML=[["غنی‌شده",t.done||0],["در انتظار",t.pending||0],["خطا / بررسی",t.error||0],["ساخته‌شده دستی",t.manual||0],["ایجادشده از پنل",t.created_by_admin||0],["محافظت‌شده",t.protected||0],["برگردانده‌شده",t.reverted||0]].map(x=>'<article class="stat"><small>'+x[0]+'</small><strong>'+Number(x[1]).toLocaleString("fa-IR")+'</strong></article>').join("");
  enrichmentCurrentItems=d.items||[];
  list.innerHTML=enrichmentCurrentItems.map(x=>{const names={done:"غنی‌سازی‌شده",pending:"در صف غنی‌سازی",error:"نیازمند بررسی",manual:"متن دستی",protected:"خارج از صف",reverted:"بازگردانی‌شده"},classes={done:"done",pending:"pending",error:"error",manual:"manual",protected:"protected",reverted:"reverted"},when=x.last_run?new Date(x.last_run).toLocaleString("fa-IR"):"هنوز پردازشی ثبت نشده",details=[x.category,x.slug].filter(Boolean).join(" · "),method=x.enrichment_method||x.model||"روش ثبت نشده",url="https://persianpod.ir"+(x.permalink||("/podcasts/"+x.slug+"/")),queue=x.auto_refresh_disabled?'<button class="btn" data-enrich-queue="include" data-slug="'+esc(x.slug)+'">بازگرداندن به صف</button>':x.status==="pending"?'<button class="btn" data-enrich-queue="exclude" data-slug="'+esc(x.slug)+'">خارج کردن از صف</button>':"";
   return '<article class="item enrichment-card"><label class="enrichment-select"><input type="checkbox" data-enrichment-select="'+esc(x.slug)+'" '+(selectedEnrichmentSlugs.has(x.slug)?"checked":"")+'> انتخاب</label><div class="enrichment-card-main"><div class="enrichment-card-heading"><b>'+esc(x.title||x.slug)+'</b><span class="enrich-label '+(classes[x.status]||"unknown")+'">'+esc(names[x.status]||"وضعیت نامشخص")+'</span>'+(x.manual_enriched?'<span class="enrich-label manual">ساخته‌شده در پنل</span>':"")+'</div><div class="enrichment-meta">'+esc(details)+'</div><p class="enrichment-reason">'+esc(x.reason||"توضیحی ثبت نشده")+'</p><div class="enrichment-details"><span><strong>آخرین پردازش:</strong> '+esc(when)+'</span><span><strong>روش:</strong> '+esc(method)+'</span>'+(x.enriched_at?'<span><strong>ذخیره در پنل:</strong> '+esc(new Date(x.enriched_at).toLocaleString("fa-IR"))+'</span>':"")+'</div></div><div class="item-actions enrichment-actions"><a class="btn" href="'+esc(url)+'" target="_blank" rel="noopener">مشاهده صفحه</a><button class="btn" data-enrich-edit="'+esc(x.slug)+'">ویرایش متن</button><button class="btn primary" data-enrich-run="'+esc(x.slug)+'">غنی‌کردن از RSS</button>'+queue+'</div></article>';
  }).join("")||'<p class="muted">صفحه‌ای با این فیلتر پیدا نشد.</p>';
  list.querySelectorAll("[data-enrich-edit]").forEach(b=>b.onclick=()=>openEnrichmentEditor(b.dataset.enrichEdit,false));list.querySelectorAll("[data-enrich-run]").forEach(b=>b.onclick=()=>openEnrichmentEditor(b.dataset.enrichRun,true));list.querySelectorAll("[data-enrich-queue]").forEach(b=>b.onclick=()=>setEnrichmentQueueBulk([b.dataset.slug],b.dataset.enrichQueue));list.querySelectorAll("[data-enrichment-select]").forEach(b=>b.onchange=()=>{b.checked?selectedEnrichmentSlugs.add(b.dataset.enrichmentSelect):selectedEnrichmentSlugs.delete(b.dataset.enrichmentSelect);updateEnrichmentSelection();});
  const all=$("#enrichment-select-page");if(all){all.checked=enrichmentCurrentItems.length>0&&enrichmentCurrentItems.every(x=>selectedEnrichmentSlugs.has(x.slug));all.indeterminate=enrichmentCurrentItems.some(x=>selectedEnrichmentSlugs.has(x.slug))&&!all.checked;}
  $("#enrichment-pagination").innerHTML='<button class="btn" data-enrich-page="'+Math.max(1,d.page-1)+'" '+(d.page<=1?'disabled':'')+'>قبلی</button><span class="muted">صفحه '+d.page.toLocaleString("fa-IR")+' از '+d.pages.toLocaleString("fa-IR")+' · '+d.total.toLocaleString("fa-IR")+' صفحه</span><button class="btn" data-enrich-page="'+Math.min(d.pages,d.page+1)+'" '+(d.page>=d.pages?'disabled':'')+'>بعدی</button>';
  $("#enrichment-updated").textContent=d.generated_at?"آخرین به‌روزرسانی نمای وضعیت: "+new Date(d.generated_at).toLocaleString("fa-IR"):(d.fallback?"نمای اولیه از صف و سوابق اکشن ساخته شده؛ جزئیات کامل با اجرای بعدی اکشن به‌روز می‌شود.":"");updateEnrichmentSelection();
 }catch(e){list.innerHTML='<div class="notice">بارگذاری وضعیت غنی‌سازی انجام نشد: '+esc(e.message)+'</div>';toast(e.message)}
}
async function setEnrichmentQueue(slug,action){return setEnrichmentQueueBulk([slug],action);}
async function setEnrichmentQueueBulk(slugs,action){
 const ids=[...new Set(slugs)].filter(x=>/^[a-z0-9][a-z0-9_-]{0,100}$/.test(x));if(!ids.length)return toast("صفحه‌ای انتخاب نشده است.");
 if(!["exclude","include"].includes(action))return toast("نوع تغییر صف معتبر نیست.");
 if(!confirm(ids.length+" صفحه "+(action==="exclude"?"از صف ساخت خودکار خارج شوند و دیگر خودکار برنگردند":"دوباره به انتهای صف ساخت خودکار اضافه شوند")+"؟ متن فعلی تغییر نمی‌کند."))return;
 const controls=[...document.querySelectorAll("[data-enrich-queue]")];controls.forEach(b=>{if(ids.includes(b.dataset.slug)){b.disabled=true;b.textContent="در حال ذخیره…";}});
 try{
  const d=await api("enrichment",{method:"POST",body:JSON.stringify({slugs:ids,action})});
  if(!d.ok||Number(d.success)!==ids.length||d.verified!==true)throw Error("سرور تغییر صف را تأیید نکرد.");
  selectedEnrichmentSlugs.clear();toast((action==="exclude"?"خارج‌شده از صف: ":"بازگردانده‌شده به صف: ")+d.success);
  await loadEnrichment(enrichmentPage);
 }catch(e){toast("تغییر صف انجام نشد: "+e.message);await loadEnrichment(enrichmentPage);}
}
async function runBulkEnrichment(){
 const ids=[...selectedEnrichmentSlugs];if(!ids.length)return toast("ابتدا صفحه‌ها را انتخاب کن.");if(ids.length>10)return toast("در هر نوبت حداکثر ۱۰ صفحه را انتخاب کن.");
 if(!confirm("برای "+ids.length+" صفحه پیش‌نویس از RSS ساخته می‌شود. پس از آماده‌شدن، فقط با تأیید تو ذخیره خواهند شد. ادامه؟"))return;
 const button=$("#enrichment-bulk-run"),status=$("#enrichment-bulk-status");button.disabled=true;let drafts=[],errors=[];
 try{
  for(let i=0;i<ids.length;i++){const slug=ids[i];status.textContent="ساخت پیش‌نویس "+(i+1)+" از "+ids.length+" · "+slug;try{const path="_podcasts/"+slug+".md",current=await api("content?path="+encodeURIComponent(path)),d=await api("content/enrich-preview",{method:"POST",body:JSON.stringify({path,sha:current.sha})});drafts.push({slug,path,sha:current.sha,content:markPodcastEnriched(d.markdown)});}catch(e){errors.push(slug+": "+e.message);}}
  if(!drafts.length){status.textContent="هیچ پیش‌نویسی ساخته نشد.";toast(errors.join(" · ").slice(0,450));return;}
  const report="پیش‌نویس موفق: "+drafts.length+" · خطا: "+errors.length+(errors.length?"\n"+errors.slice(0,6).join("\n"):"");if(!confirm(report+"\n\nفقط پیش‌نویس‌های موفق ذخیره شوند؟")){status.textContent="لغو شد؛ هیچ صفحه‌ای ذخیره نشد.";return;}
  let saved=0,saveErrors=[];for(const d of drafts){status.textContent="ذخیره "+(saved+1)+" از "+drafts.length+" · "+d.slug;try{await api("content",{method:"POST",body:JSON.stringify({path:d.path,sha:d.sha,content:d.content})});saved++;}catch(e){saveErrors.push(d.slug+": "+e.message);}}
  selectedEnrichmentSlugs.clear();status.textContent="ذخیره‌شده: "+saved+" · خطای ذخیره: "+saveErrors.length+" · خطای تولید: "+errors.length;toast(status.textContent);await loadEnrichment(enrichmentPage);
 }finally{button.disabled=false;}
}
let selectedEnrichmentDoc=null,enrichmentDraftPending=false;
async function openEnrichmentEditor(slug,generate){
 if(!/^[a-z0-9][a-z0-9_-]{0,100}$/.test(String(slug||""))){toast("شناسه صفحه معتبر نیست.");return;}
 const host=$("#enrichment-editor"),status=$("#enrichment-editor-status");
 host.hidden=false;$("#enrichment-editor-title").textContent="ویرایش صفحه: "+slug;
 status.textContent="در حال دریافت متن فعلی…";
 try{
  const d=await api("content?path="+encodeURIComponent("_podcasts/"+slug+".md"));
  selectedEnrichmentDoc={path:d.path,sha:d.sha};enrichmentDraftPending=false;
  $("#enrichment-editor-text").value=d.content;status.textContent="متن فعلی بارگذاری شد؛ هنوز هیچ تغییری ذخیره نشده است.";
  host.scrollIntoView({behavior:"smooth",block:"start"});
  if(generate)await previewEnrichmentEditor();
 }catch(e){status.textContent=e.message;toast("بازکردن صفحه انجام نشد: "+e.message);}
}
async function previewEnrichmentEditor(){
 if(!selectedEnrichmentDoc)return;
 const b=$("#enrichment-editor-preview"),status=$("#enrichment-editor-status");
 b.disabled=true;status.textContent="در حال خواندن RSS و ساخت پیش‌نویس…";
 try{
  const d=await api("content/enrich-preview",{method:"POST",body:JSON.stringify({path:selectedEnrichmentDoc.path,sha:selectedEnrichmentDoc.sha})});
  $("#enrichment-editor-text").value=d.markdown;enrichmentDraftPending=true;
  status.textContent="پیش‌نویس آماده است · "+(d.feed?.episodesRead||0)+" قسمت بررسی شد · "+(d.feed?.episodeCount||0)+" قسمت در فید";
  if(d.notes?.length)toast(d.notes.join(" "));
 }catch(e){status.textContent=e.message;toast("ساخت پیش‌نویس انجام نشد: "+e.message);}
 finally{b.disabled=false;}
}
async function saveEnrichmentEditor(){
 if(!selectedEnrichmentDoc)return;
 const b=$("#enrichment-editor-save"),status=$("#enrichment-editor-status");b.disabled=true;
 try{
  let content=$("#enrichment-editor-text").value;
  if(enrichmentDraftPending)content=markPodcastEnriched(content);
  await api("content",{method:"POST",body:JSON.stringify({path:selectedEnrichmentDoc.path,sha:selectedEnrichmentDoc.sha,content})});
  enrichmentDraftPending=false;status.textContent="ذخیره شد؛ وضعیت این صفحه در گزارش به‌روزرسانی می‌شود.";
  toast("متن صفحه ذخیره شد.");
  await loadEnrichment(enrichmentPage);
 }catch(e){status.textContent=e.message;toast("ذخیره انجام نشد: "+e.message);}
 finally{b.disabled=false;}
}
function tab(t){currentTab=t;document.querySelectorAll("[data-tab]").forEach(b=>b.classList.toggle("active",b.dataset.tab===t));document.querySelectorAll(".panel").forEach(p=>p.hidden=p.id!=="panel-"+t);if(t==="podcasts")loadPodcasts(false);if(t==="enrichment")loadEnrichment(1);if(t==="registration")loadRegistration();if(t==="blocked")loadPodcasts(true);if(t==="learn")loadLearnList();if(t==="telegram")loadTelegram();if(t==="analytics")loadAnalytics();if(t==="rss-health")loadRssHealth(1,false);if(t==="quality")loadQuality(1);if(t==="content")loadContentList();if(t==="navigation")loadNavigation();if(t==="site-data")loadSiteData();if(t==="events")loadEvents();if(t==="operations"&&typeof opsLoadAll==="function")opsLoadAll()}
let podcastEnrichmentPending=false;
const podcastLoadVersion={podcasts:0,blocked:0};
async function loadPodcasts(blocked){
 const key=blocked?"blocked":"podcasts",search=$("#"+(blocked?"blocked-search":"podcast-search")),q=search.value||"",list=$("#"+(blocked?"blocked-list":"podcast-list")),requestVersion=++podcastLoadVersion[key];
 list.innerHTML="<p class=\"muted\">در حال دریافت فهرست…</p>";
 try{
  const d=await api("podcasts?blocked="+(blocked?1:0)+"&page="+podcastPage[key]+"&q="+encodeURIComponent(q));
  if(requestVersion!==podcastLoadVersion[key]||q!==(search.value||""))return;
  if(!Array.isArray(d.items))throw Error("پاسخ فهرست پادکست‌ها معتبر نیست.");
  list.innerHTML=d.items.map(x=>{
   const logo=x.logo||("/assets/img/podcasts/"+(x.slug||"")+".webp"),src=/^https?:\/\//i.test(logo)?logo:"https://persianpod.ir"+(logo.startsWith("/")?logo:"/"+logo);
   return '<div class="item"><span class="podcast-item-main"><img class="podcast-thumb" src="'+esc(src)+'" alt="" loading="lazy" onerror="this.style.display=\'none\'"><span class="podcast-item-copy"><b>'+esc(x.title)+'</b><small>'+esc(x.category)+' · '+esc(x.slug)+' · '+esc(x.status)+(x.enriched?' · <strong>غنی‌شده</strong> · '+esc(x.enrichmentMethod||'RSS بدون هوش مصنوعی')+(x.enrichedAt?' · '+esc(x.enrichedAt.slice(0,10)):''):' · <span>غنی‌نشده</span>')+'</small></span></span><span class="item-actions"><a class="btn" href="https://persianpod.ir/podcasts/'+encodeURIComponent(x.slug)+'/" target="_blank" rel="noopener" style="text-decoration:none">مشاهده</a><button class="btn" data-edit="'+esc(x.path)+'">ویرایش</button>'+(blocked?'<button class="btn" data-unblock="'+esc(x.path)+'" data-sha="'+esc(x.sha)+'">بازگردانی</button>':'<button class="btn" data-enrich="'+esc(x.path)+'">غنی‌کردن</button><button class="btn" data-block="'+esc(x.path)+'" data-sha="'+esc(x.sha)+'">مسدودسازی</button>')+'</span></div>';
  }).join("")||'<p class="muted">موردی پیدا نشد.</p>';
  list.querySelectorAll("[data-edit]").forEach(b=>b.onclick=()=>editPodcast(b.dataset.edit,blocked));
  list.querySelectorAll("[data-enrich]").forEach(b=>b.onclick=()=>enrichPodcastFromList(b.dataset.enrich));
  list.querySelectorAll("[data-block]").forEach(b=>b.onclick=()=>movePodcast("block",{path:b.dataset.block,sha:b.dataset.sha}));
  list.querySelectorAll("[data-unblock]").forEach(b=>b.onclick=()=>movePodcast("unblock",{path:b.dataset.unblock,sha:b.dataset.sha}));
  const nav=$("#"+(blocked?"blocked":"podcast")+"-pagination");
  nav.innerHTML='<button class="btn" '+(d.page<=1?'disabled':'')+' data-prev>قبلی</button><span class="muted">صفحه '+d.page.toLocaleString("fa-IR")+' از '+d.pages.toLocaleString("fa-IR")+' · '+d.total.toLocaleString("fa-IR")+' مورد</span><button class="btn" '+(d.page>=d.pages?'disabled':'')+' data-next>بعدی</button>';
  nav.querySelector("[data-prev]").onclick=()=>{podcastPage[key]=Math.max(1,d.page-1);loadPodcasts(blocked)};
  nav.querySelector("[data-next]").onclick=()=>{podcastPage[key]=Math.min(d.pages,d.page+1);loadPodcasts(blocked)};
 }catch(e){if(requestVersion!==podcastLoadVersion[key]||q!==(search.value||""))return;list.innerHTML="<div class=\"notice\">بارگذاری فهرست انجام نشد: "+esc(e.message)+"</div>";toast(e.message)}
}
const podcastMetaFields=[
 ["title","عنوان پادکست"],["title_en","عنوان انگلیسی"],["description","معرفی کوتاه"],["category","دسته‌ی اصلی"],
 ["subcategories","زیردسته‌ها (با ویرگول جدا کن)","array"],["tags","برچسب‌ها (با ویرگول جدا کن)","array"],
 ["status","وضعیت"],["language","زبان"],["creator","سازنده"],["country","کشور"],["city","شهر"],
 ["start_year","سال شروع","number"],["episode_count","تعداد قسمت","number"],["frequency","دوره‌ی انتشار"],["duration","مدت قسمت"],["audience","مخاطب"],
 ["logo","مسیر لوگو"],["rss","آدرس RSS"],["website","وب‌سایت"],["castbox_id","شناسه کست‌باکس"],["castbox_channel","لینک کست‌باکس"],
 ["spotify","لینک اسپاتیفای"],["apple_podcasts","لینک اپل پادکست"],["youtube","لینک یوتیوب"],["instagram","لینک اینستاگرام"],["telegram","لینک تلگرام"],["collab_types","شرایط همکاری"]
];
function parsePodcastFrontMatter(markdown){
 const m=markdown.match(/^---\s*\r?\n([\s\S]*?)\r?\n---/);const out={};if(!m)return out;
 for(const line of m[1].split(/\r?\n/)){const x=line.match(/^([a-zA-Z0-9_-]+):\s*(.*)$/);if(!x)continue;let v=x[2].trim();
  if(v.startsWith("[")&&v.endsWith("]")){const inner=v.slice(1,-1);out[x[1]]=[...inner.matchAll(/"((?:\\.|[^"])*)"|'([^']*)'|([^,]+)/g)].map(z=>(z[1]??z[2]??z[3]??"").trim()).filter(Boolean);}
  else out[x[1]]=v.replace(/^["']|["']$/g,"");
 }return out;
}
function renderPodcastMeta(markdown){
 const host=$("#podcast-meta-form");if(!host)return;const values=parsePodcastFrontMatter(markdown);host.innerHTML="";
 const grid=document.createElement("div");grid.className="podcast-meta-grid";
 for(const [key,label,type] of podcastMetaFields){const wrap=document.createElement("label");wrap.className="field";wrap.textContent=label;
  const input=document.createElement("input");input.dataset.metaKey=key;input.type="text";input.value=Array.isArray(values[key])?values[key].join(", "):(values[key]??"");
  if(type==="number")input.inputMode="numeric";wrap.appendChild(input);grid.appendChild(wrap);
 }host.appendChild(grid);
}
function applyPodcastMeta(markdown){
 const host=$("#podcast-meta-form");if(!host)return markdown;const m=markdown.match(/^(---\s*\r?\n)([\s\S]*?)(\r?\n---[\s\S]*)$/);if(!m)return markdown;
 const updates={};host.querySelectorAll("[data-meta-key]").forEach(input=>{const key=input.dataset.metaKey;let value=input.value.trim();const field=podcastMetaFields.find(x=>x[0]===key);if(field?.[2]==="array"){updates[key]=value?[...new Set(value.split(",").map(x=>x.trim()).filter(Boolean))]:[];}else if(field?.[2]==="number"){updates[key]=value&&Number.isFinite(Number(value))?Number(value):"";}else updates[key]=value;});
 const lines=m[2].split(/\r?\n/);const seen=new Set();const next=lines.map(line=>{const x=line.match(/^([a-zA-Z0-9_-]+):\s*(.*)$/);if(!x||!(x[1] in updates))return line;const key=x[1];seen.add(key);const value=updates[key];return key+": "+(Array.isArray(value)?"["+value.map(v=>JSON.stringify(v)).join(", ")+"]":typeof value==="number"?String(value):JSON.stringify(value));});
 for(const [key,value] of Object.entries(updates)){if(!seen.has(key))next.push(key+": "+(Array.isArray(value)?"["+value.map(v=>JSON.stringify(v)).join(", ")+"]":typeof value==="number"?String(value):JSON.stringify(value)));}
 return m[1]+next.join("\n")+m[3];
}
$("#podcast-enrich-preview")?.addEventListener("click",previewPodcastEnrichment);
async function editPodcast(path,blocked){try{const d=await api("content?path="+encodeURIComponent(path));const box=blocked?"blocked":"podcast";if(blocked)selectedBlocked=d;else{selectedPodcast=d;podcastEnrichmentPending=false;}$("#"+box+"-editor-title").textContent=path;$("#"+box+"-editor-text").value=d.content;if(!blocked)renderPodcastMeta(d.content);$("#"+box+"-editor").hidden=false;$("#"+box+"-editor").scrollIntoView({behavior:"smooth",block:"start"});$("#"+box+"-save").onclick=()=>savePodcast(blocked);if(blocked)$("#podcast-unblock").onclick=()=>movePodcast("unblock",d);else $("#podcast-block").onclick=()=>movePodcast("block",d)}catch(e){toast(e.message)}}
async function enrichPodcastFromList(path){await editPodcast(path,false);if(selectedPodcast?.path===path)await previewPodcastEnrichment();}
function markPodcastEnriched(markdown){
 const m=markdown.match(/^(---\s*\r?\n)([\s\S]*?)(\r?\n---[\s\S]*)$/);if(!m)return markdown;
 const values={enriched:"true",enriched_at:new Date().toISOString(),enrichment_method:"RSS · بدون هوش مصنوعی"};
 const lines=m[2].split(/\r?\n/);const seen=new Set();
 const next=lines.map(line=>{const hit=line.match(/^([a-zA-Z0-9_-]+):\s*(.*)$/);if(!hit||!(hit[1] in values))return line;seen.add(hit[1]);return hit[1]+": "+JSON.stringify(values[hit[1]]);});
 for(const [key,value] of Object.entries(values))if(!seen.has(key))next.push(key+": "+JSON.stringify(value));
 return m[1]+next.join("\n")+m[3];
}
async function previewPodcastEnrichment(){
 const d=selectedPodcast;if(!d)return;
 const button=$("#podcast-enrich-preview"),status=$("#podcast-enrich-status");
 if(button)button.disabled=true;if(status)status.textContent="در حال خواندن RSS و ساخت پیش‌نویس…";
 try{
  const result=await api("content/enrich-preview",{method:"POST",body:JSON.stringify({path:d.path,sha:d.sha})});
  $("#podcast-editor-text").value=result.markdown;podcastEnrichmentPending=true;
  if(status)status.textContent="پیش‌نویس آماده است · "+(result.feed?.episodesRead||0)+" قسمت بررسی شد · "+(result.feed?.episodeCount||0)+" قسمت در فید";
  toast("پیش‌نویس غنی‌سازی ساخته شد؛ هنوز در مخزن ذخیره نشده است.");
  if(result.notes?.length)toast(result.notes.join(" "));
 }catch(e){if(status)status.textContent=e.message;toast("ساخت پیش‌نویس انجام نشد: "+e.message);}
 finally{if(button)button.disabled=false;}
}
async function savePodcast(blocked){const d=blocked?selectedBlocked:selectedPodcast;if(!d)return;try{const editor=$("#"+(blocked?"blocked":"podcast")+"-editor-text");let content=blocked?editor.value:applyPodcastMeta(editor.value);if(!blocked&&podcastEnrichmentPending)content=markPodcastEnriched(content);editor.value=content;await api("content",{method:"POST",body:JSON.stringify({path:d.path,sha:d.sha,content})});podcastEnrichmentPending=false;toast("فایل ذخیره شد؛ انتشار پس از ساخت Pages انجام می‌شود.");$("#"+(blocked?"blocked":"podcast")+"-editor").hidden=true;loadPodcasts(blocked)}catch(e){toast(e.message)}}
async function movePodcast(action,d){if(!confirm(action==="block"?"این پادکست به بخش مسدودشده‌ها منتقل شود؟":"این پادکست به فهرست اصلی بازگردد؟"))return;try{await api(action,{method:"POST",body:JSON.stringify({path:d.path,sha:d.sha})});toast(action==="block"?"پادکست به بخش مسدودشده‌ها منتقل شد و مسیر عمومی آن برای پاسخ ۴۰۴ ثبت شد؛ نمایش نهایی پس از انتشار سایت اعمال می‌شود.":"پادکست به فهرست اصلی بازگشت و قاعده‌ی مسدودسازی مسیر عمومی حذف شد؛ نمایش پس از انتشار سایت اعمال می‌شود.");$("#"+(action==="block"?"podcast":"blocked")+"-editor").hidden=true;loadPodcasts(action==="unblock")}catch(e){toast(e.message)}}

let selectedLearn=null,selectedLearnUrl="";
async function loadLearnList(){
 const host=$("#learn-list");host.innerHTML="<p class=\"muted\">در حال دریافت آموزش‌ها…</p>";
 try{
  const d=await api("content-list?collection=learn");if(!Array.isArray(d.items))throw Error("فهرست آموزش‌ها معتبر نیست.");
  const q=($("#learn-search").value||"").trim().toLocaleLowerCase("fa");
  const items=d.items.filter(x=>(x.title||x.name).toLocaleLowerCase("fa").includes(q)||(x.description||"").toLocaleLowerCase("fa").includes(q));
  host.innerHTML=items.map(x=>{
   const slug=x.name.replace(/\.md$/,""),img=x.image||("/assets/img/learn/"+slug+".webp"),url="https://persianpod.ir"+(x.permalink||("/learn/"+slug+"/"));
   return '<article class="learn-card"><img class="learn-cover" src="'+esc(/^https?:\/\//i.test(img)?img:"https://persianpod.ir"+(img.startsWith("/")?img:"/"+img))+'" alt="" loading="lazy" onerror="this.style.display=\'none\'"><div class="learn-card-copy"><b>'+esc(x.title||slug)+'</b><p>'+esc(x.description||"بدون توضیح کوتاه")+'</p><small>'+esc(x.date||"")+' · '+esc(x.name)+'</small><div class="learn-card-actions"><button class="btn" data-learn-edit="'+esc(x.path)+'">ویرایش</button><button class="btn" data-learn-share="'+esc(url)+'">اشتراک‌گذاری</button><a class="btn" href="'+esc(url)+'" target="_blank" rel="noopener" style="text-decoration:none">مشاهده مطلب ↗</a></div></div></article>';
  }).join("")||'<p class="muted">آموزشی پیدا نشد.</p>';
  host.querySelectorAll("[data-learn-edit]").forEach(b=>b.onclick=()=>editLearn(b.dataset.learnEdit));
  host.querySelectorAll("[data-learn-share]").forEach(b=>b.onclick=()=>copyLearnLink(b.dataset.learnShare));
 }catch(e){host.innerHTML='<div class="notice">بارگذاری آموزش‌ها انجام نشد: '+esc(e.message)+'</div>';toast(e.message)}
}
async function copyLearnLink(url){try{await navigator.clipboard.writeText(url);toast("پیوند آموزش کپی شد.")}catch(e){toast("امکان کپی خودکار نبود؛ پیوند را از دکمه مشاهده مطلب بردار.")}}
async function editLearn(path){
 try{selectedLearn=await api("content?path="+encodeURIComponent(path));const m=selectedLearn.content.match(/^---\s*\r?\n([\s\S]*?)\r?\n---/);const p=m&&m[1].match(/^permalink:\s*["']?(.+?)["']?\s*$/m);selectedLearnUrl="https://persianpod.ir"+(p?p[1]:"/learn/"+path.split("/").pop().replace(/\.md$/,"")+"/");$("#learn-editor-title").textContent=path;$("#learn-editor-text").value=selectedLearn.content;$("#learn-editor").hidden=false;$("#learn-editor").scrollIntoView({behavior:"smooth",block:"start"});$("#learn-save").onclick=saveLearn;$("#learn-share").onclick=()=>copyLearnLink(selectedLearnUrl);
 }catch(e){toast(e.message)}
}
async function saveLearn(){
 if(!selectedLearn)return;
 try{await api("content",{method:"POST",body:JSON.stringify({path:selectedLearn.path,sha:selectedLearn.sha,content:$("#learn-editor-text").value})});toast("آموزش ذخیره شد.");$("#learn-editor").hidden=true;loadLearnList()}
 catch(e){toast(e.message)}
}
async function loadContentList(){const kind=$("#content-kind").value;const host=$("#content-list");host.innerHTML="<p class=\"muted\">در حال دریافت فهرست…</p>";try{const d=await api("content-list?collection="+kind);if(!Array.isArray(d.items))throw Error("پاسخ فهرست محتوا معتبر نیست.");host.innerHTML=d.items.map(x=>'<button class="item" data-path="'+esc(x.path)+'"><b>'+esc(x.name)+'</b><span class="muted">ویرایش ←</span></button>').join("")||'<p class="muted">فایلی پیدا نشد.</p>';$("#content-list").querySelectorAll(".item").forEach(b=>b.onclick=()=>editContent(b.dataset.path))}catch(e){host.innerHTML="<div class=\"notice\">بارگذاری فهرست انجام نشد: "+esc(e.message)+"</div>";toast(e.message)}}
async function editContent(path){try{selectedContent=await api("content?path="+encodeURIComponent(path));$("#content-editor-title").textContent=path;$("#content-editor-text").value=selectedContent.content;$("#content-editor").hidden=false;$("#content-editor").scrollIntoView({behavior:"smooth",block:"start"});$("#content-save").onclick=saveContent}catch(e){toast(e.message)}}
async function saveContent(){if(!selectedContent)return;try{await api("content",{method:"POST",body:JSON.stringify({path:selectedContent.path,sha:selectedContent.sha,content:$("#content-editor-text").value})});toast("محتوا ذخیره شد.");loadContentList()}catch(e){toast(e.message)}}
function newContent(){const kind=$("#content-kind").value;const slug=prompt("شناسه انگلیسی و کوتاه فایل را وارد کن:");if(!slug)return;const clean=slug.toLowerCase().replace(/[^a-z0-9-]/g,"-").replace(/^-|-$/g,"");if(!clean)return toast("شناسه معتبر نیست.");const yaml=v=>String(v||"").replace(/"/g,"'").replace(/[\r\n]+/g," ").trim();const title=yaml(prompt("عنوان فارسی محتوا:")||"عنوان جدید");const desc=yaml(prompt("توضیح کوتاه:")||"");let path="",body="";if(kind==="podcasts"){const category=yaml(prompt("دسته‌بندی اصلی پادکست (مطابق دسته‌های سایت):")||"");if(!category)return toast("دسته‌بندی پادکست را وارد کن.");const rss=yaml(prompt("آدرس RSS (اختیاری):")||"");path="_podcasts/"+clean+".md";body=["---",'title: "'+title+'"','slug: "'+clean+'"','created_by: "admin"','description: "'+desc+'"','category: "'+category+'"','status: "active"','language: "فارسی"','logo: "/assets/img/podcasts/'+clean+'.webp"','rss: "'+rss+'"',"---","","## معرفی","",desc,"","## درباره‌ی این پادکست","","اطلاعات تکمیلی را اینجا بنویس."].join("\n")+"\n";}else if(kind==="blog"){const date=new Date().toISOString().slice(0,10);path="_posts/"+date+"-"+clean+".md";body=["---","layout: post",'title: "'+title+'"','description: "'+desc+'"','date: "'+date+' 09:00:00 +0330"',"---","","مطلب وبلاگ را اینجا بنویس."].join("\n")+"\n";}else if(kind==="learn"){path="_learn/"+clean+".md";body=["---",'title: "'+title+'"','description: "'+desc+'"',"layout: learn-post","---","","متن مطلب را اینجا بنویس."].join("\n")+"\n";}else{path=clean+".md";body=["---",'title: "'+title+'"','description: "'+desc+'"',"layout: page",'permalink: "/'+clean+'/"',"---","","متن صفحه را اینجا بنویس."].join("\n")+"\n";}selectedContent={path,sha:null};$("#content-editor-title").textContent="فایل جدید: "+path;$("#content-editor-text").value=body;$("#content-editor").hidden=false;$("#content-save").onclick=saveContent}
async function loadTelegram(){
 try{
  const q=$("#tg-search")?.value||"",d=await api("telegram?q="+encodeURIComponent(q));
  $("#tg-summary").textContent="ارسال‌شده: "+d.counts.sent+" · ثبت قدیمی: "+d.counts.registered+" · در انتظار: "+d.counts.pending+" · فایل‌های HTML آرشیوشده: "+d.counts.archived;
  $("#tg-warning").textContent=d.warning;
  $("#tg-list").innerHTML=d.items.map(x=>'<div class="rowitem"><div style="min-width:0;flex:1"><b>'+esc(x.slug)+'</b><small>'+(x.sentAt?'زمان ارسال: '+new Date(x.sentAt).toLocaleString("fa-IR"):'زمان ارسال ثبت نشده')+(x.messageId?' · شناسه پیام: '+esc(x.messageId):'')+'</small></div><span class="pill '+x.status+'">'+({sent:"ارسال‌شده",registered:"ثبت قدیمی",pending:"در انتظار"}[x.status])+'</span><div class="item-actions">'+(x.postUrl?'<a class="btn" href="'+esc(x.postUrl)+'" target="_blank" rel="noopener">مشاهده پست ↗</a>':'')+(x.htmlAvailable?'<button class="btn primary" type="button" data-tg-view="'+esc(x.slug)+'">مشاهده فایل HTML</button>':'<span class="muted">فایل HTML آرشیو نشده</span>')+'</div></div>').join("")||'<p class="muted">موردی پیدا نشد.</p>';
  $("#tg-list").querySelectorAll("[data-tg-view]").forEach(b=>b.addEventListener("click",()=>viewTelegramPost(b.dataset.tgView)));
 }catch(e){toast(e.message)}
}
async function viewTelegramPost(slug){
 try{
  const d=await api("telegram/item?slug="+encodeURIComponent(slug));
  $("#tg-detail").hidden=false;$("#tg-detail-title").textContent=slug+" · فایل HTML";
  $("#tg-html-preview").srcdoc=d.html;
  $("#tg-html-source").value=d.html;
  $("#tg-detail-actions").innerHTML=(d.postUrl?'<a class="btn" href="'+esc(d.postUrl)+'" target="_blank" rel="noopener">بازکردن پست تلگرام ↗</a>':"")+'<button id="tg-download-html" class="btn primary" type="button">دانلود فایل HTML</button>';
  $("#tg-download-html").onclick=()=>{const blob=new Blob([d.html],{type:"text/html;charset=utf-8"});const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download=slug+".html";document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)};
  $("#tg-detail").scrollIntoView({behavior:"smooth",block:"start"});
 }catch(e){toast(e.message)}
}
function analyticsPathLabel(path){return path==="/"?"صفحه اصلی (/)":path}
async function loadAnalytics(){try{const d=await api("analytics?days="+$("#days").value);$("#analytics-total").textContent=Number(d.total).toLocaleString("fa-IR");$("#analytics-unique").textContent=Number(d.unique).toLocaleString("fa-IR");$("#analytics-top").innerHTML=d.top.map(x=>'<div class="rowitem"><span>'+esc(analyticsPathLabel(x.path))+'</span><b>'+Number(x.views).toLocaleString("fa-IR")+'</b></div>').join("")||"هنوز داده‌ای ثبت نشده است."}catch(e){toast(e.message)}}
async function loadEvents(){try{const d=await api("events");$("#event-list").innerHTML=d.items.map(x=>'<div class="rowitem"><b>'+esc(x.kind)+'</b><span>'+esc(x.detail)+'</span><small>'+new Date(x.created_at).toLocaleString("fa-IR")+'</small></div>').join("")||"هنوز فعالیتی ثبت نشده است."}catch(e){toast(e.message)}}
async function loadNavigation(){try{const d=await api("nav");navSha=d.sha;const lines=d.content.split(/\r?\n/);const items=[];let cur=null;for(const line of lines){let m=line.match(/^- path: ["']?(.*?)["']?$/);if(m){if(cur)items.push(cur);cur={path:m[1],title:"",icon:"grid"};continue}if(cur&&(m=line.match(/^  title: ["']?(.*?)["']?$/)))cur.title=m[1];if(cur&&(m=line.match(/^  icon: ["']?(.*?)["']?$/)))cur.icon=m[1]}if(cur)items.push(cur);renderNavigation(items)}catch(e){toast(e.message)}}
function renderNavigation(items){const host=$("#nav-items");host.innerHTML=items.map((x,i)=>'<div class="navedit"><input data-k="path" value="'+esc(x.path)+'" aria-label="آدرس"><input data-k="title" value="'+esc(x.title)+'" aria-label="عنوان"><select data-k="icon"><option value="grid">پادکست‌ها</option><option value="phones">گوش بده</option><option value="spark">تازه‌ها</option><option value="scale">مقایسه</option><option value="cap">آموزش</option><option value="plus">ثبت پادکست</option><option value="info">درباره ما</option></select><button class="btn" data-remove="'+i+'">حذف</button></div>').join("");host.querySelectorAll(".navedit").forEach((row,i)=>{row.querySelector("select").value=items[i].icon;row.querySelector("[data-remove]").onclick=()=>{items.splice(i,1);renderNavigation(items)}});$("#nav-save").onclick=async()=>{const next=[...host.querySelectorAll(".navedit")].map(r=>({path:r.querySelector('[data-k="path"]').value.trim(),title:r.querySelector('[data-k="title"]').value.trim(),icon:r.querySelector('[data-k="icon"]').value}));try{const d=await api("nav",{method:"POST",body:JSON.stringify({items:next,sha:navSha})});navSha=d.sha;toast("منو ذخیره شد؛ پس از انتشار Pages اعمال می‌شود.")}catch(e){toast(e.message)}}}
$("#nav-add").addEventListener("click",()=>{const rows=[...$("#nav-items").querySelectorAll(".navedit")].map(r=>({path:r.querySelector('[data-k="path"]').value,title:r.querySelector('[data-k="title"]').value,icon:r.querySelector('[data-k="icon"]').value}));rows.push({path:"/new-page/",title:"عنوان جدید",icon:"info"});renderNavigation(rows)});
async function upload(){const f=$("#image-file").files[0];if(!f)return toast("ابتدا تصویر را انتخاب کن.");const slug=($("#image-slug").value||f.name.replace(/\.[^.]+$/,"")).toLowerCase().replace(/[^a-z0-9-]+/g,"-").replace(/^-|-$/g,"");if(!slug)return toast("نام فایل معتبر نیست.");try{const img=await createImageBitmap(f);const scale=Math.min(1,1800/Math.max(img.width,img.height));const c=document.createElement("canvas");c.width=Math.round(img.width*scale);c.height=Math.round(img.height*scale);c.getContext("2d").drawImage(img,0,0,c.width,c.height);const data=c.toDataURL("image/webp",.84);const path="assets/img/"+$("#image-kind").value+"/"+slug+".webp";await api("upload",{method:"POST",body:JSON.stringify({path,base64:data})});toast("تصویر WebP ذخیره شد: /"+path)}catch(e){toast(e.message||"تبدیل تصویر ناموفق بود.")}}
$("#podcast-search")?.addEventListener("input",()=>{podcastPage.podcasts=1;clearTimeout(window.podcastSearchTimer);window.podcastSearchTimer=setTimeout(()=>loadPodcasts(false),300)});
$("#blocked-search")?.addEventListener("input",()=>{podcastPage.blocked=1;clearTimeout(window.blockedPodcastSearchTimer);window.blockedPodcastSearchTimer=setTimeout(()=>loadPodcasts(true),300)});



let siteDataSha=null;
async function loadSiteData(){
  const path=$("#site-data-file").value;
  try{const d=await api("site-data?file="+encodeURIComponent(path));siteDataSha=d.sha;$("#site-data-path").textContent=path;$("#site-data-content").value=d.content;}
  catch(e){toast(e.message)}
}
async function saveSiteData(){
  const path=$("#site-data-file").value;
  try{const d=await api("site-data",{method:"POST",body:JSON.stringify({path,sha:siteDataSha,content:$("#site-data-content").value})});siteDataSha=d.sha;toast("تنظیمات در مخزن ذخیره شد؛ برای نمایش عمومی باید سایت دوباره ساخته شود.");}
  catch(e){toast(e.message)}
}

// Specialist admin modules: read-only diagnostics; no content is modified by audits.
let rssHealthPage=1,qualityPage=1;
async function loadRssHealth(page=1,runCheck=false){
 rssHealthPage=Math.max(1,page);const host=$("#rss-list");if(!host)return;
 $("#rss-status").textContent=runCheck?"در حال بررسی فیدهای این دسته…":"در حال دریافت فهرست…";
 host.innerHTML='<p class="muted">لطفاً کمی صبر کن…</p>';
 try{
  const d=await api("rss-health?page="+rssHealthPage+(runCheck?"&check=1":""));
  $("#rss-summary").innerHTML=[["دارای RSS",d.summary.withRss],["بدون RSS",d.summary.withoutRss],["بررسی‌شده",d.summary.checked],["سالم",d.summary.ok],["دارای خطا",d.summary.failed]].map(x=>'<article class="stat"><small>'+esc(x[0])+'</small><strong>'+Number(x[1]||0).toLocaleString("fa-IR")+'</strong></article>').join("");
  host.innerHTML=d.items.map(x=>'<div class="rowitem"><div style="min-width:0;flex:1"><b>'+esc(x.title)+'</b><small>'+esc(x.rss||"فید ثبت نشده")+'</small></div><span class="'+(x.health==="ok"?"status-ok":x.health==="error"?"status-bad":"status-warn")+'">'+esc(x.message||"بررسی نشده")+'</span></div>').join("")||'<p class="muted">موردی در این دسته نیست.</p>';
  $("#rss-pagination").innerHTML='<button class="btn" data-rss-page="'+Math.max(1,d.page-1)+'" '+(d.page<=1?"disabled":"")+'>قبلی</button><span class="muted">صفحه '+d.page+' از '+d.pages+'</span><button class="btn" data-rss-page="'+Math.min(d.pages,d.page+1)+'" '+(d.page>=d.pages?"disabled":"")+'>بعدی</button>';
  $("#rss-status").textContent="فقط "+d.items.length+" پادکست در این صفحه نمایش داده می‌شود.";
 }catch(e){host.innerHTML='<div class="notice">'+esc(e.message)+'</div>';$("#rss-status").textContent="";}
}
async function loadQuality(page=1){
 qualityPage=Math.max(1,page);const host=$("#quality-list");if(!host)return;
 $("#quality-status").textContent="در حال بررسی اطلاعات…";host.innerHTML='<p class="muted">در حال دریافت…</p>';
 try{
  const d=await api("quality?page="+qualityPage);
  $("#quality-summary").innerHTML=[["کل پادکست‌ها",d.summary.total],["عنوان ناقص",d.summary.missingTitle],["دسته‌بندی ناقص",d.summary.missingCategory],["RSS ناقص",d.summary.missingRss],["لوگوی تعریف‌نشده",d.summary.missingLogo]].map(x=>'<article class="stat"><small>'+esc(x[0])+'</small><strong>'+Number(x[1]||0).toLocaleString("fa-IR")+'</strong></article>').join("");
  host.innerHTML=d.items.map(x=>'<div class="rowitem"><div style="min-width:0;flex:1"><b>'+esc(x.title)+'</b><small>'+esc(x.path)+'</small></div><span class="'+(x.issues.length?"status-warn":"status-ok")+'">'+esc(x.issues.length?x.issues.join("، "):"کامل")+'</span></div>').join("")||'<p class="muted">موردی نیست.</p>';
  $("#quality-pagination").innerHTML='<button class="btn" data-quality-page="'+Math.max(1,d.page-1)+'" '+(d.page<=1?"disabled":"")+'>قبلی</button><span class="muted">صفحه '+d.page+' از '+d.pages+'</span><button class="btn" data-quality-page="'+Math.min(d.pages,d.page+1)+'" '+(d.page>=d.pages?"disabled":"")+'>بعدی</button>';
  $("#quality-status").textContent="این گزارش فقط صفحه جاری را تحلیل کرده است.";
 }catch(e){host.innerHTML='<div class="notice">'+esc(e.message)+'</div>';$("#quality-status").textContent="";}
}

// PersianPod Admin boot + controls (2026-12)
function downloadTextFile(name, text, type="text/csv;charset=utf-8"){
  const blob=new Blob(["\uFEFF",text],{type});
  const url=URL.createObjectURL(blob);
  const a=document.createElement("a");a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
async function exportAnalytics(){
  try{
    const days=Number($("#days").value||30);
    const d=await api("analytics?days="+days);
    const rows=[["تاریخ","بازدید"]];
    for(const x of (d.series||[]))rows.push([x.day,x.views]);
    rows.push([],["صفحه","بازدید"]);
    for(const x of (d.top||[]))rows.push([analyticsPathLabel(x.path),x.views]);
    const csv=rows.map(r=>r.map(v=>'"'+String(v??"").replace(/"/g,'""')+'"').join(",")).join("\r\n");
    const period=days===7?"weekly":days===30?"monthly":days+"-days";
    downloadTextFile("persianpod-analytics-"+period+".csv",csv);
    toast("گزارش آماده و دانلود شد.");
  }catch(e){toast(e.message)}
}
function setAdminTheme(theme){
  document.documentElement.dataset.theme=theme;
  const b=$("#theme-toggle");if(b)b.textContent=theme==="light"?"حالت شب":"حالت روز";
  try{localStorage.setItem("pp-admin-theme",theme)}catch{}
}
function bootAdmin(){
  try{const saved=localStorage.getItem("pp-admin-theme");setAdminTheme(saved==="light"?"light":"dark")}catch{setAdminTheme("dark")}
  $("#login-form")?.addEventListener("submit",login);
  $("#refresh")?.addEventListener("click",()=>{if(currentTab==="dashboard")loadDashboard();else tab(currentTab)});
  $("#logout")?.addEventListener("click",async()=>{try{await api("logout",{method:"POST"});}catch{}showLogin();toast("از پنل خارج شدی.")});
  document.querySelectorAll("[data-tab]").forEach(b=>b.addEventListener("click",()=>tab(b.dataset.tab)));

  $("#enrichment-refresh")?.addEventListener("click",()=>loadEnrichment(1));
  $("#enrichment-select-page")?.addEventListener("change",e=>{enrichmentCurrentItems.forEach(x=>e.target.checked?selectedEnrichmentSlugs.add(x.slug):selectedEnrichmentSlugs.delete(x.slug));loadEnrichment(enrichmentPage);});
  $("#enrichment-selection-clear")?.addEventListener("click",()=>{selectedEnrichmentSlugs.clear();loadEnrichment(enrichmentPage);});
  $("#enrichment-bulk-exclude")?.addEventListener("click",()=>setEnrichmentQueueBulk([...selectedEnrichmentSlugs],"exclude"));
  $("#enrichment-bulk-include")?.addEventListener("click",()=>setEnrichmentQueueBulk([...selectedEnrichmentSlugs],"include"));
  $("#enrichment-bulk-run")?.addEventListener("click",runBulkEnrichment);
  $("#enrichment-editor-preview")?.addEventListener("click",previewEnrichmentEditor);
  $("#enrichment-editor-save")?.addEventListener("click",saveEnrichmentEditor);
  $("#enrichment-editor-close")?.addEventListener("click",()=>{$("#enrichment-editor").hidden=true;selectedEnrichmentDoc=null;enrichmentDraftPending=false;});
  $("#enrichment-filter")?.addEventListener("change",()=>loadEnrichment(1));
  $("#enrichment-origin-filter")?.addEventListener("change",()=>loadEnrichment(1));
  $("#enrichment-search")?.addEventListener("input",()=>{clearTimeout(window.enrichmentSearchTimer);window.enrichmentSearchTimer=setTimeout(()=>loadEnrichment(1),250);});
  $("#enrichment-pagination")?.addEventListener("click",e=>{const b=e.target.closest("[data-enrich-page]");if(b&&!b.disabled)loadEnrichment(Number(b.dataset.enrichPage));});
  $("#content-kind")?.addEventListener("change",loadContentList);
  $("#learn-search")?.addEventListener("input",loadLearnList);
  $("#site-data-file")?.addEventListener("change",loadSiteData);
  $("#site-data-reload")?.addEventListener("click",loadSiteData);
  $("#site-data-save")?.addEventListener("click",saveSiteData);
  $("#content-new")?.addEventListener("click",newContent);
  $("#upload-btn")?.addEventListener("click",upload);
  $("#days")?.addEventListener("change",loadAnalytics);
  $("#tg-search")?.addEventListener("input",loadTelegram);
  $("#tg-detail-close")?.addEventListener("click",()=>{$("#tg-detail").hidden=true;$("#tg-html-preview").srcdoc="";$("#tg-html-source").value="";});
  $("#analytics-export")?.addEventListener("click",exportAnalytics);
  $("#rss-check")?.addEventListener("click",()=>loadRssHealth(rssHealthPage,true));$("#rss-pagination")?.addEventListener("click",e=>{const b=e.target.closest("[data-rss-page]");if(b)loadRssHealth(Number(b.dataset.rssPage),false)});$("#quality-refresh")?.addEventListener("click",()=>loadQuality(qualityPage));$("#quality-pagination")?.addEventListener("click",e=>{const b=e.target.closest("[data-quality-page]");if(b)loadQuality(Number(b.dataset.qualityPage))});
  $("#theme-toggle")?.addEventListener("click",()=>setAdminTheme(document.documentElement.dataset.theme==="light"?"dark":"light"));
  showLogin();
  api("overview").then(()=>showApp()).catch(()=>showLogin());
}
bootAdmin();
// admin-ui syntax verification checkpoint 2026-12-29
