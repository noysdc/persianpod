#!/usr/bin/env python3
"""Probe Castbox's public, nonce-signed top-channel ranking endpoint.

This is a diagnostic only: it reads public category rankings and never logs
cookies, request headers, full response bodies, or nonce values.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright

CATEGORY_ID = "10021"
CATEGORY_URL = f"https://castbox.fm/categories/{CATEGORY_ID}?country=ir"
API_URL = "https://everest.castbox.fm/data/top_channels/v2"
PERMUTATION = [24, 13, 4, 19, 6, 0, 8, 21, 25, 7, 28, 1, 15, 31, 10, 9,
               17, 18, 22, 11, 27, 23, 2, 26, 12, 5, 29, 14, 20, 30, 16, 3]


def signed_url(category_id: str, country: str, skip: int, limit: int) -> str:
    params = {
        "category_id": category_id,
        "country": country,
        "limit": limit,
        "r": 1,
        "skip": skip,
        "web": 1,
    }
    query = "&".join(f"{key}={params[key]}" for key in sorted(params))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    digest = hashlib.md5(f"{query}evst{stamp}".encode()).hexdigest()
    nonce = "".join(digest[index] for index in PERMUTATION)
    return f"{API_URL}?{query}&m={stamp}&n={nonce}"


def summarize(payload):
    if not isinstance(payload, dict):
        return {"type": type(payload).__name__}
    data = payload.get("data")
    if not isinstance(data, dict):
        return {"keys": list(payload)[:25], "data_type": type(data).__name__}
    listing = data.get("list")
    if not isinstance(listing, list):
        return {"keys": list(payload)[:25], "data_keys": list(data)[:25],
                "list_type": type(listing).__name__}
    sample = []
    for item in listing[:5]:
        if isinstance(item, dict):
            sample.append({
                "id": item.get("cid") or item.get("channel_id") or item.get("id"),
                "title": str(item.get("title") or item.get("name") or "")[:90],
                "has_cover": bool(item.get("big_cover_url") or item.get("cover_url")
                                  or item.get("image")),
            })
    return {"keys": list(payload)[:25], "data_keys": list(data)[:25],
            "list_count": len(listing), "sample": sample,
            "total": data.get("total") or data.get("count")}


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
        context = browser.new_context(
            locale="fa-IR",
            user_agent=("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
        )
        page = context.new_page()
        response = page.goto(CATEGORY_URL, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(2500)
        print("CASTBOX_API_PROBE " + json.dumps({
            "event": "public_page", "status": response.status if response else None,
            "url": CATEGORY_URL,
        }), flush=True)

        for offset in (0, 20):
            url = signed_url(CATEGORY_ID, "ir", offset, 70)
            try:
                result = context.request.get(
                    url,
                    headers={
                        "Referer": CATEGORY_URL,
                        "Accept": "application/json, text/plain, */*",
                        "Origin": "https://castbox.fm",
                    },
                    timeout=30000,
                )
                content_type = result.headers.get("content-type", "")
                record = {"event": "api_response", "offset": offset,
                          "status": result.status, "content_type": content_type}
                if "json" in content_type.lower():
                    try:
                        record["summary"] = summarize(result.json())
                    except Exception as error:
                        record["json_error"] = str(error)[:120]
                else:
                    record["body_preview"] = result.text()[:180].replace("\\n", " ")
                print("CASTBOX_API_PROBE " + json.dumps(record, ensure_ascii=False), flush=True)
            except Exception as error:
                print("CASTBOX_API_PROBE " + json.dumps({
                    "event": "api_error", "offset": offset,
                    "error": str(error)[:180],
                }), flush=True)
        browser.close()


if __name__ == "__main__":
    main()
