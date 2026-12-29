/* PersianPod: ترتیب منصفانه‌ی پادکست‌ها (مشترک بین صفحه‌ی اصلی و «گوش بده»)

   قاعده‌ها
   1) چرخش دایره‌ای روزانه (به وقت تهران): ترتیب پایه‌ی هر گروه ثابت است (بر اساس هش شناسه) و
      نقطه‌ی شروع هر روز یک گام جلو می‌رود. برای همه‌ی بازدیدکننده‌های یک روز ترتیب یکسان است.
   2) چهار بخش با این ترتیب ثابت: فعال ← غیرفعال (inactive/paused) ← متوقف (stopped/ended) ← سایر (unknown).
      فقط وضعیت صریحاً active در بخش فعال‌هاست.
   3) مرز بخش‌ها هرگز جابه‌جا نمی‌شود؛ هر بخش چرخش روزانه‌ی مستقل خودش را دارد.
   scope: نام صفحه/دسته؛ برای اینکه ترتیب هر دسته مستقل باشد. */
(function () {
  "use strict";
  var STEP = 6, KEY_STEP = 3;

  function hash(s) {                                   // FNV-1a ۳۲ بیتی
    s = String(s);
    var h = 2166136261;
    for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; }
    return h >>> 0;
  }
  function dayNumber() {                               // شماره‌ی روز به وقت تهران
    var parts = {}, y, m, d;
    try {
      // formatToParts مستقل از شکل رشته‌ای تاریخ در مرورگر و سیستم‌عامل است.
      new Intl.DateTimeFormat("en-US", {
        timeZone: "Asia/Tehran", year: "numeric", month: "2-digit", day: "2-digit"
      }).formatToParts(new Date()).forEach(function (part) {
        if (part.type === "year" || part.type === "month" || part.type === "day") {
          parts[part.type] = +part.value;
        }
      });
      y = parts.year; m = parts.month; d = parts.day;
      if (y > 0 && m >= 1 && m <= 12 && d >= 1 && d <= 31) {
        return Math.floor(Date.UTC(y, m - 1, d) / 864e5);
      }
    } catch (e) {}
    // پشتیبانِ مستقل از قالب محلی مرورگر؛ تهران در حال حاضر UTC+03:30 است.
    var fallback = new Date(Date.now() + 210 * 60 * 1000);
    return Math.floor(Date.UTC(fallback.getUTCFullYear(), fallback.getUTCMonth(), fallback.getUTCDate()) / 864e5);
  }
  function keyOf(p) { return String(p.slug || p.id || p._id || p.url || p.title || ""); }

  function statusOf(p) {
    var raw = p && (p._status || p.status);
    if (raw == null || String(raw).trim() === "") {
      if (p && typeof p._active === "boolean") return p._active ? "active" : "unknown";
      if (p && typeof p._active === "string") {
        var flag = p._active.trim().toLowerCase();
        if (flag === "true" || flag === "active" || flag === "فعال") return "active";
        if (flag === "false") return "unknown";
      }
      return "unknown";
    }
    var s = String(raw).trim().toLowerCase()
      .replace(/[\u064B-\u065F\u0670]/g, "")
      .replace(/[\u200c\u200f\u200e\s_-]+/g, "");
    if (s === "active" || s === "فعال") return "active";
    if (s === "inactive" || s === "paused" || s === "غیرفعال" || s === "تعلیق" || s === "معلق") return "inactive";
    if (s === "stopped" || s === "ended" || s === "متوقف" || s === "متوقفشده" ||
        s === "تمامشده" || s === "پایانیافته" || s === "پایان‌یافته") return "stopped";
    return "unknown";
  }

  function isNew() { return false; }
  function base(list) {                                // ترتیب پایه‌ی ثابت
    return list.map(function (p) { var k = keyOf(p); return { p: p, k: k, h: hash(k) }; })
      .sort(function (a, b) { return a.h - b.h || (a.k < b.k ? -1 : a.k > b.k ? 1 : 0); })
      .map(function (x) { return x.p; });
  }
  function gcd(a, b) { while (b) { var t = a % b; a = b; b = t; } return a; }
  function stepFor(n, step) {
    for (var s = step; s < step + n; s++) if (gcd(s, n) === 1) return s;
    return 1;
  }
  function rotate(arr, salt, step) {
    var n = arr.length;
    if (n < 2) return arr;
    var k = (((dayNumber() * stepFor(n, step) + hash(salt)) % n) + n) % n;
    return arr.slice(k).concat(arr.slice(0, k));
  }

  function order(list, scope) {
    scope = scope || "all";
    var active = [], inactive = [], stopped = [], other = [];
    list.forEach(function (p) {
      var status = statusOf(p);
      if (status === "active") active.push(p);
      else if (status === "inactive") inactive.push(p);
      else if (status === "stopped") stopped.push(p);
      else other.push(p);                              // unknown / سایر
    });

    // چهار چرخه‌ی مستقل: فعال ← غیرفعال ← متوقف ← سایر؛ مرز بخش‌ها در هیچ روزی جابه‌جا نمی‌شود.
    return rotate(base(active), scope + "|active", STEP)
      .concat(rotate(base(inactive), scope + "|inactive", STEP))
      .concat(rotate(base(stopped), scope + "|stopped", STEP))
      .concat(rotate(base(other), scope + "|other", STEP));
  }

  function orderKeys(keys, scope) {
    var b = keys.map(function (k) { return { k: k, h: hash(k) }; })
      .sort(function (a, c) { return a.h - c.h || (a.k < c.k ? -1 : a.k > c.k ? 1 : 0); })
      .map(function (x) { return x.k; });
    return rotate(b, (scope || "cats") + "|keys", KEY_STEP);
  }

  window.PPOrder = { order: order, orderKeys: orderKeys, isNew: isNew, dayNumber: dayNumber, NEW_DAYS: 0, NEW_SLOTS: 0 };
})();