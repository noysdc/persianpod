#!/usr/bin/env python3
"""به‌روزرسانی فصلی و تدریجیِ بخش خودکار صفحه‌ی پادکست‌ها (PersianPod).

اصل کار:
  ۱) هر ~۹۰ روز یک «چرخه» شروع می‌شود و همه‌ی فایل‌های _podcasts/*.md در یک صف قرار می‌گیرند.
  ۲) هر اجرای روزانه فقط چند پادکست از سر صف برمی‌دارد (سقف Gemini و سقف فید).
  ۳) برای هر پادکست: RSS خودش خوانده می‌شود؛ اگر نسبت به دفعه‌ی قبل تغییری نکرده بود، Gemini صدا زده نمی‌شود.
  ۴) خروجی Gemini فقط وقتی نوشته می‌شود که همه‌ی شواهدش عیناً در RSS باشد.
  ۵) فقط بین دو نشانگر <!-- auto-profile:start --> و <!-- auto-profile:end --> نوشته می‌شود.
     Front Matter و همه‌ی متن‌های دیگر صفحه (از جمله متن دستی) هرگز تغییر نمی‌کنند.

آمار (episode_count، status، تازه‌ترین قسمت‌ها) کار update_rss.py است و اینجا دست نمی‌خورد.
فقط با کتابخانه‌ی استاندارد پایتون + PyYAML.
"""
import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from email.utils import parsedate_to_datetime
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import update_rss as rss  # فقط fetch و parse_xml؛ دریافت‌کننده‌ی موازی ساخته نمی‌شود

ROOT = Path(__file__).resolve().parent.parent
PODS = ROOT / "_podcasts"
STATE = ROOT / "_data" / "refresh_state.json"
REPORT = ROOT / "refresh-report.md"

BEGIN = "<!-- auto-profile:start -->"
END = "<!-- auto-profile:end -->"
ZW = "\u200c"
HEADINGS = [
    f"درباره{ZW}ی این پادکست",
    f"موضوعات و فضای برنامه",
    f"از قسمت{ZW}های اخیر",
]
FM = re.compile(r"^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", re.S)
LINKS_HEADING = re.compile(r"^## لینک.{0,2}های مرتبط", re.M)
CREDIT_LINE = re.compile(r"^> این صفحه بر اساس", re.M)
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")

MIN_SOURCE_CHARS = 200      # کمتر از این، متن کافی برای نوشتن چیزی نیست
MAX_EPISODES = 10
EP_DESC_CHARS = 500
CHANNEL_DESC_CHARS = 2500
BODY_CONTEXT_CHARS = 1500
MAX_ATTEMPTS = 2            # فید خراب در همین چرخه حداکثر دو بار امتحان می‌شود


class QuotaExceeded(Exception):
    """سقف Gemini تمام شد؛ اجرا همان‌جا متوقف می‌شود."""


class GeminiFatal(Exception):
    """خطای دائمی (کلید نامعتبر و…)؛ ادامه فایده ندارد."""


# ----------------------------------------------------------------------------- ابزارهای متن

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def norm(text):
    """متن را برای مقایسه‌ی شاهد یکدست می‌کند (ی/ک عربی، نیم‌فاصله، ارقام، نشانه‌گذاری)."""
    s = unicodedata.normalize("NFKC", text or "")
    s = s.replace("ي", "ی").replace("ك", "ک").replace("ـ", "").replace(ZW, " ")
    s = re.sub(r"[\u064b-\u065f\u0670]", "", s).translate(_DIGITS).lower()
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def strip_html(raw, limit=None):
    s = html.unescape(raw or "")
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"https?://\S+", " ", s)           # آدرس‌ها به مدل نمی‌رسند
    s = re.sub(r"\S+@\S+\.\S+", " ", s)           # ایمیل‌ها هم نه
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s).strip()
    if limit and len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0] + "…"
    return s


def sha(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def stamp(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    return now.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso(s):
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


# ----------------------------------------------------------------------------- فایل صفحه

def parse_page(path):
    with open(path, encoding="utf-8", newline="") as f:      # پایان خط‌های فایل (CRLF/LF) عیناً حفظ شود
        raw = f.read()
    m = FM.match(raw)
    if not m:
        return None
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except Exception:
        return None
    if not isinstance(meta, dict):
        return None
    return raw, meta, raw[m.end():], m.end()


def block_span(body):
    a = body.find(BEGIN)
    b = body.find(END, a + 1) if a != -1 else -1
    if a == -1 or b == -1:
        return None
    return a, b + len(END)


def current_block(body):
    span = block_span(body)
    return body[span[0]:span[1]] if span else None


def build_block(sections):
    lines = [BEGIN]
    for s in sections:
        lines += [f"## {s['heading']}", "", s["text"].strip(), ""]
    lines.append(END)
    return "\n".join(lines)


def apply_block(body, block):
    """بلوک را جایگزین/اضافه می‌کند؛ هیچ بخش دیگری از متن لمس نمی‌شود."""
    nl = "\r\n" if "\r\n" in body else "\n"
    block = block.replace("\n", nl)
    span = block_span(body)
    if span:
        return body[:span[0]] + block + body[span[1]:]
    m = LINKS_HEADING.search(body) or None
    if m is None:
        m = CREDIT_LINE.search(body)
    if m:
        head, tail = body[:m.start()], body[m.start():]
        head = head.rstrip() + nl + nl
        return head + block + nl + nl + tail
    return body.rstrip() + nl + nl + block + nl


def without_block(body):
    span = block_span(body)
    return body if not span else body[:span[0]] + body[span[1]:]


# ----------------------------------------------------------------------------- خواندن RSS

def fetch_feed(url):
    return rss.parse_xml(rss.fetch(url))


def _date(text):
    try:
        d = parsedate_to_datetime((text or "").strip())
        return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)
    except Exception:
        return None


def extract(root):
    """فقط متن عمومی: بدون enclosure، بدون ایمیل مالک، بدون آدرس."""
    ch = root.find("channel")
    if ch is None:
        raise ValueError("RSS بدون channel")
    desc = strip_html(ch.findtext("description") or "", CHANNEL_DESC_CHARS)
    summary = strip_html(ch.findtext(f"{ITUNES}summary") or "", CHANNEL_DESC_CHARS)
    info = {
        "title": strip_html(ch.findtext("title") or "", 200),
        "description": desc,
        "summary": summary if norm(summary) != norm(desc) else "",
        "subtitle": strip_html(ch.findtext(f"{ITUNES}subtitle") or "", 300),
        "author": strip_html(ch.findtext(f"{ITUNES}author") or "", 120),
        "language": (ch.findtext("language") or "").strip()[:12],
        "categories": sorted({(c.get("text") or "").strip() for c in ch.iter(f"{ITUNES}category") if c.get("text")})[:5],
    }
    items = []
    for i, it in enumerate(root.iter("item")):
        d = _date(it.findtext("pubDate"))
        text = strip_html(it.findtext("description") or it.findtext(f"{ITUNES}summary") or "", EP_DESC_CHARS)
        items.append({
            "order": i,
            "date": d,
            "title": strip_html(it.findtext("title") or "", 200),
            "text": text,
        })
    dated = [x for x in items if x["date"]]
    items.sort(key=lambda x: (x["date"] or dt.datetime.min.replace(tzinfo=dt.timezone.utc)) if dated else -x["order"],
               reverse=True)
    recent = items[:MAX_EPISODES]
    for x in recent:
        x["date"] = x["date"].date().isoformat() if x["date"] else ""
    info["episode_total"] = len(items)
    info["recent"] = [{k: x[k] for k in ("date", "title", "text")} for x in recent if x["title"]]
    return info


def source_text(info):
    parts = [info["title"], info["description"], info["summary"], info["subtitle"]]
    for e in info["recent"]:
        parts += [e["title"], e["text"]]
    return "\n".join(p for p in parts if p)


def fingerprint(info):
    return sha(json.dumps({
        "t": info["title"], "d": info["description"], "s": info["summary"],
        "n": info["episode_total"], "r": [e["title"] for e in info["recent"]],
    }, ensure_ascii=False, sort_keys=True))


# ----------------------------------------------------------------------------- Gemini

def build_prompt(info, meta, body):
    recent = "\n".join(
        f"- [{e['date']}] {e['title']}" + (f" — {e['text']}" if e["text"] else "")
        for e in info["recent"])
    status = str(meta.get("status") or "")
    last = str(meta.get("last_episode_date") or "")
    existing = strip_html(without_block(body), BODY_CONTEXT_CHARS)
    return f"""تو ویراستار فهرست پادکست‌های فارسی «پرشین‌پاد» هستی. فقط از «داده‌های RSS» زیر استفاده کن؛ هیچ چیزی از خودت یا از دانسته‌های قبلی‌ات اضافه نکن.

وظیفه: برای صفحه‌ی این پادکست حداکثر ۳ بخش متنی کوتاه، روایی و روان بنویس.
عنوان هر بخش باید دقیقاً یکی از این‌ها باشد:
1. {HEADINGS[0]} — معرفی کلی برنامه و رویکرد آن
2. {HEADINGS[1]} — موضوعات تکرارشونده و حال‌وهوای برنامه (فقط اگر از چند قسمت یا توضیح کانال معلوم است)
3. {HEADINGS[2]} — جمع‌بندی موضوع قسمت‌های اخیر (فقط اگر دست‌کم ۳ قسمت با عنوان داریم)

قواعد سخت:
- لحن سوم‌شخص، نثر روایی؛ بدون فهرست، بدون عنوان داخل متن، بدون مارک‌داون.
- هر بخش ۲ تا ۴ جمله (حدود ۲۰۰ تا ۷۰۰ نویسه). اعداد با رقم انگلیسی.
- هیچ آدرس اینترنتی، ایمیل، شماره‌ی تماس، کد تخفیف یا تبلیغ ننویس.
- ادعای کیفیت، محبوبیت، رتبه یا جایزه نکن مگر عیناً در داده باشد.
- متن فعلی صفحه را تکرار یا کپی نکن؛ فقط اطلاعات تازه و مفید اضافه کن.
- برای هر بخش، «quotes» را بساز: ۱ تا ۳ عبارت کوتاه (۴ تا ۲۵ کلمه) که عیناً و بدون تغییر از داده‌های RSS کپی شده و ادعای همان بخش را پشتیبانی می‌کند.
- اگر داده برای یک بخش کافی نیست، آن بخش را ننویس. اگر برای هیچ بخشی کافی نیست: {{"sections": []}}

وضعیت پادکست در سایت: {status or 'نامشخص'}؛ تاریخ آخرین قسمت: {last or 'نامشخص'}؛ تعداد قسمت‌ها در فید: {info['episode_total']}.
اگر پادکست متوقف است، درباره‌ی برنامه به زمان گذشته بنویس.

خروجی فقط JSON معتبر با این شکل:
{{"sections": [{{"heading": "...", "text": "...", "quotes": ["...", "..."]}}]}}

=== متن فعلی صفحه (برای تکرار نکردن) ===
{existing or '(خالی)'}

=== داده‌های RSS: کانال ===
عنوان: {info['title']}
سازنده: {info['author']}
توضیح: {info['description']}
{('خلاصه‌ی iTunes: ' + info['summary']) if info['summary'] else ''}
{('زیرعنوان: ' + info['subtitle']) if info['subtitle'] else ''}
دسته‌بندی‌ها: {', '.join(info['categories'])}

=== داده‌های RSS: قسمت‌های اخیر ===
{recent or '(ندارد)'}
"""


def gemini_call(prompt, key, model=MODEL, timeout=90):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
    }).encode("utf-8")
    last = None
    for attempt in range(3):
        req = urllib.request.Request(url, data=body, headers={
            "Content-Type": "application/json", "x-goog-api-key": key})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
            return json.loads(text)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                if attempt == 0:          # شاید سقف دقیقه‌ای باشد؛ یک بار صبر می‌کنیم
                    time.sleep(30)
                    continue
                raise QuotaExceeded("HTTP 429")
            if e.code in (400, 401, 403, 404):
                raise GeminiFatal(f"HTTP {e.code}")
            last = f"HTTP {e.code}"
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError) as e:
            last = f"{type(e).__name__}: {e}"
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(last or "Gemini failed")


# ----------------------------------------------------------------------------- اعتبارسنجی

def _shingles(text, n=4):
    w = norm(text).split()
    return {" ".join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def validate(sections, src_norm, body_norm):
    ok, reasons, seen = [], [], set()
    if not isinstance(sections, list):
        return [], ["ساختار خروجی نامعتبر"]
    for s in sections[:3]:
        if not isinstance(s, dict):
            reasons.append("بخش نامعتبر")
            continue
        h = s.get("heading")
        t = re.sub(r"[ \t]+", " ", (s.get("text") or "").strip())
        q = s.get("quotes") if isinstance(s.get("quotes"), list) else []
        if h not in HEADINGS or h in seen:
            reasons.append(f"عنوان غیرمجاز: {h}")
            continue
        if not 80 <= len(t) <= 900:
            reasons.append(f"طول نامناسب ({len(t)}) در «{h}»")
            continue
        if re.search(r"https?://|www\.|\S+@\S+|\d{9,}", t):
            reasons.append(f"آدرس/ایمیل/شماره در «{h}»")
            continue
        if re.search(r"(^|\n)\s*(#|[-*>•]|\d+[.)])\s|[<>|`]", t) or "\n" in t.strip():
            reasons.append(f"ساختار مارک‌داون در «{h}»")
            continue
        good = [x for x in q if isinstance(x, str) and len(norm(x)) >= 15 and norm(x) in src_norm]
        if not good:
            reasons.append(f"بدون شاهد در RSS: «{h}»")
            continue
        sh = _shingles(t)
        if sh and len(sh & _shingles(body_norm)) / len(sh) > 0.5:
            reasons.append(f"کپی از متن فعلی صفحه: «{h}»")
            continue
        seen.add(h)
        ok.append({"heading": h, "text": t, "quotes": good[:3]})
    return ok, reasons


# ----------------------------------------------------------------------------- صف و وضعیت

def load_state():
    try:
        st = json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        st = {}
    st.setdefault("cycle", {})
    st.setdefault("queue", [])
    st.setdefault("podcasts", {})
    return st


def save_state(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def plan(st, pages, now, interval_days, force_new=False):
    """صف را به‌روز می‌کند. pages: {slug: (has_block, body_len)}"""
    q, known = st["queue"], st["podcasts"]
    q[:] = [s for s in q if s in pages]
    started = parse_iso(st["cycle"].get("started", ""))
    due = started is None or (now - started).days >= interval_days
    if not q and (force_new or due):
        order = sorted(pages, key=lambda s: (pages[s][0], pages[s][1] if not pages[s][0] else 0,
                                             known.get(s, {}).get("last_run", ""), s))
        q.extend(order)
        st["cycle"] = {"started": stamp(now), "id": now.date().isoformat(), "total": len(order)}
    fresh = [s for s in sorted(pages) if s not in known and s not in q]
    q[:0] = fresh          # پادکست تازه‌اضافه‌شده منتظر چرخه‌ی بعد نمی‌ماند
    return st


# ----------------------------------------------------------------------------- پردازش یک پادکست

def process(slug, st, generate, get_feed, now, write):
    """برمی‌گرداند (نتیجه، توضیح، بلوک‌یا‌None، آیا_Gemini_صدا_زده_شد)."""
    path = PODS / f"{slug}.md"
    page = parse_page(path)
    ps = st["podcasts"].setdefault(slug, {})
    if page is None:
        return "skipped", "Front Matter نامعتبر", None, False
    raw, meta, body, fm_end = page
    if meta.get("auto_refresh") is False or meta.get("published") is False:
        return "skipped", "auto_refresh: false یا published: false", None, False
    url = str(meta.get("rss") or "").strip()
    if not url.startswith(("http://", "https://")):
        return "skipped", "RSS ندارد", None, False

    cur = current_block(body)
    if cur is not None and ps.get("block_hash") and sha(cur.replace("\r\n", "\n")) != ps["block_hash"]:
        return "manual_edit", "بلوک خودکار دستی ویرایش شده؛ دست نمی‌زنیم", None, False

    try:
        info = extract(get_feed(url))
    except Exception as e:  # فید خراب، HTML به‌جای RSS، دامنه‌ی ناموجود…
        ps["attempts"] = ps.get("attempts", 0) + 1
        return "fetch_error", str(e)[:200], None, False

    fp = fingerprint(info)
    if cur is not None and ps.get("fp") == fp:
        return "unchanged", "RSS از دفعه‌ی قبل تغییر نکرده", None, False
    src = source_text(info)
    if len(src) < MIN_SOURCE_CHARS:
        ps["fp"] = fp
        return "insufficient", "داده‌ی RSS کم است", None, False

    resp = generate(build_prompt(info, meta, body))     # QuotaExceeded بالا می‌رود
    sections, reasons = validate((resp or {}).get("sections"), norm(src), norm(body))
    if not sections:
        ps["fp"] = fp
        return "rejected", "؛ ".join(reasons) or "مدل بخشی پیشنهاد نکرد", None, True

    block = build_block(sections)
    if cur is not None and cur.replace("\r\n", "\n") == block:
        ps["fp"] = fp
        return "unchanged", "خروجی جدید با بلوک فعلی یکسان است", None, True

    new_body = apply_block(body, block)
    # دو نگهبان: Front Matter و هرچه بیرون از بلوک است باید دست‌نخورده بماند
    new_raw = raw[:fm_end] + new_body
    if cur is not None:
        same = without_block(new_body) == without_block(body)
    else:
        same = re.sub(r"\s+", "", without_block(new_body)) == re.sub(r"\s+", "", body)
    if new_raw[:fm_end] != raw[:fm_end] or not same:
        ps["fp"] = fp
        return "rejected", "نگهبان ایمنی: تغییر بیرون از بلوک شناسایی شد؛ ننوشتیم", None, True
    if write:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(new_raw)
        ps["block_hash"] = sha(block)
        ps["fp"] = fp
    return "updated", f"{len(sections)} بخش", block, True


# ----------------------------------------------------------------------------- اجرا

def run(args, generate=None, get_feed=None, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    get_feed = get_feed or fetch_feed
    key = os.getenv("GEMINI_API_KEY", "")
    if generate is None:
        if not key:
            print("GEMINI_API_KEY تنظیم نشده است.", file=sys.stderr)
            return 2
        generate = lambda p: gemini_call(p, key)

    pages = {}
    for p in sorted(PODS.glob("*.md")):
        page = parse_page(p)
        if page:
            pages[p.stem] = (1 if current_block(page[2]) else 0, len(page[2]))
    st = load_state()
    only = [s.strip() for s in args.only.split(",") if s.strip()] if args.only else []
    write = not args.dry_run
    if not only:
        plan(st, pages, now, args.interval_days, args.new_cycle)

    todo = only or list(st["queue"])
    started, gem, done, results, details = time.time(), 0, 0, {}, []
    stop = ""
    for slug in todo:
        if slug not in pages:
            details.append((slug, "skipped", "فایل پیدا نشد", None))
            continue
        if gem >= args.limit:
            stop = f"سقف روزانه‌ی Gemini ({args.limit}) پر شد"
            break
        if done >= args.max_feeds:
            stop = f"سقف {args.max_feeds} فید در این اجرا"
            break
        if (time.time() - started) / 60 > args.minutes:
            stop = f"سقف زمان {args.minutes} دقیقه"
            break
        try:
            res, why, block, used = process(slug, st, generate, get_feed, now, write)
        except QuotaExceeded:
            stop = "سقف Gemini تمام شد (429)؛ فردا از همین‌جا ادامه می‌دهد"
            break
        except GeminiFatal as e:
            stop = f"خطای دائمی Gemini ({e}); کلید/مدل را بررسی کن"
            break
        gem += 1 if used else 0
        done += 1
        results[res] = results.get(res, 0) + 1
        details.append((slug, res, why, block))
        if not only and write:
            ps = st["podcasts"][slug]
            ps.update(last_run=stamp(now), result=res, error=why if res == "fetch_error" else "")
            if slug in st["queue"]:
                st["queue"].remove(slug)
            if res == "fetch_error" and ps.get("attempts", 0) < MAX_ATTEMPTS:
                st["queue"].append(slug)      # یک بار دیگر، ته صف همین چرخه
            else:
                ps["attempts"] = 0
        if used and args.pause:
            time.sleep(args.pause)

    if write:
        if not only and not st["queue"] and st["cycle"].get("started") and not st["cycle"].get("completed"):
            st["cycle"]["completed"] = stamp(now)
        save_state(st)
    write_report(details, results, gem, stop, st, args, len(todo))
    print(f"پردازش‌شده: {done} | Gemini: {gem} | نتیجه‌ها: {results} | مانده در صف: {len(st['queue'])}"
          + (f" | توقف: {stop}" if stop else ""))
    return 0


def write_report(details, results, gem, stop, st, args, total):
    L = ["# گزارش به‌روزرسانی پروفایل پادکست‌ها", "",
         f"- حالت: {'Dry Run (چیزی نوشته نشد)' if args.dry_run else 'اعمال'}",
         f"- تماس Gemini: {gem} از سقف {args.limit}",
         f"- نتیجه‌ها: {json.dumps(results, ensure_ascii=False)}",
         f"- مانده در صف چرخه: {len(st['queue'])} (چرخه از {st['cycle'].get('started', '-')})"]
    if stop:
        L.append(f"- علت توقف: {stop}")
    L.append("")
    for slug, res, why, block in details:
        L.append(f"## {slug} — {res}")
        L.append(f"{why}")
        if block:
            L += ["", "```markdown", block, "```"]
        L.append("")
    REPORT.write_text("\n".join(L), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=int(os.getenv("REFRESH_LIMIT", "20")),
                    help="حداکثر تماس Gemini در این اجرا")
    ap.add_argument("--max-feeds", type=int, default=int(os.getenv("REFRESH_MAX_FEEDS", "60")),
                    help="حداکثر تعداد فیدی که در این اجرا خوانده می‌شود")
    ap.add_argument("--interval-days", type=int, default=90, help="طول چرخه")
    ap.add_argument("--minutes", type=float, default=25, help="سقف زمان اجرا")
    ap.add_argument("--pause", type=float, default=4, help="مکث بین تماس‌های Gemini (ثانیه)")
    ap.add_argument("--only", default="", help="فقط این slugها (با ویرگول)؛ صف و وضعیت را تغییر نمی‌دهد")
    ap.add_argument("--dry-run", action="store_true", help="هیچ فایل یا وضعیتی نوشته نشود؛ فقط گزارش")
    ap.add_argument("--new-cycle", action="store_true", help="اگر صف خالی است، چرخه‌ی تازه را همین حالا شروع کن")
    sys.exit(run(ap.parse_args()))


if __name__ == "__main__":
    main()
