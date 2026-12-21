#!/usr/bin/env python3
"""Inspect public Castbox top-channel API paging and record schema safely."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from playwright.sync_api import sync_playwright

CATEGORY_ID = "10021"
CATEGORY_URL = f"https://castbox.fm/categories/{CATEGORY_ID}?country=ir"
API_URL = "https://everest.castbox.fm/data/top_channels/v2"
PERMUTATION = [24, 13, 4, 19, 6, 0, 8, 21, 25, 7, 28, 1, 15, 31, 10, 9,
               17, 18, 22, 11, 27, 23, 2, 26, 12, 5, 29, 14, 20, 30, 16, 3]


def signed_url(category_id: str, country: str, skip: int, limit: int) -> str:
    params = {"category_id": category_id, "country": country, "limit": limit,
              "r": 1, "skip": skip, "web": 1}
    query = "&".join(f"{key}={params[key]}" for key in sorted(params))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    digest = hashlib.md5(f"{query}evst{stamp}".encode()).hexdigest()
    nonce = "".join(digest[index] for index in PERMUTATION)
    return f"{API_URL}?{query}&m={stamp}&n={nonce}"


def main():
    seen = set()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
        context = browser.new_context(
            locale="fa-IR",
            user_agent=("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
        )
        page = context.new_page()
        response = page.goto(CATEGORY_URL, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(2000)
        print("CASTBOX_API_PROBE " + json.dumps({
            "event": "public_page", "status": response.status if response else None,
        }), flush=True)

        for offset in (0, 70, 140):
            try:
                result = context.request.get(
                    signed_url(CATEGORY_ID, "ir", offset, 70),
                    headers={"Referer": CATEGORY_URL,
                             "Accept": "application/json, text/plain, */*",
                             "Origin": "https://castbox.fm"},
                    timeout=30000,
                )
                record = {"event": "api_response", "offset": offset,
                          "status": result.status,
                          "content_type": result.headers.get("content-type", "")}
                if "json" in record["content_type"].lower():
                    payload = result.json()
                    data = payload.get("data") if isinstance(payload, dict) else None
                    listing = data.get("list") if isinstance(data, dict) else None
                    record["code"] = payload.get("code") if isinstance(payload, dict) else None
                    if isinstance(listing, list):
                        record["list_count"] = len(listing)
                        record["item_keys"] = sorted(list(listing[0].keys())) if listing and isinstance(listing[0], dict) else []
                        record["sample"] = []
                        for item in listing[:3]:
                            if not isinstance(item, dict):
                                continue
                            cid = str(item.get("cid") or item.get("channel_id") or item.get("id") or "")
                            seen.add(cid)
                            record["sample"].append({
                                "id": cid,
                                "title": str(item.get("title") or item.get("name") or "")[:90],
                                "author": str(item.get("author") or item.get("author_name") or "")[:80],
                                "cover": str(item.get("big_cover_url") or item.get("cover_url") or item.get("small_cover_url") or "")[:240],
                                "url_fields": {k: str(v)[:180] for k, v in item.items()
                                               if "url" in k.lower() and isinstance(v, str)},
                            })
                else:
                    record["body_preview"] = result.text()[:160].replace("\\n", " ")
                print("CASTBOX_API_PROBE " + json.dumps(record, ensure_ascii=False), flush=True)
            except Exception as error:
                print("CASTBOX_API_PROBE " + json.dumps({
                    "event": "api_error", "offset": offset,
                    "error": str(error)[:180],
                }), flush=True)
        print("CASTBOX_API_PROBE " + json.dumps({"event": "unique_ids_in_samples", "count": len(seen)}), flush=True)
        browser.close()


if __name__ == "__main__":
    main()
