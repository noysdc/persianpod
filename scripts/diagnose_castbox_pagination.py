#!/usr/bin/env python3
"""Click Castbox's public More Podcast control and trace resulting public requests."""
import json, re
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
from playwright.sync_api import sync_playwright

URL = "https://castbox.fm/categories/10021?country=ir"

def safe_url(value):
    p=urlparse(value); sensitive={"m","n","token","access_token","authorization","signature","sig","key","api_key"}
    q=[]
    for k, values in parse_qs(p.query,keep_blank_values=True).items():
        for v in values: q.append((k,"[redacted]" if k.lower() in sensitive else v))
    return urlunparse((p.scheme,p.netloc,p.path,p.params,urlencode(q,doseq=True),""))

def cards(page):
    return page.locator('a[href*="/channel/"]').evaluate_all("""els => {
      const clean=s=>(s||'').replace(/\\s+/g,' ').trim(), seen=new Set(), out=[];
      for(const a of els){const href=a.href||'',title=clean(a.innerText||a.textContent);
        if(!href.startsWith('https://castbox.fm/channel/')||!title||seen.has(href))continue;
        seen.add(href);out.push({href,title});} return out;
    }""")

def summarize(data):
    arrays=[]
    def walk(x,path="$",depth=0):
        if depth>7 or len(arrays)>=10:return
        if isinstance(x,dict):
            for k,v in x.items():walk(v,path+"."+k,depth+1)
        elif isinstance(x,list):
            sample=[]
            for v in x[:4]:
                if isinstance(v,dict):sample.append({"id":v.get("cid") or v.get("channel_id") or v.get("id"),"title":str(v.get("title") or v.get("name") or v.get("channel_name") or "")[:80]})
            if x and any(z["id"] or z["title"] for z in sample):arrays.append({"path":path,"count":len(x),"sample":sample[:3]})
            for i,v in enumerate(x[:2]):
                if isinstance(v,(dict,list)):walk(v,f"{path}[{i}]",depth+1)
    walk(data)
    return {"keys":list(data.keys())[:25] if isinstance(data,dict) else [],"arrays":arrays}

def main():
  with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=["--no-sandbox"])
    context=browser.new_context(locale="fa-IR",viewport={"width":1440,"height":1000})
    page=context.new_page(); page.set_default_timeout(12000); count={"n":0}
    def relevant(url):
      host=urlparse(url).hostname or "";return host=="castbox.fm" or host.endswith(".castbox.fm")
    def request(req):
      if not relevant(req.url) or count["n"]>=100:return
      count["n"]+=1;q=parse_qs(urlparse(req.url).query)
      print("CASTBOX_CLICK "+json.dumps({"event":"request","method":req.method,"url":safe_url(req.url),"type":req.resource_type,"skip":q.get("skip",[]),"limit":q.get("limit",[]),"category_id":q.get("category_id",[])},ensure_ascii=False),flush=True)
    def response(resp):
      if not relevant(resp.url) or count["n"]>=100:return
      count["n"]+=1;q=parse_qs(urlparse(resp.url).query)
      item={"event":"response","status":resp.status,"url":safe_url(resp.url),"content_type":resp.headers.get("content-type",""),"skip":q.get("skip",[]),"limit":q.get("limit",[]),"category_id":q.get("category_id",[])}
      if "json" in item["content_type"].lower():
        try:item["json_summary"]=summarize(resp.json())
        except Exception as e:item["json_error"]=str(e)[:120]
      print("CASTBOX_CLICK "+json.dumps(item,ensure_ascii=False),flush=True)
    page.on("request",request);page.on("response",response)
    print("CASTBOX_CLICK "+json.dumps({"event":"open","url":URL}),flush=True)
    first=page.goto(URL,wait_until="domcontentloaded",timeout=45000);page.wait_for_timeout(2500)
    before=cards(page)
    print("CASTBOX_CLICK "+json.dumps({"event":"initial","status":first.status if first else None,"url":safe_url(page.url),"count":len(before),"sample":before[:5]},ensure_ascii=False),flush=True)
    controls=page.locator("a,button,[role='button']").filter(has_text=re.compile(r"more\\s+podcast",re.I))
    details=[]
    for i in range(min(controls.count(),10)):
      el=controls.nth(i)
      try:
        if el.is_visible():details.append(el.evaluate("""e=>({tag:e.tagName,text:(e.innerText||e.textContent||'').trim().slice(0,100),href:e.href||e.getAttribute('href')||'',role:e.getAttribute('role')||''})"""))
      except Exception:pass
    print("CASTBOX_CLICK "+json.dumps({"event":"controls","count":len(details),"items":details},ensure_ascii=False),flush=True)
    if not details:
      browser.close();return 2
    control=controls.first
    try:
      control.scroll_into_view_if_needed();control.click(timeout=12000)
      print("CASTBOX_CLICK "+json.dumps({"event":"clicked","before_count":len(before)}),flush=True)
    except Exception as e:
      print("CASTBOX_CLICK "+json.dumps({"event":"click_error","error":str(e)[:220]}),flush=True)
      browser.close();return 3
    page.wait_for_timeout(10000);after=cards(page);old={x["href"] for x in before}
    print("CASTBOX_CLICK "+json.dumps({"event":"after_click","url":safe_url(page.url),"before_count":len(before),"after_count":len(after),"new_count":len({x["href"] for x in after}-old),"sample_new":[x for x in after if x["href"] not in old][:8],"network_events":count["n"]},ensure_ascii=False),flush=True)
    browser.close();return 0
if __name__=="__main__":raise SystemExit(main())
