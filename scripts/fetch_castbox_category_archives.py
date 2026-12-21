#!/usr/bin/env python3
"""Capture public Castbox Iran category Top Shows into an isolated archive."""
from __future__ import annotations
import hashlib, json, os, re, sys, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qs, urlencode, urlunparse, quote
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"assets"/"data"
MANIFEST=BASE/"castbox-top-shows"/"categories.json"
OUT=BASE/"castbox-categories"
MAIN_ARCHIVE=BASE/"castbox-top-shows"
TARGET=200
API_PAGE_SIZE=70
API_URL="https://everest.castbox.fm/data/top_channels/v2"
NONCE_PERMUTATION=[24,13,4,19,6,0,8,21,25,7,28,1,15,31,10,9,17,18,22,11,27,23,2,26,12,5,29,14,20,30,16,3]
MAX_STEPS=35
WAIT_MS=3000
API_REQUEST_GAP_SECONDS=20
PAGE_NAVIGATION_GAP_SECONDS=25
REQUEST_MAX_ATTEMPTS=6
REQUEST_BACKOFF_BASE_SECONDS=30
REQUEST_BACKOFF_MAX_SECONDS=300
_last_castbox_request_at=0.0
SEEDS={
"10021":[("10022","کتاب‌ها · Books","https://castbox.fm/categories/Books-10022?country=ir"),("10023","طراحی · Design","https://castbox.fm/categories/Design-10023?country=ir"),("10024","مد و زیبایی · Fashion & Beauty","https://castbox.fm/categories/Fashion-%26-Beauty-10024?country=ir"),("10025","غذا · Food","https://castbox.fm/categories/Food-10025?country=ir"),("10026","هنرهای نمایشی · Performing Arts","https://castbox.fm/categories/Performing-Arts-10026?country=ir"),("10027","هنرهای تجسمی · Visual Arts","https://castbox.fm/categories/Visual-Arts-10027?country=ir")],
"10028":[("10029","مسیر شغلی · Careers","https://castbox.fm/categories/Careers-10029?country=ir"),("10030","کارآفرینی · Entrepreneurship","https://castbox.fm/categories/Entrepreneurship-10030?country=ir"),("10031","سرمایه‌گذاری · Investing","https://castbox.fm/categories/Investing-10031?country=ir"),("10032","مدیریت · Management","https://castbox.fm/categories/Management--10032?country=ir"),("10033","بازاریابی · Marketing","https://castbox.fm/categories/Marketing-10033?country=ir"),("10034","سازمان‌های غیرانتفاعی · Non-profit","https://castbox.fm/categories/Non-profit-10034?country=ir")]
}
def clean(s): return re.sub(r"\s+"," ",s or "").strip()

def _wait_for_castbox_slot(minimum_gap):
    """Keep top-level requests spaced even when several categories are processed in sequence."""
    global _last_castbox_request_at
    now=time.monotonic()
    delay=minimum_gap-(now-_last_castbox_request_at)
    if delay>0:
        time.sleep(delay)
    _last_castbox_request_at=time.monotonic()


def _retry_delay(response, attempt):
    retry_after=(getattr(response,"headers",{}) or {}).get("retry-after","")
    try:
        if retry_after:
            return min(REQUEST_BACKOFF_MAX_SECONDS,max(1,int(float(retry_after))))
    except (TypeError,ValueError):
        pass
    return min(REQUEST_BACKOFF_MAX_SECONDS,REQUEST_BACKOFF_BASE_SECONDS*(2**(attempt-1)))


def request_castbox_api_with_retry(request_context, url, headers):
    """Retry Castbox rate limits and transient server/network errors with bounded backoff."""
    last_error=None
    for attempt in range(1,REQUEST_MAX_ATTEMPTS+1):
        _wait_for_castbox_slot(API_REQUEST_GAP_SECONDS)
        try:
            response=request_context.get(url,headers=headers,timeout=45000)
            status=response.status
            if status==200:
                return response
            if status!=429 and status<500:
                raise RuntimeError("Castbox top_channels returned HTTP {}.".format(status))
            last_error="HTTP {}".format(status)
            if attempt<REQUEST_MAX_ATTEMPTS:
                delay=_retry_delay(response,attempt)
                print("Castbox API {} at attempt {}/{}; waiting {}s before retry.".format(last_error,attempt,REQUEST_MAX_ATTEMPTS,delay),flush=True)
                time.sleep(delay)
        except RuntimeError:
            raise
        except Exception as exc:
            last_error=str(exc)[:240]
            if attempt<REQUEST_MAX_ATTEMPTS:
                delay=min(REQUEST_BACKOFF_MAX_SECONDS,REQUEST_BACKOFF_BASE_SECONDS*(2**(attempt-1)))
                print("Castbox API network error at attempt {}/{}; waiting {}s before retry: {}".format(attempt,REQUEST_MAX_ATTEMPTS,delay,last_error),flush=True)
                time.sleep(delay)
    raise RuntimeError("Castbox API retry limit reached after {} attempts: {}".format(REQUEST_MAX_ATTEMPTS,last_error or "unknown error"))


def goto_castbox_with_retry(page, url, timeout=45000, minimum_gap=PAGE_NAVIGATION_GAP_SECONDS):
    """Navigate to a public Castbox page with spacing and bounded retries for 429/5xx."""
    last_status=None
    for attempt in range(1,REQUEST_MAX_ATTEMPTS+1):
        _wait_for_castbox_slot(minimum_gap)
        try:
            response=page.goto(url,wait_until="domcontentloaded",timeout=timeout)
            status=response.status if response is not None else 200
            if status==200 or (status<400 and status!=429):
                return response
            last_status=status
            if status!=429 and status<500:
                raise RuntimeError("Castbox page returned HTTP {} for {}".format(status,url))
            if attempt<REQUEST_MAX_ATTEMPTS:
                delay=min(REQUEST_BACKOFF_MAX_SECONDS,REQUEST_BACKOFF_BASE_SECONDS*(2**(attempt-1)))
                print("Castbox page HTTP {}; waiting {}s before retry ({}/{}).".format(status,delay,attempt,REQUEST_MAX_ATTEMPTS),flush=True)
                time.sleep(delay)
        except RuntimeError:
            raise
        except Exception as exc:
            if attempt==REQUEST_MAX_ATTEMPTS:
                raise
            delay=min(REQUEST_BACKOFF_MAX_SECONDS,REQUEST_BACKOFF_BASE_SECONDS*(2**(attempt-1)))
            print("Castbox page navigation error; waiting {}s before retry ({}/{}): {}".format(delay,attempt,REQUEST_MAX_ATTEMPTS,str(exc)[:180]),flush=True)
            time.sleep(delay)
    raise RuntimeError("Castbox page retry limit reached; last HTTP status {}".format(last_status))



def entry_is_complete(entry):
    """A ranking is complete only when it has the target count and every item has an HTTPS cover."""
    if not isinstance(entry, dict) or not entry.get("complete"):
        return False
    items=entry.get("items") or []
    expected=int(entry.get("expected_count") or TARGET)
    if len(items)<expected:
        return False
    return all(isinstance(item,dict) and isinstance(item.get("image"),str) and item["image"].startswith("https://") for item in items)

def snapshot_is_complete(snapshot):
    """Validate the full daily snapshot before allowing it to replace a complete archive."""
    if not isinstance(snapshot,dict) or snapshot.get("mode")!="full" or not entry_is_complete(snapshot.get("main")):
        return False
    categories=snapshot.get("categories") or []
    if len(categories)!=19:
        return False
    for category in categories:
        if not entry_is_complete(category) or not category.get("subcategory_discovery_complete",False):
            return False
        if not all(entry_is_complete(sub) for sub in category.get("subcategories",[])):
            return False
    return True

def save_archive_checkpoint(path, date, mode, main_entry, categories, selected_count, previous_complete):
    """Atomically persist progress after each top-level category/subcategory."""
    payload={
        "date":date,"mode":mode,
        "scope":"all_categories" if mode=="full" else "pilot_arts_business_and_arts_books",
        "country":"ir","source":"https://castbox.fm/categories?country=ir",
        "captured_at":datetime.now(timezone.utc).isoformat(),
        "main":main_entry,"categories":categories
    }
    if previous_complete and not snapshot_is_complete(payload):
        return
    temporary=path.with_name(path.name+".tmp")
    temporary.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    temporary.replace(path)


def sanitize_diagnostic_url(url):
    """Keep pagination inputs visible while redacting nonce/auth-like query values."""
    from urllib.parse import parse_qsl
    p=urlparse(url)
    sensitive={"m","n","token","access_token","authorization","signature","sig","key","api_key"}
    query=[]
    for key,value in parse_qsl(p.query,keep_blank_values=True):
        query.append((key,"[redacted]" if key.lower() in sensitive else value))
    return urlunparse((p.scheme,p.netloc,p.path,p.params,urlencode(query,doseq=True),p.fragment))

def summarize_castbox_json(payload):
    """Return compact evidence about channel arrays without dumping full API bodies."""
    arrays=[]
    def walk(value,path="$",depth=0):
        if depth>7 or len(arrays)>=20: return
        if isinstance(value,dict):
            for key,item in value.items():
                walk(item,f"{path}.{key}",depth+1)
        elif isinstance(value,list):
            sample=[]
            for item in value[:5]:
                if isinstance(item,dict):
                    sample.append({
                        "id":item.get("cid") or item.get("channel_id") or item.get("id"),
                        "title":clean(str(item.get("title") or item.get("name") or item.get("channel_name") or ""))[:100]
                    })
            if value and sum(1 for x in sample if x.get("title") or x.get("id")):
                arrays.append({"path":path,"count":len(value),"sample":sample[:3]})
            for index,item in enumerate(value[:3]):
                if isinstance(item,(dict,list)): walk(item,f"{path}[{index}]",depth+1)
    walk(payload)
    return {"top_level_keys":list(payload.keys())[:30] if isinstance(payload,dict) else [],"arrays":arrays[:8]}

def attach_network_diagnostics(page):
    """Trace public Castbox page/API traffic; never record cookies or request headers."""
    seen=set()
    count={"events":0}
    def relevant(url):
        p=urlparse(url)
        return (p.hostname == "castbox.fm" or (p.hostname or "").endswith(".castbox.fm")) and ("/data/" in p.path or "/categories/" in p.path or "top_channels" in p.path)
    def on_request(request):
        if not relevant(request.url) or count["events"]>=120: return
        key=("request",request.url)
        if key in seen: return
        seen.add(key); count["events"]+=1
        p=urlparse(request.url); q=parse_qs(p.query)
        print("CASTBOX_NET "+json.dumps({"event":"request","method":request.method,"url":sanitize_diagnostic_url(request.url),"skip":q.get("skip",[]),"limit":q.get("limit",[]),"category_id":q.get("category_id",[]),"resource_type":request.resource_type},ensure_ascii=False),flush=True)
    def on_response(response):
        if not relevant(response.url) or count["events"]>=120: return
        count["events"]+=1
        p=urlparse(response.url); q=parse_qs(p.query)
        record={"event":"response","status":response.status,"url":sanitize_diagnostic_url(response.url),"skip":q.get("skip",[]),"limit":q.get("limit",[]),"category_id":q.get("category_id",[]),"content_type":response.headers.get("content-type","")}
        if "json" in record["content_type"].lower():
            try:
                payload=response.json()
                record["json_summary"]=summarize_castbox_json(payload)
            except Exception as exc:
                record["json_parse_error"]=str(exc)[:160]
        print("CASTBOX_NET "+json.dumps(record,ensure_ascii=False),flush=True)
    def on_failed(request):
        if relevant(request.url) and count["events"]<120:
            count["events"]+=1
            print("CASTBOX_NET "+json.dumps({"event":"request_failed","url":sanitize_diagnostic_url(request.url),"failure":(request.failure or "")[:180]},ensure_ascii=False),flush=True)
    page.on("request",on_request)
    page.on("response",on_response)
    page.on("requestfailed",on_failed)
    print("CASTBOX_NET "+json.dumps({"event":"diagnostics_started","note":"Only public Castbox URLs and response summaries are logged; cookies and headers are excluded."}),flush=True)
MAIN_CATEGORY_IDS={"10021","10028","10035","10039","10044","10048","10057","10058","10059","10066","10071","10075","10083","10091","10101","10107","10123","10124","10125"}

def category_id(url):
    m=re.search(r"/categories/(?:[^/?#]*-)?(\d+)(?:[/?#]|$)",url)
    return m.group(1) if m else None

def is_subcategory_id(cid,parent_id):
    return bool(cid) and str(cid)!="0" and str(cid)!=str(parent_id) and str(cid) not in MAIN_CATEGORY_IDS

def discover_subcategories(page,parent):
    found={}
    try:
        discovery=page.evaluate("""(parentId) => {
          const all=[...document.querySelectorAll('a[href*="/categories/"]')];
          const idOf=a=>{
            try { const p=new URL(a.href,location.href).pathname, m=p.match(/\\/categories\\/(?:[^/?#]*-)?(\\d+)(?:[/?#]|$)/); return m?m[1]:''; }
            catch (_) { return ''; }
          };
          const parentLink=all.find(a=>idOf(a)===String(parentId));
          let container=null;
          if(parentLink){
            let node=parentLink.parentElement;
            while(node){
              const count=node.querySelectorAll('a[href*="/categories/"]').length;
              if(count>1&&count<=30){container=node;break;}
              node=node.parentElement;
            }
            if(!container)container=parentLink.closest('ul,[role="tablist"],nav');
          }
          const source=container?[...container.querySelectorAll('a[href*="/categories/"]')]:[];
          return {scoped:!!(parentLink&&container),links:source.map(a=>({href:a.href||a.getAttribute('href')||'',name:(a.innerText||a.textContent||'').trim()}))};
        }""",str(parent["id"])) or {"scoped":False,"links":[]}
        if not discovery.get("scoped"):
            raise RuntimeError("could not isolate the current category subcategory navigation")
        for item in discovery.get("links",[])[:500]:
            href=urljoin(page.url,item.get("href",""))
            if urlparse(href).netloc not in {"castbox.fm","www.castbox.fm"}: continue
            cid=category_id(href)
            name=clean(item.get("name",""))
            if not is_subcategory_id(cid,parent["id"]) or not name: continue
            if "country=" in href and "country=ir" not in href: continue
            if "country=ir" not in href: href += ("&" if "?" in href else "?") + "country=ir"
            if cid not in found:
                found[cid]={"id":cid,"name":name,"url":href.split("#")[0],"items":[],"count":0,"expected_count":TARGET,"complete":False,"status":"not_captured","subcategories":[]}
    except Exception as e: raise RuntimeError(f"subcategory discovery failed for {parent['id']}: {e}") from e
    ordered={}
    for cid,name,url in SEEDS.get(str(parent["id"]),[]):
        ordered[cid]={"id":cid,"name":name,"url":url,"items":[],"count":0,"expected_count":TARGET,"complete":False,"status":"not_captured","subcategories":[]}
    for cid,item in found.items():
        if cid!="0" and cid not in ordered:
            ordered[cid]=item
    return list(ordered.values())
def cards(page):
    return page.evaluate("""() => {
      const clean = value => (value || '').replace(/\s+/g, ' ').trim();
      const channelSelector = 'a[href*="/channel/"]';
      const absolute = value => {
        if (!value) return '';
        try {
          const url = new URL(value, location.href);
          return /^https?:$/.test(url.protocol) ? url.href : '';
        } catch (_) { return ''; }
      };
      const srcsetBest = value => {
        if (!value) return '';
        const choices = value.split(',').map(part => {
          const bits = part.trim().split(/\s+/);
          const descriptor = bits[1] || '1x';
          const n = parseFloat(descriptor) || 1;
          return {url: bits[0], score: descriptor.endsWith('w') ? n : n * 1000};
        }).filter(x => x.url);
        choices.sort((a,b) => b.score-a.score);
        return choices.length ? choices[0].url : '';
      };
      const imageFrom = node => {
        if (!node) return '';
        const imgs = [...node.querySelectorAll('img')];
        const ranked = imgs.map(img => {
          const raw = img.currentSrc || img.getAttribute('src') ||
            img.getAttribute('data-src') || img.getAttribute('data-original') ||
            img.getAttribute('data-lazy-src') || img.getAttribute('data-lazy') ||
            srcsetBest(img.getAttribute('srcset'));
          const url = absolute(raw);
          if (!url || /placeholder|avatar-default|logo-default/i.test(url)) return null;
          const w = img.naturalWidth || img.width || parseInt(img.getAttribute('width') || '0',10);
          const h = img.naturalHeight || img.height || parseInt(img.getAttribute('height') || '0',10);
          const ratio = w && h ? Math.min(w,h)/Math.max(w,h) : 0;
          const meta = ((img.alt || '')+' '+(img.className || '')+' '+(img.getAttribute('title') || '')).toLowerCase();
          let score = 0;
          if (/cover|podcast|channel|artwork/.test(meta)) score += 5;
          if (ratio >= 0.75) score += 3;
          if (w >= 60 && h >= 60) score += 2;
          if (img.closest('a[href*="/channel/"]')) score += 2;
          if (img.closest('a[href*="/episode/"]')) score -= 5;
          return {url,score};
        }).filter(Boolean).sort((a,b)=>b.score-a.score);
        if (ranked.length) return ranked[0].url;
        for (const el of [node,...node.querySelectorAll('*')]) {
          const bg = getComputedStyle(el).backgroundImage || '';
          const match = bg.match(/url\(["']?(.*?)["']?\)/i);
          if (match) {
            const url = absolute(match[1]);
            if (url && !/placeholder|avatar-default|logo-default/i.test(url)) return url;
          }
        }
        return '';
      };
      const out = [], seen = new Set();
      for (const a of document.querySelectorAll(channelSelector)) {
        const href = absolute(a.href || a.getAttribute('href') || '');
        const title = clean(a.innerText || a.textContent || '');
        if (!href || !href.startsWith('https://castbox.fm/channel/') || !title || seen.has(href)) continue;
        seen.add(href);
        let best = a.parentElement, imageNode = null;
        let probe = a;
        for (let depth=0; depth<9 && probe; depth++, probe=probe.parentElement) {
          const links = [...probe.querySelectorAll(channelSelector)].filter(x => absolute(x.href || x.getAttribute('href') || '').startsWith('https://castbox.fm/channel/'));
          if (links.length !== 1) continue;
          if (!best) best = probe;
          if (imageFrom(probe)) { imageNode = probe; best = probe; break; }
        }
        const card = imageNode || best || a.parentElement || a;
        const lines = clean(card.innerText || title).split(String.fromCharCode(10)).map(clean).filter(Boolean);
        const creator = lines.find(x => x !== title && !/^\d{1,3}$/.test(x) && !/more podcast|top shows/i.test(x)) || '';
        out.push({href,title,creator,lines,image:imageFrom(card)});
      }
      return out;
    }""") or []
def log_page_evidence(page, meta, stage):
    """Log the rendered page and channel identities around pagination."""
    try:
        found=cards(page)
        def sample(items):
            return [{"channel_path":urlparse(x.get("href","")).path.rstrip("/")[-100:],"title":clean(x.get("title",""))[:90]} for x in items]
        print("CASTBOX_PAGE "+json.dumps({"stage":stage,"category_id":str(meta.get("id","")),"requested_url":sanitize_diagnostic_url(meta.get("url","")),"final_url":sanitize_diagnostic_url(page.url),"rendered_channel_count":len(found),"sample_first":sample(found[:5]),"sample_last":sample(found[-3:])},ensure_ascii=False),flush=True)
    except Exception as exc:
        print("CASTBOX_PAGE "+json.dumps({"stage":stage,"category_id":str(meta.get("id","")),"error":str(exc)[:180]},ensure_ascii=False),flush=True)


def page_key(url):
    from urllib.parse import parse_qsl, urlencode
    p=urlparse(url)
    query=sorted((k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if k not in {"_t","timestamp"})
    return p.path+"?"+urlencode(query)

def more_podcast_href(page, expected_id):
    try:
        return page.evaluate("""(expectedId) => {
          const visible = el => {
            const r=el.getBoundingClientRect(),s=getComputedStyle(el);
            return r.width>0 && r.height>0 && s.visibility!=='hidden' && s.display!=='none';
          };
          for (const a of document.querySelectorAll('a[href]')) {
            if (!visible(a) || !/more\\s+podcast/i.test((a.innerText||a.textContent||'').trim())) continue;
            try {
              const u=new URL(a.href,location.href);
              if (!['castbox.fm','www.castbox.fm'].includes(u.hostname)) continue;
              const tail=u.pathname.split('/').pop()||'';
              const match=tail.match(/(\\d+)$/);
              if (!match || match[1]!==String(expectedId)) continue;
              if (u.searchParams.get('country')!=='ir') continue;
              if (!u.searchParams.has('limit') || !u.searchParams.has('skip')) continue;
              return u.href;
            } catch (_) {}
          }
          return '';
        }""",str(expected_id)) or ""
    except Exception:
        return ""

def request_page_url(href, offset=None, limit=None):
    """Build a public Castbox category URL with an explicit pagination offset."""
    p=urlparse(href)
    query=parse_qs(p.query,keep_blank_values=True)
    if query.get("country",[""])[0]!="ir" or "limit" not in query or "skip" not in query:
        return ""
    if limit is not None:
        query["limit"]=[str(limit)]
    if offset is not None:
        query["skip"]=[str(offset)]
    return urlunparse((p.scheme,p.netloc,p.path,p.params,urlencode(query,doseq=True),p.fragment))


def request_target_page_url(href, offset=None):
    """Use Castbox's public list URL, requesting up to 200 items at the next offset."""
    return request_page_url(href, offset=offset, limit=TARGET)

def signed_top_channels_url(category_id_value, country, offset, limit, stamp=None):
    """Build Castbox's public top_channels/v2 URL using its web nonce pattern."""
    stamp=stamp or datetime.now(timezone.utc).strftime("%Y%m%d")
    params={"category_id":str(category_id_value),"country":country,"limit":int(limit),"r":1,"skip":int(offset),"web":1}
    query="&".join("{}={}".format(key,params[key]) for key in sorted(params))
    digest=hashlib.md5("{}evst{}".format(query,stamp).encode("utf-8")).hexdigest()
    nonce="".join(digest[index] for index in NONCE_PERMUTATION)
    return "{}?{}&m={}&n={}".format(API_URL,query,stamp,nonce)


def api_channel_url(item, cid):
    """Prefer Castbox's canonical link; otherwise use its public channel-id URL form."""
    raw=clean(str(item.get("link") or ""))
    if raw.startswith("//"):
        raw="https:"+raw
    elif raw.startswith("/"):
        raw=urljoin("https://castbox.fm",raw)
    parsed=urlparse(raw)
    if parsed.scheme in {"http","https"} and parsed.netloc in {"castbox.fm","www.castbox.fm"} and "/channel/" in parsed.path:
        return raw.split("#",1)[0]
    title=clean(str(item.get("title") or item.get("name") or ""))
    slug=quote(title or "channel-{}".format(cid),safe="")
    return "https://castbox.fm/channel/{}-id{}".format(slug,cid)


def capture_via_api(page, meta, result, known_covers=None):
    """Read the public Castbox category ranking in signed 70-item pages."""
    found={}
    request_context=page.context.request
    for offset in range(0,TARGET,API_PAGE_SIZE):
        url=signed_top_channels_url(meta["id"],"ir",offset,API_PAGE_SIZE)
        response=request_castbox_api_with_retry(request_context,url,{
            "Referer":meta["url"],
            "Origin":"https://castbox.fm",
            "Accept":"application/json, text/plain, */*",
        })
        try:
            payload=response.json()
        except Exception as exc:
            raise RuntimeError("Castbox top_channels returned invalid JSON at offset {}".format(offset)) from exc
        if not isinstance(payload,dict) or payload.get("code") not in (0,"0",None):
            code=payload.get("code") if isinstance(payload,dict) else "invalid"
            raise RuntimeError("Castbox top_channels returned API code {} at offset {}".format(code,offset))
        data=payload.get("data") or {}
        listing=data.get("list") if isinstance(data,dict) else None
        if not isinstance(listing,list):
            raise RuntimeError("Castbox top_channels has no data.list at offset {}".format(offset))
        result["steps"]+=1
        # Persist pagination evidence without signed nonce values.
        result["pages_visited"].append("{}?category_id={}&country=ir&skip={}&limit={}".format(API_URL,meta["id"],offset,API_PAGE_SIZE))
        for raw_item in listing:
            if not isinstance(raw_item,dict):
                continue
            cid=str(raw_item.get("cid") or raw_item.get("channel_id") or raw_item.get("id") or "").strip()
            title=clean(str(raw_item.get("title") or raw_item.get("name") or ""))
            if not cid or not title or cid in found:
                continue
            channel_url=api_channel_url(raw_item,cid)
            image=(raw_item.get("https_cover_url") or raw_item.get("big_cover_url")
                   or raw_item.get("small_cover_url") or raw_item.get("cover_url") or "")
            if isinstance(image,str) and image.startswith("http://"):
                image="https://"+image[7:]
            if not isinstance(image,str) or not image.startswith("https://"):
                image=""
            found[cid]={
                "rank":len(found)+1,
                "title":title,
                "creator":clean(str(raw_item.get("author") or raw_item.get("author_name") or "")),
                "image":image,
                "url":channel_url,
            }
            if len(found)>=TARGET:
                break
        # Keep each successful API page in memory immediately. If a later page is
        # rate-limited, the caller can still checkpoint the records already received.
        result["items"]=list(found.values())[:TARGET]
        result["count"]=len(result["items"])
        result["complete"]=result["count"]>=TARGET
        result["status"]="complete" if result["complete"] else "incomplete"
        result["missing_cover_count"]=sum(1 for item in result["items"] if not item.get("image"))
        result["source"]="castbox_top_channels_v2"
        if len(found)>=TARGET or len(listing)<API_PAGE_SIZE:
            break
    result["items"]=list(found.values())[:TARGET]
    result["count"]=len(result["items"])
    result["complete"]=result["count"]>=TARGET
    result["status"]="complete" if result["complete"] else "incomplete"
    for item in result["items"]:
        if not item.get("image") and known_covers and known_covers.get(item.get("url","")):
            item["image"]=known_covers[item["url"]]
    result["missing_cover_count"]=sum(1 for item in result["items"] if not item.get("image"))
    result["source"]="castbox_top_channels_v2"
    return True

def click_more_button(page):
    try:
        candidates=page.locator("button,[role='button']").filter(has_text=re.compile(r"more\s+podcast",re.I))
        for i in range(min(candidates.count(),4)):
            item=candidates.nth(i)
            if not item.is_visible():
                continue
            before={x["href"] for x in cards(page)}
            item.click(timeout=5000)
            page.wait_for_timeout(WAIT_MS)
            after={x["href"] for x in cards(page)}
            if len(after-before)>0:
                return True
    except Exception:
        pass
    return False



def load_known_covers() -> dict[str, str]:
    """Reuse verified covers from earlier Top Shows/category snapshots by channel URL."""
    known: dict[str, str] = {}

    def remember(items):
        for item in items or []:
            if not isinstance(item, dict):
                continue
            url, image = item.get("url"), item.get("image")
            if url and image and url not in known:
                known[url] = image

    for folder in (MAIN_ARCHIVE, OUT):
        for path in sorted(folder.glob("20??-??-??.json"), reverse=True):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                remember(data.get("items", []))
                main = data.get("main") or {}
                remember(main.get("items", []))
                for category in data.get("categories", []):
                    remember(category.get("items", []))
                    for subcategory in category.get("subcategories", []):
                        remember(subcategory.get("items", []))
            except (OSError, ValueError, TypeError):
                continue
    return known

def capture(page,meta,known_covers=None):
    url=meta["url"]
    result={k:meta[k] for k in ("id","name","url")}
    result.update({"items":[],"count":0,"expected_count":TARGET,"complete":False,"status":"incomplete","steps":0,"pages_visited":[],"missing_cover_count":0})
    try:
        goto_castbox_with_retry(page,url,timeout=45000)
        page.wait_for_timeout(6000)
        log_page_evidence(page,meta,"initial")
        if urlparse(page.url).netloc not in {"castbox.fm","www.castbox.fm"} or "country=ir" not in page.url: raise RuntimeError("Castbox Iran category page could not be verified")
        try:
            if capture_via_api(page,meta,result,known_covers):
                print("{}: Castbox public API {}/{} complete={} pages={} missing_covers={}".format(meta["name"],result["count"],TARGET,result["complete"],result["steps"],result["missing_cover_count"]),flush=True)
                return result
        except Exception as api_error:
            if "HTTP 429" in str(api_error) or "retry limit reached" in str(api_error):
                raise
            print("{}: public API pagination unavailable; falling back to public HTML: {}".format(meta["name"],api_error),flush=True)
        found={}
        visited=set()
        stable=0
        for step in range(1,MAX_STEPS+1):
            result["steps"]=step
            current=page.url
            key=page_key(current)
            if key not in visited:
                visited.add(key)
                result["pages_visited"].append(current)
            for c in cards(page):
                href=c["href"].split("#",1)[0]
                if href not in found:
                    found[href]={"rank":len(found)+1,"title":clean(c["title"]),"creator":clean(c.get("creator","")),"image":c.get("image",""),"url":href}
                else:
                    if not found[href].get("image") and c.get("image"):
                        found[href]["image"]=c["image"]
                    if not found[href].get("creator") and c.get("creator"):
                        found[href]["creator"]=clean(c["creator"])
            if len(found)>=TARGET: break
            before=len(found)
            next_href=more_podcast_href(page,meta["id"])
            if next_href:
                target_href=request_target_page_url(next_href, offset=len(found))
                candidate=target_href if target_href and page_key(target_href) not in visited else next_href
                next_key=page_key(candidate)
                if next_key not in visited:
                    print(f"{meta['name']}: following public Castbox list URL -> {candidate}",flush=True)
                    goto_castbox_with_retry(page,candidate,timeout=45000)
                    page.wait_for_timeout(4000)
                    log_page_evidence(page,meta,"target_page")
                    if urlparse(page.url).netloc not in {"castbox.fm","www.castbox.fm"} or "country=ir" not in page.url or category_id(page.url)!=str(meta["id"]):
                        raise RuntimeError(f"pagination left the requested Iran category: {page.url}")
                    after_urls={x["href"] for x in cards(page)}
                    new_count=len(after_urls-set(found))
                    if new_count:
                        stable=0
                        continue
                    if candidate!=next_href and page_key(next_href) not in visited:
                        fallback_href=request_page_url(next_href, offset=len(found)) or next_href
                        print(f"{meta['name']}: 200-item request did not advance; falling back to Castbox's original More Podcast URL -> {fallback_href}",flush=True)
                        goto_castbox_with_retry(page,fallback_href,timeout=45000)
                        page.wait_for_timeout(4000)
                        log_page_evidence(page,meta,"fallback_page")
                        if urlparse(page.url).netloc not in {"castbox.fm","www.castbox.fm"} or "country=ir" not in page.url or category_id(page.url)!=str(meta["id"]):
                            raise RuntimeError(f"fallback pagination left the requested Iran category: {page.url}")
                        fallback_urls={x["href"] for x in cards(page)}
                        if len(fallback_urls-set(found))>0:
                            stable=0
                            continue
                    print(f"{meta['name']}: public list URL yielded no new channels; stopping safely.",flush=True)
                    break
                print(f"{meta['name']}: Castbox repeated an already visited More Podcast URL ({candidate}); trying its visible control once.",flush=True)
                try:
                    link=page.locator("a[href]").filter(has_text=re.compile(r"more\s+podcast",re.I)).first
                    if link.is_visible():
                        before={x["href"] for x in cards(page)}
                        link.click(timeout=5000)
                        page.wait_for_timeout(WAIT_MS)
                        after={x["href"] for x in cards(page)}
                        if len(after-before)>0:
                            stable=0
                            continue
                except Exception:
                    pass
            if click_more_button(page):
                stable=0
                continue
            page.evaluate("""()=>{window.scrollTo(0,document.body.scrollHeight);for(const el of document.querySelectorAll('body *')){const s=getComputedStyle(el);if(/auto|scroll/.test(s.overflowY)&&el.scrollHeight>el.clientHeight+80)el.scrollTop=el.scrollHeight;}}""")
            page.wait_for_timeout(WAIT_MS)
            after=len({x["href"] for x in cards(page)})
            if after<=before: stable+=1
            else: stable=0
            if stable>=3: break
        result["items"]=list(found.values())[:TARGET]
        result["count"]=len(result["items"])
        result["complete"]=result["count"]>=TARGET
        result["status"]="complete" if result["complete"] else "incomplete"
        # Recover only missing covers from each podcast's own public channel page.
        if result["items"]:
            image_page=page.context.new_page()
            image_page.set_default_timeout(8000)
            for item in result["items"]:
                if item.get("image"): continue
                try:
                    goto_castbox_with_retry(image_page,item["url"],timeout=20000,minimum_gap=15)
                    image_page.wait_for_timeout(1500)
                    recovered=image_page.evaluate("""() => {
                      const valid=u=>{try{const x=new URL(u,location.href);return /^https?:$/.test(x.protocol)?x.href:''}catch(_){return ''}};
                      for(const sel of ['meta[property="og:image"]','meta[name="twitter:image"]','meta[property="twitter:image"]']) {
                        const el=document.querySelector(sel),u=el&&valid(el.content);if(u)return u;
                      }
                      const imgs=[...document.querySelectorAll('img')].map(x=>({u:valid(x.currentSrc||x.getAttribute('src')||x.getAttribute('data-src')||x.getAttribute('data-original')||''),w:x.naturalWidth||x.width||0,h:x.naturalHeight||x.height||0,alt:(x.alt||'').toLowerCase()})).filter(x=>x.u&&!/placeholder|avatar-default/i.test(x.u));
                      imgs.sort((a,b)=>(b.w>=60&&b.h>=60?2:0)+(b.w&&b.h&&Math.min(b.w,b.h)/Math.max(b.w,b.h)>.7?2:0)-(a.w>=60&&a.h>=60?2:0)-(a.w&&a.h&&Math.min(a.w,a.h)/Math.max(a.w,a.h)>.7?2:0));
                      return imgs.length?imgs[0].u:'';
                    }""")
                    if recovered: item["image"]=recovered
                except Exception as e:
                    print(f"cover recovery failed for {item['url']}: {e}",flush=True)
            image_page.close()
        # Preserve a verified image for the same channel if the current page omits it.
        for item in result["items"]:
            if not item.get("image") and known_covers and known_covers.get(item.get("url", "")):
                item["image"] = known_covers[item["url"]]
        result["missing_cover_count"]=sum(1 for x in result["items"] if not x.get("image"))
    except Exception as e:
        result["error"]=str(e)
        print(f"capture failed {meta['name']}: {e}",flush=True)
    print(f"{meta['name']}: {result['count']}/{TARGET} complete={result['complete']} pages={len(result['pages_visited'])} missing_covers={result['missing_cover_count']}",flush=True)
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
        main_entry={"id":"0","name":"فهرست اصلی Top Shows","url":"https://castbox.fm/categories/0?country=ir","items":d.get("items",[]),"count":d.get("count",0),"expected_count":20,"complete":len(d.get("items",[]))>=20,"missing_cover_count":sum(1 for item in d.get("items",[]) if not isinstance(item.get("image"),str) or not item.get("image","").startswith("https://")),"status":"complete" if len(d.get("items",[]))>=20 else "incomplete"}
    path=OUT/f"{date}.json"
    previous=None
    if path.exists():
        try:
            previous=json.loads(path.read_text(encoding="utf-8"))
        except (OSError,ValueError,TypeError):
            previous=None
    previous_by_id={
        str(item.get("id")):item
        for item in (previous or {}).get("categories",[])
        if isinstance(item,dict) and item.get("id") is not None
    } if (previous or {}).get("mode")=="full" else {}
    previous_complete=snapshot_is_complete(previous)
    categories=[]
    known_covers=load_known_covers()
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=["--no-sandbox"])
        context=browser.new_context(locale="fa-IR",viewport={"width":1440,"height":1000})
        page=context.new_page();page.set_default_timeout(8000);attach_network_diagnostics(page)
        for c in selected_categories:
            meta={"id":str(c["id"]),"name":c["name"],"url":c["url"]}
            saved_category=previous_by_id.get(meta["id"])
            saved_subs={str(x.get("id")):x for x in (saved_category or {}).get("subcategories",[]) if isinstance(x,dict)}
            if saved_category and entry_is_complete(saved_category) and saved_category.get("subcategory_discovery_complete",False) and int(saved_category.get("subcategory_count",0))==len(saved_category.get("subcategories",[])) and all(entry_is_complete(x) for x in saved_category.get("subcategories",[])):
                categories.append(saved_category)
                print("RESUME: {} already complete; skipping its requests.".format(meta["name"]),flush=True)
                continue
            discovery_ok=True
            discovery_error=None
            subs=None
            for discovery_attempt in range(1,4):
                try:
                    goto_castbox_with_retry(page,meta["url"],timeout=45000)
                    page.wait_for_timeout(8000 + (discovery_attempt-1)*3000)
                    subs=discover_subcategories(page,meta)
                    discovery_error=None
                    break
                except Exception as e:
                    discovery_error=e
                    print("subcategory discovery attempt {}/3 failed for {}: {}".format(discovery_attempt,meta["name"],e),flush=True)
                    if discovery_attempt<3:
                        time.sleep(60*discovery_attempt)
            if discovery_error is not None:
                discovery_ok=False
                print("discovery failed {}: {}".format(meta["name"],discovery_error),flush=True)
                subs=SEEDS.get(meta["id"],[])
                subs=[{"id":x[0],"name":x[1],"url":x[2],"items":[],"count":0,"expected_count":TARGET,"complete":False,"status":"not_captured","subcategories":[]} for x in subs]
            if mode=="pilot": subs=subs[:1] if meta["id"]=="10021" else []
            entry=capture(page,meta,known_covers)
            entry["subcategory_discovery_complete"]=discovery_ok
            entry["subcategory_count"]=len(subs)
            entry["subcategories"]=[]
            categories.append(entry)
            save_archive_checkpoint(path,date,mode,main_entry,categories,len(selected_categories),previous_complete)
            for sub in subs:
                saved_sub=saved_subs.get(str(sub.get("id")))
                if saved_sub and entry_is_complete(saved_sub):
                    entry["subcategories"].append(saved_sub)
                    print("RESUME: {} / {} already complete; skipping its requests.".format(meta["name"],sub["name"]),flush=True)
                else:
                    sub_result=capture(page,sub,known_covers)
                    entry["subcategories"].append(sub_result)
                save_archive_checkpoint(path,date,mode,main_entry,categories,len(selected_categories),previous_complete)
            print("CHECKPOINT: saved progress for {} ({} of {} top-level categories).".format(meta["name"],len(categories),len(selected_categories)),flush=True)
        browser.close()
    payload={"date":date,"mode":mode,"scope":"all_categories" if mode=="full" else "pilot_arts_business_and_arts_books","country":"ir","source":"https://castbox.fm/categories?country=ir","captured_at":datetime.now(timezone.utc).isoformat(),"main":main_entry,"categories":categories}
    current_complete=snapshot_is_complete(payload)
    if mode=="pilot" and previous_complete:
        print("PILOT SKIPPED: preserving the already complete full archive for today.",flush=True)
        return 0
    if mode=="full" and not current_complete and previous_complete:
        print("ERROR: full capture was incomplete; preserving the existing complete archive.",file=sys.stderr,flush=True)
        return 3
    path.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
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
            complete=snapshot_is_complete(x)
            snapshots.append({"date":x["date"],"category_count":len(x.get("categories",[])),"complete":complete,"status":"complete" if complete else "incomplete"})
        except Exception: pass
    (OUT/"index.json").write_text(json.dumps({"country":"ir","retention_days":30,"snapshots":snapshots},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    total=sum(c["count"]+sum(s["count"] for s in c["subcategories"]) for c in categories)
    complete=sum(1 for c in categories for x in [c]+c["subcategories"] if x.get("complete"))
    print(f"FINAL: {len(categories)} categories, {total} entries, {complete} lists complete",flush=True)
    if mode=="full" and len(categories)!=19:
        print("ERROR: full archive did not process all 19 top-level categories.",file=sys.stderr)
        return 2
    incomplete=[x for c in categories for x in [c]+c.get("subcategories",[]) if not entry_is_complete(x)]
    undiscovered=[c["name"] for c in categories if not c.get("subcategory_discovery_complete",False)]
    if incomplete or undiscovered:
        print(f"ERROR: {mode} archive remains incomplete: {len(incomplete)} ranking lists below {TARGET}; subcategory discovery failures={len(undiscovered)}.",file=sys.stderr)
        return 3
    return 0
if __name__=="__main__":raise SystemExit(main())
