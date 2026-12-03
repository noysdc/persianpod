/* PersianPod: direct podcast-page and RSS lookup.
   Deliberately isolated from PPSearch and the advanced-filter pipeline. */
(function () {
  "use strict";
  var form = document.querySelector(".pp-search");
  var input = document.getElementById("q");
  if (!form || !input) return;

  var status = document.createElement("span");
  status.className = "pp-url-search-status";
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  status.style.cssText = "position:absolute;inset-inline:0;top:calc(100% + 6px);z-index:30;padding:7px 12px;border-radius:12px;background:var(--card,#fff);color:var(--ink,#222);box-shadow:0 4px 18px rgba(0,0,0,.12);font-size:.82rem;display:none";
  form.style.position = form.style.position || "relative";
  form.appendChild(status);

  function canonical(value, keepQuery) {
    try {
      var u = new URL(String(value || "").trim(), window.location.origin);
      if (u.protocol !== "http:" && u.protocol !== "https:") return "";
      u.hash = "";
      if (!keepQuery) u.search = "";
      u.pathname = u.pathname.replace(/\/+$/, "") || "/";
      return (u.origin + u.pathname + (keepQuery ? u.search : "")).toLowerCase();
    } catch (_) { return ""; }
  }
  function isWebAddress(value) {
    var s = String(value || "").trim();
    return /^(https?:\/\/|www\.)/i.test(s) || /^[\w.-]+\.[a-z]{2,}(?:[/:?#]|$)/i.test(s);
  }
  function show(message) {
    status.textContent = message;
    status.style.display = "block";
  }
  function hide() { status.style.display = "none"; status.textContent = ""; }

  form.addEventListener("submit", function (event) {
    var raw = input.value.trim();
    if (!isWebAddress(raw)) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    var entered = canonical(/^www\./i.test(raw) ? "https://" + raw : raw, true);
    if (!entered) { show("آدرس واردشده معتبر نیست."); return; }
    show("در حال شناسایی پادکست…");

    var endpoint = document.body.getAttribute("data-search") || "/search.json";
    var url = new URL(endpoint, window.location.href);
    url.searchParams.set("_url_lookup", String(Date.now()));
    fetch(url.href, { cache: "no-store", credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (response) {
        if (!response.ok) throw new Error("index");
        return response.json();
      })
      .then(function (items) {
        if (!Array.isArray(items)) throw new Error("format");
        var found = null;
        var pageInput = canonical(raw, false);
        for (var i = 0; i < items.length; i++) {
          var item = items[i] || {};
          var feed = canonical(item.rss, true);
          var page = canonical(item.url, false);
          if ((feed && feed === entered) || (page && page === pageInput)) {
            found = item;
            break;
          }
        }
        if (found && found.url) {
          window.location.assign(new URL(found.url, window.location.origin).href);
          return;
        }
        show("پادکستی با این آدرس در پرشین‌پاد پیدا نشد. می‌توانی نام پادکست را جست‌وجو کنی.");
      })
      .catch(function () {
        show("شناسایی آدرس فعلاً ممکن نشد؛ جست‌وجوی نام پادکست همچنان در دسترس است.");
      });
  }, true);

  input.addEventListener("input", function () {
    if (!isWebAddress(input.value)) hide();
  });
})();