
let regFeed=null,regCategories=[],regImageBlob=null,regSubmissionId=null;
const reg$=s=>document.querySelector(s);
function regStatus(t){reg$("#reg-status").textContent=t||"";}
function regTextCard(title,value){return '<div class="stat"><b>'+esc(title)+'</b><p>'+esc(value||"در منبع موجود نیست")+'</p></div>';}
function regTelegramSummary(x){
 if(!x.telegram_attempted_at)return "وضعیت ارسال تلگرام برای این درخواست ثبت نشده است.";
 if(!x.telegram_configured)return "تلگرام: تنظیمات Worker ناقص است.";
 const parts=[];
 parts.push(x.telegram_document_sent?"متن تلگرام: ارسال شد":"متن تلگرام: ناموفق"+(x.telegram_document_error?" — "+x.telegram_document_error:""));
 if(x.logo_bytes)parts.push(x.telegram_photo_sent?"کاور تلگرام: ارسال شد":"کاور تلگرام: ناموفق"+(x.telegram_photo_error?" — "+x.telegram_photo_error:""));
 return parts.join(" · ");
}
async function loadRegistration(){try{const c=await api("registration/config");regCategories=c.categories||[];const useGemini=reg$("#reg-use-gemini"),options=reg$("#reg-gemini-options");if(useGemini)useGemini.checked=c.geminiConfigured===true;if(options)options.hidden=!c.geminiConfigured;const sel=reg$("#reg-model");if(sel){sel.innerHTML=(c.models||[{id:c.model,label:c.model}]).map(m=>'<option value="'+esc(m.id)+'">'+esc(m.label)+'</option>').join("");sel.value=c.model||"gemini-3.8-flash";}regStatus(c.geminiConfigured?"موتور پیش‌فرض: تولید با پرامپت تحریریه و مرجع سبک NOYS؛ اطلاعات واقعی فقط از RSS و فرم گرفته می‌شود. برای تولید مستقیم و بدون Gemini می‌توانی تیک را برداری.":"کلید Gemini تنظیم نشده است؛ تولید مستقیم از RSS فعال است و پس از تنظیم کلید، پرامپت تحریریه و مرجع سبک NOYS نیز به‌صورت پیش‌فرض استفاده می‌شوند.");await regLoadInbox();}catch(e){regStatus(e.message);}}
let regInboxPage=1,regInboxQuery="";
async function regLoadInbox(page=regInboxPage){
 const box=reg$("#reg-inbox-list");if(!box)return;
 regInboxPage=Math.max(1,page);
 reg$("#reg-inbox-status").textContent="در حال دریافت…";
 try{
  const d=await api("registration/inbox?page="+regInboxPage+"&pageSize=30&q="+encodeURIComponent(regInboxQuery));
  const items=d.items||[];
  box.innerHTML=items.length?items.map(x=>{
   const done=x.status==="registered",rejected=x.status==="ignored";
   return '<div class="stat"><div class="row" style="justify-content:space-between"><b>'+esc(x.title||("درخواست شماره "+x.id))+'</b><span class="muted">'+esc(new Date(x.received_at).toLocaleString("fa-IR"))+'</span></div>'+
   (x.logo_bytes?'<img src="/api/registration/inbox/logo?id='+x.id+'" alt="لوگوی پیوست‌شده" loading="lazy" style="width:76px;height:76px;object-fit:contain;border:1px solid var(--pp-line);border-radius:10px;margin:8px 0">':'')+
   '<p class="muted">'+esc(x.rss||"بدون RSS")+'</p><p class="muted">وضعیت: <span data-reg-status="'+x.id+'">'+esc(({pending:"در انتظار بررسی",processing:"در حال بررسی",registered:"ثبت‌شده",ignored:"رد شده"})[x.status]||x.status)+'</span> · '+(x.logo_bytes?"دارای لوگو":"بدون لوگو")+(x.source?" · منبع: "+esc(x.source):"")+(x.notes?" · یادداشت: "+esc(x.notes):"")+'</p><p class="muted" style="color:'+(x.telegram_document_sent?"var(--pp-success,#16834a)":"var(--pp-danger,#b42318)")+'"> '+esc(regTelegramSummary(x))+'</p>'+
   '<div class="row" style="justify-content:space-between"><button class="btn primary" type="button" data-reg-select="'+x.id+'">مشاهده و بررسی درخواست</button><button class="btn" type="button" data-reg-note="'+x.id+'">یادداشت داخلی</button><label class="row" style="gap:7px;cursor:pointer"><input type="checkbox" data-reg-done="'+x.id+'" '+(done?"checked":"")+' style="accent-color:var(--pp-accent);width:18px;height:18px"> ساخته شده</label><label class="row" style="gap:7px;cursor:pointer"><input type="checkbox" data-reg-rejected="'+x.id+'" '+(rejected?"checked":"")+' style="accent-color:var(--pp-danger,#c44);width:18px;height:18px"> رد شده</label><button class="btn" type="button" data-reg-delete="'+x.id+'" style="border-color:#b42318;color:#b42318">حذف درخواست</button></div></div>';
  }).join(""):'<p class="muted">درخواستی با این جست‌وجو پیدا نشد.</p>';
  const doneCount=items.filter(x=>x.status==="registered").length;
  reg$("#reg-inbox-status").textContent="نمایش "+items.length+" مورد از "+(d.total||0)+" درخواست · صفحه "+(d.page||1)+" از "+(d.pages||1)+" · ساخته‌شده در این صفحه: "+doneCount;
  const pager=reg$("#reg-inbox-pagination");
  if(pager)pager.innerHTML='<button class="btn" type="button" data-reg-page="'+Math.max(1,(d.page||1)-1)+'" '+((d.page||1)<=1?"disabled":"")+'>قبلی</button><span class="muted">صفحه '+(d.page||1)+' / '+(d.pages||1)+'</span><button class="btn" type="button" data-reg-page="'+Math.min(d.pages||1,(d.page||1)+1)+'" '+((d.page||1)>=(d.pages||1)?"disabled":"")+'>بعدی</button>';
 }catch(e){box.innerHTML='<p class="muted">دریافت فهرست ممکن نشد: '+esc(e.message)+'</p>';reg$("#reg-inbox-status").textContent="";}
}
async function regSetStatus(id,status,control){
 control.disabled=true;
 try{
  await api("registration/inbox/status",{method:"POST",body:JSON.stringify({id,status})});
  await regLoadInbox();
 }catch(e){control.checked=!control.checked;toast("ذخیره وضعیت انجام نشد: "+e.message);}
 finally{control.disabled=false;}
}
async function regSelectSubmission(id){try{const d=await api("registration/inbox/item?id="+encodeURIComponent(id));const x=d.item;regSubmissionId=x.id;reg$("#reg-review").hidden=true;reg$("#reg-form").value=x.markdown||"";reg$("#reg-rss").value=x.rss||((x.markdown.match(/^rss:\s*[\"']?([^\"'\\n]+)/m)||[])[1]||"");regImageBlob=null;reg$("#reg-logo-preview").removeAttribute("src");if(x.logo_bytes){const r=await fetch("/api/registration/inbox/logo?id="+encodeURIComponent(id),{credentials:"include"});if(r.ok){regImageBlob=await r.blob();await regPreviewLogo(regImageBlob);reg$("#reg-logo-area").hidden=false;}}await api("registration/inbox/status",{method:"POST",body:JSON.stringify({id,status:"processing"})});regStatus("درخواست شماره "+id+" انتخاب شد؛ فرم و "+(x.logo_bytes?"لوگو":"بدون لوگو")+" بارگذاری شدند. · "+regTelegramSummary(x));reg$("#reg-inbox-status").textContent="درخواست انتخاب‌شده: "+(x.title||id);reg$("#reg-generate").disabled=true;await regInspect();}catch(e){toast(e.message);}}


function regRssCandidates(text){
 const s=String(text||"");const found=[];
 const add=v=>{try{const u=new URL(String(v||"").trim());if(["https:","http:"].includes(u.protocol)&&!found.includes(u.href))found.push(u.href);}catch{}};
 for(const m of s.matchAll(/\bxmlUrl\s*=\s*["']([^"']+)["']/gi))add(m[1]);
 for(const m of s.matchAll(/<link\b[^>]*>/gi)){const tag=m[0],rel=(tag.match(/\brel=["']([^"']+)["']/i)||[])[1]||"",href=(tag.match(/\bhref=["']([^"']+)["']/i)||[])[1]||"";if(/^(self|alternate)$/i.test(rel))add(href);}
 for(const m of s.matchAll(/["']?(?:rss|feed|feed_url|feedUrl|xml_url|xmlUrl)["']?\s*[:=]\s*["']?(https?:\/\/[^\s"'<>]+)/gi))add(m[1].replace(/[),;]+$/,""));
 for(const m of s.matchAll(/https?:\/\/[^\s"'<>]+/gi)){const raw=m[0].replace(/[),;\]}]+$/,"");if(/(?:rss|feed|\.xml|\.atom|\.json|podcast)/i.test(raw))add(raw);}
 return found;
}
async function regHandleIncomingFile(file){
 if(!file)return;
 if(file.type.startsWith("image/")){reg$("#reg-logo-area").hidden=false;await regPreviewLogo(file);regStatus("تصویر انتخاب شد و برای تبدیل به WebP آماده است.");return;}
 if(file.size>2*1024*1024)throw Error("حجم فایل متنی نباید بیشتر از ۲ مگابایت باشد.");
 const text=await file.text();regSubmissionId=null;reg$("#reg-form").value=text;regDetectRss(text);
}
function regDetectRss(text){
 const urls=regRssCandidates(text);
 const host=reg$("#reg-rss-detected");if(!host)return;
 if(!urls.length){host.textContent="آدرس RSS در محتوای واردشده پیدا نشد؛ می‌توانی آن را دستی وارد کنی.";return;}
 if(urls.length===1){reg$("#reg-rss").value=urls[0];host.textContent="فید شناسایی شد؛ در حال بررسی و استخراج لوگو…";regInspect();return;}
 host.innerHTML="<span class='muted'>چند آدرس احتمالی پیدا شد؛ فید درست را انتخاب کن:</span> "+urls.map((u,i)=>'<button class="btn" type="button" data-reg-rss-choice="'+i+'" data-url="'+esc(u)+'">'+(i+1)+". "+esc(u)+'</button>').join("");
}

async function regInspect(){
 const requestedRss=reg$("#reg-rss").value.trim();
 if(regFeed?.url&&regFeed.url!==requestedRss){
  regImageBlob=null;
  const preview=reg$("#reg-logo-preview");
  if(preview?.dataset.objectUrl)URL.revokeObjectURL(preview.dataset.objectUrl);
  if(preview){delete preview.dataset.objectUrl;preview.removeAttribute("src");}
  const remove=reg$("#reg-logo-remove");if(remove)remove.hidden=true;
  const info=reg$("#reg-logo-upload-status");if(info)info.textContent="برای فید جدید هنوز لوگویی انتخاب نشده است.";
 }
 regStatus("در حال دریافت فرم و RSS…");reg$("#reg-generate").disabled=true;reg$("#reg-review").hidden=true;
 try{
  const d=await api("registration/inspect",{method:"POST",body:JSON.stringify({rss:requestedRss,form:reg$("#reg-form").value})});
  regFeed=d.feed;regCategories=d.categories||[];
  if(d.feed){
   reg$("#reg-rss").value=d.feed.url;
   const form=d.form?.front||{},episodes=d.feed.episodes||[];
   const diagnostics=d.feed.diagnostics||{};
   const described=episodes.filter(x=>String(x.description||"").trim().length>=35).length;
   const episodePreview=episodes.slice(0,6).map(ep=>{
    const title=esc(ep.title||"بدون عنوان");
    const description=String(ep.description||"").trim();
    return '<div class="stat"><b>'+title+'</b><p>'+esc(description?description.slice(0,220)+(description.length>220?"…":""):"برای این قسمت توضیحی در RSS پیدا نشد.")+'</p></div>';
   }).join("");
   const readStatus=diagnostics.itemsFound===0?"هیچ قسمت RSS شناسایی نشد.":described===0?"قسمت‌ها شناسایی شدند، اما توضیحات آن‌ها استخراج نشد.":described+" قسمت دارای توضیح قابل استفاده از "+episodes.length+" قسمت دریافت‌شده.";
   reg$("#reg-comparison").innerHTML=
    regTextCard("عنوان در فرم",form.name_fa||form.title||"ثبت نشده")+
    regTextCard("عنوان در RSS",d.feed.title)+
    regTextCard("دسته در فرم",form.category||"انتخاب نشده")+
    regTextCard("سازنده در فرم",form.creator||"ثبت نشده")+
    regTextCard("سازنده در RSS",d.feed.author||"ثبت نشده")+
    regTextCard("توضیح کانال RSS",d.feed.description)+
    regTextCard("تعداد قسمت‌ها",String(d.feed.episodeCount))+
    regTextCard("وضعیت استخراج توضیحات",readStatus)+
    (episodePreview?'<div class="stat" style="grid-column:1/-1"><b>نمونه‌ی واقعی قسمت‌های دریافت‌شده از RSS</b><div class="grid2" style="margin-top:8px">'+episodePreview+'</div></div>':"");
   if(d.feed.diagnostics?.itemsFound===0)regStatus("فید دریافت شد، اما هیچ قسمت RSS شناسایی نشد. آدرس فید و ساختار XML را بررسی کن.");
   else if(described===0)regStatus("قسمت‌ها شناسایی شدند، اما توضیحات آن‌ها از RSS استخراج نشد. تولید متن غنی فعلاً ممکن نیست.");
   else regStatus("RSS درست خوانده شد: "+readStatus);
   if(d.feed.image&&!regImageBlob){
    reg$("#reg-logo-area").hidden=false;
    try{
     const image=await fetch("/api/registration/logo?url="+encodeURIComponent(d.feed.image),{credentials:"include"});
     if(image.ok){regImageBlob=await image.blob();await regPreviewLogo(regImageBlob);}
     else regStatus(reg$("#reg-status").textContent+" لوگوی فید دریافت نشد؛ در صورت نیاز دستی بارگذاری کن.");
    }catch{regStatus(reg$("#reg-status").textContent+" لوگوی فید دریافت نشد؛ در صورت نیاز دستی بارگذاری کن.");}
   }
   reg$("#reg-generate").disabled=false;
  }else{
   reg$("#reg-comparison").innerHTML=regTextCard("RSS","آدرس RSS وارد نشده است.");
   regStatus("آدرس RSS وارد نشده است.");
  }
 }catch(e){
  regFeed=null;reg$("#reg-generate").disabled=true;
  regStatus(e.message);toast(e.message);
 }
}
async function regPreviewLogo(blob){
 if(!blob||!String(blob.type||"").startsWith("image/"))throw Error("فایل انتخابی تصویر معتبر نیست.");
 if(blob.size>2*1024*1024)throw Error("حجم فایل تصویر نباید بیشتر از ۲ مگابایت باشد.");
 let img;try{img=await createImageBitmap(blob);}catch{throw Error("تصویر باز نشد؛ لطفاً فایل سالم با فرمت PNG، JPG یا WebP انتخاب کن.");}
 let width=Math.min(1400,img.width),height=Math.max(1,Math.round(img.height*width/img.width)),webp=null;
 for(let attempt=0;attempt<4;attempt++){
  const c=document.createElement("canvas");c.width=width;c.height=height;
  const ctx=c.getContext("2d");if(!ctx){img.close?.();throw Error("مرورگر امکان پردازش تصویر را فراهم نکرد.");}
  ctx.drawImage(img,0,0,width,height);
  webp=await new Promise(resolve=>c.toBlob(resolve,"image/webp",attempt===0?.84:.72));
  if(webp&&webp.size<=2*1024*1024)break;
  width=Math.max(240,Math.round(width*.78));height=Math.max(240,Math.round(height*.78));
 }
 img.close?.();
 if(!webp)throw Error("تبدیل تصویر به WebP ممکن نشد.");
 if(webp.size>2*1024*1024)throw Error("حجم تصویر پس از فشرده‌سازی هنوز بیشتر از ۲ مگابایت است؛ تصویر کوچک‌تری انتخاب کن.");
 regImageBlob=webp;
 const preview=reg$("#reg-logo-preview");if(preview.dataset.objectUrl)URL.revokeObjectURL(preview.dataset.objectUrl);
 preview.dataset.objectUrl=URL.createObjectURL(webp);preview.src=preview.dataset.objectUrl;const removeButton=reg$("#reg-logo-remove");if(removeButton)removeButton.hidden=false;
 const info=reg$("#reg-logo-upload-status");if(info)info.textContent="آماده‌ی ثبت · WebP · "+(webp.size/1024).toFixed(0)+" کیلوبایت";
}
function regRemoveLogo(){
 regImageBlob=null;const preview=reg$("#reg-logo-preview");
 if(preview.dataset.objectUrl)URL.revokeObjectURL(preview.dataset.objectUrl);
 delete preview.dataset.objectUrl;preview.removeAttribute("src");const removeButton=reg$("#reg-logo-remove");if(removeButton)removeButton.hidden=true;
 const file=reg$("#reg-logo-file");if(file)file.value="";
 const info=reg$("#reg-logo-upload-status");if(info)info.textContent="لوگو حذف شد؛ صفحه بدون تصویر ثبت خواهد شد.";
}
async function regGenerate(){
 const useGemini=reg$("#reg-use-gemini")?.checked===true;
 regStatus(useGemini?"Gemini در حال ساخت پیش‌نویس است…":"در حال ساخت پیش‌نویس مستقیم از اطلاعات RSS…");reg$("#reg-generate").disabled=true;
 try{const d=await api(useGemini?"registration/generate":"registration/generate-rss",{method:"POST",body:JSON.stringify({rss:reg$("#reg-rss").value.trim(),form:reg$("#reg-form").value,feed:regFeed?.url===reg$("#reg-rss").value.trim()?regFeed:null,hasLogo:!!regImageBlob,model:reg$("#reg-model")?.value||"",fallback:reg$("#reg-fallback")?.checked!==false})});const g=d.generated;regFeed=d.feed;regCategories=d.categories||regCategories;
  reg$("#reg-slug").value=g.slug||"";reg$("#reg-subs").value=(g.subcategories||[]).join(", ");reg$("#reg-markdown").value=g.markdown||"";reg$("#reg-review-notes").textContent=(g.review_notes||[]).join(" • ")||"نکته‌ای گزارش نشده است؛ با این حال همه‌ی اطلاعات و لینک‌ها را بررسی کن.";
  reg$("#reg-category").innerHTML='<option value="">انتخاب دسته‌بندی</option>'+regCategories.map(c=>'<option value="'+esc(c.name)+'">'+esc(c.name)+'</option>').join("");reg$("#reg-category").value=g.category||"";
  reg$("#reg-review").hidden=false;reg$("#reg-review").scrollIntoView({behavior:"smooth",block:"start"});regStatus("پیش‌نویس ساخته شد با "+(d.modelUsed||"موتور انتخابی")+". متن، دسته‌بندی، لینک‌ها و حریم خصوصی را بررسی کن.");
 }catch(e){regStatus(e.message);toast(e.message);}finally{reg$("#reg-generate").disabled=false;}
}
async function regSave(){
 if(!reg$("#reg-consent").checked){toast("برای ثبت نهایی، تأیید رضایت لازم است.");return;}
 const slug=reg$("#reg-slug").value.trim().toLowerCase();let markdown=reg$("#reg-markdown").value;const category=reg$("#reg-category").value;const subs=reg$("#reg-subs").value.split(",").map(x=>x.trim()).filter(Boolean);
 if(!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug)){toast("شناسه انگلیسی معتبر نیست.");return;}if(subs.length>3){toast("حداکثر سه زیردسته انتخاب کن.");return;}
 const cat=regCategories.find(x=>x.name===category);if(!cat||subs.some(x=>!cat.subcategories.includes(x))){toast("زیردسته‌ها باید از همان دسته‌ی اصلی انتخاب شوند.");return;}
 markdown=markdown.replace(/^(slug:\s*).+$/m,"$1"+JSON.stringify(slug)).replace(/^(category:\s*).+$/m,"$1"+JSON.stringify(category));
 const subLine="subcategories: ["+subs.map(x=>JSON.stringify(x)).join(", ")+"]";
 if(/^subcategories:\s*.*$/m.test(markdown))markdown=markdown.replace(/^subcategories:\s*.*$/m,subLine);else markdown=markdown.replace(/^(category:.*)$/m,"$1\n"+subLine);
 const logoLine="logo: "+JSON.stringify(regImageBlob?"/assets/img/podcasts/"+slug+".webp":"");
 if(/^logo:\s*.*$/m.test(markdown))markdown=markdown.replace(/^logo:\s*.*$/m,logoLine);else markdown=markdown.replace(/^(slug:.*)$/m,"$1\n"+logoLine);
 regStatus(regImageBlob?"در حال ثبت صفحه و لوگوی بارگذاری‌شده در یک commit امن…":"در حال ثبت صفحه بدون لوگو…");reg$("#reg-save").disabled=true;
 try{
  let imageBase64="";if(regImageBlob){const img=await createImageBitmap(regImageBlob);const c=document.createElement("canvas");const scale=Math.min(1,1800/Math.max(img.width,img.height));c.width=Math.max(1,Math.round(img.width*scale));c.height=Math.max(1,Math.round(img.height*scale));c.getContext("2d").drawImage(img,0,0,c.width,c.height);imageBase64=c.toDataURL("image/webp",.86);if(imageBase64.length>2800000)throw Error("حجم نهایی تصویر برای ارسال به سرور زیاد است؛ لوگو را کوچک‌تر انتخاب کن.");}
  const d=await api("registration/save",{method:"POST",body:JSON.stringify({slug,markdown,imageBase64,consent:true,submissionId:regSubmissionId})});regStatus("ثبت انجام شد؛ فایل: "+d.path+(d.imagePath?" و لوگو: "+d.imagePath:"")+" · Commit: "+d.commit.slice(0,8));toast("پادکست با موفقیت در مخزن ثبت شد.");
  reg$("#reg-review").hidden=true;reg$("#reg-consent").checked=false;reg$("#reg-form").value="";reg$("#reg-rss").value="";reg$("#reg-comparison").innerHTML="";regFeed=null;regImageBlob=null;regSubmissionId=null;await regLoadInbox();if(typeof loadPodcasts==="function")loadPodcasts(false);
 }catch(e){regStatus(e.message);toast(e.message);}finally{reg$("#reg-save").disabled=false;}
}
document.addEventListener("DOMContentLoaded",()=>{
 reg$("#reg-use-gemini")?.addEventListener("change",e=>{const enabled=e.target.checked;const options=reg$("#reg-gemini-options");if(options)options.hidden=!enabled;});
 reg$("#reg-inspect")?.addEventListener("click",regInspect);reg$("#reg-inbox-refresh")?.addEventListener("click",()=>regLoadInbox(1));
 reg$("#reg-inbox-search")?.addEventListener("input",e=>{regInboxQuery=e.target.value.trim();clearTimeout(window.regInboxSearchTimer);window.regInboxSearchTimer=setTimeout(()=>regLoadInbox(1),250);});
 reg$("#reg-inbox-list")?.addEventListener("click",async e=>{
  const del=e.target.closest("[data-reg-delete]");
  if(del){
   const id=Number(del.dataset.regDelete);
   if(!Number.isInteger(id)||id<1||!confirm("این درخواست و تصویر پیوست‌شده‌اش برای همیشه از صندوق دریافتی حذف شود؟"))return;
   del.disabled=true;
   try{
    await api("registration/inbox/delete",{method:"POST",body:JSON.stringify({id})});
    if(regSubmissionId===id){regSubmissionId=null;reg$("#reg-form").value="";reg$("#reg-rss").value="";regImageBlob=null;regRemoveLogo();reg$("#reg-review").hidden=true;reg$("#reg-comparison").innerHTML="";}
    toast("درخواست و فایل پیوست‌شده حذف شد.");
    await regLoadInbox();
   }catch(err){toast("حذف درخواست انجام نشد: "+err.message);del.disabled=false;}
   return;
  }
  const b=e.target.closest("[data-reg-select]");if(b)regSelectSubmission(b.dataset.regSelect);
 });
 reg$("#reg-inbox-pagination")?.addEventListener("click",e=>{const b=e.target.closest("[data-reg-page]");if(b)regLoadInbox(Number(b.dataset.regPage));});
 reg$("#reg-inbox-list")?.addEventListener("change",e=>{const done=e.target.closest("[data-reg-done]");if(done){regSetStatus(Number(done.dataset.regDone),done.checked?"registered":"pending",done);return;}const rejected=e.target.closest("[data-reg-rejected]");if(rejected)regSetStatus(Number(rejected.dataset.regRejected),rejected.checked?"ignored":"pending",rejected);});
 reg$("#reg-rss-detected")?.addEventListener("click",e=>{const b=e.target.closest("[data-reg-rss-choice]");if(!b)return;reg$("#reg-rss").value=b.dataset.url;reg$("#reg-rss-detected").textContent="فید انتخاب شد؛ در حال بررسی…";regInspect();});
 reg$("#reg-generate")?.addEventListener("click",regGenerate);reg$("#reg-save")?.addEventListener("click",regSave);
 reg$("#reg-logo-file")?.addEventListener("change",async e=>{const f=e.target.files?.[0];if(!f)return;try{reg$("#reg-logo-area").hidden=false;await regPreviewLogo(f);regStatus("لوگوی انتخابی آماده‌ی ثبت است.");}catch(x){regRemoveLogo();regStatus("بارگذاری لوگو ناموفق بود: "+x.message);toast(x.message);}});reg$("#reg-logo-remove")?.addEventListener("click",regRemoveLogo);
 const drop=reg$("#reg-dropzone"),fileInput=reg$("#reg-source-file");
 fileInput?.addEventListener("change",async e=>{try{await regHandleIncomingFile(e.target.files?.[0]);}catch(x){toast(x.message);}});
 if(drop){
  ["dragenter","dragover"].forEach(n=>drop.addEventListener(n,e=>{e.preventDefault();drop.classList.add("drag-over");}));
  ["dragleave","dragend"].forEach(n=>drop.addEventListener(n,()=>drop.classList.remove("drag-over")));
  drop.addEventListener("drop",async e=>{e.preventDefault();drop.classList.remove("drag-over");const file=e.dataTransfer?.files?.[0];try{await regHandleIncomingFile(file);}catch(x){toast(x.message);}});
 }
 reg$("#reg-form")?.addEventListener("paste",e=>{
  const image=[...(e.clipboardData?.items||[])].find(x=>x.type.startsWith("image/"));
  if(image){const file=image.getAsFile();if(file){e.preventDefault();regHandleIncomingFile(file).catch(x=>toast(x.message));}return;}
  setTimeout(()=>regDetectRss(reg$("#reg-form").value),0);
 });
});
