(function () {
  "use strict";
  var rssPanel = document.getElementById("nw-rss-panel");
  var panel = document.getElementById("nw-castbox-panel");
  var tab = document.querySelector("[data-castbox-tab]");
  var rssTabs = Array.prototype.slice.call(document.querySelectorAll(".nw-tabs [data-view]"));
  var dateSelect = document.getElementById("nw-castbox-date");
  var search = document.getElementById("nw-castbox-search");
  var download = document.getElementById("nw-castbox-download");
  var status = document.getElementById("nw-castbox-status");
  var list = document.getElementById("nw-castbox-list");
  if (!panel || !tab || !list) return;

  var index = null, snapshot = null, currentDate = "", items = [];
  var FA = "۰۱۲۳۴۵۶۷۸۹";
  function fa(n) { return String(n).replace(/\d/g, function (d) { return FA[d]; }); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }[c]; }); }
  function safeUrl(s) { return /^https:\/\//i.test(s || "") ? s : ""; }
  function showCastbox(on, activeTab) {
    rssPanel.hidden = !!on;
    panel.hidden = !on;
    tab.setAttribute("aria-selected", on ? "true" : "false");
    rssTabs.forEach(function (b) { b.setAttribute("aria-selected", !on && b === activeTab ? "true" : "false"); });
  }
  tab.addEventListener("click", function () { showCastbox(true, null); });
  rssTabs.forEach(function (b) { b.addEventListener("click", function () { showCastbox(false, b); }); });

  list.addEventListener("error", function (event) {
    var img = event.target;
    if (!img || img.tagName !== "IMG" || !img.classList.contains("nw-castbox-cover")) return;
    var fallback = document.createElement("span");
    fallback.className = "nw-castbox-cover nw-castbox-placeholder";
    fallback.setAttribute("aria-hidden", "true");
    fallback.textContent = "♪";
    img.replaceWith(fallback);
  }, true);

  function render() {
    var q = (search.value || "").trim().toLocaleLowerCase();
    var filtered = items.filter(function (x) {
      return !q || (x.title + " " + (x.creator || "")).toLocaleLowerCase().indexOf(q) >= 0;
    });
    list.innerHTML = filtered.map(function (x) {
      var img = safeUrl(x.image);
      return '<li class="nw-castbox-row"><span class="nw-castbox-rank">' + fa(x.rank) + '</span>' +
        (img ? '<img class="nw-castbox-cover" src="' + esc(img) + '" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer">' : '<span class="nw-castbox-cover nw-castbox-placeholder" aria-hidden="true">♪</span>') +
        '<div class="nw-castbox-main"><h3>' + esc(x.title) + '</h3>' + (x.creator ? '<p>' + esc(x.creator) + '</p>' : '') + '</div>' +
        '<a class="nw-castbox-link" href="' + esc(safeUrl(x.url)) + '" target="_blank" rel="noopener noreferrer">کست‌باکس</a></li>';
    }).join("");
    if (!filtered.length) list.innerHTML = '<li class="nw-castbox-empty">موردی با این عبارت پیدا نشد.</li>';
    status.textContent = snapshot ? (snapshot.complete ? "آرشیو کامل" : "این روز ناقص دریافت شده و نباید به‌عنوان رتبه‌بندی کامل در نظر گرفته شود") +
      " · " + fa(snapshot.count) + " پادکست · " + currentDate : "برای این روز آرشیوی ثبت نشده است.";
  }

  function loadDate(date) {
    currentDate = date;
    status.textContent = "در حال دریافت فهرست…";
    list.innerHTML = "";
    var archiveBase = (window.PP_CASTBOX_INDEX || "/assets/data/castbox-top-shows/index.json").replace(/index\.json(?:\?.*)?$/, "");
    fetch(archiveBase + encodeURIComponent(date) + ".json", { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("not found"); return r.json(); })
      .then(function (data) {
        snapshot = data;
        items = Array.isArray(data.items) ? data.items : [];
        download.disabled = !items.length;
        render();
      })
      .catch(function () {
        snapshot = null; items = []; download.disabled = true;
        status.textContent = "آرشیو این روز در دسترس نیست.";
        list.innerHTML = '<li class="nw-castbox-empty">برای این تاریخ داده‌ای ثبت نشده است.</li>';
      });
  }

  function init() {
    fetch(window.PP_CASTBOX_INDEX || "/assets/data/castbox-top-shows/index.json", { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("not found"); return r.json(); })
      .then(function (data) {
        index = data;
        var snapshots = Array.isArray(data.snapshots) ? data.snapshots : [];
        dateSelect.innerHTML = snapshots.map(function (s) {
          return '<option value="' + esc(s.date) + '">' + esc(s.date) + (s.complete ? " · کامل" : " · ناقص") + " (" + fa(s.count) + ")</option>";
        }).join("");
        dateSelect.disabled = !snapshots.length;
        if (!snapshots.length) { status.textContent = "هنوز آرشیوی ثبت نشده است؛ پس از اجرای نخستین دریافت روزانه اینجا نمایش داده می‌شود."; return; }
        loadDate(snapshots[0].date);
      })
      .catch(function () {
        dateSelect.disabled = true;
        status.textContent = "هنوز آرشیوی ثبت نشده است. دریافت روزانه پس از فعال‌شدن گردش‌کار آغاز می‌شود.";
        list.innerHTML = '<li class="nw-castbox-empty">داده‌ای برای نمایش وجود ندارد.</li>';
      });
  }
  dateSelect.addEventListener("change", function () { if (dateSelect.value) loadDate(dateSelect.value); });
  search.addEventListener("input", render);
  download.addEventListener("click", function () {
    if (!snapshot || !items.length) return;
    var lines = ["# تاپ‌شو کست‌باکس ایران", "", "- تاریخ: " + snapshot.date, "- منبع: " + snapshot.source,
      "- تعداد: " + snapshot.count, "- وضعیت: " + (snapshot.complete ? "کامل" : "ناقص"), "", "| رتبه | نام پادکست | سازنده / ناشر | لینک کست‌باکس |", "|---:|---|---|---|"];
    items.forEach(function (x) {
      var cell = function (v) { return String(v || "").replace(/[|\r\n]/g, " ").trim(); };
      lines.push("| " + x.rank + " | " + cell(x.title) + " | " + cell(x.creator) + " | [مشاهده](" + safeUrl(x.url) + ") |");
    });
    var blob = new Blob(["\ufeff" + lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    var url = URL.createObjectURL(blob), a = document.createElement("a");
    a.href = url; a.download = "castbox-iran-top-shows-" + snapshot.date + ".md";
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  });
  init();
})();