#!/usr/bin/env python3
"""Staged PersianPod profile maintenance. Preview is the safe default."""
import argparse, datetime as dt, html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from html.parser import HTMLParser
from pathlib import Path
import yaml

ROOT=Path(__file__).resolve().parent.parent
PODS=ROOT/"_podcasts"; STATS=ROOT/"_data"/"rss_stats.json"
STATE=ROOT/"_data"/"profile_maintenance_state.json"
REPORT=ROOT/"profile-maintenance-report.md"; PROPOSALS=ROOT/"profile-maintenance-proposals.json"
FM=re.compile(r"^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)",re.S)
URL=re.compile(r"""https?://[^\s)>\"']+""",re.I)
PROTECTED={"noys"}; MODEL=os.getenv("GEMINI_MODEL","gemini-3.1-flash-lite")

def load(p,d):
    try: return json.loads(p.read_text(encoding="utf-8"))
    except Exception: return d
def stamp(): return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
def parse(p):
    raw=p.read_text(encoding="utf-8"); m=FM.match(raw)
    if not m: return None
    try: meta=yaml.safe_load(m.group(1)) or {}
    except Exception: return None
    return raw,meta,raw[m.end():],m
def patch(raw,key,value):
    m=FM.match(raw)
    if not m: return raw
    fm=m.group(1); v=str(value) if isinstance(value,int) else json.dumps(str(value),ensure_ascii=False)
    line=f"{key}: {v}"; pat=re.compile(rf"^{re.escape(key)}\s*:.*$",re.M)
    fm=pat.sub(lambda _:line,fm,count=1) if pat.search(fm) else fm.rstrip()+"\n"+line
    return "---\n"+fm+"\n---"+raw[m.end():]
def patch_stats(raw,s):
    changed=[]
    if isinstance(s.get("episodes"),int):
        n=patch(raw,"episode_count",s["episodes"])
        if n!=raw: changed.append("episode_count"); raw=n
    status={"active":"فعال","inactive":"غیرفعال","stopped":"متوقف شده"}.get(s.get("status"))
    if status:
        n=patch(raw,"status",status)
        if n!=raw: changed.append("status"); raw=n
    last=s.get("last")
    if isinstance(last,str) and re.fullmatch(r"\d{4}/\d{2}/\d{2}",last):
        n=patch(raw,"last_episode_date",last)
        if n!=raw: changed.append("last_episode_date"); raw=n
    return raw,changed
def update_recent(body,recent):
    titles=[str(x.get("title") or "").strip() for x in recent[:3] if isinstance(x,dict)]
    titles=[x for x in titles if x]; h=re.search(r"(?im)^##\s+تازه‌ترین قسمت‌ها\s*$",body)
    if not h or not titles: return body,False
    nxt=re.search(r"(?m)^##\s+",body[h.end():]); end=h.end()+nxt.start() if nxt else len(body)
    block="\n\n"+"\n".join("- "+x for x in titles)+"\n\n"
    if re.sub(r"\s+","",body[h.end():end])==re.sub(r"\s+","",block): return body,False
    return body[:h.end()]+block+body[end:],True
class Extract(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self,t,a):
        if t in ("script","style","noscript"): self.skip+=1
    def handle_endtag(self,t):
        if t in ("script","style","noscript") and self.skip: self.skip-=1
    def handle_data(self,d):
        if not self.skip:
            d=re.sub(r"\s+"," ",d).strip()
            if d: self.parts.append(d)
def public_source(url):
    p=urllib.parse.urlparse(url)
    if p.scheme!="https" or any(x in url.lower() for x in ("/feed",".rss",".mp3",".m4a",".aac",".ogg")): return ""
    req=urllib.request.Request(url,headers={"User-Agent":"PersianPodResearchBot/1.0 (+https://persianpod.ir)"})
    try:
        with urllib.request.urlopen(req,timeout=10) as r:
            if "html" not in (r.headers.get("Content-Type") or "").lower(): return ""
            raw=r.read(200000).decode("utf-8",errors="replace")
    except Exception: return ""
    ex=Extract()
    try: ex.feed(raw)
    except Exception: return ""
    return html.unescape(" ".join(ex.parts))[:3500]
def get_sources(meta):
    out=[]
    for k in ("website","castbox_channel","apple_podcasts","spotify","youtube","instagram","telegram","threads"):
        u=meta.get(k)
        if isinstance(u,str) and u.startswith("https://"):
            txt=public_source(u)
            if txt: out.append({"id":"S%02d"%(len(out)+1),"url":u,"excerpt":txt})
        if len(out)>=3: break
    return out
def get_eps(slug):
    rows=load(ROOT/"assets"/"eps"/(slug+".json"),[]); out=[]
    for r in rows[:10] if isinstance(rows,list) else []:
        if isinstance(r,dict):
            x={"title":str(r.get("t") or "")[:160]}
            if r.get("d"): x["description"]=str(r["d"])[:500]
            if x["title"] or x.get("description"): out.append(x)
    return out
def gemini(meta,body,sources,eps):
    key=os.getenv("GEMINI_API_KEY","")
    if not key: return None,"GEMINI_API_KEY تنظیم نشده"
    context={"podcast":{"title":meta.get("title",""),"creator":meta.get("creator",""),"description":meta.get("description",""),"category":meta.get("category","")},"public_sources":sources,"recent_episode_titles_and_descriptions":eps,"current_markdown_body":body}
    prompt="""ویراستار پژوهشی PersianPod هستی. فقط وقتی شواهد داده‌شده اطلاعات تازه، معتبر و ارزشمند دارند معرفی را تکمیل کن.
واقعیت، زندگی‌نامه، تاریخ، حساب شبکه اجتماعی یا لینک را حدس نزن. فقط از منابع S01 و ... و توضیحات اپیزودهای ورودی استفاده کن.
متن دقیق و دستی موجود را حفظ کن؛ صرفاً برای سبک یا SEO بازنویسی نکن. لینک جدید نساز.
هرگز آدرس RSS، فید یا فایل صوتی را وارد متن نکن. فقط JSON با decision (update/no_change)، updated_body، summary فارسی و used_source_ids برگردان."""
    reqdata={"system_instruction":{"parts":[{"text":prompt}]},"contents":[{"role":"user","parts":[{"text":json.dumps(context,ensure_ascii=False)}]}],"generationConfig":{"temperature":0.15,"responseMimeType":"application/json","maxOutputTokens":5500}}
    if os.getenv("GEMINI_SEARCH_ENABLED","0")=="1": reqdata["tools"]=[{"google_search":{}}]
    endpoint="https://generativelanguage.googleapis.com/v1beta/models/"+MODEL+":generateContent?key="+urllib.parse.quote(key)
    req=urllib.request.Request(endpoint,data=json.dumps(reqdata).encode(),headers={"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=90) as r: data=json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        msg=e.read(1000).decode(errors="replace")
        if e.code==429: raise RuntimeError("QUOTA_429 "+msg)
        return None,"Gemini HTTP "+str(e.code)+": "+msg[:250]
    except Exception as e: return None,str(e)
    try:
        raw_answer="".join(x.get("text","") for x in data["candidates"][0]["content"]["parts"])
        obj=json.loads(raw_answer)
        if isinstance(obj,list):
            obj=next((x for x in obj if isinstance(x,dict) and "decision" in x),None)
        if not isinstance(obj,dict): return None,"پاسخ Gemini به‌جای شیء JSON ساختار قابل‌قبولی نداشت: "+raw_answer[:350]
    except Exception as e: return None,"پاسخ Gemini نامعتبر: "+str(e)
    if obj.get("decision")!="update": return {"decision":"no_change","summary":obj.get("summary","بدون تغییر"),"used_source_ids":[]},None
    body2=obj.get("updated_body"); used=obj.get("used_source_ids") or []
    if not isinstance(body2,str) or not used or not set(used).issubset({x["id"] for x in sources}): return None,"پیشنهاد فاقد منبع معتبر است"
    allowed=set(URL.findall(body))|{x["url"] for x in sources}
    if set(URL.findall(body2))-allowed: return None,"لینک تأییدنشده در پیشنهاد وجود دارد"
    if re.search(r"(?i)https?://\S*(/feed|\.rss|\.mp3|\.m4a|\.aac|\.ogg)",body2): return None,"آدرس RSS یا فایل صوتی شناسایی شد"
    return {"decision":"update","body":body2.rstrip()+"\n","summary":obj.get("summary","معرفی تکمیل شد"),"used":used},None
def words(s): return len(re.findall(r"[\wآ-ی]+",s))
def select_test(pages,n):
    ordered=sorted(pages,key=lambda x:x["words"]); chosen=[]
    found=next((x for x in pages if x["slug"]=="60-sanih-ktab"),None)
    if found: chosen.append(found)
    rest=[x for x in ordered if x not in chosen]; slots=max(0,n-len(chosen))
    for i in range(slots):
        if rest:
            idx=round(i*(len(rest)-1)/max(1,slots-1))
            if rest[idx] not in chosen: chosen.append(rest[idx])
    return chosen[:n]
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--mode",choices=("preview","apply"),default=os.getenv("PROFILE_MODE","preview")); ap.add_argument("--limit",type=int,default=int(os.getenv("PROFILE_LIMIT","50"))); ap.add_argument("--test",action="store_true",default=os.getenv("PROFILE_TEST","true").lower()=="true"); a=ap.parse_args()
    limit=max(1,min(50,a.limit))
    if a.mode=="apply" and os.getenv("PROFILE_AUTO_APPLY")!="1": print("SAFE STOP: PROFILE_AUTO_APPLY is not 1"); return 2
    stats=load(STATS,{}); state=load(STATE,{})
    pages=[]
    for p in sorted(PODS.glob("*.md")):
        z=parse(p)
        if not z: continue
        raw,meta,body,_=z; slug=str(meta.get("slug") or p.stem)
        if slug in PROTECTED or not meta.get("rss") or meta.get("published") is False: continue
        pages.append({"path":p,"raw":raw,"meta":meta,"body":body,"slug":slug,"words":words(body)})
    if a.test: selected=select_test(pages,limit)
    else:
        now=dt.datetime.now(dt.timezone.utc); due=[]
        for p in pages:
            e=state.get(p["slug"],{})
            try:
                if e.get("last_reviewed_at") and (now-dt.datetime.fromisoformat(e["last_reviewed_at"].replace("Z","+00:00"))).days<30: continue
                if e.get("last_attempt_at") and (now-dt.datetime.fromisoformat(e["last_attempt_at"].replace("Z","+00:00"))).days<7: continue
            except Exception: pass
            due.append(p)
        due.sort(key=lambda p:(state.get(p["slug"],{}).get("last_reviewed_at",""),p["words"],p["slug"]))
        selected=due[:limit]
    report=["# گزارش بررسی معرفی پادکست‌ها","",f"- زمان: {stamp()}",f"- حالت: {a.mode}",f"- تعداد انتخاب‌شده: {len(selected)} از سقف {limit}",f"- مدل: {MODEL if os.getenv('GEMINI_API_KEY') else 'کلید Gemini تنظیم نشده'}",""]
    results=[]; changed=[]; quota=False
    for i,p in enumerate(selected,1):
        slug,meta,body,raw=p["slug"],p["meta"],p["body"],p["raw"]; st=stats.get(slug,{})
        updated,meta_changes=patch_stats(raw,st)
        body2,title_changed=update_recent(body,st.get("recent",[]))
        src=get_sources(meta); eps=get_eps(slug); proposal=None; error=None
        if os.getenv("GEMINI_API_KEY") and not quota:
            try: proposal,error=gemini(meta,body2,src,eps)
            except RuntimeError as e:
                error=str(e)
                if error.startswith("QUOTA_429"): quota=True
            time.sleep(1)
        else: error=error or "کلید Gemini تنظیم نشده"
        decision="no_change"; summary="شواهد کافی برای تکمیل معرفی پیدا نشد"; used=[]; finalbody=body2
        if proposal:
            decision=proposal["decision"]; summary=proposal.get("summary",summary); used=proposal.get("used",[])
            if decision=="update": finalbody=proposal["body"]
        m=FM.match(updated)
        if m and (title_changed or decision=="update"): updated=updated[:m.end()]+finalbody
        did=updated!=raw
        if a.mode=="apply" and did: p["path"].write_text(updated,encoding="utf-8"); changed.append(str(p["path"].relative_to(ROOT)))
        entry=state.setdefault(slug,{}); entry["last_attempt_at"]=stamp()
        if proposal is not None: entry["last_reviewed_at"]=stamp()
        entry["last_result"]=decision if proposal else "skipped"
        results.append({"slug":slug,"file":str(p["path"].relative_to(ROOT)),"word_count":p["words"],"metadata_changes":meta_changes,"recent_titles_changed":title_changed,"decision":decision,"summary":summary,"source_ids":used,"sources":[{"id":x["id"],"url":x["url"]} for x in src],"error":error,"proposed_body":finalbody if decision=="update" else None})
        report += [f"## {i}. {meta.get('title',slug)}",f"- فایل: {p['path'].relative_to(ROOT)}",f"- وضعیت RSS: {st.get('status','نامشخص')} | تعداد: {st.get('episodes','نامشخص')} | آخرین انتشار: {st.get('last','نامشخص')}",f"- فیلدهای آماری: {', '.join(meta_changes) if meta_changes else 'بدون تغییر'}",f"- تازه‌ترین قسمت‌ها: {'نیازمند تغییر' if title_changed else 'بدون تغییر'}",f"- تصمیم معرفی: **{decision}**",f"- خلاصه: {summary}",f"- منابع: {', '.join(x['id'] for x in src) if src else 'منبع عمومی قابل خواندن پیدا نشد'}",f"- محدودیت/خطا: {error or 'ندارد'}",""]
        if quota: report += ["**توقف ایمن:** Gemini پاسخ 429 داد؛ باقی پادکست‌ها برای اجرای بعدی می‌مانند.",""]; break
    STATE.parent.mkdir(parents=True,exist_ok=True); STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    PROPOSALS.write_text(json.dumps(results,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    REPORT.write_text("\n".join(report)+"\n",encoding="utf-8")
    print(f"Selected={len(selected)} changed={len(changed)} quota_stop={quota}")
    return 0
if __name__=="__main__": sys.exit(main())
