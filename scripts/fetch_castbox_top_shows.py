#!/usr/bin/env python3
"""Archive Castbox Iran Top Shows by scrolling the public page (no private API)."""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "assets" / "data" / "castbox-top-shows"
SOURCE = "https://castbox.fm/categories/0?country=ir"
TARGET = 200
MIN_COMPLETE = TARGET
MAX_SCROLLS = 100


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def collect_cards(page):
    return page.evaluate("""() => {
      const anchors = [...document.querySelectorAll('a[href*="/channel/"]')];
      const out = [];
      const seen = new Set();
      for (const a of anchors) {
        const href = a.href || '';
        if (!href.includes('castbox.fm/channel/') || seen.has(href)) continue;
        const title = (a.innerText || a.textContent || '').trim();
        if (!title) continue;
        seen.add(href);
        let node = a;
        let chosen = a.parentElement;
        for (let i = 0; i < 7 && node.parentElement; i++) {
          node = node.parentElement;
          const txt = (node.innerText || '').trim();
          if (txt.length > 0 && txt.length < 900 && txt.includes(title)) {
            chosen = node;
            if (/^\\s*\\d{1,3}\\b/m.test(txt)) break;
          }
        }
        const text = (chosen?.innerText || title).split('\\n').map(x => x.trim()).filter(Boolean);
        const img = chosen?.querySelector('img');
        const image = img ? (img.currentSrc || img.src || img.getAttribute('data-src') || '') : '';
        out.push({href, title, text, image});
      }
      return out;
    }""") or []


def main() -> int:
    today = datetime.now(timezone.utc).date().isoformat()
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    records = {}
    scrolls = 0
    stable = 0
    previous = 0
    page_url = SOURCE

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(locale="fa-IR", viewport={"width": 1440, "height": 1000})
        page.set_default_timeout(15000)
        page.goto(SOURCE, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(4500)
        if "country=ir" not in page.url:
            browser.close()
            raise RuntimeError("Castbox page did not retain country=ir; refusing to archive another region.")

        for scrolls in range(1, MAX_SCROLLS + 1):
            cards = collect_cards(page)
            for card in cards:
                href = card.get("href", "").split("#", 1)[0]
                if not href.startswith("https://castbox.fm/channel/"):
                    continue
                title = clean(card.get("title"))
                if not title:
                    continue
                lines = [clean(x) for x in card.get("text", []) if clean(x)]
                lines = [x for x in lines if x != title and not re.fullmatch(r"\d{1,3}", x)]
                creator = next((x for x in lines if x and x.lower() not in {"more podcast", "top shows"}), "")
                records[href] = {
                    "title": title,
                    "creator": creator,
                    "image": card.get("image", ""),
                    "url": href,
                }

            count = len(records)
            if count >= MIN_COMPLETE and count == previous:
                stable += 1
            else:
                stable = 0
            if stable >= 6:
                break
            previous = count
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1800)
            page_url = page.url
        browser.close()

    items = []
    for rank, item in enumerate(list(records.values())[:TARGET], start=1):
        items.append({"rank": rank, **item})

    complete = len(items) >= MIN_COMPLETE and stable >= 6 and "country=ir" in page_url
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
        "scrolls": scrolls,
        "items": items,
    }
    (ARCHIVE / f"{today}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cutoff = datetime.now(timezone.utc).date() - timedelta(days=29)
    for old in ARCHIVE.glob("20??-??-??.json"):
        try:
            old_date = datetime.strptime(old.stem, "%Y-%m-%d").date()
            if old_date < cutoff:
                old.unlink()
        except ValueError:
            continue

    snapshots = []
    for path in sorted(ARCHIVE.glob("20??-??-??.json"), reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            snapshots.append({"date": data["date"], "count": data["count"], "complete": data["complete"], "status": data["status"]})
        except (OSError, ValueError, KeyError):
            continue
    index = {"country": "ir", "source": SOURCE, "retention_days": 30, "snapshots": snapshots}
    (ARCHIVE / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Castbox Iran Top Shows: {len(items)} records; complete={complete}; scrolls={scrolls}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
