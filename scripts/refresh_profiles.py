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
# زنجیره‌ی مدل‌ها: اول سبک‌ترین، بعد قوی‌تر. مثلاً GEMINI_MODELS="مدل-سبک,مدل-میانی,مدل-قوی"
MODELS = [m.strip() for m in (os.getenv("GEMINI_MODELS") or MODEL).split(",") if m.strip()]
RICH_SOURCE_CHARS = 1500    # منبع این‌قدر غنی است ولی خروجی مدل ارزان کم‌جان بود → مدل بعدی
THIN_OUTPUT_CHARS = 700

PROMPTS = ROOT / "prompts"
PROMPT_FILE = Path(os.getenv("REFRESH_PROMPT_FILE") or PROMPTS / "refresh-body-prompt.md")
REFERENCE_FILE = Path(os.getenv("REFRESH_REFERENCE_FILE") or PROMPTS / "style-reference-noys.md")
PROMPT_VERSION = "body-3"   # با عوض شدنِ پرامپت، صفحه‌ها در چرخه‌ی بعد دوباره نوشته می‌شوند

MIN_SOURCE_CHARS = 200      # کمتر از این، متن کافی برای نوشتن چیزی نیست
MAX_EPISODES = 30
MAX_TITLES = 200          # عنوان همه‌ی قسمت‌ها برای «نقشه‌ی موضوعی» (حتی وقتی توضیح قسمت‌ها خالی است)
EP_DESC_CHARS = 700
CHANNEL_DESC_CHARS = 4000
BODY_CONTEXT_CHARS = 1500
MANUAL_RICH_CHARS = 2500      # صفحه‌ای که بیرون از بلوک این‌قدر متن دستی دارد، دست‌نخورده می‌ماند
MANUAL_RICH_HEADINGS = 4
KEEP_OLD_RATIO = 0.8        # بلوک جدید کوتاه‌تر از ۸۰٪ بلوک قبلی، جایگزین نمی‌شود
STOPPED_STATUSES = ("متوقف شده", "متوقف", "غیرفعال")   # در چرخه عقب‌تر می‌روند
# پیش‌فرض: صفحه‌ای که یک‌بار بلوک گرفته دیگر خودکار بازنویسی نمی‌شود (فقط با only دستی).
REGENERATE = os.getenv("REFRESH_REGENERATE", "").lower() in ("1", "true", "yes")
MAX_SECTIONS = 7
POLISH = os.getenv("REFRESH_POLISH", "").lower() in ("1", "true", "yes")   # دور دومِ ویراستاری با قوی‌ترین مدل زنجیره
MIN_TEXT, MAX_TEXT = 120, 2000
HYPE = re.compile("بهترین|برترین|محبوب‌ ?ترین|پربازدیدترین|پرمخاطب|پرشنونده|جایزه|برنده|رتبه‌ی اول|شماره‌ی? ?یک|معتبرترین|شناخته‌شده‌ترین|مشهورترین|معروف‌ترین|برجسته‌ترین")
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


def build_block(sections, hashtags=None):
    lines = [BEGIN]
    for s in sections:
        lines += [f"## {s['heading']}", "", s["text"].strip(), ""]
    if hashtags:
        lines += [" ".join("#" + h for h in hashtags), ""]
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


def manual_stats(body):
    """طول و تعداد سرتیترِ متن دستی (بدون بلوک خودکار، «تازه‌ترین قسمت‌ها» و «لینک‌ها»)."""
    b = without_block(body)
    m = LINKS_HEADING.search(b)
    if m:
        b = b[:m.start()]
    b = re.sub(r"(?ms)^##[ \t]+تازه‌ترین قسمت‌ها.*?(?=^##[ \t]|^---[ \t]*$|\Z)", "", b)
    return len(b.strip()), len(re.findall(r"^## ", b, re.M))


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
    older = [x["title"] for x in items[MAX_EPISODES:MAX_EPISODES + MAX_TITLES] if x["title"]]
    info["older_titles"] = [t[:120] for t in older]
    return info


def source_text(info):
    parts = [info["title"], info["description"], info["summary"], info["subtitle"]]
    for e in info["recent"]:
        parts += [e["title"], e["text"]]
    parts += info.get("older_titles", [])
    return "\n".join(p for p in parts if p)


def fingerprint(info):
    return sha(json.dumps({
        "t": info["title"], "d": info["description"], "s": info["summary"],
        "n": info["episode_total"], "r": [e["title"] for e in info["recent"]],
        "o": len(info.get("older_titles", [])), "v": PROMPT_VERSION,
    }, ensure_ascii=False, sort_keys=True))


# ----------------------------------------------------------------------------- Gemini

def _read(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        return ""


def system_prompt():
    """پرامپت اصلی + صفحه‌ی مرجع سبک؛ هر دو از پوشه‌ی prompts/ خوانده می‌شوند."""
    base = _read(PROMPT_FILE)
    if not base:
        raise GeminiFatal(f"فایل پرامپت پیدا نشد: {PROMPT_FILE}")
    ref = _read(REFERENCE_FILE)
    if ref:
        base += ("\n\n================================================================\n"
                 "صفحه‌ی مرجع (فقط برای لحن و ساختار؛ هیچ واقعیتی از آن برنداری)\n"
                 "================================================================\n" + ref)
    return base


def build_prompt(info, meta, body):
    recent = "\n".join(
        f"- [{e['date']}] {e['title']}" + (f" — {e['text']}" if e["text"] else "")
        for e in info["recent"])
    older = "\n".join(f"- {t}" for t in info.get("older_titles", []))
    status = str(meta.get("status") or "")
    last = str(meta.get("last_episode_date") or "")
    existing = strip_html(without_block(body), BODY_CONTEXT_CHARS)
    return f"""بدنه‌ی صفحه‌ی این پادکست را بنویس. قواعد در دستورالعمل سیستم آمده است.

وضعیت پادکست در سایت: {status or 'نامشخص'}؛ تاریخ آخرین قسمت: {last or 'نامشخص'}؛ تعداد قسمت‌ها در فید: {info['episode_total']}.

=== متن فعلی صفحه (تکرار نشود) ===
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

=== داده‌های RSS: عنوان قسمت‌های قدیمی‌تر (برای دیدن طیف موضوعات) ===
{older or '(ندارد)'}
"""


def deepseek_call(prompt, key, model, timeout=180):
    """DeepSeek با رابط سازگار با OpenAI. فقط داده‌ی عمومی RSS (بدون ایمیل و آدرس صوتی) می‌رود."""
    url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/") + "/chat/completions"
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt() + "\n\nخروجی را فقط به‌صورت json معتبر بده."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.7, "max_tokens": 8000,
        "response_format": {"type": "json_object"},
    }).encode("utf-8")
    last = None
    for attempt in range(3):
        req = urllib.request.Request(url, data=body, headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {key}"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            text = data["choices"][0]["message"]["content"]
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
            return json.loads(text)
        except urllib.error.HTTPError as e:
            if e.code in (402, 429):          # موجودی/سقف تمام شد
                if e.code == 429 and attempt == 0:
                    time.sleep(20)
                    continue
                raise QuotaExceeded(f"HTTP {e.code}")
            if e.code in (400, 401, 403, 404):
                raise GeminiFatal(f"HTTP {e.code}")
            last = f"HTTP {e.code}"
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError) as e:
            last = f"{type(e).__name__}: {e}"
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(last or "DeepSeek failed")


def split_spec(spec):
    """«deepseek:deepseek-chat» → ("deepseek", "deepseek-chat")؛ بدون پیشوند یعنی Gemini."""
    if ":" in spec and spec.split(":", 1)[0].lower() in ("gemini", "deepseek"):
        prov, name = spec.split(":", 1)
        return prov.lower(), name.strip()
    return "gemini", spec


def dispatch(prompt, spec, keys):
    prov, name = split_spec(spec or MODEL)
    if prov == "deepseek":
        return deepseek_call(prompt, keys["deepseek"], name)
    return gemini_call(prompt, keys["gemini"], name)


def polish_prompt(prompt, draft):
    return (prompt + "\n\n=== پیش‌نویس فعلی (خروجی دور اول) ===\n"
            + json.dumps(draft, ensure_ascii=False, indent=1)
            + """

وظیفه‌ی این دور: ویراستار ارشد باش و همین پیش‌نویس را غنی‌تر و دقیق‌تر کن.
- جمله‌های کلی و بی‌جزئیات را حذف یا با جزئیات مشخص از داده‌ی RSS جایگزین کن.
- هر ادعایی که در داده‌ی RSS پشتوانه ندارد (نتیجه، سازوکار، صفت برای افراد، سال‌ها تجربه…) حذف شود.
- اگر موضوع یا قسمتی در عنوان‌ها هست که در پیش‌نویس نیامده و به نقشه‌ی موضوعی می‌خورد، اضافه کن.
- بخش‌های خوب را کوتاه نکن؛ ساختار، سرتیترهای مناسب و رعایت همه‌ی قواعد سخت حفظ شود.
- خروجی همان شکل JSON باشد، با quotes عیناً از RSS برای هر بخش.""")


def gemini_call(prompt, key, model=MODEL, timeout=120):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = json.dumps({
        "system_instruction": {"parts": [{"text": system_prompt()}]},
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.6, "maxOutputTokens": 8192,
                             "responseMimeType": "application/json"},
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


BAD_HEADINGS = re.compile(r"^(تازه‌ترین قسمت|لینک|درباره‌ی این پادکست$|معرفی$|درباره$)")
_NUM = re.compile(r"\d{2,}")


def validate(sections, src_norm, body_norm, episode_total=None):
    ok, reasons, seen = [], [], set()
    if not isinstance(sections, list):
        return [], ["ساختار خروجی نامعتبر"]
    src_nums = set(_NUM.findall(src_norm)) | ({str(episode_total)} if episode_total else set())
    for s in sections[:MAX_SECTIONS]:
        if not isinstance(s, dict):
            reasons.append("بخش نامعتبر")
            continue
        h = re.sub(r"\s+", " ", (s.get("heading") or "").strip())
        t = re.sub(r"[ \t]+", " ", (s.get("text") or "").strip())
        t = re.sub(r"\n{3,}", "\n\n", t)
        q = s.get("quotes") if isinstance(s.get("quotes"), list) else []
        if not 3 <= len(h) <= 90 or re.search(r"[#<>|`\[\]]|https?:|\d{4,}", h) or BAD_HEADINGS.search(h) or h in seen:
            reasons.append(f"عنوان نامناسب: {h[:40]}")
            continue
        if not MIN_TEXT <= len(t) <= MAX_TEXT:
            reasons.append(f"طول نامناسب ({len(t)}) در «{h}»")
            continue
        if re.search(r"https?://|www\.|\S+@\S+|\d{9,}|\]\(", t):
            reasons.append(f"آدرس/ایمیل/شماره/لینک در «{h}»")
            continue
        if re.search(r"(^|\n)\s*(#+|>|\d+[.)])\s|[<>|`]", t):
            reasons.append(f"ساختار غیرمجاز در «{h}»")
            continue
        loose = [n for n in _NUM.findall(norm(t)) if n not in src_nums]
        if loose:
            reasons.append(f"عدد بدون پشتوانه ({loose[0]}) در «{h}»")
            continue
        hype = [m.group(0) for m in HYPE.finditer(t) if norm(m.group(0)) not in src_norm]
        if hype:
            reasons.append(f"ادعای کیفیت/رتبه ({hype[0]}) در «{h}»")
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


def clean_hashtags(tags, body):
    """هشتگ‌ها را یکدست می‌کند؛ اگر صفحه از قبل خط هشتگ دارد، چیزی اضافه نمی‌شود."""
    if re.search(r"(^|\n)\s*#\S+\s+#\S+", body) or not isinstance(tags, list):
        return []
    out = []
    for x in tags:
        if not isinstance(x, str):
            continue
        x = re.sub(r"\s+", "_", x.strip().lstrip("#")).strip("_")
        if 2 <= len(x) <= 30 and re.fullmatch(r"[\w\u200c]+", x) and x not in out:
            out.append(x)
    return out[:10] if len(out) >= 3 else []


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
        # اول پادکست‌های فعال، بعد متوقف‌شده‌ها؛ در هر گروه: بدون بلوک اول، صفحه‌ی لاغرتر اول
        def stopped(s):
            return pages[s][2] if len(pages[s]) > 2 else 0
        order = sorted((s for s in pages if REGENERATE or not pages[s][0]), key=lambda s: (stopped(s), pages[s][0], pages[s][1] if not pages[s][0] else 0,
                                             known.get(s, {}).get("last_run", ""), s))
        q.extend(order)
        st["cycle"] = {"started": stamp(now), "id": now.date().isoformat(), "total": len(order)}
    fresh = [s for s in sorted(pages) if s not in known and s not in q]
    q[:0] = fresh          # پادکست تازه‌اضافه‌شده منتظر چرخه‌ی بعد نمی‌ماند
    return st


# ----------------------------------------------------------------------------- پردازش یک پادکست

def process(slug, st, generate, get_feed, now, write, models=None, dead=None, force=False):
    """برمی‌گرداند (نتیجه، توضیح، بلوک‌یا‌None، تعداد تماس Gemini).
    مدل‌ها به‌ترتیب امتحان می‌شوند؛ اگر خروجی رد شد، کم‌جان بود یا سقف مدل پر شد، نوبت مدل بعدی است."""
    models = models or [None]
    dead = dead if dead is not None else set()
    path = PODS / f"{slug}.md"
    page = parse_page(path)
    ps = st["podcasts"].setdefault(slug, {})
    if page is None:
        return "skipped", "Front Matter نامعتبر", None, 0
    raw, meta, body, fm_end = page
    if meta.get("auto_refresh") is False or meta.get("published") is False:
        return "skipped", "auto_refresh: false یا published: false", None, 0
    url = str(meta.get("rss") or "").strip()
    if not url.startswith(("http://", "https://")):
        return "skipped", "RSS ندارد", None, 0

    cur = current_block(body)
    if cur is not None and not (force or REGENERATE):
        return "skipped", "قبلاً نوشته شده؛ بازنویسی خودکار خاموش است", None, 0
    if cur is None:
        chars, heads = manual_stats(body)
        if chars >= MANUAL_RICH_CHARS or heads >= MANUAL_RICH_HEADINGS:
            return "skipped", f"صفحه‌ی دستیِ غنی ({chars} نویسه، {heads} سرتیتر)؛ دست نمی‌زنیم", None, 0
    if cur is not None and ps.get("block_hash") and sha(cur.replace("\r\n", "\n")) != ps["block_hash"]:
        return "manual_edit", "بلوک خودکار دستی ویرایش شده؛ دست نمی‌زنیم", None, 0

    try:
        info = extract(get_feed(url))
    except Exception as e:  # فید خراب، HTML به‌جای RSS، دامنه‌ی ناموجود…
        ps["attempts"] = ps.get("attempts", 0) + 1
        return "fetch_error", str(e)[:200], None, 0

    fp = fingerprint(info)
    if cur is not None and ps.get("fp") == fp and not force:
        return "unchanged", "RSS از دفعه‌ی قبل تغییر نکرده", None, 0
    src = source_text(info)
    if len(src) < MIN_SOURCE_CHARS:
        ps["fp"] = fp
        return "insufficient", "داده‌ی RSS کم است", None, 0

    prompt = build_prompt(info, meta, body)
    live = [m for m in models if m not in dead]
    if not live:
        raise QuotaExceeded("همه‌ی مدل‌ها پر شدند")
    sections, resp, reasons, calls, used_model, notes = [], None, [], 0, "", []
    fallback = None                          # (sections, resp, model) قابل‌قبول ولی کم‌جان
    for i, m in enumerate(live):
        last = i == len(live) - 1
        try:
            got = generate(prompt, m)
        except QuotaExceeded:
            dead.add(m)                      # سقف همین مدل پر شد؛ مدل بعدی ادامه می‌دهد
            notes.append(f"{m}: سقف پر شد")
            continue
        except GeminiFatal as e:
            if "404" in str(e) and m:        # نام مدل اشتباه است؛ فقط همین مدل کنار می‌رود
                dead.add(m)
                notes.append(f"{m}: پیدا نشد")
                continue
            raise
        calls += 1
        secs, reasons = validate((got or {}).get("sections"), norm(src), norm(body), info["episode_total"])
        total = sum(len(x["text"]) for x in secs)
        rich = len(src) >= RICH_SOURCE_CHARS or info["episode_total"] >= 20
        want = 5 if info["episode_total"] >= 50 else 4 if rich and info["episode_total"] >= 20 else 2
        thin = rich and (len(secs) < want or total < want * 450)
        if secs and not (thin and not last):
            sections, resp, used_model = secs, got, m or ""
            break
        if secs:
            fallback = (secs, got, m or "")
            notes.append(f"{m}: خروجی کم‌جان")
        else:
            notes.append(f"{m}: " + ("؛ ".join(reasons) or "بخشی پیشنهاد نشد"))
    if not sections and fallback:
        sections, resp, used_model = fallback
    if not sections and calls == 0:
        raise QuotaExceeded("همه‌ی مدل‌ها پر شدند")   # هیچ مدلی جواب نداد
    if sections and POLISH:
        pm = next((m for m in reversed(live) if m not in dead), used_model)
        try:
            draft = {"sections": sections, "hashtags": (resp or {}).get("hashtags") or []}
            got = generate(polish_prompt(prompt, draft), pm)
            calls += 1
            secs2, why2 = validate((got or {}).get("sections"), norm(src), norm(body), info["episode_total"])
            old_len = sum(len(x["text"]) for x in sections)
            if secs2 and sum(len(x["text"]) for x in secs2) >= 0.8 * old_len:
                sections, resp = secs2, got
                notes.append(f"ویراستاری با {pm}: اعمال شد")
            else:
                notes.append(f"ویراستاری با {pm}: رد شد ({'؛ '.join(why2) or 'کوتاه‌تر از پیش‌نویس'})؛ پیش‌نویس ماند")
        except (QuotaExceeded, GeminiFatal, RuntimeError):
            notes.append(f"ویراستاری با {pm}: ناموفق؛ پیش‌نویس ماند")
    if not sections:
        ps["fp"] = fp
        return "rejected", "؛ ".join(notes) or "مدل بخشی پیشنهاد نکرد", None, calls
    block = build_block(sections, clean_hashtags((resp or {}).get("hashtags"), without_block(body)))
    if cur is not None:
        old_total = sum(len(x) for x in re.findall(r"(?ms)^## .*?\n\n(.*?)(?=^## |<!-- auto-profile:end -->)", cur))
        new_total = sum(len(x["text"]) for x in sections)
        if old_total and new_total < KEEP_OLD_RATIO * old_total:
            ps["fp"] = fp
            return "unchanged", f"نسخه‌ی جدید ضعیف‌تر بود ({new_total} در برابر {old_total} نویسه)؛ نسخه‌ی قبلی ماند", None, calls
    if cur is not None and cur.replace("\r\n", "\n") == block:
        ps["fp"] = fp
        return "unchanged", "خروجی جدید با بلوک فعلی یکسان است", None, calls

    new_body = apply_block(body, block)
    # دو نگهبان: Front Matter و هرچه بیرون از بلوک است باید دست‌نخورده بماند
    new_raw = raw[:fm_end] + new_body
    if cur is not None:
        same = without_block(new_body) == without_block(body)
    else:
        same = re.sub(r"\s+", "", without_block(new_body)) == re.sub(r"\s+", "", body)
    if new_raw[:fm_end] != raw[:fm_end] or not same:
        ps["fp"] = fp
        return "rejected", "نگهبان ایمنی: تغییر بیرون از بلوک شناسایی شد؛ ننوشتیم", None, calls
    if write:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(new_raw)
        ps["block_hash"] = sha(block)
        ps["fp"] = fp
        ps["model"] = used_model
    extra = f" | مدل: {used_model}" if used_model else ""
    if notes:
        extra += " | تلاش‌های قبلی: " + "؛ ".join(notes)
    return "updated", f"{len(sections)} بخش{extra}", block, calls


# ----------------------------------------------------------------------------- اجرا

def export_inputs(args, get_feed, now):
    """بسته‌ی ورودی برای نوشتنِ دستی/با Claude: پرامپت + داده‌ی RSS هر پادکست؛ هیچ مدلی صدا زده نمی‌شود."""
    pages = {}
    for p in sorted(PODS.glob("*.md")):
        page = parse_page(p)
        if page:
            stopped = 1 if str(page[1].get("status") or "").strip() in STOPPED_STATUSES else 0
            pages[p.stem] = (1 if current_block(page[2]) else 0, len(page[2]), stopped)
    only = [x.strip() for x in args.only.split(",") if x.strip()] if args.only else []
    if only:
        todo = only
    else:
        st = {"cycle": {}, "queue": [], "podcasts": {}}
        plan(st, pages, now, args.interval_days, True)
        todo = [x for x in st["queue"] if not pages[x][0]]     # فقط صفحه‌های بدون بلوک
    items, skipped = {}, {}
    for slug in todo:
        if len(items) >= args.limit:
            break
        page = parse_page(PODS / f"{slug}.md")
        if page is None:
            skipped[slug] = "فایل/Front Matter نامعتبر"
            continue
        raw, meta, body, _ = page
        if meta.get("auto_refresh") is False or meta.get("published") is False:
            skipped[slug] = "auto_refresh: false یا published: false"
            continue
        url = str(meta.get("rss") or "").strip()
        if not url.startswith(("http://", "https://")):
            skipped[slug] = "RSS ندارد"
            continue
        if not only and current_block(body) is None:
            chars, heads = manual_stats(body)
            if chars >= MANUAL_RICH_CHARS or heads >= MANUAL_RICH_HEADINGS:
                skipped[slug] = "صفحه‌ی دستیِ غنی"
                continue
        try:
            info = extract(get_feed(url))
        except Exception as e:
            skipped[slug] = f"خطای RSS: {str(e)[:120]}"
            continue
        src = source_text(info)
        if len(src) < MIN_SOURCE_CHARS:
            skipped[slug] = "داده‌ی RSS کم است"
            continue
        items[slug] = {"prompt": build_prompt(info, meta, body), "episodes": info["episode_total"], "rss_chars": len(src)}
    out = {
        "system": system_prompt(),
        "answer_format": '{"slug": {"sections": [{"heading": "...", "text": "...", "quotes": ["..."]}], "hashtags": ["..."]}, ...}',
        "items": items, "skipped": skipped,
    }
    Path(args.export_inputs).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"بسته‌ی ورودی: {len(items)} پادکست، {len(skipped)} ردشده → {args.export_inputs}")
    return 0


def run(args, generate=None, get_feed=None, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    get_feed = get_feed or fetch_feed
    if getattr(args, "export_inputs", ""):
        return export_inputs(args, get_feed, now)
    keys = {"gemini": os.getenv("GEMINI_API_KEY", ""), "deepseek": os.getenv("DEEPSEEK_API_KEY", "")}
    models, dead = list(MODELS), set()
    holder, answers = {"slug": None}, None
    if getattr(args, "from_file", ""):
        # پاسخ‌های آماده (نوشته‌شده با Claude/ChatGPT/…) همان گیت‌های ایمنی را رد می‌کنند و فقط بین نشانگرها می‌نشینند
        answers = json.loads(Path(args.from_file).read_text(encoding="utf-8"))
        answers = answers.get("answers", answers)
        generate = lambda p, m=None: answers.get(holder["slug"]) or {"sections": []}
        models, dead = [None], set()
        args.only = args.only or ",".join(answers)
        args.limit = args.max_feeds = 10 ** 6
    if generate is None:
        for m in models:                      # مدلِ بدون کلید کنار می‌رود، نه کل اجرا
            if not keys[split_spec(m)[0]]:
                dead.add(m)
                print(f"کلید API برای «{m}» تنظیم نشده؛ این مدل کنار گذاشته شد.", file=sys.stderr)
        if len(dead) == len(models):
            print("هیچ کلید API‌ای تنظیم نشده است.", file=sys.stderr)
            return 2
        generate = lambda p, m=None: dispatch(p, m, keys)

    pages = {}
    for p in sorted(PODS.glob("*.md")):
        page = parse_page(p)
        if page:
            stopped = 1 if str(page[1].get("status") or "").strip() in STOPPED_STATUSES else 0
            pages[p.stem] = (1 if current_block(page[2]) else 0, len(page[2]), stopped)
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
        holder["slug"] = slug
        try:
            res, why, block, used = process(slug, st, generate, get_feed, now, write, models, dead, force=bool(only))
        except QuotaExceeded:
            stop = "سقف Gemini تمام شد (429)؛ فردا از همین‌جا ادامه می‌دهد"
            break
        except GeminiFatal as e:
            stop = f"خطای دائمی Gemini ({e}); کلید/مدل را بررسی کن"
            break
        gem += used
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
    ap.add_argument("--export-inputs", default="", metavar="FILE",
                    help="به‌جای تماس با مدل، بسته‌ی ورودی (پرامپت + داده‌ی RSS) را در این فایل JSON بنویس")
    ap.add_argument("--from-file", default="", metavar="FILE",
                    help="پاسخ‌های آماده (JSON) را به‌جای تماس با مدل بپذیر و با همان گیت‌ها بنویس")
    ap.add_argument("--dry-run", action="store_true", help="هیچ فایل یا وضعیتی نوشته نشود؛ فقط گزارش")
    ap.add_argument("--new-cycle", action="store_true", help="اگر صف خالی است، چرخه‌ی تازه را همین حالا شروع کن")
    sys.exit(run(ap.parse_args()))


if __name__ == "__main__":
    main()
