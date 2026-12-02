/* PersianPod: ترتیب منصفانه‌ی پادکست‌ها (مشترک بین صفحه‌ی اصلی و «گوش بده»)

   قاعده‌ها
   1) چرخش دایره‌ای روزانه (به وقت تهران): ترتیب پایه‌ی هر گروه ثابت است (بر اساس هش شناسه) و
      نقطه‌ی شروع هر روز یک گام جلو می‌رود. برای همه‌ی بازدیدکننده‌های یک روز ترتیب یکسان است.
   2) چهار وضعیت در چهار چرخه‌ی مستقل قرار می‌گیرند: active، inactive، stopped و unknown.
   3) ترتیب گروه‌ها ثابت است: فعال، غیرفعال، متوقف، نامشخص؛ هیچ چرخه‌ای از مرز گروه خود عبور نمی‌کند.
   scope: نام صفحه/دسته؛ برای اینکه ترتیب هر دسته مستقل باشد. */
(function () {
  "use strict";
  var STEP = 6, KEY_STEP = 3;
  var STATUS_ORDER = ["active", "inactive", "stopped", "unknown"];

  function hash(s) {                                   // FNV-1a ۳۲ بیتی
    s = String(s);
    var h = 2166136261;
    for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; }
    return h >>> 0;
  }
  function dayNumber() {                               // شماره‌ی روز به وقت تهران
    var y, m, d;
    try {
      var p = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Tehran", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date()).split("-");
      y = +p[0]; m = +p[1]; d = +p[2];
    } catch (e) { var n = new Date(); y = n.getFullYear(); m = n.getMonth() + 1; d = n.getDate(); }
    return Math.floor(Date.UTC(y, m - 1, d) / 864e5);
  }
  function keyOf(p) { return String(p.slug || p.id || p._id || p.url || p.title || ""); }

  function normalizeStatus(value) {
    var s = String(value == null ? "" : value).trim().toLowerCase()
      .replace(/[\u064B-\u065F\u0670]/g, "")
      .replace(/[\u200c\u200f\u200e\s_-]+/g, "");
    if (s === "active" || s === "فعال") return "active";
    if (s === "inactive" || s === "paused" || s === "غیرفعال") return "inactive";
    if (s === "stopped" || s === "ended" || s === "متوقف" || s === "متوقفشده" || s === "تمامشده" || s === "پایانیافته") return "stopped";
    return "unknown";
  }

  function statusOf(p) {
    if (p && p.status != null && String(p.status).trim() !== "") return normalizeStatus(p.status);
    if (p && p._status != null && String(p._status).trim() !== "") return normalizeStatus(p._status);
    if (p && typeof p._active === "boolean") return p._active ? "active" : "inactive";
    if (p && typeof p._active === "string") {
      var flag = p._active.trim().toLowerCase();
      if (flag === "true" || flag === "active" || flag === "فعال") return "active";
      if (flag === "false" || flag === "inactive" || flag === "غیرفعال") return "inactive";
    }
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
    var groups = { active: [], inactive: [], stopped: [], unknown: [] };
    list.forEach(function (p) { groups[statusOf(p)].push(p); });

    // هر وضعیت چرخه‌ی روزانه‌ی مستقل دارد؛ ترتیب چهار گروه همیشه ثابت می‌ماند.
    return STATUS_ORDER.reduce(function (result, status) {
      return result.concat(rotate(base(groups[status]), scope + "|" + status, STEP));
    }, []);
  }

  function orderKeys(keys, scope) {
    var b = keys.map(function (k) { return { k: k, h: hash(k) }; })
      .sort(function (a, c) { return a.h - c.h || (a.k < c.k ? -1 : a.k > c.k ? 1 : 0); })
      .map(function (x) { return x.k; });
    return rotate(b, (scope || "cats") + "|keys", KEY_STEP);
  }

  window.PPOrder = { order: order, orderKeys: orderKeys, isNew: isNew, dayNumber: dayNumber, NEW_DAYS: 0, NEW_SLOTS: 0 };
})();