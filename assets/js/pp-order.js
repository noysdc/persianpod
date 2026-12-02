/* PersianPod: ترتیب تصادفی روزانه‌ی پادکست‌ها
   - هر روز به وقت تهران، برای هر scope یک ترتیب شبه‌تصادفی تازه ساخته می‌شود.
   - ترتیب در تمام طول روز و برای همه‌ی بازدیدکنندگان یکسان می‌ماند.
   - هر دسته و هر صفحه چرخه‌ی مستقل خودش را دارد.
   - اولویت وضعیت ثابت است: فعال، غیرفعال، متوقف‌شده، نامشخص.
   - چرخش روزانه فقط درون هر گروه وضعیت انجام می‌شود.
   - پادکست تازه هیچ برچسب، اولویت یا جایگاه ویژه‌ای ندارد. */
(function () {
  "use strict";

  function hash(s) {                         // FNV-1a ۳۲ بیتی
    s = String(s);
    var h = 2166136261;
    for (var i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 16777619) >>> 0;
    }
    return h >>> 0;
  }

  function dayNumber() {                     // شماره‌ی روز به وقت تهران
    var y, m, d;
    try {
      var p = new Intl.DateTimeFormat("en-CA", {
        timeZone: "Asia/Tehran", year: "numeric", month: "2-digit", day: "2-digit"
      }).format(new Date()).split("-");
      y = +p[0]; m = +p[1]; d = +p[2];
    } catch (e) {
      var n = new Date();
      y = n.getFullYear(); m = n.getMonth() + 1; d = n.getDate();
    }
    return Math.floor(Date.UTC(y, m - 1, d) / 864e5);
  }

  function keyOf(p) {
    return String(p.slug || p.id || p._id || p.url || p.title || "");
  }

  function statusGroup(p) {
    var raw = p && p.status != null ? String(p.status) : "";
    if (!raw.trim() && p && p._status != null) raw = String(p._status);
    var status = raw.trim().toLowerCase()
      .replace(/[\\u064B-\\u065F\\u0670]/g, "")
      .replace(/[\\u200c\\u200f\\u200e\\s_-]+/g, "");

    if (status === "active" || status === "فعال") return "active";
    if (status === "inactive" || status === "paused" || status === "غیرفعال") return "inactive";
    if (status === "stopped" || status === "ended" || status === "متوقف" ||
        status === "متوقفشده" || status === "تمامشده" || status === "پایانیافته") return "stopped";

    /* سازگاری با داده‌های قدیمی که فقط پرچم فعال بودن را دارند. */
    if (!status && p && p._active === true) return "active";
    if (!status && p && p._active === false) return "inactive";
    if (!status && p && typeof p._active === "string") {
      var flag = p._active.trim().toLowerCase();
      if (flag === "true" || flag === "active" || flag === "فعال") return "active";
      if (flag === "false" || flag === "inactive" || flag === "غیرفعال") return "inactive";
    }
    return "unknown";
  }

  function isNew() { return false; }

  function dailySort(items, scope, getKey) {
    var day = dayNumber();
    return items.map(function (item) {
      var key = String(getKey(item));
      return { item: item, key: key, rank: hash(day + "|" + scope + "|" + key) };
    }).sort(function (a, b) {
      return a.rank - b.rank || (a.key < b.key ? -1 : a.key > b.key ? 1 : 0);
    }).map(function (entry) { return entry.item; });
  }

  function order(list, scope) {
    scope = scope || "all";
    var groups = { active: [], inactive: [], stopped: [], unknown: [] };
    list.forEach(function (p) {
      groups[statusGroup(p)].push(p);
    });
    /* اولویت وضعیت ثابت است؛ چرخش روزانه فقط درون هر وضعیت انجام می‌شود. */
    return dailySort(groups.active, scope + "|active", keyOf)
      .concat(dailySort(groups.inactive, scope + "|inactive", keyOf))
      .concat(dailySort(groups.stopped, scope + "|stopped", keyOf))
      .concat(dailySort(groups.unknown, scope + "|unknown", keyOf));
  }

  function orderKeys(keys, scope) {
    return dailySort(keys, scope || "categories", function (key) { return key; });
  }

  window.PPOrder = {
    order: order,
    orderKeys: orderKeys,
    isNew: isNew,
    dayNumber: dayNumber,
    NEW_DAYS: 0,
    NEW_SLOTS: 0
  };
})();