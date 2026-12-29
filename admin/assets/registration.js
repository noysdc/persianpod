
let regFeed=null,regCategories=[],regImageBlob=null,regSubmissionId=null;
const reg$=s=>document.querySelector(s);
function regStatus(t){reg$("#reg-status").textContent=t||"";}
function regTextCard(title,value){return '<div class="stat"><b>'+esc(title)+'</b><p>'+esc(value||"در منبع موجود نیست")+'</p></div>';}
async function loadRegistration(){try{const c=await api("registration/config");regCategories=c.categories||[];const sel=reg$("#reg-model");if(sel){sel.innerHTML=(c.models||[{id:c.model,label:c.model}]).map(m=>'<option value="'+esc(m.id)+'">'+esc(m.label)+'</option>').join("");sel.value=c.model||"gemini-3.8-flash";}regStatus(c.geminiConfigured?"Gemini آماده است؛ مدل پیش‌فرض: "+c.model:"برای فعال شدن تولید، Secret با نام GEMINI_API_KEY به Worker اضافه شود.");await regLoadInbox();}catch(e){regStatus(e.message);}}
async function regLoadInbox(){
 const box=reg$("#reg-inbox-list");if(!box)return;
 reg$("#reg-inbox-status").textContent="در حال دریافت…";
 try{
  const d=await api("registration/inbox");const items=d.items||[];
  box.innerHTML=items.length?items.map(x=>{
   const done=x.status==="registered";
   return '<div class="stat"><div class="row" style="justify-content:space-between"><b>'+esc(x.title||("درخواست شماره "+x.id))+'</b><span class="muted">'+esc(new Date(x.received_at).toLocaleString("fa-IR"))+'</span></div>'+
   (x.logo_bytes?'<img src="/api/registration/inbox/logo?id='+x.id+'" alt="لوگوی پیوست‌شده" loading="lazy" style="width:76px;height:76px;object-fit:contain;border:1px solid var(--pp-line);border-radius:10px;margin:8px 0">':'')+
   '<p class="muted">'+esc(x.rss||"بدون RSS")+'</p><p class="muted">وضعیت: <span data-reg-status="'+x.id+'">'+esc(({pending:"در انتظار بررسی",processing:"در حال بررسی",registered:"ثبت‌شده",ignored:"بایگانی‌شده"})[x.status]||x.status)+'</span> · '+(x.logo_bytes?"دارای لوگو":"بدون لوگو")+'</p>'+
   '<div class="row" style="justify-content:space-between"><button class="btn primary" type="button" data-reg-select="'+x.id+'">مشاهده و بررسی درخواست</button><label class="row" style="gap:7px;cursor:pointer"><input type="checkbox" data-reg-done="'+x.id+'" '+(done?"checked":"")+' style="accent-color:var(--pp-accent);width:18px;height:18px"> ساخته شده</label></div></div>';
  }).join(""):'<p class="muted">هنوز درخواستی در صندوق ثبت نشده است.</p>';
  const doneCount=items.filter(x=>x.status==="registered").length;
  reg$("#reg-inbox-status").textContent="تعداد درخواست‌ها: "+items.length+" · ساخته‌شده: "+doneCount+" · باقی‌مانده: "+(items.length-doneCount);
 }catch(e){box.innerHTML='<p class="muted">دریافت فهرست ممکن نشد: '+esc(e.message)+'</p>';reg$("#reg-inbox-status").textContent="";}
}
async function regSetDone(id,done,control){
 control.disabled=true;
 try{
  const status=done?"registered":"pending";
  await api("registration/inbox/status",{method:"POST",body:JSON.stringify({id,status})});
  const label=reg$('[data-reg-status="'+id+'"]');
  if(label)label.textContent=done?"ثبت‌شده":"در انتظار بررسی";
  await regLoadInbox();
 }catch(e){control.checked=!done;toast("ذخیره وضعیت انجام نشد: "+e.message);}
 finally{control.disabled=false;}
}
async function regSelectSubmission(id){try{const d=await api("registration/inbox/item?id="+encodeURIComponent(id));const x=d.item;regSubmissionId=x.id;reg$("#reg-review").hidden=true;reg$("#reg-form").value=x.markdown||"";reg$("#reg-rss").value=x.rss||((x.markdown.match(/^rss:\s*[\"']?([^\"'\\n]+)/m)||[])[1]||"");regImageBlob=null;reg$("#reg-logo-preview").removeAttribute("src");if(x.logo_bytes){const r=await fetch("/api/registration/inbox/logo?id="+encodeURIComponent(id),{credentials:"include"});if(r.ok){regImageBlob=await r.blob();await regPreviewLogo(regImageBlob);reg$("#reg-logo-area").hidden=false;}}await api("registration/inbox/status",{method:"POST",body:JSON.stringify({id,status:"processing"})});regStatus("درخواست شماره "+id+" انتخاب شد؛ فرم و "+(x.logo_bytes?"لوگو":"بدون لوگو")+" بارگذاری شدند.");reg$("#reg-inbox-status").textContent="درخواست انتخاب‌شده: "+(x.title||id);reg$("#reg-generate").disabled=true;await regInspect();}catch(e){toast(e.message);}}

async function regInspect(){
 regStatus("در حال دریافت فرم و RSS…");reg$("#reg-generate").disabled=true;reg$("#reg-review").hidden=true;reg$("#reg-logo-area").hidden=false;if(!regSubmissionId)regImageBlob=null;
 try{
  const d=await api("registration/inspect",{method:"POST",body:JSON.stringify({rss:reg$("#reg-rss").value.trim(),form:reg$("#reg-form").value})});regFeed=d.feed;regCategories=d.categories||[];
  if(d.feed){reg$("#reg-rss").value=d.feed.url;const f=d.form?.front||{};reg$("#reg-comparison").innerHTML=regTextCard("عنوان در فرم",f.name_fa||f.title||"ثبت نشده")+regTextCard("عنوان در RSS",d.feed.title)+regTextCard("دسته در فرم",f.category||"انتخاب نشده")+regTextCard("میزبان در فرم",f.hosts||"ثبت نشده")+regTextCard("توضیح RSS",d.feed.description)+regTextCard("تعداد اپیزودهای RSS",String(d.feed.episodeCount))+regTextCard("آخرین اپیزود",d.feed.latest?.title||"");}
  else reg$("#reg-comparison").innerHTML=regTextCard("RSS","آدرس RSS وارد نشده است.");
  if(d.feed?.image&&!regImageBlob){reg$("#reg-logo-area").hidden=false;regStatus("فید خوانده شد؛ در حال دریافت لوگو…");try{const r=await fetch("/api/registration/logo?url="+encodeURIComponent(d.feed.image),{credentials:"include"});if(r.ok){regImageBlob=await r.blob();await regPreviewLogo(regImageBlob);}else regStatus("اطلاعات RSS خوانده شد؛ دریافت لوگو ممکن نشد.");}catch{regStatus("اطلاعات RSS خوانده شد؛ دریافت لوگو ممکن نشد.");}}
  reg$("#reg-generate").disabled=!d.feed;regStatus(d.geminiConfigured?"بررسی کامل شد. حالا صفحه را با Gemini تولید کن.":"بررسی کامل شد؛ ابتدا Secret کلید Gemini را تنظیم کن.");
 }catch(e){regStatus(e.message);toast(e.message);}
}
async function regPreviewLogo(blob){
 const img=await createImageBitmap(blob);const c=document.createElement("canvas");const scale=Math.min(1,1400/Math.max(img.width,img.height));c.width=Math.max(1,Math.round(img.width*scale));c.height=Math.max(1,Math.round(img.height*scale));c.getContext("2d").drawImage(img,0,0,c.width,c.height);const webp=await new Promise(resolve=>c.toBlob(resolve,"image/webp",.86));if(!webp)throw Error("تبدیل تصویر به WebP ممکن نشد.");regImageBlob=webp;reg$("#reg-logo-preview").src=URL.createObjectURL(webp);
}
async function regGenerate(){
 regStatus("Gemini در حال بررسی داده‌ها و ساخت صفحه است…");reg$("#reg-generate").disabled=true;
 try{const d=await api("registration/generate",{method:"POST",body:JSON.stringify({rss:reg$("#reg-rss").value.trim(),form:reg$("#reg-form").value,model:reg$("#reg-model")?.value||"",fallback:reg$("#reg-fallback")?.checked!==false})});const g=d.generated;regFeed=d.feed;regCategories=d.categories||regCategories;
  reg$("#reg-slug").value=g.slug||"";reg$("#reg-subs").value=(g.subcategories||[]).join(", ");reg$("#reg-markdown").value=g.markdown||"";reg$("#reg-review-notes").textContent=(g.review_notes||[]).join(" • ")||"نکته‌ای گزارش نشده است؛ با این حال همه‌ی اطلاعات و لینک‌ها را بررسی کن.";
  reg$("#reg-category").innerHTML=regCategories.map(c=>'<option value="'+esc(c.name)+'">'+esc(c.name)+'</option>').join("");reg$("#reg-category").value=g.category||"";
  reg$("#reg-review").hidden=false;reg$("#reg-review").scrollIntoView({behavior:"smooth",block:"start"});regStatus("پیش‌نویس ساخته شد با "+(d.modelUsed||"مدل انتخابی")+(d.modelAttempts?.length>1?" (پس از تغییر خودکار مدل)":"")+". متن، لینک‌ها و حریم خصوصی را بررسی کن.");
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
 regStatus("در حال ثبت فایل و لوگو در یک commit امن…");reg$("#reg-save").disabled=true;
 try{
  let imageBase64="";if(regImageBlob){const img=await createImageBitmap(regImageBlob);const c=document.createElement("canvas");const scale=Math.min(1,1800/Math.max(img.width,img.height));c.width=Math.max(1,Math.round(img.width*scale));c.height=Math.max(1,Math.round(img.height*scale));c.getContext("2d").drawImage(img,0,0,c.width,c.height);imageBase64=c.toDataURL("image/webp",.86);}
  const d=await api("registration/save",{method:"POST",body:JSON.stringify({slug,markdown,imageBase64,consent:true,submissionId:regSubmissionId})});regStatus("ثبت انجام شد؛ فایل: "+d.path+(d.imagePath?" و لوگو: "+d.imagePath:"")+" · Commit: "+d.commit.slice(0,8));toast("پادکست با موفقیت در مخزن ثبت شد.");
  reg$("#reg-review").hidden=true;reg$("#reg-consent").checked=false;reg$("#reg-form").value="";reg$("#reg-rss").value="";reg$("#reg-comparison").innerHTML="";regFeed=null;regImageBlob=null;regSubmissionId=null;await regLoadInbox();if(typeof loadPodcasts==="function")loadPodcasts(false);
 }catch(e){regStatus(e.message);toast(e.message);}finally{reg$("#reg-save").disabled=false;}
}
document.addEventListener("DOMContentLoaded",()=>{
 reg$("#reg-inspect")?.addEventListener("click",regInspect);reg$("#reg-inbox-refresh")?.addEventListener("click",regLoadInbox);reg$("#reg-inbox-list")?.addEventListener("click",e=>{const b=e.target.closest("[data-reg-select]");if(b)regSelectSubmission(b.dataset.regSelect);});reg$("#reg-inbox-list")?.addEventListener("change",e=>{const cb=e.target.closest("[data-reg-done]");if(cb)regSetDone(Number(cb.dataset.regDone),cb.checked,cb);});reg$("#reg-generate")?.addEventListener("click",regGenerate);reg$("#reg-save")?.addEventListener("click",regSave);
 reg$("#reg-logo-file")?.addEventListener("change",async e=>{const f=e.target.files?.[0];if(!f)return;try{reg$("#reg-logo-area").hidden=false;await regPreviewLogo(f);regStatus("لوگوی انتخابی آماده‌ی تبدیل به WebP است.");}catch(x){toast(x.message);}});
});
