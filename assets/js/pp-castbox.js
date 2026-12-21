(function () {
  "use strict";
  var panel=document.getElementById("nw-castbox-panel"),tab=document.querySelector("[data-castbox-tab]");
  var rssPanel=document.getElementById("nw-rss-panel"),rssTabs=[].slice.call(document.querySelectorAll(".nw-tabs [data-view]"));
  var dateEl=document.getElementById("nw-castbox-date"),catEl=document.getElementById("nw-castbox-category"),subEl=document.getElementById("nw-castbox-subcategory");
  var search=document.getElementById("nw-castbox-search"),list=document.getElementById("nw-castbox-list"),status=document.getElementById("nw-castbox-status");
  var oneBtn=document.getElementById("nw-castbox-download"),allBtn=document.getElementById("nw-castbox-download-all");
  if(!panel||!tab||!list||!dateEl||!catEl||!subEl)return;
  var FA="۰۱۲۳۴۵۶۷۸۹",manifest=null,archive=null,selectedItems=[],selectedMeta=null,searchFiltered=[];
  function fa(v){return String(v).replace(/\d/g,function(d){return FA[d];});}
  function esc(s){return String(s==null?"":s).replace(/[&<>"']/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}
  function safeUrl(s){return /^https:\/\//i.test(s||"")?s:"";}
  function slug(s){return String(s||"").toLowerCase().replace(/[^a-z0-9\u0600-\u06ff]+/g,"-").replace(/^-|-$/g,"").slice(0,70)||"archive";}
  function show(on,b){if(rssPanel)rssPanel.hidden=!!on;panel.hidden=!on;tab.setAttribute("aria-selected",on?"true":"false");rssTabs.forEach(function(x){x.setAttribute("aria-selected",!on&&x===b?"true":"false");});}
  tab.addEventListener("click",function(){show(true,null);});rssTabs.forEach(function(b){b.addEventListener("click",function(){show(false,b);});});
  list.addEventListener("error",function(e){var im=e.target;if(!im||im.tagName!=="IMG"||!im.classList.contains("nw-castbox-cover"))return;var f=document.createElement("span");f.className="nw-castbox-cover nw-castbox-placeholder";f.textContent="♪";im.replaceWith(f);},true);
  function allCategories(){return manifest&&Array.isArray(manifest.categories)?manifest.categories:[];}
  function options(el,items,placeholder){el.innerHTML='<option value="">'+esc(placeholder)+'</option>'+items.map(function(x){return '<option value="'+esc(x.id)+'">'+esc(x.name)+'</option>';}).join("");}
  function dateLoad(){var ix=window.PP_CASTBOX_INDEX||"/assets/data/castbox-top-shows/index.json";return fetch(ix,{cache:"no-store"}).then(function(r){if(!r.ok)throw 0;return r.json();}).then(function(idx){var snaps=idx.snapshots||[];dateEl.innerHTML=snaps.map(function(s){return '<option value="'+esc(s.date)+'">'+esc(s.date)+(s.complete?" · کامل":" · ناقص")+'</option>';}).join("");dateEl.disabled=!snaps.length;if(snaps.length) return loadArchive(snaps[0].date);status.textContent="هنوز آرشیوی ثبت نشده است.";}).catch(function(){status.textContent="فهرست تاریخ‌ها در دسترس نیست.";});}
  function loadManifest(){var u=(window.PP_CASTBOX_CATEGORIES||"/assets/data/castbox-top-shows/categories.json");return fetch(u,{cache:"no-store"}).then(function(r){if(!r.ok)throw 0;return r.json();}).then(function(m){manifest=m;options(catEl,allCategories(),"همه‌ی دسته‌ها / فهرست اصلی");catEl.disabled=false;subEl.disabled=true;});}
  function loadArchive(date){status.textContent="در حال بارگذاری آرشیو…";list.innerHTML="";archive=null;selectedItems=[];selectedMeta=null;return fetch("/assets/data/castbox-categories/"+encodeURIComponent(date)+".json",{cache:"no-store"}).then(function(r){if(!r.ok)throw 0;return r.json();}).then(function(d){archive=d;dateEl.value=date;categoryChange();renderSelection();}).catch(function(){archive=null;renderSelection();});}
  function getEntry(){if(!archive)return null;var cid=catEl.value,sid=subEl.value;if(!cid)return archive.main||null;var c=(archive.categories||[]).find(function(x){return String(x.id)===String(cid);});if(!c)return null;if(!sid)return c;return (c.subcategories||[]).find(function(x){return String(x.id)===String(sid);})||null;}
  function renderSelection(){
    var entry=getEntry(),q=(search.value||"").trim().toLocaleLowerCase();selectedMeta=entry;
    selectedItems=entry&&Array.isArray(entry.items)?entry.items:[];
    searchFiltered=selectedItems.filter(function(x){return !q||(String(x.title||"")+" "+String(x.creator||"")).toLocaleLowerCase().indexOf(q)>=0;});
    list.innerHTML=searchFiltered.map(function(x){var img=safeUrl(x.image);return '<li class="nw-castbox-row"><span class="nw-castbox-rank">'+fa(x.rank||"")+'</span>'+(img?'<img class="nw-castbox-cover" src="'+esc(img)+'" alt="" loading="lazy" decoding="async">':'<span class="nw-castbox-cover nw-castbox-placeholder">♪</span>')+'<div class="nw-castbox-main"><h3>'+esc(x.title)+'</h3>'+(x.creator?'<p>'+esc(x.creator)+'</p>':"")+'</div><a class="nw-castbox-link" href="'+esc(safeUrl(x.url))+'" target="_blank" rel="noopener noreferrer">کست‌باکس</a></li>';}).join("");
    if(!searchFiltered.length)list.innerHTML='<li class="nw-castbox-empty">'+(entry?"موردی برای نمایش پیدا نشد.":"برای این انتخاب هنوز آرشیوی ثبت نشده است.")+'</li>';
    var count=selectedItems.length,complete=!!(entry&&entry.complete);
    status.textContent=entry?(entry.name||"فهرست اصلی")+" · "+fa(count)+" رکورد · "+(complete?"کامل":"ناقص / در انتظار تکمیل")+" · "+dateEl.value+(q?" · "+fa(searchFiltered.length)+" نتیجه از جست‌وجو":""):"برای این تاریخ و دسته داده‌ای ثبت نشده است.";
    oneBtn.disabled=!count;allBtn.disabled=!(archive&&(archive.main||archive.categories||[]).length);
  }
  function categoryChange(){var c=(archive&&archive.categories||[]).find(function(x){return String(x.id)===String(catEl.value);});var seeded=allCategories().find(function(x){return String(x.id)===String(catEl.value);});var subs=c&&c.subcategories&&c.subcategories.length?c.subcategories:(seeded&&seeded.subcategories||[]);options(subEl,subs,"همه‌ی زیر‌دسته‌ها");subEl.disabled=!catEl.value||!subs.length;renderSelection();}
  function tableFor(entry,heading){var items=Array.isArray(entry.items)?entry.items:[];var out=["## "+heading,"","- تعداد ثبت‌شده: "+items.length,"- تعداد مورد انتظار: "+(entry.expected_count||"نامشخص"),"- وضعیت: "+(entry.complete?"کامل":"ناقص"),"","| رتبه | پادکست | سازنده / ناشر | لینک |","|---:|---|---|---|"];items.forEach(function(x){function cell(v){return String(v||"").replace(/[|\r\n]/g," ").trim();}out.push("| "+(x.rank||"")+" | "+cell(x.title)+" | "+cell(x.creator)+" | [مشاهده]("+safeUrl(x.url)+") |");});return out.join("\n");}
  function makeMarkdown(entries,filename){var lines=["# آرشیو Top Shows کست‌باکس ایران","","- تاریخ آرشیو: "+(archive.date||dateEl.value),"- منبع: https://castbox.fm/categories/0?country=ir","- تولید: PersianPod","- توضیح: هر رتبه‌بندی مستقل است؛ تکرار یک پادکست در دسته‌های مختلف عمداً حفظ شده است.",""];entries.forEach(function(e){lines.push(tableFor(e,e.name||"فهرست"));lines.push("");});var blob=new Blob(["\ufeff"+lines.join("\n")],{type:"text/markdown;charset=utf-8"}),url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download=filename;document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(url);},1500);}
  function allEntries(){var out=[];if(archive.main)out.push(archive.main);(archive.categories||[]).forEach(function(c){out.push(c);(c.subcategories||[]).forEach(function(s){out.push(s);});});return out;}
  function selectedDownload(){if(!selectedMeta||!selectedItems.length)return;var q=(search.value||"").trim();var copy=Object.assign({},selectedMeta,{items:q?searchFiltered:selectedItems});if(q)copy.name+=" — نتایج جست‌وجو";makeMarkdown([copy],"castbox-"+archive.date+"-"+slug(copy.id||copy.name)+ (q?"-search":"")+".md");}
  function fullDownload(){if(!archive)return;var entries=allEntries();if(!entries.length)return;makeMarkdown(entries,"castbox-iran-full-archive-"+archive.date+".md");}
  dateEl.addEventListener("change",function(){if(dateEl.value)loadArchive(dateEl.value);});
  catEl.addEventListener("change",categoryChange);subEl.addEventListener("change",renderSelection);search.addEventListener("input",renderSelection);
  oneBtn.addEventListener("click",selectedDownload);allBtn.addEventListener("click",fullDownload);
  Promise.all([loadManifest(),dateLoad()]).then(function(){categoryChange();});
})();