#!/usr/bin/env python3
"""Archive the public Castbox Iran Top Shows page, including its load-more list."""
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
TARGET = 200
MAX_STEPS = 140
STABLE_STEPS = 8
WAIT_MS = 1600


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def collect_cards(page):
    return page.evaluate("""() => {
      const anchors = [...document.querySelectorAll('a[href*="/channel/"]')];
      const out = [];
      const seen = new Set();
      for (const a of anchors) {
        const href = a.href || '';
        if (!href.startsWith('https://castbox.fm/channel/') || seen.has(href)) continue;
        const title = (a.innerText || a.textContent || '').trim();
        if (!title) continue;
        seen.add(href);
        let node = a;
        let chosen = a.parentElement;
        for (let i = 0; i < 8 && node.parentElement; i++) {
          node = node.parentElement;
          const txt = (node.innerText || '').trim();
          if (txt.length > 0 && txt.length < 1200 && txt.includes(title)) {
            chosen = node;
            if (/^\\s*\\d{1,3}\\b/m.test(txt)) break;
          }
        }
        const lines = (chosen?.innerText || title).split('\\n').map(x => x.trim()).filter(Boolean);
        // Castbox may lazy-load covers or paint them as CSS backgrounds.
        // Search the selected card and its nearby ancestors instead of relying
        // on one img.src value, which can be empty before lazy loading.
        let image = '';
        let probe = a;
        for (let depth = 0; depth < 9 && probe; depth++, probe = probe.parentElement) {
          const imgs = [...probe.querySelectorAll('img')];
          const img = imgs.find(el => {
            const raw = el.currentSrc || el.getAttribute('src') ||
              el.getAttribute('data-src') || el.getAttribute('data-original') ||
              el.getAttribute('data-lazy-src') || el.getAttribute('srcset');
            return raw && !/^(data:|about:)/i.test(raw);
          });
          if (img) {
            image = img.currentSrc || img.getAttribute('src') ||
              img.getAttribute('data-src') || img.getAttribute('data-original') ||
              img.getAttribute('data-lazy-src') || '';
            if (image && image.includes(',')) image = image.split(',')[0].trim().split(' ')[0];
            if (image) break;
          }
          const bg = [...probe.querySelectorAll('*')].map(el =>
            getComputedStyle(el).backgroundImage
          ).find(value => value && value !== 'none' && /url\\(/i.test(value));
          if (!image && bg) {
            const match = bg.match(/url\\(["']?(.*?)["']?\\)/i);
            if (match) { image = match[1]; break; }
          }
        }
        out.push({href, title, lines, image});
      }
      return out;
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


def main() -> int:
    today = datetime.now(timezone.utc).date().isoformat()
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    records: dict[str, dict] = {}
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
                records.setdefault(href, {
                    "title": title,
                    "creator": creator,
                    "image": card.get("image", ""),
                    "url": href,
                })

            count = len(records)
            print(
                f"Step {steps:03d}: unique={count}; url={page.url}; "
                f"more_clicks={actions['load_more_clicks']}; scrolls={actions['scrolls']}",
                flush=True,
            )
            if count >= TARGET:
                if count == previous:
                    stable += 1
                else:
                    stable = 0
                if stable >= STABLE_STEPS:
                    break
            else:
                stable = 0

            grew = count > previous
            previous = count

            # Prefer Castbox's own "More Podcast" control when present. It is
            # part of the public page UI and may fetch another batch without
            # changing the document scroll height.
            clicked = click_more(page)
            if clicked:
                actions["load_more_clicks"] += 1
                continue

            advance_scroll(page)
            actions["scrolls"] += 1
            page.wait_for_timeout(WAIT_MS if grew else WAIT_MS * 2)

        browser.close()

    items = [{"rank": rank, **item} for rank, item in enumerate(list(records.values())[:TARGET], start=1)]
    complete = len(items) == TARGET and stable >= STABLE_STEPS and "country=ir" in page_url

    payload = {
        "date": today,
        "country": "ir",
        "country_name": "ایران",
        "source": SOURCE,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "count": len(items),
        "expected_count": TARGET,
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
        f"FINAL: {payload['count']} records; complete={payload['complete']}; "
        f"steps={steps}; scrolls={actions['scrolls']}; "
        f"load_more_clicks={actions['load_more_clicks']}",
        flush=True,
    )
    # Fail the workflow when the daily target was not actually achieved.
    if not payload.get("complete"):
        print("ERROR: did not capture all 200 Iran Top Shows; snapshot remains marked incomplete.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
