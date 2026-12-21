#!/usr/bin/env python3
"""Inspect Castbox's public More Podcast link and the pagination requests it triggers."""
import json
import re
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from playwright.sync_api import sync_playwright

URL = "https://castbox.fm/categories/10021?country=ir"
MAX_NETWORK_EVENTS = 80
SENSITIVE = {"m", "n", "token", "access_token", "authorization", "signature", "sig", "key", "api_key"}


def safe_url(value):
    parsed = urlparse(value)
    query = []
    for key, values in parse_qs(parsed.query, keep_blank_values=True).items():
        for value in values:
            query.append((key, "[redacted]" if key.lower() in SENSITIVE else value))
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, urlencode(query, doseq=True), ""))


def emit(event, **data):
    print("CASTBOX_CLICK " + json.dumps({"event": event, **data}, ensure_ascii=False), flush=True)


def cards(page):
    return page.locator('a[href*="/channel/"]').evaluate_all("""els => {
      const clean=s=>(s||'').replace(/\\s+/g,' ').trim(), seen=new Set(), out=[];
      for(const a of els){const href=a.href||'',title=clean(a.innerText||a.textContent);
        if(!href.startsWith('https://castbox.fm/channel/')||!title||seen.has(href))continue;
        seen.add(href);out.push({href,title});} return out;
    }""")


def summarize(data):
    arrays = []

    def walk(value, path="$", depth=0):
        if depth > 7 or len(arrays) >= 10:
            return
        if isinstance(value, dict):
            for key, child in value.items():
                walk(child, path + "." + key, depth + 1)
        elif isinstance(value, list):
            sample = []
            for item in value[:4]:
                if isinstance(item, dict):
                    sample.append({
                        "id": item.get("cid") or item.get("channel_id") or item.get("id"),
                        "title": str(item.get("title") or item.get("name") or item.get("channel_name") or "")[:80],
                    })
            if value and any(item["id"] or item["title"] for item in sample):
                arrays.append({"path": path, "count": len(value), "sample": sample[:3]})
            for index, child in enumerate(value[:2]):
                if isinstance(child, (dict, list)):
                    walk(child, f"{path}[{index}]", depth + 1)

    walk(data)
    return {"keys": list(data.keys())[:25] if isinstance(data, dict) else [], "arrays": arrays}


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
        context = browser.new_context(locale="fa-IR", viewport={"width": 1440, "height": 1000})
        page = context.new_page()
        page.set_default_timeout(15000)
        network_count = {"n": 0}

        def relevant_request(request):
            host = urlparse(request.url).hostname or ""
            return (host == "castbox.fm" or host.endswith(".castbox.fm")) and request.resource_type in {"document", "xhr", "fetch"}

        def on_request(request):
            if not relevant_request(request) or network_count["n"] >= MAX_NETWORK_EVENTS:
                return
            network_count["n"] += 1
            query = parse_qs(urlparse(request.url).query)
            emit("request", method=request.method, url=safe_url(request.url), type=request.resource_type,
                 skip=query.get("skip", []), limit=query.get("limit", []),
                 category_id=query.get("category_id", []))

        def on_response(response):
            if not relevant_request(response.request) or network_count["n"] >= MAX_NETWORK_EVENTS:
                return
            network_count["n"] += 1
            query = parse_qs(urlparse(response.url).query)
            item = {"status": response.status, "url": safe_url(response.url),
                    "content_type": response.headers.get("content-type", ""),
                    "skip": query.get("skip", []), "limit": query.get("limit", []),
                    "category_id": query.get("category_id", [])}
            if "json" in item["content_type"].lower():
                try:
                    item["json_summary"] = summarize(response.json())
                except Exception as error:
                    item["json_error"] = str(error)[:120]
            emit("response", **item)

        page.on("request", on_request)
        page.on("response", on_response)
        emit("open", url=URL)
        first = page.goto(URL, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(3000)
        before = cards(page)
        emit("initial", status=first.status if first else None, url=safe_url(page.url),
             count=len(before), sample=before[:5])

        controls = page.locator("a,button,[role='button']").filter(has_text=re.compile(r"more\\s+podcast", re.I))
        details = []
        for index in range(min(controls.count(), 10)):
            element = controls.nth(index)
            try:
                if element.is_visible():
                    details.append(element.evaluate("""e=>({tag:e.tagName,text:(e.innerText||e.textContent||'').trim().slice(0,100),
                      href:e.href||e.getAttribute('href')||'',role:e.getAttribute('role')||''})"""))
            except Exception:
                pass
        emit("controls", count=len(details), items=details)
        if not details or not details[0].get("href"):
            browser.close()
            return 2

        more_url = details[0]["href"]
        try:
            # Trigger the actual anchor found in the rendered public page, bypassing
            # Playwright's pointer/actionability checks that timed out previously.
            controls.first.evaluate("(element) => element.click()")
            page.wait_for_timeout(6500)
            emit("dom_click_result", url=safe_url(page.url), expected_url=safe_url(more_url),
                 network_events=network_count["n"])
        except Exception as error:
            emit("dom_click_error", error=str(error)[:220])

        # If the site's anchor handler did not navigate, request the exact href
        # discovered in the page. This tests the public pagination URL, not a guessed API.
        if page.url != more_url:
            emit("direct_href_fallback", url=safe_url(more_url))
            try:
                response = page.goto(more_url, wait_until="domcontentloaded", timeout=45000)
                emit("direct_href_result", status=response.status if response else None, url=safe_url(page.url))
                page.wait_for_timeout(5000)
            except Exception as error:
                emit("direct_href_error", error=str(error)[:220])

        after = cards(page)
        old = {item["href"] for item in before}
        new = [item for item in after if item["href"] not in old]
        emit("final", url=safe_url(page.url), before_count=len(before), after_count=len(after),
             new_count=len(new), sample_new=new[:8], network_events=network_count["n"])
        browser.close()
        return 0 if len(after) > len(before) or network_count["n"] > 0 else 4


if __name__ == "__main__":
    raise SystemExit(main())
