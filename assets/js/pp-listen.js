/* PersianPod: صفحه‌ی «گوش بده»
   - پلیر اصلی: پخش مستقیم قسمت‌های اخیر (فیلد eps در podcasts.json)؛ اگر نبود، به embed قدیمی برمی‌گردد.
   - پلیرها مثل پادکست‌ها دسته‌بندی دارند: ردیف افقی برای هر دسته، با نام کلیک‌پذیر.
   - ترتیب دسته‌ها و پلیرها در هر بار باز شدن صفحه عوض می‌شود. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var out = $("#pl-results"), stage = $("#pl-stage");
  if (!out || !stage) return;

  var FA = "۰۱۲۳۴۵۶۷۸۹", AR = "٠١٢٣٤٥٦٧٨٩";
  function toFa(n) { return String(n).replace(/\d/g, function (d) { return FA[d]; }); }

  /* ---------- ساعت زنده‌ی بالای صفحه: جای نقطه = نسبت گذشته‌ی روز ---------- */
  (function clock() {
    var box = $("#pl-clock"), tEl = $("#pl-clock-t");
    if (!box || !tEl) return;
    function tick() {
      if (!document.body.contains(box)) { clearInterval(iv); return; }     // با رفتن به صفحه‌ی دیگر متوقف می‌شود
      var d = new Date(), h = d.getHours(), m = d.getMinutes();
      var txt = toFa((h < 10 ? "0" : "") + h + ":" + (m < 10 ? "0" : "") + m);
      if (tEl.textContent !== txt) tEl.textContent = txt;
      box.style.setProperty("--p", ((h * 60 + m) / 1440).toFixed(4));
      box.setAttribute("aria-label", "ساعت " + txt);
    }
    var iv = setInterval(tick, 15000);
    tick();
  })();
  function norm(s) {
    return String(s == null ? "" : s).replace(/[يى]/g, "ی").replace(/ك/g, "ک").replace(/[\u064B-\u065F\u0670]/g, "")
      .replace(/\u200c/g, " ").replace(/\s+/g, " ")
      .replace(/[۰-۹]/g, function (d) { return FA.indexOf(d); }).replace(/[٠-٩]/g, function (d) { return AR.indexOf(d); })
      .toLowerCase().trim();
  }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  var collator = new Intl.Collator("fa");

  /* ---------- منبع پلیر ---------- */
  // فقط سرویس‌های پادکستی شناخته‌شده اجازه‌ی iframe دارند
  var ALLOWED = /^https:\/\/(castbox\.fm|open\.spotify\.com|embed\.podcasts\.apple\.com|podcasts\.apple\.com|w\.soundcloud\.com|www\.youtube\.com|www\.youtube-nocookie\.com|player\.podbean\.com|www\.podbean\.com|anchor\.fm|podcasters\.spotify\.com|embed\.acast\.com|share\.transistor\.fm|www\.buzzsprout\.com|player\.fireside\.fm|html5-player\.libsyn\.com|player\.simplecast\.com)\//;
  function embedSrc(v) {                       // کد iframe یا لینک ساده
    v = String(v || "").trim();
    var m = v.match(/src\s*=\s*["']([^"']+)["']/i);
    return m ? m[1] : v;
  }
  function playerSrc(p) {
    var e = embedSrc(p.embed) || embedSrc(p.castbox_embed);
    if (e && ALLOWED.test(e)) return e;
    var c = String(p.castbox || ""), m = c.match(/-id(\d{4,})/) || c.match(/\/vh\/(\d{4,})/) || c.match(/^\D{0,3}(\d{4,})\D{0,3}$/);
    if (m) return "https://castbox.fm/app/castbox/player/id" + m[1] + "?v=8.22.11&autoplay=0";
    var s = String(p.spotify || "").match(/\/show\/([A-Za-z0-9]+)/);
    if (s) return "https://open.spotify.com/embed/show/" + s[1];
    return fromLink(p.podcast_link);
  }
  // پلیر خودکار از «لینک پادکست» (Castbox، اسپاتیفای، اپل پادکست)
  function fromLink(u) {
    u = String(u || "");
    var m = u.match(/castbox\.fm\/(?:ch|channel|vh)\/([^\s\/?#]+)/i), id = m && (m[1].match(/(\d{4,})$/) || [])[1];
    if (id) return "https://castbox.fm/app/castbox/player/id" + id + "?v=8.22.11&autoplay=0";
    m = u.match(/open\.spotify\.com\/(?:intl-[a-z]+\/)?show\/([A-Za-z0-9]+)/i);
    if (m) return "https://open.spotify.com/embed/show/" + m[1];
    m = u.match(/podcasts\.apple\.com\/([a-z]{2})\/podcast\/([^\s\/?#]+)\/(id\d+)/i);
    if (m) return "https://embed.podcasts.apple.com/" + m[1] + "/podcast/" + m[2] + "/" + m[3];
    return "";
  }
  function kindOf(src) { return /castbox/.test(src) ? "castbox" : /spotify/.test(src) ? "spotify" : "other"; }
  function castboxPage(p) {
    var c = String(p.castbox || ""), m = c.match(/-id(\d{4,})/) || c.match(/\/vh\/(\d{4,})/) || c.match(/^\D{0,3}(\d{4,})\D{0,3}$/);
    if (m) return "https://castbox.fm/vh/" + m[1];
    return /castbox\.fm\//i.test(String(p.podcast_link || "")) ? String(p.podcast_link) : "";
  }
  function youtubeId(u) {
    var m = String(u || "").match(/(?:v=|youtu\.be\/|embed\/|shorts\/)([\w-]{11})/);
    return m ? m[1] : "";
  }

  /* ---------- ترتیب تصادفی مستقل ----------
     فقط برای همین صفحه است؛ هیچ مقدار تصادفی با صفحه‌ی پادکست‌ها مشترک نیست.
     اگر ترتیب تازه با ترتیب دفعه‌ی قبلِ همین صفحه یکی شد، دوباره می‌چینیم. */
  function rnd() {
    try { var a = new Uint32Array(1); crypto.getRandomValues(a); return a[0] / 4294967296; } catch (e) { return Math.random(); }
  }
  function signature() {
    var firstOf = {};
    data.slice().sort(function (a, b) { return a._rnd - b._rnd; }).forEach(function (p) { if (!firstOf[p._cat]) firstOf[p._cat] = p.id; });
    return Object.keys(firstOf).sort(function (a, b) { return catRank[a] - catRank[b]; }).map(function (c) { return firstOf[c]; }).join("|");
  }
  function shuffleAll() {
    var prev = ""; try { prev = localStorage.getItem("pp-listen-order") || ""; } catch (e) {}
    for (var t = 0; t < 4; t++) {
      catRank = {};
      data.forEach(function (p) { p._rnd = rnd(); });
      data.forEach(function (p) { if (catRank[p._cat] == null) catRank[p._cat] = rnd(); });
      if (data.length < 3 || signature() !== prev) break;
    }
    try { localStorage.setItem("pp-listen-order", signature()); } catch (e) {}
  }

  /* ---------- حالت ---------- */
  var data = [], cat = "", current = null, catRank = {}, SE = null, noIntent = false, lastQ = "";
  var qEl = $("#q");
  var PLAY = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>';
  /* موج صدای جداکننده‌ی بین دسته‌ها: همان موج صفحه‌ی اصلی (استایلش در pp-dir.css و فایل‌های بعدی است) */
  var WAVE = (function () {
    var bars = "";
    for (var i = 0; i < 48; i++) {
      var h = 8 + Math.round(Math.abs(Math.sin(i * 0.55) * Math.cos(i * 0.21)) * 26);
      bars += '<rect class="b" style="--i:' + i + '" x="' + (i * 10 + 3) + '" y="' + (20 - h / 2) + '" width="4" height="' + h + '" rx="2"/>';
    }
    return '<div class="pd-wave" aria-hidden="true"><svg viewBox="0 0 480 40" preserveAspectRatio="none" focusable="false">' + bars + "</svg></div>";
  })();
  var HEAD = '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 15v-3a8 8 0 0 1 16 0v3"/><rect x="3" y="14" width="4" height="6" rx="1.5"/><rect x="17" y="14" width="4" height="6" rx="1.5"/></svg>';

  function prep(p) {
    p._src = playerSrc(p);
    p._eps = (p.eps || []).filter(function (e) { return e && e.a; });
    p._cat = p.category || "سایر";
    p._hay = norm([p.title, p.description, p.category, p.city, (p.tags || []).join(" ")].join(" "));
    p._rnd = 0;
    p._new = window.PPOrder ? window.PPOrder.isNew(p) : false;
    return p;
  }
  function match(p, f, skipCat) {
    if (!skipCat && f.cat && p._cat !== f.cat) return false;
    if (f.q) {
      if (f.S) { if (!f.S.score[p._sid]) return false; }            // موتور جست‌وجوی مشترک با صفحه‌ی اصلی
      else { var w = f.q.split(" "); for (var i = 0; i < w.length; i++) if (p._hay.indexOf(w[i]) === -1) return false; }
    }
    return true;
  }
  function read() {
    var raw = qEl ? qEl.value : "";
    if (raw !== lastQ) { noIntent = false; lastQ = raw; }
    var q = norm(raw);
    return { q: q, cat: cat, S: (SE && q) ? SE.search(raw, { intents: !noIntent }) : null };
  }
  function intentHtml(S) {
    if (!S) return "";
    if (S.ignoredIntents) return ' <span class="pd-intent">برداشت خودکار خاموش است <button type="button" class="pd-useint">فعال‌سازی</button></span>';
    var h = "";
    if (S.intents.length) {
      var by = {}, order = [];
      S.intents.forEach(function (i) { if (!by[i.dim]) { by[i.dim] = []; order.push(i.dim); } by[i.dim].push(i.label); });
      h += ' <span class="pd-intent">برداشت: <b>' + order.map(function (d) { return esc(by[d].join(" یا ")); }).join("</b> و <b>") + '</b> <button type="button" class="pd-noint">فقط متن را جست‌وجو کن</button></span>';
    }
    if (S.relaxed) h += ' <span class="pd-intent">' + (S.dropped ? "با شرط‌های بالا نتیجه‌ای نبود؛ نزدیک‌ترین‌ها بدون آن شرط‌ها نشان داده شد." : "نتیجه‌ی دقیقی نبود؛ نزدیک‌ترین‌ها نشان داده شد.") + "</span>";
    return h;
  }

  /* ---------- نمایش ---------- */
  function statusBadge(p) {
    var s = String(p.status || "active").trim().toLowerCase();
    var info = s === "inactive" || s === "paused" || s === "غیرفعال" ? ["inactive", "غیرفعال"] :
      s === "stopped" || s === "متوقف" || s === "متوقف‌شده" || s === "ended" || s === "تمام‌شده" ? ["stopped", "متوقف"] :
      s === "unknown" ? ["unknown", "نیازمند بررسی"] : ["active", "فعال"];
    return '<span class="pd-status pd-status--' + info[0] + '" role="img" aria-label="وضعیت پادکست: ' + info[1] + '" title="' + info[1] + '"></span>';
  }

  function card(p) {
    var logo = p.logo ? '<img src="' + esc(p.logo) + '" alt="" loading="lazy" decoding="async" width="72" height="72">' : "<i>" + esc((p.title || "").trim().charAt(0)) + "</i>";
    var status = String(p.status || "unknown").trim().toLowerCase()
      .replace(/[\u064B-\u065F\u0670]/g, "")
      .replace(/[\u200c\u200f\u200e\s_-]+/g, "");
    status = status === "active" || status === "فعال" ? "active" :
      status === "inactive" || status === "paused" || status === "غیرفعال" ? "inactive" :
      status === "stopped" || status === "ended" || status === "متوقف" || status === "متوقفشده" || status === "تمامشده" ? "stopped" : "unknown";
    return '<button type="button" class="pd-card pl-card pd-card--' + status + '" data-id="' + esc(p.id) + '"' + (current && current.id === p.id ? ' aria-current="true"' : "") + ">" +
      '<span class="pd-logo">' + logo + "</span>" +
      '<span class="pd-body">' + (p._new ? '<span class="pd-b new">جدید</span>' : "") + "<h3>" + esc(p.title) + "</h3>" +
      (p.description ? '<span class="pd-desc">' + esc(p.description) + "</span>" : "") +
      '<span class="pl-play">' + PLAY + "پخش</span></span></button>";
  }
  function render() {
    var f = read();
    var list = data.filter(function (p) { return match(p, f); });
    if (f.cat || f.S) {
      if (window.PPOrder) list = window.PPOrder.order(list, "listen:" + (f.cat || "all"));
      else list.sort(function (a, b) { return a._rnd - b._rnd; });
    } // در نمای دسته‌بندی‌شده، ترتیب هر دسته فقط یک‌بار و مستقل تعیین می‌شود.
    if (f.S) list.sort(function (a, b) { return (f.S.score[b._sid] || 0) - (f.S.score[a._sid] || 0); });     // با جست‌وجو: به ترتیب ارتباط
    $("#pl-count").innerHTML = esc(toFa(list.length) + " پلیر" + (f.q || f.cat ? " مطابق فیلترها" : "")) + intentHtml(f.S);

    if (!list.length) {
      out.innerHTML = '<p class="pd-empty">پلیری با این فیلتر پیدا نشد.</p>';
    } else if (!f.cat && !f.S) {
      var groups = {}, order = [];
      list.forEach(function (p) { if (!groups[p._cat]) { groups[p._cat] = []; order.push(p._cat); } groups[p._cat].push(p); });
      if (window.PPOrder) {
        order.forEach(function (c) { if (catRank[c] == null) catRank[c] = rnd(); });
        order.sort(function (a, b) { return catRank[a] - catRank[b]; });   // ترتیب دسته‌ها: تصادفی با هر لود صفحه
        order.forEach(function (c) { groups[c] = window.PPOrder.order(groups[c], "listen:" + c); });
      } else order.sort(function (a, b) { return catRank[a] - catRank[b]; });
      out.innerHTML = order.map(function (c, idx) {
        return (idx ? WAVE : "") + '<section class="pd-group" aria-label="' + esc(c) + '"><h2 class="pd-cat">' +
          '<a class="pd-cat-link" href="?category=' + encodeURIComponent(c) + '" data-cat="' + esc(c) + '"><span class="pd-cat-ic">' + HEAD + "</span>" +
          esc(c) + " <small>" + toFa(groups[c].length) + '</small><span class="pd-more">مشاهده‌ی همه <span aria-hidden="true">←</span></span></a></h2>' +
          '<div class="pd-row-wrap">' +
          '<button type="button" class="pd-arrow pd-prev" data-dir="prev" aria-label="حرکت به سمت راست: ' + esc(c) + '"><span aria-hidden="true">›</span></button>' +
          '<div class="pd-row pl-row" tabindex="0">' + groups[c].map(card).join("") + "</div>" +
          '<button type="button" class="pd-arrow pd-next" data-dir="next" aria-label="حرکت به سمت چپ: ' + esc(c) + '"><span aria-hidden="true">‹</span></button>' +
          "</div></section>";
      }).join("");
    } else {
      out.innerHTML = '<div class="pd-grid">' + list.map(card).join("") + "</div>";
    }
    markScrollable(); chips(f); counts(f);
  }
  function markScrollable() {
    $$(".pd-row-wrap", out).forEach(function (w) { var r = $(".pd-row", w); w.classList.toggle("no-scroll", r.scrollWidth <= r.clientWidth + 4); });
  }
  window.addEventListener("resize", markScrollable);

  function chips(f) {
    var h = "";
    function add(k, t) { h += '<button type="button" class="pd-chip" data-k="' + k + '">' + esc(t) + ' <span aria-hidden="true">×</span><span class="sr">حذف</span></button>'; }
    if (f.q) add("q", "جست‌وجو: " + qEl.value.trim());
    if (f.cat) add("cat", "دسته: " + f.cat);
    $("#pl-chips").innerHTML = h;
  }
  /* شمارنده‌ی ستون راست = تعداد پلیرهای هر دسته */
  function counts(f) {
    var by = {}, total = 0;
    data.forEach(function (p) { if (match(p, f, true)) { by[p._cat] = (by[p._cat] || 0) + 1; total++; } });
    $$(".pp-cats a").forEach(function (a) {
      var c = a.getAttribute("data-cat"), n = c ? (by[c] || 0) : total, b = $(".n", a);
      if (b) b.textContent = toFa(n);
      a.classList.toggle("zero", n === 0 && c !== cat);
      if (c === cat) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current");
    });
  }

  /* ---------- صحنه‌ی پخش ---------- */
  function select(p, scroll) {
    current = p;
    try { history.replaceState(null, "", location.pathname + "?p=" + encodeURIComponent(p.id)); } catch (e) {}
    var src = p._src, kind = kindOf(src), yt = youtubeId(p.youtube);
    stage.innerHTML =
      '<div class="pl-head">' + (p.logo ? '<img src="' + esc(p.logo) + '" alt="" width="68" height="68">' : "<i>" + esc((p.title || "").trim().charAt(0)) + "</i>") +
      "<div><h2>" + esc(p.title) + "</h2><small>" + esc(p._cat) + "</small></div></div>" +
      '<div id="pl-slot">' + (window.PPPlayer ? '<p class="pp-poster-note">پلیر به‌صورت شناور باز می‌شود و هنگام گشت‌وگذار در سایت هم پخش ادامه دارد.</p><button type="button" class="pp-poster-btn" id="pl-play" aria-label="پخش ' + esc(p.title) + '">' + PLAY + 'پخش پادکست</button>' : "") + "</div>" +
      (yt ? '<h3 class="pl-sub">قسمت منتخب در یوتیوب</h3><div id="pl-yt"></div>' : "") +
      '<div class="pl-links"><a href="' + esc(p.url) + '">صفحه‌ی معرفی پادکست</a></div>';
    renderEpList(p); loadAllEps(p);
    function mount(id, cls, url, title, allow) {
      var slot = document.getElementById(id); if (!slot) return;
      var f = document.createElement("iframe");
      f.className = cls; f.src = url; f.title = title; f.loading = "lazy";
      f.setAttribute("allow", allow || "autoplay; encrypted-media; clipboard-write");
      f.setAttribute("allowfullscreen", ""); f.referrerPolicy = "strict-origin-when-cross-origin";
      f.setAttribute("sandbox", "allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox allow-presentation");
      slot.appendChild(f);
    }
    if (window.PPPlayer) {
      var pb = document.getElementById("pl-play");
      if (pb) pb.addEventListener("click", function () { playFloat(p); });
    } else if (src) mount("pl-slot", "e-" + kind, src, "پلیر " + p.title);
    if (yt) mount("pl-yt", "e-youtube", "https://www.youtube-nocookie.com/embed/" + yt, "قسمت منتخب " + p.title, "accelerometer; encrypted-media; picture-in-picture");
    $$(".pl-card", out).forEach(function (b) { if (b.getAttribute("data-id") === p.id) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); });
    if (scroll) stage.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  /* فهرست کامل قسمت‌ها: فایل جدای هر پادکست، بعد از انتخاب بار می‌شود (اولش ۸ قسمت آماده است) */
  var EPS_BASE = String(window.PP_DATA_URL || "/podcasts.json").replace(/podcasts\.json.*$/, "") + "assets/eps/";
  function epsUrl(p) { return EPS_BASE + encodeURIComponent(p.id) + ".json"; }
  var SHOW = 20;                                         // تعداد اولیه‌ی قسمت‌های نمایش‌داده‌شده در فهرست
  function renderEpList(p) {
    var slot = document.getElementById("pl-slot");
    if (!slot || current !== p) return;
    var old = $(".pp-eplist", slot); if (old) old.remove();
    var oldMore = $(".pp-more-btn", slot); if (oldMore) oldMore.remove();
    if (p._eps.length < 2) return;
    slot.setAttribute("data-pp-playlist", ""); slot.setAttribute("data-title", p.title); slot.setAttribute("data-logo", p.logo || ""); slot.setAttribute("data-eps-url", epsUrl(p));
    var ul = document.createElement("ul"); ul.className = "pp-eplist"; ul.setAttribute("aria-label", "قسمت‌ها");
    slot.appendChild(ul);
    if (window.PPPlayer && window.PPPlayer.fillList) window.PPPlayer.fillList(ul, p._eps, "", p.logo);
    else p._eps.slice(0, 100).forEach(function (e) {
      var li = document.createElement("li"), b = document.createElement("button"), sp = document.createElement("span");
      b.type = "button"; b.setAttribute("data-pp-audio", e.a); b.setAttribute("data-t", e.t || ""); b.title = e.t || "";
      b.innerHTML = PLAY; sp.textContent = e.t || ""; b.appendChild(sp); li.appendChild(b); ul.appendChild(li);
    });
  }
  function loadAllEps(p) {
    if (!window.fetch || p._epsAll) return;
    p._epsAll = true;
    fetch(epsUrl(p), { credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw 0; return r.json(); })
      .then(function (j) {
        var list = (j || []).filter(function (e) { return e && e.a; });
        if (list.length > p._eps.length) { p._eps = list; if (current === p) renderEpList(p); }
      }).catch(function () { p._epsAll = false; });
  }

  function playFloat(p) {
    if (!p._eps.length && !p._src) return;
    function go() {
      window.PPPlayer.open(p._eps.length
        ? { eps: p._eps.map(function (e) { return { t: e.t, a: e.a, i: e.i }; }), index: 0, title: p.title, logo: p.logo || "", epsUrl: epsUrl(p) }
        : { src: p._src, title: p.title, page: castboxPage(p) || p.podcast_link || "" });
    }
    if (window.PPPlayer) return go();
    // اگر اسکریپت پلیر شناور هنوز لود نشده بود (کش قدیمی)، همین‌جا لودش می‌کنیم
    var me = document.querySelector('script[src*="pp-listen.js"]');
    if (!me) return;
    var sc = document.createElement("script");
    sc.src = me.src.replace(/pp-listen\.js/, "pp-float-player.js");
    sc.onload = function () { if (window.PPPlayer) go(); };
    document.head.appendChild(sc);
  }

  /* ---------- رویدادها ---------- */
  function setCat(c) { cat = c || ""; render(); }
  out.addEventListener("click", function (e) {
    var a = e.target.closest(".pd-arrow");
    if (a) {
      var wrap = a.closest(".pd-row-wrap");
      var row = wrap && $(".pd-row", wrap);
      if (!row) return;
      var step = Math.max(240, row.clientWidth * 0.85);
      /* فلشِ سمت چپ به چپ و فلشِ سمت راست به راست حرکت می‌کند؛
         این جهت در ریل RTL کروم نیز با scrollLeft منفی درست عمل می‌کند. */
      var delta = a.classList.contains("pd-prev") ? -step : step;
      row.scrollBy({ left: delta, behavior: "smooth" });
      return;
    }
    var t = e.target.closest(".pd-cat-link");
    if (t && !(e.metaKey || e.ctrlKey || e.shiftKey)) { e.preventDefault(); setCat(t.getAttribute("data-cat")); var h = $(".pd-head"); if (h) h.scrollIntoView({ behavior: "smooth", block: "start" }); return; }
    var b = e.target.closest(".pl-card");
    if (b) { var p = data.filter(function (x) { return x.id === b.getAttribute("data-id"); })[0]; if (p) { select(p, true); playFloat(p); } }
  });
  $("#pl-count").addEventListener("click", function (e) {
    if (e.target.closest(".pd-noint")) { noIntent = true; render(); }
    else if (e.target.closest(".pd-useint")) { noIntent = false; render(); }
  });
  $("#pl-chips").addEventListener("click", function (e) {
    var b = e.target.closest(".pd-chip"); if (!b) return;
    if (b.getAttribute("data-k") === "q" && qEl) qEl.value = ""; else cat = "";
    render();
  });
  $$(".pp-cats a").forEach(function (a) {                      // ستون راست روی همین صفحه فیلتر می‌کند
    a.addEventListener("click", function (e) {
      if (e.metaKey || e.ctrlKey || e.shiftKey) return;
      e.preventDefault(); setCat(a.getAttribute("data-cat"));
    });
  });
  if (qEl) {
    var t0; qEl.addEventListener("input", function () { clearTimeout(t0); t0 = setTimeout(render, 90); });
    if (qEl.form) qEl.form.addEventListener("submit", function (e) { e.preventDefault(); render(); });
  }

  function qs0(u) { u.delete("p"); var t = u.toString(); return t ? "?" + t : ""; }

  /* ---------- شروع ---------- */
  fetch(window.PP_DATA_URL)
    .then(function (r) { if (!r.ok) throw 0; return r.json(); })
    .then(function (d) {
      data = d.map(prep).filter(function (p) { return p._eps.length || p._src; });
      if (!data.length) {
        stage.innerHTML = '<p class="pd-empty">هنوز قسمتی برای پخش آماده نیست. کمی بعد دوباره سر بزنید.</p>';
        out.innerHTML = ""; return;
      }
      SE = window.PPSearch && PPSearch.create ? PPSearch.create() : null;   // فهرست جدا: فقط پادکست‌های دارای پلیر
      if (SE) SE.build(data);
      if (!window.PPOrder) shuffleAll();  // اگر ماژول ترتیب منصفانه نبود، همان تصادفی قبلی
      var u = new URLSearchParams(location.search), want = u.get("p") || decodeURIComponent(location.hash.slice(1));
      /* ریلود (F5): پادکست انتخاب‌شده‌ی دفعه‌ی قبل در آدرس (?p=...) می‌ماند و باعث می‌شد صحنه‌ی بالای صفحه تکراری باشد
         و انگار چیزی عوض نشده. در ریلود آن را کنار می‌گذاریم تا مثل صفحه‌ی اصلی هر بار تازه چیده شود؛
         لینک اشتراکی با ?p و دکمه‌ی «برگشت» مرورگر مثل قبل کار می‌کنند. */
      try {
        var nav = performance.getEntriesByType("navigation")[0];
        if (nav && nav.type === "reload" && want) { want = ""; history.replaceState(null, "", location.pathname + (qs0(u))); }
      } catch (e) {}
      var qs = u.get("category"); if (qs) { var n = norm(qs); data.some(function (p) { if (norm(p._cat) === n) { cat = p._cat; return true; } }); }
      var first = data.filter(function (p) { return p.id === want; })[0] || data[Math.floor(rnd() * data.length)];
      render(); select(first, false);
    })
    .catch(function () { stage.innerHTML = '<p class="pd-empty">بارگذاری فهرست انجام نشد. صفحه را دوباره باز کنید.</p>'; });
})();
