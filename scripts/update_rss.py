#!/usr/bin/env python3
"""خواندن RSS پادکست‌ها و ساخت _data/rss_stats.json
برای هر فایل _podcasts/<slug>.md که فیلد rss: دارد:
  episodes (تعداد)، avg_length (دقیقه)، first_year (شمسی)، last (تاریخ آخرین قسمت، شمسی)، status
  status از تاریخ آخرین اپیزود: تا ۳ سال فعال، ۳ تا ۴ سال غیرفعال، از ۴ سال متوقف‌شده.
فقط با کتابخانه‌ی استاندارد پایتون + PyYAML."""
import concurrent.futures, gzip, html, json, os, re, socket, statistics, sys, threading, time, urllib.error, urllib.parse, urllib.request, zlib
import datetime as dt
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
PODCASTS = ROOT / "_podcasts"
OUT = ROOT / "_data" / "rss_stats.json"
INACTIVE_AFTER_YEARS = 3     # پس از سه سال بدون قسمت جدید: غیرفعال
STOPPED_AFTER_YEARS = 4       # پس از چهار سال بدون قسمت جدید: متوقف‌شده
RECENT_FOR_AVG = 30           # میانگین طول از چند قسمت آخر
PLAY_COUNT = 8                # قسمت‌های آماده‌ی لحظه‌ی اول (داخل rss_stats و podcasts.json)
ALL_EPS_MAX = 3000            # سقف همه‌ی قسمت‌ها در فایل جدای هر پادکست
EPS_DIR = ROOT / "assets" / "eps"   # assets/eps/<slug>.json؛ پلیر در صورت نیاز می‌خواندش
DESC_MAX = 300                # سقف طول توضیح تمیزشده‌ی هر قسمت (برای ایندکس جست‌وجو)
ERRORS = ROOT / "_data" / "rss_errors.json"
WORKERS = 12                  # فیدها هم‌زمان گرفته می‌شوند (قبلاً پشت‌سرهم؛ اجرا ۸ تا ۱۱ دقیقه طول می‌کشید)
PER_HOST = 3                  # حداکثر درخواست هم‌زمان به یک میزبان (acast، castbox و anchor دهها فید دارند)
RETRY_EVERY_H = 6             # فید خراب فقط هر چند ساعت یک‌بار دوباره امتحان می‌شود (اجرای دستی همه را امتحان می‌کند)
FEED_TIMEOUT_SECONDS = 180   # سقف زمان مستقل هر فید، شامل صفحه‌بندی و retryها
# بعضی میزبان‌ها (Anchor، Audiya و…) به User-Agent ربات یا IP سرورهای ابری جواب ۴۰۳ می‌دهند؛
# پس چند هویت را به‌ترتیب امتحان می‌کنیم.
UAS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Mozilla/5.0 (compatible; PodcastFeedReader/1.0; +https://persianpod.ir)",
    "PersianPodBot/1.0 (+https://persianpod.ir)",
]
ACCEPT = "application/rss+xml, application/xml;q=0.9, text/xml;q=0.8, */*;q=0.5"


def g2j(gy, gm, gd):
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = 355666 + 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 + gd + g_d_m[gm - 1]
    jy = -1595 + 33 * (days // 12053); days %= 12053
    jy += 4 * (days // 1461); days %= 1461
    if days > 365:
        jy += (days - 1) // 365; days = (days - 1) % 365
    if days < 186:
        jm = 1 + days // 31; jd = 1 + days % 31
    else:
        jm = 7 + (days - 186) // 30; jd = 1 + (days - 186) % 30
    return jy, jm, jd


def front_matter(path):
    text = path.read_text(encoding="utf-8")
    # جداکننده فقط یک خطِ تنهای --- است؛ split ساده روی "---" لینک‌هایی مثل کست‌باکس را که --- دارند نصف می‌کرد
    m = re.match(r"^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", text, re.S)
    if not m:
        return {}
    try:
        return yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError as e:      # فایل خراب نباید کل اجرا را از کار بیندازد
        print(f"WARN {path.name}: front matter invalid: {e}", file=sys.stderr)
        return {}


def parse_duration(s):
    s = (s or "").strip()
    if not s:
        return 0
    try:
        if ":" in s:
            sec = 0
            for p in s.split(":"):
                sec = sec * 60 + float(p)
            return sec
        return float(s)
    except ValueError:
        return 0


_TAG = re.compile(r"<[^>]+>")
_URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
_WS = re.compile(r"\s+")


def clean_desc(raw, limit=DESC_MAX):
    """توضیح قسمت را برای جست‌وجو تمیز می‌کند: بدون تگ HTML، لینک و فاصله‌ی اضافه؛ حداکثر limit حرف (برش در مرز کلمه)."""
    if not raw:
        return ""
    t = re.sub(r"<(?:br|/p|/div|/li)\s*/?>", " ", raw, flags=re.I)
    t = _TAG.sub(" ", t)
    t = html.unescape(t)
    t = _URL.sub(" ", t)
    t = t.replace("\u200f", "").replace("\u200e", "").replace("\xa0", " ")
    t = _WS.sub(" ", t).strip()
    if len(t) <= limit:
        return t
    cut = t[:limit]
    sp = cut.rfind(" ")
    if sp >= limit * 0.6:
        cut = cut[:sp]
    return cut.rstrip(" ،,.:;-–—") + "…"


def item_desc(it):
    """اولین توضیح غیرخالی قسمت: description، بعد itunes:summary، بعد content:encoded، بعد itunes:subtitle."""
    order = ("description", "summary", "encoded", "subtitle")
    found = {}
    for child in it:
        name = child.tag.rsplit("}", 1)[-1]
        if name in order and name not in found and (child.text or "").strip():
            found[name] = child.text
    for name in order:
        if name in found:
            d = clean_desc(found[name])
            if d:
                return d
    return ""


def fetch(feed_url, deadline=None):
    """دریافت فید با چند User-Agent؛ خطای آخر با جزئیات برمی‌گردد.
    خطای دائمی (دامنه‌ی ناموجود، اتصال ردشده) فوراً قطع می‌شود؛ ۴۰۳/۴۰۴/۴۲۹/۵۰۳ فقط با User-Agent بعدی امتحان می‌شود،
    و تلاش دوباره با همان User-Agent فقط برای خطای موقت (تایم‌اوت، قطع اتصال، ۵۰۰) است."""
    last_err = None
    for ua in UAS:
        for attempt in range(2):
            req = urllib.request.Request(feed_url, headers={
                "User-Agent": ua, "Accept": ACCEPT, "Accept-Encoding": "gzip",
                "Accept-Language": "fa,en;q=0.8"})
            try:
                remaining = deadline - time.monotonic() if deadline is not None else 30
                if remaining <= 0:
                    raise TimeoutError(f"feed exceeded {FEED_TIMEOUT_SECONDS}s time limit")
                with urllib.request.urlopen(req, timeout=min(30, remaining)) as r:
                    chunks = bytearray()
                    while len(chunks) < 20_000_000:
                        remaining = deadline - time.monotonic() if deadline is not None else 30
                        if remaining <= 0:
                            raise TimeoutError(f"feed exceeded {FEED_TIMEOUT_SECONDS}s time limit")
                        chunk = r.read(min(65_536, 20_000_000 - len(chunks)))
                        if not chunk:
                            break
                        chunks.extend(chunk)
                    data = bytes(chunks)
                    if (r.headers.get("Content-Encoding") or "").lower() == "gzip" or data[:2] == b"\x1f\x8b":
                        data = gzip.decompress(data)
                    return data
            except urllib.error.HTTPError as e:
                last_err = f"HTTP {e.code} ({e.reason}) با UA «{ua[:20]}…»"
                if e.code in (403, 404, 410, 429, 503):
                    break                    # با همین UA فایده ندارد؛ سراغ UA بعدی
            except urllib.error.URLError as e:
                last_err = f"{type(e).__name__}: {e}"
                if isinstance(e.reason, (socket.gaierror, ConnectionRefusedError)):
                    raise RuntimeError(last_err)      # دامنه وجود ندارد یا پورت بسته است؛ UA فرقی نمی‌کند
            except Exception as e:
                last_err = f"{type(e).__name__}: {e}"
            if attempt == 0:
                remaining = deadline - time.monotonic() if deadline is not None else 2
                if remaining <= 0:
                    raise TimeoutError(f"feed exceeded {FEED_TIMEOUT_SECONDS}s time limit")
                time.sleep(min(2, remaining))
    raise RuntimeError(last_err or "unknown fetch error")


def parse_xml(data):
    """XML فیدهای ناقص را هم تحمل می‌کند (BOM، فاصله‌ی ابتدای فایل، & بدون escape، کاراکتر کنترلی)."""
    head = data[:600].lstrip().lower()
    if head.startswith((b"<!doctype html", b"<html")):
        raise ValueError("به‌جای فید، صفحه‌ی HTML برگشت (احتمالاً مسدود یا چالش ضدربات)")
    text = data.decode("utf-8-sig", errors="replace").lstrip()
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    try:
        return ET.fromstring(text.encode("utf-8"))
    except ET.ParseError:
        fixed = re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", text)
        # اعلان encoding بالای فایل با bytes سازگار نیست؛ حذفش می‌کنیم
        fixed = re.sub(r"^<\?xml[^>]*\?>", "", fixed)
        return ET.fromstring(fixed.encode("utf-8"))


def year_cutoff(now, years):
    """تاریخ دقیقِ n سال قبل؛ ۲۹ فوریه در سال غیرکبیسه به ۲۸ فوریه تبدیل می‌شود."""
    try:
        return now.replace(year=now.year - years)
    except ValueError:
        return now.replace(year=now.year - years, day=28)


def parse_date(text):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError):
        pass
    try:                                       # ISO 8601 مثل 2026-09-18T14:30:00Z
        return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


MAX_EXTRA_PAGES = 60          # سقف صفحه‌های اضافه برای فیدهایی که فقط N قسمت آخر را می‌دهند


def item_key(it):
    g = (it.findtext("guid") or "").strip()
    if g:
        return g
    enc = it.find("enclosure")
    return ((enc.get("url") if enc is not None else "") or it.findtext("link") or it.findtext("title") or "").strip()


def collect_pages(first_items, feed_url, paged, deadline=None):
    """بعضی فیدها (فیدبرنر، وردپرس) فقط ۱۰ تا ۲۰ قسمت آخر را می‌دهند، پس تعداد قسمت‌ها کمتر از واقعیت می‌ماند (مثل «جادی»: ۲۰ به‌جای ۲۶۵).
    در front matter بنویس:
      rss_paged: true                                  ← همان rss با ?paged=2 و ۳ و …
      rss_paged: "https://site.com/feed/podcast/?paged={n}"   ← آدرس دیگر (صفحه‌ی ۱ هم از همان گرفته می‌شود)
    هر خطا فقط صفحه‌گردانی را متوقف می‌کند و آنچه تا اینجا گرفته شده می‌ماند؛ قسمت‌های تکراری با guid حذف می‌شوند."""
    items, seen = list(first_items), {item_key(i) for i in first_items}
    if isinstance(paged, str) and "{n}" in paged:
        template, start = paged, 1
    else:
        sep = "&" if "?" in feed_url else "?"
        template, start = feed_url + sep + "paged={n}", 2
    for n in range(start, start + MAX_EXTRA_PAGES):
        try:
            more = list(parse_xml(fetch(template.replace("{n}", str(n)), deadline=deadline)).iter("item"))
        except Exception:
            break
        if not more:
            break
        fresh = [i for i in more if item_key(i) not in seen]
        if not fresh and n > start:      # صفحه‌ی اول آدرس جایگزین ممکن است همان قسمت‌های فید اصلی باشد؛ از صفحه‌ی دوم به بعد تکراری یعنی تمام
            break
        for i in fresh:
            seen.add(item_key(i))
        items.extend(fresh)
    return items


def _img_url(v):
    """فقط آدرس https معقول؛ http به https ارتقا می‌یابد."""
    v = (v or "").strip()
    if v.startswith("//"):
        v = "https:" + v
    if v.lower().startswith("http://"):
        v = "https://" + v[7:]
    return v if v.lower().startswith("https://") and len(v) <= 400 and " " not in v else ""


def item_image(node):
    """کاور قسمت/کانال را از تگ‌های تصویر RSS استخراج می‌کند؛ جست‌وجو بازگشتی است تا media:group هم پوشش داده شود."""
    cand = {"itunes": "", "podcast": "", "media": "", "plain": ""}
    # iter() مهم است: بعضی میزبان‌ها media:thumbnail و media:content را داخل media:group می‌گذارند.
    for ch in node.iter():
        if not isinstance(ch.tag, str):
            continue
        ns, _, tag = ch.tag.rpartition("}")
        ns = ns.lower()
        if tag == "image":
            if "itunes" in ns:
                cand["itunes"] = cand["itunes"] or (ch.get("href") or ch.get("url") or "")
            elif "podcast" in ns:
                # Podcasting 2.0 و میزبان‌هایی که تصویر را در podcast:image می‌گذارند
                cand["podcast"] = cand["podcast"] or (ch.get("href") or ch.get("src") or ch.get("url") or "")
            elif "media" in ns:
                cand["media"] = cand["media"] or (ch.get("url") or ch.get("href") or "")
            else:
                cand["plain"] = cand["plain"] or (ch.findtext("url") or ch.get("href") or ch.get("url") or "")
        elif tag == "thumbnail":
            cand["media"] = cand["media"] or (ch.get("url") or ch.get("href") or "")
        elif tag == "content" and (
            (ch.get("medium") or "").lower() == "image"
            or (ch.get("type") or "").lower().startswith("image/")
        ):
            cand["media"] = cand["media"] or (ch.get("url") or ch.get("href") or "")
    # اولویت با تصویر صریح اپیزود است؛ بعد استانداردهای Podcasting 2.0 و Media RSS.
    for k in ("itunes", "podcast", "media", "plain"):
        u = _img_url(cand[k])
        if u:
            return u
    return ""


def _same_img(a, b):
    strip = lambda u: (u or "").split("?")[0].split("#")[0].lower()
    return bool(a) and strip(a) == strip(b)


def analyse(feed_url, paged=None):
    deadline = time.monotonic() + FEED_TIMEOUT_SECONDS
    root = parse_xml(fetch(feed_url, deadline=deadline))
    all_items = list(root.iter("item"))
    channel = root.find("channel")
    show_img = item_image(channel) if channel is not None else ""   # کاور خود پادکست؛ اگر کاور قسمت همین بود ذخیره نمی‌شود
    if paged:
        all_items = collect_pages(all_items, feed_url, paged, deadline=deadline)
    # بعضی RSSها یک قسمت را چند بار با GUID یا enclosure یکسان برمی‌گردانند.
    # حذف تکراری‌ها برای همه‌ی فیدها انجام می‌شود، نه فقط فیدهای صفحه‌بندی‌شده.
    unique_items, seen_items = [], set()
    for node in all_items:
        key = item_key(node)
        if key and key in seen_items:
            continue
        if key:
            seen_items.add(key)
        unique_items.append(node)
    all_items = unique_items
    items = []
    eps = []      # (تاریخ، عنوان، لینک، کاور قسمت) برای صفحه‌ی «تازه‌ها»
    audio_eps = []  # (تاریخ، عنوان، آدرس فایل صوتی، توضیح، کاور قسمت) برای پلیر داخلی
    for it in all_items:
        pub = it.findtext("pubDate")
        if not pub:                                  # بعضی فیدها به‌جای pubDate از dc:date استفاده می‌کنند
            for child in it:
                if child.tag.endswith("}date") or child.tag.endswith("}published"):
                    pub = child.text
                    break
        d = parse_date(pub)
        dur = 0
        for child in it:
            if child.tag.endswith("}duration"):
                dur = parse_duration(child.text)
        items.append((d, dur))
        link = (it.findtext("link") or "").strip()
        if not link.lower().startswith(("http://", "https://")):
            enc = it.find("enclosure")
            link = (enc.get("url") if enc is not None else "") or ""
            link = link if link.lower().startswith(("http://", "https://")) else ""
        img = item_image(it)
        if _same_img(img, show_img):
            img = ""                                  # همان کاور پادکست است؛ سمت سایت از لوگوی پادکست استفاده می‌شود
        eps.append((d, (it.findtext("title") or "").strip()[:160], link, img))
        enc = it.find("enclosure")                    # فایل صوتی قسمت (برای پلیر داخلی)
        au = ((enc.get("url") if enc is not None else "") or "").strip()
        ty = ((enc.get("type") if enc is not None else "") or "").lower()
        if au.lower().startswith(("http://", "https://")) and (ty.startswith("audio") or ty in ("", "application/octet-stream") or re.search(r"\.(mp3|m4a|aac|ogg|oga|wav)(\?|$)", au, re.I)):
            audio_eps.append((d, (it.findtext("title") or "").strip()[:160], au, item_desc(it), img))
    if not items:
        raise ValueError("no items in feed")
    now_utc = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    def utc(d):
        return d.replace(tzinfo=None) if d.tzinfo is None else d.astimezone(dt.timezone.utc).replace(tzinfo=None)
    # انتشار با تاریخ آینده (اشتباه timezone یا RSS خراب) نباید در آمار یا فهرست تازه‌ها شمرده شود.
    valid_items = [(d, x) for d, x in items if not d or utc(d) <= now_utc + dt.timedelta(minutes=5)]
    result = {"episodes": len(valid_items)}
    dated = [(d, x) for d, x in valid_items if d]
    if dated:
        norm = [utc(d) for d, _ in dated]
        first, last = min(norm), max(norm)
        result["first_year"] = g2j(first.year, first.month, first.day)[0]
        result["first_at"] = first.strftime("%Y-%m-%d")      # تاریخ اولین قسمت (میلادی)؛ برای برچسب «جدید»
        jy, jm, jd = g2j(last.year, last.month, last.day)
        result["last"] = f"{jy:04d}/{jm:02d}/{jd:02d}"
        now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
        if last > year_cutoff(now, INACTIVE_AFTER_YEARS):
            result["status"] = "active"
        elif last > year_cutoff(now, STOPPED_AFTER_YEARS):
            result["status"] = "inactive"
        else:
            result["status"] = "stopped"
        recent = sorted([(utc(d), x) for d, x in dated if x > 0], key=lambda t: t[0], reverse=True)[:RECENT_FOR_AVG]
        if recent:
            result["avg_length"] = max(1, round(statistics.mean(x for _, x in recent) / 60))
    else:
        # فید بدون تاریخ معتبر: نه فعال فرض می‌شود و نه متوقف‌شده؛ نیازمند بررسی است.
        result["status"] = "unknown"
    # --- صفحه‌ی «تازه‌ها»: آخرین قسمت‌ها با زمان دقیق (UTC) ---
    def utc2(d):
        return utc(d)
    newest = sorted(((utc2(d), t, l, im) for d, t, l, im in eps if d and utc2(d) <= now_utc + dt.timedelta(minutes=5)), key=lambda x: x[0], reverse=True)[:3]
    if newest:
        result["last_at"] = newest[0][0].strftime("%Y-%m-%dT%H:%M:%SZ")
        result["last_title"] = newest[0][1]
        result["last_link"] = newest[0][2]
        result["recent"] = [dict({"at": d.strftime("%Y-%m-%dT%H:%M:%SZ"), "title": t, "link": l}, **({"i": im} if im else {})) for d, t, l, im in newest]
    # --- پلیر داخلی: ۸ قسمت آخر که فایل صوتی دارند ---
    play = sorted(((utc2(d), t, u, im) for d, t, u, _, im in audio_eps if d and utc2(d) <= now_utc + dt.timedelta(minutes=5)), key=lambda x: x[0], reverse=True)[:PLAY_COUNT]
    if play:
        result["play"] = [dict({"at": d.strftime("%Y-%m-%dT%H:%M:%SZ"), "t": t, "a": u}, **({"i": im} if im else {})) for d, t, u, im in play]
    # همه‌ی قسمت‌ها (جدیدترین اول؛ بدون تاریخ‌ها آخر). خروجی ثابت است تا بدون قسمت جدید، فایل تغییر نکند.
    def ep_row(t, u, desc, img=""):
        row = {"t": t, "a": u}
        if desc:
            row["d"] = desc          # توضیح تمیزشده؛ فقط وقتی هست که فید داشته باشد
        if img:
            row["i"] = img           # کاور اختصاصی قسمت؛ فقط وقتی با کاور پادکست فرق دارد
        return row
    dated_all = sorted(((utc2(d), t, u, x, im) for d, t, u, x, im in audio_eps if d and utc2(d) <= now_utc + dt.timedelta(minutes=5)), key=lambda x: x[0], reverse=True)
    all_list = [ep_row(t, u, x, im) for _, t, u, x, im in dated_all] + [ep_row(t, u, x, im) for d, t, u, x, im in audio_eps if not d]
    if all_list:
        result["_all"] = all_list[:ALL_EPS_MAX]
    # --- آمار تکمیلی برای صفحه‌ی «مقایسه»؛ همه از خود RSS و قابل بازتولید ---
    durs = sorted(x for _, x in valid_items if x > 0)
    if durs:
        mins = lambda sec: max(1, round(sec / 60))
        result["median_length"] = mins(statistics.median(durs))
        result["min_length"] = mins(durs[0])
        result["max_length"] = mins(durs[-1])
    if dated:
        now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
        dates = sorted(n for n in norm if n <= now)
        result["eps_90"] = sum(1 for d in dates if (now - d).days < 90)
        year = [d for d in dates if (now - d).days < 365]
        result["eps_365"] = len(year)
        buckets = [0] * 12                      # ۱۲ بازه‌ی ۳۰ روزه؛ آخرین عنصر = ۳۰ روز اخیر
        for d in dates:
            age = (now - d).days
            if 0 <= age < 360:
                buckets[11 - age // 30] += 1
        result["recent_30d"] = buckets
        if len(year) >= 2:
            result["avg_gap_days"] = round((year[-1] - year[0]).days / (len(year) - 1), 1)
    return result


def retry_due(slug, now=None):
    """فید خراب فقط در یک بازه‌ی یک‌ساعته از هر RETRY_EVERY_H ساعت دوباره امتحان می‌شود (بر اساس slug پخش می‌شود)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    return now.hour % RETRY_EVERY_H == zlib.crc32(slug.encode("utf-8")) % RETRY_EVERY_H


def write_totals(stats):
    """مجموع قسمت‌ها و ساعت‌ها برای آمار ستون کناری (_data/site_totals.json).
    قبلاً این جمع در قالب سایت با Liquid برای هر ۳۵۸ صفحه جداگانه حساب می‌شد و حدود ۴۰٪ زمان بیلد را می‌گرفت.
    ساعت = تعداد قسمت × میانگین طول (دقیقه) ÷ ۶۰، فقط پادکست‌های منتشرشده."""
    eps = minutes = 0
    for path in sorted(PODCASTS.glob("*.md")):
        fm = front_matter(path)
        if fm.get("published") is False:
            continue
        st = stats.get(str(fm.get("slug") or path.stem)) or {}
        e = int(st.get("episodes") or 0); l = int(st.get("avg_length") or 0)
        eps += e; minutes += e * l
    out = ROOT / "_data" / "site_totals.json"
    txt = json.dumps({"episodes": eps, "hours": minutes // 60}, ensure_ascii=False) + "\n"
    if not out.exists() or out.read_text(encoding="utf-8") != txt:
        out.write_text(txt, encoding="utf-8")



def sync_recent_episodes(path, recent, limit=3):
    """Refresh the Markdown latest-episodes block from the successful RSS snapshot."""
    if not path or not path.exists() or not isinstance(recent, list):
        return False

    bullets = []
    for episode in recent:
        if not isinstance(episode, dict):
            continue
        title = str(episode.get("title") or "").strip()
        link = str(episode.get("link") or "").strip()
        parsed = urllib.parse.urlsplit(link)
        if not title or parsed.scheme not in ("http", "https") or not parsed.netloc:
            continue
        title = title.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
        link = urllib.parse.quote(link, safe=":/?#[]@!+,;=%")
        bullets.append(f'- [{title}]({link}){{:target="_blank" rel="noopener"}}')
        if len(bullets) >= limit:
            break

    # If RSS has no usable episode-page links, keep the existing block.
    if not bullets:
        return False

    raw = path.read_text(encoding="utf-8")
    pattern = re.compile(
        r"(?ms)(^##[ \t]+تازه‌ترین قسمت‌ها[ \t]*\r?\n)(.*?)"
        r"(?=^(?:##[ \t]+|---[ \t]*$)|\Z)"
    )
    match = pattern.search(raw)
    if not match:
        return False
    replacement = match.group(1) + "\n".join(bullets) + "\n\n"
    updated = raw[:match.start()] + replacement + raw[match.end():]
    if updated == raw:
        return False
    path.write_text(updated, encoding="utf-8")
    return True


def apply_rss_reactivation(result, previous, front_matter_data):
    """Reactivate a manually inactive podcast only when RSS gains a genuinely newer episode.
    Explicitly stopped podcasts remain stopped; the reactivation flag persists across later RSS runs.
    """
    previous = previous or {}
    front_matter_data = front_matter_data or {}
    manual = str(front_matter_data.get("status_override") or front_matter_data.get("status") or "").strip().lower()
    stopped = {"stopped", "ended", "متوقف", "تمام‌شده", "تمام شده", "پایانیافته", "پایان‌یافته", "پایان یافته"}
    inactive = {"inactive", "paused", "غیرفعال", "تعلیق", "معلق"}

    if manual in stopped:
        result.pop("rss_reactivated", None)
        return result
    if manual not in inactive:
        result.pop("rss_reactivated", None)
        return result

    old_at = parse_date(previous.get("last_at"))
    new_at = parse_date(result.get("last_at"))
    if old_at and new_at:
        old_utc = old_at.replace(tzinfo=dt.timezone.utc) if old_at.tzinfo is None else old_at.astimezone(dt.timezone.utc)
        new_utc = new_at.replace(tzinfo=dt.timezone.utc) if new_at.tzinfo is None else new_at.astimezone(dt.timezone.utc)
        if new_utc > old_utc and result.get("status") == "active":
            result["rss_reactivated"] = True
            return result

    # Keep the override only while RSS itself still classifies the latest episode as active.
    if previous.get("rss_reactivated") and result.get("status") == "active":
        result["rss_reactivated"] = True
    else:
        result.pop("rss_reactivated", None)
    return result


def main():
    previous = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    prev_errors = json.loads(ERRORS.read_text(encoding="utf-8")) if ERRORS.exists() else {}
    retry_all = bool(os.environ.get("RSS_RETRY_ALL"))
    stats = dict(previous)
    errors = {}
    jobs = []
    podcast_paths = {}
    podcast_meta = {}
    all_slugs = set()
    for path in sorted(PODCASTS.glob("*.md")):
        fm = front_matter(path)
        feed = fm.get("rss")
        all_slugs.add(str(fm.get("slug") or path.stem))
        # کلید همان slug داخل فایل است (که سایت و صفحه‌ی «تازه‌ها» با آن می‌خوانند)؛ اگر نبود، نام فایل
        slug = str(fm.get("slug") or path.stem)
        podcast_paths[slug] = path
        podcast_meta[slug] = fm
        if not feed:
            continue
        if slug in prev_errors and prev_errors[slug].get("rss") == feed and not retry_all and not retry_due(slug):
            errors[slug] = prev_errors[slug]         # فید خراب: این بار دوباره امتحان نمی‌شود، خطای قبلی می‌ماند
            print(f"skip {slug}: failing, retry later", file=sys.stderr)
            continue
        jobs.append((slug, feed, fm.get("rss_paged")))

    host_gate = {}
    gate_lock = threading.Lock()

    def gate(feed):
        host = urllib.parse.urlsplit(feed).netloc.lower()
        with gate_lock:
            return host_gate.setdefault(host, threading.Semaphore(PER_HOST))

    def work(job):
        slug, feed, paged = job
        try:
            with gate(feed):
                return slug, feed, analyse(feed, paged), None
        except Exception as e:           # اگر خطا شد، آمار قبلی حفظ می‌شود
            return slug, feed, None, f"{type(e).__name__}: {e}"[:300]

    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(work, job): job for job in jobs}
        for future in concurrent.futures.as_completed(futures):
            slug, feed, res, err = future.result()
            if err:
                errors[slug] = {"rss": feed, "error": err}
                print(f"FAIL {slug}: {err}", file=sys.stderr)
                continue
            # بعضی میزبان‌ها گاهی snapshot قدیمی‌تر RSS را برمی‌گردانند.
            # چنین پاسخی نباید آخرین قسمت ثبت‌شده را عقب ببرد یا فایل‌های قسمت‌ها را به عقب برگرداند.
            old = stats.get(slug) or {}
            old_at = parse_date(old.get("last_at"))
            new_at = parse_date(res.get("last_at"))
            if old_at:
                old_utc = old_at.replace(tzinfo=dt.timezone.utc) if old_at.tzinfo is None else old_at.astimezone(dt.timezone.utc)
                new_utc = (new_at.replace(tzinfo=dt.timezone.utc) if new_at and new_at.tzinfo is None
                           else new_at.astimezone(dt.timezone.utc) if new_at else None)
                if new_utc is None or new_utc < old_utc:
                    incoming = new_utc.isoformat() if new_utc else "no valid publication date"
                    print(f"STALE {slug}: RSS snapshot {incoming} older/incomplete than saved {old_utc.isoformat()}; keeping previous data", file=sys.stderr)
                    continue
            apply_rss_reactivation(res, old, podcast_meta.get(slug))
            stats[slug] = res
            sync_recent_episodes(podcast_paths.get(slug), stats[slug].get("recent"))
            all_eps = stats[slug].pop("_all", None)
            if all_eps:
                EPS_DIR.mkdir(parents=True, exist_ok=True)
                fp = EPS_DIR / (slug.replace("/", "_") + ".json")
                txt = json.dumps(all_eps, ensure_ascii=False, separators=(",", ":")) + "\n"
                if not fp.exists() or fp.read_text(encoding="utf-8") != txt:
                    fp.write_text(txt, encoding="utf-8")
            print(f"ok   {slug}: {stats[slug]}")
    # دلیل خطای هر فید در فایل جدا ثبت می‌شود تا بدون لاگ Actions هم دیده شود
    err_text = json.dumps(errors, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if not ERRORS.exists() or ERRORS.read_text(encoding="utf-8") != err_text:
        ERRORS.write_text(err_text, encoding="utf-8")
    # پادکستی که فایلش حذف یا slugش عوض شده، آمار و فایل قسمت‌هایش نباید برای همیشه بماند (در جست‌وجو و آمار تکراری می‌شد)
    for gone in [k for k in stats if k not in all_slugs]:
        del stats[gone]
        print(f"pruned stats: {gone}")
    keep = {slug.replace("/", "_") for slug in all_slugs}
    if EPS_DIR.exists():
        for fp in EPS_DIR.glob("*.json"):
            if fp.stem not in keep:
                fp.unlink()
                print(f"pruned eps file: {fp.name}")
    write_totals(stats)
    OUT.parent.mkdir(exist_ok=True)
    new_text = json.dumps(stats, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if not OUT.exists() or OUT.read_text(encoding="utf-8") != new_text:
        OUT.write_text(new_text, encoding="utf-8")
        print("rss_stats.json updated")
    else:
        print("no changes")
    return 0   # خطای یک فید نباید کل اجرا را قرمز کند


if __name__ == "__main__":
    sys.exit(main())
