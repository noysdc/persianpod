/* PersianPod: صفحه‌ی «تازه‌ها»
   دو نمایش: «فید قسمت‌ها» (همه‌ی قسمت‌های اخیر همه‌ی پادکست‌ها، جدیدترین اول)
   و «به تفکیک پادکست» (هر پادکست یک ردیف، بر اساس زمان آخرین قسمت).
   آمار تازه از rss_stats.json خوانده می‌شود؛ اگر GitHub raw در دسترس نبود، نسخه‌ی /new.json (زمان دیپلوی) استفاده می‌شود.
   تا وقتی صفحه باز است، هر ۲ دقیقه دوباره خوانده می‌شود. */
(function () {
  "use strict";
  var list = document.getElementById("nw-list"), status = document.getElementById("nw-status");
  if (!list) return;

  var FA = "۰۱۲۳۴۵۶۷۸۹", FEED_MAX = 200;
  function toFa(n) { return String(n).replace(/\d/g, function (d) { return FA[d]; }); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function safe(u) { return /^https?:\/\//i.test(u || "") ? u : ""; }
  var fmtDate = (function () { try { return new Intl.DateTimeFormat("fa-IR-u-ca-persian", { year: "numeric", month: "long", day: "numeric" }); } catch (e) { return null; } })();
  var fmtTime = (function () { try { return new Intl.DateTimeFormat("fa-IR", { hour: "2-digit", minute: "2-digit" }); } catch (e) { return null; } })();

  function ago(ms) {
    var s = Math.max(0, (Date.now() - ms) / 1000);
    if (s < 60) return "همین حالا";
    if (s < 3600) return toFa(Math.floor(s / 60)) + " دقیقه پیش";
    if (s < 86400) return toFa(Math.floor(s / 3600)) + " ساعت پیش";
    if (s < 7 * 86400) return toFa(Math.floor(s / 86400)) + " روز پیش";
    return fmtDate ? fmtDate.format(new Date(ms)) : new Date(ms).toISOString().slice(0, 10);
  }

  var meta = [], rows = [], eps = [], view = "feed", fetchedAt = 0, timer = 0;
  var tabs = [].slice.call(document.querySelectorAll(".nw-tabs [data-view]"));

  /* آمار را بدون توجه به بزرگ/کوچکی حروف slug پیدا می‌کند */
  function statOf(stats, slug) {
    if (!stats) return {};
    if (stats[slug]) return stats[slug];
    var l = String(slug).toLowerCase();
    for (var k in stats) if (k.toLowerCase() === l) return stats[k];
    return {};
  }

  function validMs(value) {
    var ms = value ? Date.parse(value) : 0;
    return Number.isFinite(ms) && ms > 0 && ms <= Date.now() + 300000 ? ms : 0;
  }

  function merge(stats) {
    rows = []; eps = [];
    var seenEpisodes = Object.create(null);
    meta.forEach(function (p) {
      var st = statOf(stats, p.slug);
      var at = st.last_at || p.last_at;
      var ms = validMs(at);
      rows.push({
        p: p,
        ms: ms,
        title: ms ? (st.last_title || p.last_title || "") : "",
        link: ms ? safe(st.last_link || p.last_link) : ""
      });

      var rec = (st.recent && st.recent.length) ? st.recent : (p.recent && p.recent.length) ? p.recent
        : (ms ? [{ at: at, title: st.last_title || p.last_title, link: st.last_link || p.last_link }] : []);
      rec.forEach(function (x) {
        var episodeMs = x && validMs(x.at);
        if (!episodeMs) return;
        var link = safe(x.link);
        var title = String(x.title || "").trim();
        if (!title && !link) return;
        // یک RSS ممکن است یک قسمت را چند بار برگرداند؛ در فید نهایی فقط یک بار نشان بده.
        var key = String(p.slug).toLowerCase() + "|" + (link ? link.replace(/#.*$/, "").toLowerCase() : title.toLowerCase() + "|" + episodeMs);
        if (seenEpisodes[key]) return;
        seenEpisodes[key] = true;
        eps.push({ p: p, ms: episodeMs, title: title, link: link, img: safe(x.i) });
      });
    });
    rows.sort(function (a, b) {
      return (b.ms || 0) - (a.ms || 0) || a.p.title.localeCompare(b.p.title, "fa") || String(a.p.slug).localeCompare(String(b.p.slug));
    });
    eps.sort(function (a, b) {
      return b.ms - a.ms || a.p.title.localeCompare(b.p.title, "fa") || a.title.localeCompare(b.title, "fa");
    });
  }

  function logoOf(p) {
    return p.logo ? '<img class="nw-logo" src="' + esc(p.logo) + '" alt="" width="64" height="64" loading="lazy" decoding="async">'
      : '<i class="nw-logo">' + esc((p.title || "").trim().charAt(0)) + "</i>";
  }
  /* «به ترتیب اپیزود»: کاور خود قسمت؛ اگر نبود یا لود نشد، لوگوی پادکست */
  function epLogo(r) {
    if (!r.img) return logoOf(r.p);
    return '<img class="nw-logo nw-ep-cover" src="' + esc(r.img) + '" data-fb="' + esc(r.p.logo || "") + '" alt="" width="64" height="64" loading="lazy" decoding="async" referrerpolicy="no-referrer">';
  }
  list.addEventListener("error", function (e) {
    var im = e.target;
    if (!im || !im.tagName || im.tagName.toLowerCase() !== "img" || !im.classList.contains("nw-logo")) return;
    var fb = im.getAttribute("data-fb");
    if (im.classList.contains("nw-ep-cover") && fb && im.src !== fb) {
      im.classList.remove("nw-ep-cover");
      im.removeAttribute("data-fb");
      im.src = fb;
      return;
    }
    var p = im.closest("li");
    var title = p && p.getAttribute("data-slug") ? p.getAttribute("data-slug").charAt(0).toLocaleUpperCase() : "♪";
    var fallback = document.createElement("i");
    fallback.className = "nw-logo nw-logo-fallback";
    fallback.setAttribute("aria-hidden", "true");
    fallback.textContent = "♪";
    im.replaceWith(fallback);
  }, true);
  function listenOf(p) { return '<a class="nw-listen" href="' + esc("/listen/?p=" + encodeURIComponent(p.slug)) + '">گوش بده</a>'; }

  function renderFeed() {
    var html = "";
    eps.slice(0, FEED_MAX).forEach(function (r, i) {
      var p = r.p, isNew = Date.now() - r.ms < 86400000;
      var t = r.title || "قسمت جدید";
      var tl = r.link ? '<a href="' + esc(r.link) + '" target="_blank" rel="noopener noreferrer">' + esc(t) + "</a>" : esc(t);
      html += '<li class="nw-row nw-feed" data-slug="' + esc(p.slug) + '"><span class="nw-rank" aria-hidden="true">' + toFa(i + 1) + "</span>" + epLogo(r) +
        '<div class="nw-main"><h2>' + tl + '</h2><span class="nw-ep"><a href="' + esc(p.url) + '">' + esc(p.title) + '</a><span class="nw-cat">' + esc(p.category) + "</span></span></div>" +
        '<div class="nw-side"><span class="nw-time">' + (isNew ? '<span class="nw-new">جدید</span>' : "") + esc(ago(r.ms)) + "</span>" + listenOf(p) + "</div></li>";
    });
    if (!html) html = '<li class="nw-sep">هنوز قسمتی برای نمایش نیست.</li>';
    var missing = rows.filter(function (r) { return !r.ms; });
    if (missing.length) html += '<li class="nw-sep">بدون اطلاعات انتشار (RSS ثبت نشده یا خوانده نشد): ' + missing.map(function (r) { return '<a href="' + esc(r.p.url) + '">' + esc(r.p.title) + "</a>"; }).join("، ") + "</li>";
    return html;
  }

  function renderPods() {
    var html = "", sepDone = false;
    rows.forEach(function (r, i) {
      var p = r.p, none = !r.ms;
      if (none && !sepDone) { sepDone = true; html += '<li class="nw-sep" aria-hidden="true">بدون اطلاعات انتشار (RSS ثبت نشده یا خوانده نشد)</li>'; }
      var isNew = !none && Date.now() - r.ms < 86400000;
      var ep = r.title ? (r.link ? '<a href="' + esc(r.link) + '" target="_blank" rel="noopener noreferrer">' + esc(r.title) + "</a>" : esc(r.title)) : "";
      html += '<li class="nw-row' + (none ? " nw-none" : "") + '" data-slug="' + esc(p.slug) + '"><span class="nw-rank" aria-hidden="true">' + toFa(i + 1) + "</span>" + logoOf(p) +
        '<div class="nw-main"><h2><a href="' + esc(p.url) + '">' + esc(p.title) + '</a><span class="nw-cat">' + esc(p.category) + "</span></h2>" + (ep ? '<span class="nw-ep">' + ep + "</span>" : "") + "</div>" +
        '<div class="nw-side"><span class="nw-time">' + (isNew ? '<span class="nw-new">جدید</span>' : "") + (none ? "نامشخص" : esc(ago(r.ms))) + "</span>" + listenOf(p) + "</div></li>";
    });
    return html;
  }

  function render() {
    if (!document.body.contains(list)) return;
    list.innerHTML = view === "feed" ? renderFeed() : renderPods();
    tabs.forEach(function (b) { b.setAttribute("aria-selected", b.getAttribute("data-view") === view ? "true" : "false"); });
    var withData = rows.filter(function (r) { return r.ms; }).length;
    status.textContent = fetchedAt ? "آخرین به‌روزرسانی فهرست: " + (fmtTime ? fmtTime.format(new Date(fetchedAt)) : "") + " · آمار انتشار برای " + toFa(withData) + " از " + toFa(rows.length) + " پادکست" : "";
  }

  tabs.forEach(function (b) { b.addEventListener("click", function () { view = b.getAttribute("data-view"); render(); }); });

  function load() {
    var bucket = Math.floor(Date.now() / 300000);        // raw.githubusercontent خودش ۵ دقیقه کش می‌کند
    var ac = window.AbortController ? new AbortController() : null; if (ac) setTimeout(function () { ac.abort(); }, 4000);   /* GitHub raw در ایران گاهی گیر می‌کند؛ بعد از ۴ ثانیه نسخه‌ی /new.json کافی است */
    var live = window.PP_STATS_RAW ? fetch(window.PP_STATS_RAW + "?t=" + bucket, ac ? { cache: "no-store", signal: ac.signal } : { cache: "no-store" }).then(function (r) { if (!r.ok) throw 0; return r.json(); }).catch(function () { return null; }) : Promise.resolve(null);
    var base = fetch(window.PP_NEW_URL + "?t=" + bucket, { cache: "no-store" }).then(function (r) { if (!r.ok) throw 0; return r.json(); }).catch(function () { return meta.length ? meta : null; });
    return Promise.all([base, live]).then(function (res) {
      if (!res[0]) throw 0;
      meta = res[0]; fetchedAt = Date.now(); merge(res[1]); render();
    }).catch(function () { if (!meta.length) status.textContent = "بارگذاری فهرست انجام نشد. صفحه را دوباره باز کنید."; });
  }

  function loop() {
    clearTimeout(timer);
    if (!document.body.contains(list)) return;            // با ناوبری نرم صفحه عوض شده
    timer = setTimeout(function () { (document.hidden ? Promise.resolve() : load()).then(loop); }, 120000);
  }
  // زمان‌های «n دقیقه پیش» بدون دریافت دوباره تازه می‌شوند
  setInterval(function () { if (rows.length && document.body.contains(list) && !document.hidden) render(); }, 30000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden && document.body.contains(list) && Date.now() - fetchedAt > 60000) load(); });

  load().then(loop);
})();
