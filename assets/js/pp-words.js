/* PersianPod — rotating, source-aware collection of lasting words */
(function () {
  "use strict";
  var DATA_URL = "/assets/data/kalemat-mandegar.md", TEHRAN = "Asia/Tehran", cached = null;
  function esc(v){return String(v==null?"":v).replace(/[&<>"']/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}
  function parseData(md){
    var items=[],re=/<!--\s*quote\s*\n([\s\S]*?)-->([\s\S]*?)<!--\s*\/quote\s*-->/g,m;
    while((m=re.exec(md))){
      var meta={};
      m[1].split(/\r?\n/).forEach(function(line){var p=line.match(/^([a-z_]+):\s*(.*)$/i);if(p)meta[p[1].toLowerCase()]=p[2].trim();});
      var text=m[2].replace(/^\s+|\s+$/g,"").replace(/^>\s?/gm,"").trim();
      if(!meta.id||!meta.person||!text||meta.status!=="تأییدشده")continue;
      items.push({id:meta.id,person:meta.person,text:text,categories:(meta.category||"").split(/[،,]/).map(function(x){return x.trim();}).filter(Boolean),kind:meta.kind||"",source:meta.source||"",sourceUrl:meta.source_url||""});
    }
    return items;
  }
  function load(){if(cached)return cached;cached=fetch(DATA_URL,{cache:"no-cache"}).then(function(r){if(!r.ok)throw new Error("data");return r.text();}).then(parseData);return cached;}
  function clock(date){
    var parts=new Intl.DateTimeFormat("en-US",{timeZone:TEHRAN,year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"}).formatToParts(date),o={};
    parts.forEach(function(p){if(p.type!=="literal")o[p.type]=Number(p.value);});return o;
  }
  function slotInfo(now){
    var p=clock(now),start=p.hour<12?0:12,slot=Math.floor(Date.UTC(p.year,p.month-1,p.day,start)/43200000);
    var left=((p.hour<12?12:24)-p.hour)*3600-p.minute*60-p.second;return {slot:slot,remaining:Math.max(0,left)};
  }
  function seed(s){var h=2166136261;for(var i=0;i<s.length;i++){h^=s.charCodeAt(i);h=Math.imul(h,16777619);}return h>>>0;}
  function shuffled(items,n){
    var a=items.slice(),x=seed("persianpod-kalemat-"+n);
    function rnd(){x^=x<<13;x^=x>>>17;x^=x<<5;return(x>>>0)/4294967296;}
    for(var i=a.length-1;i>0;i--){var j=Math.floor(rnd()*(i+1)),t=a[i];a[i]=a[j];a[j]=t;}return a;
  }
  function current(items,now){if(!items.length)return null;var s=slotInfo(now),cycle=Math.floor(s.slot/items.length),pos=s.slot%items.length;return {quote:shuffled(items,cycle)[pos],remaining:s.remaining};}
  function fa(s){return String(s).replace(/\d/g,function(d){return "۰۱۲۳۴۵۶۷۸۹"[Number(d)];});}
  function countdown(n){var h=Math.floor(n/3600),m=Math.floor(n%3600/60);return fa(h?h+" ساعت و "+m+" دقیقه تا جمله‌ی بعدی":m+" دقیقه تا جمله‌ی بعدی");}
  function safeUrl(u){return /^https?:\/\//i.test(u||"")?u:"";}
  function copy(text,status){
    if(!navigator.clipboard||!navigator.clipboard.writeText){if(status)status.textContent="کپی در این مرورگر در دسترس نیست.";return;}
    navigator.clipboard.writeText(text).then(function(){if(status)status.textContent="جمله کپی شد.";}).catch(function(){if(status)status.textContent="کپی انجام نشد؛ دوباره تلاش کن.";});
  }
  function widget(items){
    var root=document.querySelector("[data-pp-words-widget]");if(!root)return;
    if(!items.length){root.hidden=true;return;}
    var q=root.querySelector("[data-pp-quote]"),person=root.querySelector("[data-pp-person]"),source=root.querySelector("[data-pp-source]"),timer=root.querySelector("[data-pp-countdown]"),status=root.querySelector("[data-pp-status]"),btn=root.querySelector("[data-pp-copy]"),active=null;
    function update(){
      var r=current(items,new Date());if(!r)return;
      if(!active||active.id!==r.quote.id){active=r.quote;q.textContent=active.text;person.textContent="— "+active.person;var url=safeUrl(active.sourceUrl);source.hidden=!url;if(url){source.href=url;source.textContent=active.source||"منبع";}}
      timer.textContent=countdown(r.remaining);
    }
    btn.addEventListener("click",function(){if(active)copy(active.text+"\n— "+active.person,status);});
    update();window.setInterval(update,30000);
  }
  function archive(items){
    var list=document.querySelector("[data-pp-words-list]");if(!list)return;
    var search=document.querySelector("[data-pp-words-search]"),select=document.querySelector("[data-pp-words-category]"),status=document.querySelector("[data-pp-words-results]"),more=document.querySelector("[data-pp-words-more]"),cats=[],filtered=items.slice(),page=1,PAGE_SIZE=40;
    items.forEach(function(q){q.categories.forEach(function(c){if(cats.indexOf(c)<0)cats.push(c);});});cats.sort(function(a,b){return a.localeCompare(b,"fa");});
    select.innerHTML='<option value="">همه‌ی دسته‌ها</option>'+cats.map(function(c){return '<option value="'+esc(c)+'">'+esc(c)+'</option>';}).join("");
    function render(){
      var visible=filtered.slice(0,page*PAGE_SIZE);
      status.textContent=fa(visible.length)+" از "+fa(filtered.length)+" جمله";
      if(!filtered.length){list.innerHTML='<p class="pp-words-empty">جمله‌ای با این جست‌وجو پیدا نشد.</p>';more.hidden=true;return;}
      list.innerHTML=visible.map(function(q){
        var url=safeUrl(q.sourceUrl);
        return '<article class="pp-words-card"><blockquote>'+esc(q.text)+'</blockquote><div class="pp-words-card-foot"><strong>— '+esc(q.person)+'</strong>'+(q.kind?'<span>'+esc(q.kind)+'</span>':'')+'</div>'+
          (q.categories.length?'<div class="pp-words-card-cats">'+q.categories.map(function(c){return '<span>'+esc(c)+'</span>';}).join("")+'</div>':'')+
          '<div class="pp-words-card-actions"><button type="button" data-pp-archive-copy="'+esc(q.id)+'">کپی جمله</button>'+(url?'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">دیدن منبع</a>':'')+'</div></article>';
      }).join("");
      more.hidden=visible.length>=filtered.length;
      list.querySelectorAll("[data-pp-archive-copy]").forEach(function(b){b.addEventListener("click",function(){var q=items.find(function(x){return x.id===b.getAttribute("data-pp-archive-copy");});if(q)copy(q.text+"\\n— "+q.person,status);});});
    }
    function draw(){
      var term=(search.value||"").trim().toLocaleLowerCase("fa"),cat=select.value;
      filtered=items.filter(function(q){var hay=(q.text+" "+q.person+" "+q.categories.join(" ")).toLocaleLowerCase("fa");return(!term||hay.indexOf(term)>=0)&&(!cat||q.categories.indexOf(cat)>=0);});
      page=1;render();
    }
    more.addEventListener("click",function(){page++;render();});
    search.addEventListener("input",draw);select.addEventListener("change",draw);draw();
  }
  function start(){
    if(!document.querySelector("[data-pp-words-widget], [data-pp-words-list]"))return;
    load().then(function(items){widget(items);archive(items);}).catch(function(){var root=document.querySelector("[data-pp-words-widget]");if(root)root.hidden=true;var s=document.querySelector("[data-pp-words-results]");if(s)s.textContent="بارگذاری جمله‌ها ممکن نشد.";});
  }
  if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",start);else start();
})();