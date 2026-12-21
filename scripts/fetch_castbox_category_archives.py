#!/usr/bin/env python3
"""Capture public Castbox Iran category Top Shows into an isolated archive."""
from __future__ import annotations
import json, os, re, sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"assets"/"data"
MANIFEST=BASE/"castbox-top-shows"/"categories.json"
OUT=BASE/"castbox-categories"
MAIN_ARCHIVE=BASE/"castbox-top-shows"
TARGET=200
MAX_STEPS=35
WAIT_MS=900
SEEDS={
"10021":[("10022","کتاب‌ها · Books","https://castbox.fm/categories/Books-10022?country=ir"),("10023","طراحی · Design","https://castbox.fm/categories/Design-10023?country=ir"),("10024","مد و زیبایی · Fashion & Beauty","https://castbox.fm/categories/Fashion-%26-Beauty-10024?country=ir"),("10025","غذا · Food","https://castbox.fm/categories/Food-10025?country=ir"),("10026","هنرهای نمایشی · Performing Arts","https://castbox.fm/categories/Performing-Arts-10026?country=ir"),("10027","هنرهای تجسمی · Visual Arts","https://castbox.fm/categories/Visual-Arts-10027?country=ir")],
"10028":[("10029","مسیر شغلی · Careers","https://castbox.fm/categories/Careers-10029?country=ir"),("10030","کارآفرینی · Entrepreneurship","https://castbox.fm/categories/Entrepreneurship-10030?country=ir"),("10031","سرمایه‌گذاری · Investing","https://castbox.fm/categories/Investing-10031?country=ir"),("10032","مدیریت · Management","https://castbox.fm/categories/Management--10032?country=ir"),("10033","بازاریابی · Marketing","https://castbox.fm/categories/Marketing-10033?country=ir"),("10034","سازمان‌های غیرانتفاعی · Non-profit","https://castbox.fm/categories/Non-profit-10034?country=ir")]
}
def clean(s): return re.sub(r"\s+"," ",s or "").strip()
def category_id(url):
    m=re.search(r"/categories/(?:[^/?#]*-)?(\d+)(?:[/?#]|$)",url)
    return m.group(1) if m else None
def discover_subcategories(page,parent):
    found={}
    main_ids={"10021","10028","10035","10039","10044","10048","10057","10058","10059","10066","10071","10075","10083","10091","10101","10107","10123","10124","10125"}
    try:
        anchors=page.locator('a[href*="/categories/"]')
        for i in range(min(anchors.count(),500)):
            a=anchors.nth(i)
            href=urljoin(page.url,a.get_attribute("href") or "")
            cid=category_id(href)
            name=clean(a.inner_text(timeout=700))
            if not cid or cid==str(parent["id"]) or cid in main_ids or not name: continue
            if "country=" in href and "country=ir" not in href: continue
            if "country=ir" not in href: href += ("&" if "?" in href else "?") + "country=ir"
            if cid not in found:
                found[cid]={"id":cid,"name":name,"url":href.split("#")[0],"items":[],"count":0,"expected_count":TARGET,"complete":False,"status":"not_captured","subcategories":[]}
    except Exception as e: raise RuntimeError(f"subcategory discovery failed for {parent['id']}: {e}") from e
    for cid,name,url in SEEDS.get(str(parent["id"]),[]):
        found[cid]={"id":cid,"name":name,"url":url,"items":[],"count":0,"expected_count":TARGET,"complete":False,"status":"not_captured","subcategories":[]}
    return sorted(found.values(),key=lambda x:x["name"])
def cards(page):
    return page.evaluate("""() => {
      const seen=new Set(),out=[];
      for(const a of document.querySelectorAll('a[href*="/channel/"]')){
        const href=a.href||'',title=(a.innerText||a.textContent||'').trim();
        if(!href.startsWith('https://castbox.fm/channel/')||!title||seen.has(href))continue;
        seen.add(href);let node=a,chosen=a.parentElement;
        for(let n=0;n<7&&node.parentElement;n++){node=node.parentElement;const t=(node.innerText||'').trim();if(t.length<1000&&t.includes(title)){chosen=node;if(/^\\s*\\d{1,3}\\b/m.test(t))break;}}
        const lines=(chosen?.innerText||title).split('\\n').map(x=>x.trim()).filter(Boolean);
        let image='';let probe=a;
        for(let d=0;d<8&&probe;d++,probe=probe.parentElement){
          const im=[...probe.querySelectorAll('img')].find(x=>[x.currentSrc,x.getAttribute('src'),x.getAttribute('data-src'),x.getAttribute('data-original'),x.getAttribute('data-lazy-src')].some(v=>v&&!/^(data:|about:)/i.test(v)));
          if(im){image=im.currentSrc||im.getAttribute('src')||im.getAttribute('data-src')||im.getAttribute('data-original')||im.getAttribute('data-lazy-src')||'';if(image)break;}
        }
        out.push({href,title,creator:lines.find(x=>x!==title&&!/^\\d{1,3}$/.test(x)&&!/more podcast|top shows/i.test(x))||'',image});
      }return out;
    }""") or []
def click_more(page):
    before={x["href"] for x in cards(page)}
    try:
        loc=page.get_by_text(re.compile(r"more\s+podcast",re.I)).first
        if not loc.is_visible(): return False
        href=loc.get_attribute("href")
        old=page.url
        if href:
            target=urljoin(page.url,href)
            p=urlparse(target)
            if p.netloc not in ("castbox.fm","www.castbox.fm") or not p.path.startswith("/categories/"): return False
            if target!=old:
                page.goto(target,wait_until="domcontentloaded",timeout=30000)
            else: loc.click(timeout=4000)
        else: loc.click(timeout=4000)
        try: page.wait_for_function("""old => location.href!==old || [...document.querySelectorAll('a[href*="/channel/"]')].length>0""",arg=old,timeout=7000)
        except PlaywrightTimeoutError: pass
        page.wait_for_timeout(WAIT_MS)
        after={x["href"] for x in cards(page)}
        return len(after)>len(before) or page.url!=old
    except Exception: return False
def capture(page,meta):
    url=meta["url"]
    result={k:meta[k] for k in ("id","name","url")}
    result.update({"items":[],"count":0,"expected_count":TARGET,"complete":False,"status":"incomplete","steps":0})
    try:
        page.goto(url,wait_until="domcontentloaded",timeout=45000);page.wait_for_timeout(1800)
        if "country=ir" not in page.url: raise RuntimeError("Iran country filter missing")
        found={}
        stable=0
        for step in range(1,MAX_STEPS+1):
            result["steps"]=step
            for c in cards(page):
                href=c["href"].split("#",1)[0]
                if href not in found:
                    found[href]={"rank":len(found)+1,"title":clean(c["title"]),"creator":clean(c["creator"]),"image":c["image"],"url":href}
            if len(found)>=TARGET: break
            before=len(found)
            if click_more(page): continue
            page.evaluate("""()=>{for(const el of document.querySelectorAll('body *')){const s=getComputedStyle(el);if(/auto|scroll/.test(s.overflowY)&&el.scrollHeight>el.clientHeight+80)el.scrollTop=el.scrollHeight;}window.scrollTo(0,document.body.scrollHeight);}""")
            page.wait_for_timeout(WAIT_MS)
            if len(found)==before: stable+=1
            else: stable=0
            if stable>=5: break
        result["items"]=list(found.values())[:TARGET]
        result["count"]=len(result["items"])
        result["complete"]=result["count"]>=TARGET
        result["status"]="complete" if result["complete"] else "incomplete"
    except Exception as e:
        result["error"]=str(e)
        print(f"capture failed {meta['name']}: {e}",flush=True)
    print(f"{meta['name']}: {result['count']}/{TARGET} complete={result['complete']}",flush=True)
    return result
def main():
    OUT.mkdir(parents=True,exist_ok=True)
    manifest=json.loads(MANIFEST.read_text(encoding="utf-8"))
    date=datetime.now(timezone.utc).date().isoformat()
    mode=os.environ.get("ARCHIVE_MODE","pilot").strip().lower()
    if mode not in {"pilot","full"}: raise ValueError("ARCHIVE_MODE must be pilot or full")
    source_categories=manifest.get("categories",[])
    selected_categories=source_categories if mode=="full" else source_categories[:2]
    main_path=MAIN_ARCHIVE/f"{date}.json"
    if not main_path.exists():
        latest=sorted(MAIN_ARCHIVE.glob("20??-??-??.json"),reverse=True)
        main_path=latest[0] if latest else None
    main_entry=None
    if main_path:
        d=json.loads(main_path.read_text(encoding="utf-8"))
        main_entry={"id":"0","name":"فهرست اصلی Top Shows","url":"https://castbox.fm/categories/0?country=ir","items":d.get("items",[]),"count":d.get("count",0),"expected_count":20,"complete":len(d.get("items",[]))>=20,"status":"complete" if len(d.get("items",[]))>=20 else "incomplete"}
    categories=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=["--no-sandbox"])
        context=browser.new_context(locale="fa-IR",viewport={"width":1440,"height":1000})
        page=context.new_page();page.set_default_timeout(8000)
        for c in selected_categories:
            meta={"id":str(c["id"]),"name":c["name"],"url":c["url"]}
            discovery_ok=True
            try:
                page.goto(meta["url"],wait_until="domcontentloaded",timeout=45000);page.wait_for_timeout(900)
                subs=discover_subcategories(page,meta)
                if mode=="pilot": subs=subs[:1] if meta["id"]=="10021" else []
            except Exception as e:
                discovery_ok=False
                print(f"discovery failed {meta['name']}: {e}",flush=True);subs=SEEDS.get(meta["id"],[])
                subs=[{"id":x[0],"name":x[1],"url":x[2],"items":[],"count":0,"expected_count":TARGET,"complete":False,"status":"not_captured","subcategories":[]} for x in subs]
            entry=capture(page,meta)
            entry["subcategory_discovery_complete"]=discovery_ok
            entry["subcategory_count"]=len(subs)
            entry["subcategories"]=[]
            for sub in subs:
                sub_result=capture(page,sub)
                entry["subcategories"].append(sub_result)
            categories.append(entry)
        browser.close()
    payload={"date":date,"mode":mode,"scope":"all_categories" if mode=="full" else "pilot_arts_business_and_arts_books","country":"ir","source":"https://castbox.fm/categories?country=ir","captured_at":datetime.now(timezone.utc).isoformat(),"main":main_entry,"categories":categories}
    path=OUT/f"{date}.json";path.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    from datetime import timedelta
    cutoff=datetime.now(timezone.utc).date()-timedelta(days=29)
    for old in OUT.glob("20??-??-??.json"):
        try:
            if datetime.strptime(old.stem,"%Y-%m-%d").date()<cutoff: old.unlink()
        except ValueError: pass
    snapshots=[]
    for f in sorted(OUT.glob("20??-??-??.json"),reverse=True):
        try:
            x=json.loads(f.read_text(encoding="utf-8"))
            complete=x.get("mode")=="full" and len(x.get("categories",[]))==19 and all(c.get("complete") and c.get("subcategory_discovery_complete",False) and all(s.get("complete") for s in c.get("subcategories",[])) for c in x["categories"])
            snapshots.append({"date":x["date"],"category_count":len(x.get("categories",[])),"complete":complete,"status":"complete" if complete else "incomplete"})
        except Exception: pass
    (OUT/"index.json").write_text(json.dumps({"country":"ir","retention_days":30,"snapshots":snapshots},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    total=sum(c["count"]+sum(s["count"] for s in c["subcategories"]) for c in categories)
    complete=sum(1 for c in categories for x in [c]+c["subcategories"] if x.get("complete"))
    print(f"FINAL: {len(categories)} categories, {total} entries, {complete} lists complete",flush=True)
    if mode=="full" and len(categories)!=19:return 2
    return 0
if __name__=="__main__":raise SystemExit(main())
