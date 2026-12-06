(function () {
  "use strict";
  if (window.__noysAnalyticsLoaded) return;
  window.__noysAnalyticsLoaded = true;

  try {
    if (navigator.doNotTrack === "1" || window.doNotTrack === "1" || navigator.globalPrivacyControl === true) return;
  } catch (_) {}

  var endpoint = "https://noysdc-ir-core.younes-shojaei.workers.dev/api/v1/analytics/page-view";
  function makeId() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") return window.crypto.randomUUID();
    return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, function (c) {
      var r = Math.random() * 16 | 0;
      return (c === "x" ? r : (r & 3 | 8)).toString(16);
    });
  }
  function storedId(storage, key, ttl) {
    try {
      var now = Date.now();
      var saved = JSON.parse(storage.getItem(key) || "null");
      if (saved && saved.id && saved.expires > now) return saved.id;
      var id = makeId();
      storage.setItem(key, JSON.stringify({ id: id, expires: now + ttl }));
      return id;
    } catch (_) {
      return makeId();
    }
  }

  var visitorId = storedId(window.localStorage, "noys_analytics_visitor", 24 * 60 * 60 * 1000);
  var sessionId = storedId(window.sessionStorage, "noys_analytics_session", 12 * 60 * 60 * 1000);
  var referrerHost = "";
  try {
    if (document.referrer) referrerHost = new URL(document.referrer).hostname;
  } catch (_) {}

  var params = new URLSearchParams(window.location.search);
  var payload = {
    visitor_id: visitorId,
    session_id: sessionId,
    path: window.location.pathname || "/",
    referrer_host: referrerHost,
    utm_source: params.get("utm_source") || "",
    utm_medium: params.get("utm_medium") || "",
    utm_campaign: params.get("utm_campaign") || ""
  };
  var body = JSON.stringify(payload);
  try {
    var beacon = new Blob([body], { type: "text/plain;charset=UTF-8" });
    if (navigator.sendBeacon && navigator.sendBeacon(endpoint, beacon)) return;
  } catch (_) {}
  try {
    fetch(endpoint, {
      method: "POST",
      mode: "cors",
      credentials: "omit",
      headers: { "Content-Type": "text/plain;charset=UTF-8" },
      body: body,
      keepalive: true
    }).catch(function () {});
  } catch (_) {}
})();
