/* PersianPod: ترتیب تصادفی روزانه‌ی پادکست‌ها
   - هر روز به وقت تهران، برای هر scope یک ترتیب شبه‌تصادفی تازه ساخته می‌شود.
   - ترتیب در تمام طول روز و برای همه‌ی بازدیدکنندگان یکسان می‌ماند.
   - هر دسته و هر صفحه چرخه‌ی مستقل خودش را دارد.
   - پادکست‌های فعال همیشه پیش از پادکست‌های غیرفعال می‌آیند.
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

  function isActive(p) {
    if (p && p.status != null && String(p.status).trim() !== "") {
      var status = String(p.status).trim().toLowerCase();
      return status === "active" || status === "فعال";
    }
    if (p && typeof p._active === "boolean") return p._active;
    if (p && typeof p._active === "string") {
      var flag = p._active.trim().toLowerCase();
      return flag === "true" || flag === "active" || flag === "فعال";
    }
    return true;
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
    var active = [], inactive = [];
    list.forEach(function (p) {
      if (isActive(p)) active.push(p);
      else inactive.push(p);
    });
    return dailySort(active, scope + "|active", keyOf)
      .concat(dailySort(inactive, scope + "|inactive", keyOf));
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