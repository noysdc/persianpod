#!/usr/bin/env python3
"""Archive the 20-item public Castbox Iran Top Shows landing list."""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "assets" / "data" / "castbox-top-shows"
SOURCE = "https://castbox.fm/categories/0?country=ir"
TARGET = 20
MAX_STEPS = 12
STABLE_STEPS = 2
WAIT_MS = 1200


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def collect_cards(page):
    return page.evaluate("""() => {
      const clean=v=>(v||'').replace(/\s+/g,' ').trim();
      const abs=v=>{try{const u=new URL(v,location.href);return /^https?:$/.test(u.protocol)?u.href:''}catch(_){return ''}};
      const srcset=v=>{if(!v)return '';const p=v.split(',').map(x=>{const z=x.trim().split(/\s+/),d=z[1]||'1x',n=parseFloat(d)||1;return {u:z[0],s:d.endsWith('w')?n:n*1000}}).filter(x=>x.u).sort((x,y)=>y.s-x.s);return p.length?p[0].u:''};
      const image=node=>{
        if(!node)return '';
        const imgs=[...node.querySelectorAll('img')].map(x=>{
          const u=abs(x.currentSrc||x.getAttribute('src')||x.getAttribute('data-src')||x.getAttribute('data-original')||x.getAttribute('data-lazy-src')||x.getAttribute('data-lazy')||srcset(x.getAttribute('srcset')));
          if(!u||/placeholder|avatar-default|logo-default/i.test(u))return null;
          const w=x.naturalWidth||x.width||0,h=x.naturalHeight||x.height||0,r=w&&h?Math.min(w,h)/Math.max(w,h):0,m=((x.alt||'')+' '+(x.className||'')).toLowerCase();
          let score=(/cover|podcast|channel|artwork/.test(m)?5:0)+(r>.75?3:0)+(w>=60&&h>=60?2:0)+(x.closest('a[href*="/channel/"]')?2:0)-(x.closest('a[href*="/episode/"]')?5:0);
          return {u,score};
        }).filter(Boolean).sort((a,b)=>b.score-a.score);
        if(imgs.length)return imgs[0].u;
        for(const el of [node,...node.querySelectorAll('*')]){const m=(getComputedStyle(el).backgroundImage||'').match(/url\(["']?(.*?)["']?\)/i);if(m){const u=abs(m[1]);if(u&&!/placeholder|avatar-default/i.test(u))return u;}}
        return '';
      };
      const out=[],seen=new Set(),sel='a[href*="/channel/"]';
      for(const a of document.querySelectorAll(sel)){
        const href=abs(a.href||a.getAttribute('href')||''),title=clean(a.innerText||a.textContent||'');
        if(!href||!href.startsWith('https://castbox.fm/channel/')||!title||seen.has(href))continue;
        seen.add(href);let best=a.parentElement,imgNode=null,probe=a;
        for(let d=0;d<9&&probe;d++,probe=probe.parentElement){const links=[...probe.querySelectorAll(sel)].filter(x=>abs(x.href||x.getAttribute('href')||'').startsWith('https://castbox.fm/channel/'));if(links.length!==1)continue;if(!best)best=probe;if(image(probe)){best=probe;imgNode=probe;break;}}
        const card=imgNode||best||a.parentElement||a,lines=clean(card.innerText||title).split('\n').map(clean).filter(Boolean);
        out.push({href,title,lines,image:image(card)});
      }return out;
    }""") or []

def click_more(page) -> bool:
    """Click Castbox's visible More Podcast control only when it loads a new batch."""
    try:
        candidates = page.locator("a, button, [role='button']").filter(
            has_text=re.compile(r"more\s+podcast", re.I)
        )
        for index in range(min(candidates.count(), 4)):
            item = candidates.nth(index)
            if not item.is_visible():
                continue
            href = item.get_attribute("href") or ""
            if href:
                parsed = urlparse(href)
                if parsed.netloc and parsed.netloc not in {"castbox.fm", "www.castbox.fm"}:
                    continue
                if parsed.path and parsed.path != "/categories/0":
                    continue
            before_count = page.locator('a[href*="/channel/"]').count()
            before_url = page.url
            item.scroll_into_view_if_needed(timeout=2500)
            item.click(timeout=5000)
            try:
                page.wait_for_function(
                    """({before, oldUrl}) =>
                      document.querySelectorAll('a[href*="/channel/"]').length > before ||
                      location.href !== oldUrl""",
                    arg={"before": before_count, "oldUrl": before_url},
                    timeout=5000,
                )
            except PlaywrightTimeoutError:
                return False
            page.wait_for_timeout(WAIT_MS)
            return True
    except Exception:
        return False
    return False

def advance_scroll(page) -> None:
    # Castbox may place the list in an internal scroll container rather than
    # the document. Advance all substantial scrollable containers safely.
    page.evaluate("""() => {
      const nodes = [...document.querySelectorAll('body, body *')];
      for (const el of nodes) {
        const s = getComputedStyle(el);
        const canScroll = /(auto|scroll)/.test(s.overflowY) &&
          el.scrollHeight > el.clientHeight + 80;
        if (canScroll) el.scrollTop = el.scrollHeight;
      }
      window.scrollTo(0, document.body.scrollHeight);
    }""")



def load_known_covers() -> dict[str, str]:
    """Reuse a previously verified cover for the exact same public channel URL."""
    known: dict[str, str] = {}
    for path in sorted(ARCHIVE.glob("20??-??-??.json"), reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            for item in data.get("items", []):
                url, image = item.get("url"), item.get("image")
                if url and image and url not in known:
                    known[url] = image
        except (OSError, ValueError, TypeError):
            continue
    return known

def main() -> int:
    today = datetime.now(timezone.utc).date().isoformat()
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    records: dict[str, dict] = {}
    known_covers = load_known_covers()
    stable = 0
    previous = 0
    steps = 0
    page_url = SOURCE
    actions = {"load_more_clicks": 0, "scrolls": 0}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        context = browser.new_context(
            locale="fa-IR",
            viewport={"width": 1440, "height": 1000},
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
        )
        page = context.new_page()
        page.set_default_timeout(15000)
        page.goto(SOURCE, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(5000)
        if "castbox.fm" not in urlparse(page.url).netloc or "country=ir" not in page.url:
            browser.close()
            raise RuntimeError(
                f"Castbox did not retain the Iran country filter (landed on {page.url!r}); refusing to archive another region."
            )

        for steps in range(1, MAX_STEPS + 1):
            page_url = page.url
            for card in collect_cards(page):
                href = card.get("href", "").split("#", 1)[0]
                title = clean(card.get("title", ""))
                if not href.startswith("https://castbox.fm/channel/") or not title:
                    continue
                lines = [clean(x) for x in card.get("lines", []) if clean(x)]
                creator = next(
                    (x for x in lines if x != title and not re.fullmatch(r"\d{1,3}", x)
                     and x.lower() not in {"more podcast", "top shows"}),
                    "",
                )
                if href not in records:
                    records[href] = {
                        "title": title,
                        "creator": creator,
                        "image": card.get("image", ""),
                        "url": href,
                    }
                else:
                    if not records[href].get("image") and card.get("image"):
                        records[href]["image"] = card["image"]
                    if not records[href].get("creator") and creator:
                        records[href]["creator"] = creator

            count = len(records)
            print(
                f"Step {steps:03d}: unique={count}; url={page.url}; "
                f"more_clicks={actions['load_more_clicks']}; scrolls={actions['scrolls']}",
                flush=True,
            )
            if count >= TARGET:
                break
            else:
                stable = 0

            grew = count > previous
            previous = count
            advance_scroll(page)
            actions["scrolls"] += 1
            page.wait_for_timeout(WAIT_MS if grew else WAIT_MS * 2)
            stable = stable + 1 if not grew else 0
            if stable >= STABLE_STEPS:
                break

        # Recover missing covers from the matching public channel page.
        if records:
            image_page = context.new_page()
            image_page.set_default_timeout(8000)
            for item in records.values():
                if item.get("image"):
                    continue
                try:
                    image_page.goto(item["url"], wait_until="domcontentloaded", timeout=20000)
                    image_page.wait_for_timeout(350)
                    recovered = image_page.evaluate("""() => {
                      const valid=u=>{try{const x=new URL(u,location.href);return /^https?:$/.test(x.protocol)?x.href:''}catch(_){return ''}};
                      for(const sel of ['meta[property="og:image"]','meta[name="twitter:image"]','meta[property="twitter:image"]']){
                        const el=document.querySelector(sel),u=el&&valid(el.content);if(u)return u;
                      }
                      const imgs=[...document.querySelectorAll('img')].map(x=>({u:valid(x.currentSrc||x.getAttribute('src')||x.getAttribute('data-src')||x.getAttribute('data-original')||''),w:x.naturalWidth||x.width||0,h:x.naturalHeight||x.height||0})).filter(x=>x.u&&!/placeholder|avatar-default/i.test(x.u));
                      imgs.sort((a,b)=>(b.w>=60&&b.h>=60?2:0)+(b.w&&b.h&&Math.min(b.w,b.h)/Math.max(b.w,b.h)>.7?2:0)-(a.w>=60&&a.h>=60?2:0)-(a.w&&a.h&&Math.min(a.w,a.h)/Math.max(a.w,a.h)>.7?2:0));
                      return imgs.length?imgs[0].u:'';
                    }""")
                    if recovered:
                        item["image"] = recovered
                except Exception as exc:
                    print(f"cover recovery failed for {item['url']}: {exc}", flush=True)
            image_page.close()

        # If Castbox omits an image in the current HTML, retain the last known
        # cover for that exact channel URL instead of publishing an empty one.
        for item in records.values():
            if not item.get("image") and known_covers.get(item.get("url", "")):
                item["image"] = known_covers[item["url"]]

        browser.close()

    items = [{"rank": rank, **item} for rank, item in enumerate(list(records.values())[:TARGET], start=1)]
    complete = len(items) == TARGET and "country=ir" in page_url

    payload = {
        "date": today,
        "country": "ir",
        "country_name": "ایران",
        "source": SOURCE,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "count": len(items),
        "expected_count": TARGET,
        "missing_cover_count": sum(1 for item in items if not item.get("image")),
        "complete": complete,
        "status": "complete" if complete else "incomplete",
        "steps": steps,
        "scrolls": actions["scrolls"],
        "load_more_clicks": actions["load_more_clicks"],
        "items": items,
    }

    daily_path = ARCHIVE / f"{today}.json"
    # Never replace a verified complete daily snapshot with a later partial run.
    if daily_path.exists():
        try:
            old = json.loads(daily_path.read_text(encoding="utf-8"))
            if old.get("complete") is True and not complete:
                payload = old
                print("Preserved the already-complete snapshot; this run was incomplete.", flush=True)
        except (OSError, ValueError):
            pass
    daily_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cutoff = datetime.now(timezone.utc).date() - timedelta(days=29)
    for old_path in ARCHIVE.glob("20??-??-??.json"):
        try:
            old_date = datetime.strptime(old_path.stem, "%Y-%m-%d").date()
            if old_date < cutoff:
                old_path.unlink()
        except ValueError:
            continue

    snapshots = []
    for path in sorted(ARCHIVE.glob("20??-??-??.json"), reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            snapshots.append({
                "date": data["date"],
                "count": data["count"],
                "complete": data["complete"],
                "status": data["status"],
            })
        except (OSError, ValueError, KeyError):
            continue
    index = {
        "country": "ir",
        "source": SOURCE,
        "retention_days": 30,
        "snapshots": snapshots,
    }
    (ARCHIVE / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        f"FINAL: {payload['count']}/{TARGET} Top Shows records; complete={payload['complete']}; "
        f"steps={steps}; scrolls={actions['scrolls']}; missing_covers={sum(1 for x in items if not x.get('image'))}",
        flush=True,
    )
    # Fail the workflow when the daily target was not actually achieved.
    if not payload.get("complete"):
        print(f"ERROR: did not capture all {TARGET} Iran Top Shows; snapshot remains marked incomplete.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
