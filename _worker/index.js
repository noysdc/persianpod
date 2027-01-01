// Cloudflare Worker: receives the PersianPod questionnaire (POST /api/form)
// and emails it to your verified inbox through Cloudflare Email Routing.
// No third-party form service and no API key.
import { EmailMessage } from "cloudflare:email";

const FROM = "form@persianpod.ir";            // any address on persianpod.ir (Email Routing must be enabled)
const MAX_BYTES = 3 * 1024 * 1024;
const MAX_LOGO_BYTES = 2 * 1024 * 1024;

const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json; charset=utf-8" } });

function b64utf8(str) {
  const bytes = new TextEncoder().encode(str);
  let bin = "";
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin);
}
const wrap = (b) => b.replace(/.{1,76}/g, "$&\r\n").trimEnd();
const clean = (s) => String(s).replace(/[\r\n]+/g, " ").trim();

function buildRaw({ subject, body, replyTo, to }) {
  const headers = [
    `From: ${b64word("پرشین‌پاد")} <${FROM}>`,
    `To: ${to}`,
    `Subject: =?UTF-8?B?${b64utf8(subject)}?=`,
    `Date: ${new Date().toUTCString()}`,
    `Message-ID: <${crypto.randomUUID()}@persianpod.ir>`,
    "MIME-Version: 1.0",
    "Content-Type: text/plain; charset=UTF-8",
    "Content-Transfer-Encoding: base64",
  ];
  if (replyTo && /^\S+@\S+\.\S+$/.test(replyTo)) headers.push(`Reply-To: ${replyTo}`);
  return headers.join("\r\n") + "\r\n\r\n" + wrap(b64utf8(body)) + "\r\n";
}
function b64word(s) { return `=?UTF-8?B?${b64utf8(s)}?=`; }

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/api/form/health" && request.method === "GET") {
      let inboxTableReady = false;
      if (env.DB) {
        try { await env.DB.prepare("SELECT 1 FROM registration_submissions LIMIT 1").first(); inboxTableReady = true; }
        catch { inboxTableReady = false; }
      }
      return json({ ok: true, service: "persianpod-form", dbBindingConfigured: !!env.DB, inboxTableReady });
    }
    if (url.pathname !== "/api/form") return new Response("Not found", { status: 404 });
    if (request.method !== "POST") return json({ success: false, message: "Method not allowed" }, 405);
    const recipient = clean(env.FORM_TO || "");
    if (!/^\S+@\S+\.\S+$/.test(recipient)) return json({ success: false, message: "Form delivery is not configured" }, 503);

    const len = Number(request.headers.get("content-length") || 0);
    if (len > MAX_BYTES) return json({ success: false, message: "Too large" }, 413);

    let data = {}, body = "", title = "", rss = "", logoBytes = null, logoMime = "", replyTo = "";
    const contentType = request.headers.get("content-type") || "";
    try {
      if (contentType.includes("multipart/form-data")) {
        const fd = await request.formData();
        if (clean(fd.get("hp_url") || "")) return json({ success: true });
        const md = fd.get("md");
        if (!(md instanceof Blob)) return json({ success: false, message: "Missing form file" }, 400);
        body = await md.text();
        title = clean(fd.get("title") || "درخواست جدید ثبت پادکست");
        const logo = fd.get("logo");
        if (logo instanceof Blob && logo.size) {
          if (!/^image\/(png|jpeg|webp)$/.test(logo.type) || logo.size > MAX_LOGO_BYTES) return json({ success: false, message: "Invalid logo" }, 400);
          logoBytes = new Uint8Array(await logo.arrayBuffer()); logoMime = logo.type;
        }
        const fm = (key) => { const m = body.match(new RegExp("^" + key + ":\\s*[\\\"']?([^\\\"'\\r\\n]+)", "m")); return m ? m[1].trim() : ""; };
        rss = fm("rss"); replyTo = fm("email");
      } else {
        data = await request.json();
        if (!data || typeof data !== "object") return json({ success: false, message: "Bad data" }, 400);
        if (data.botcheck) return json({ success: true });
        const skip = new Set(["access_key", "subject", "from_name", "botcheck"]);
        body = Object.keys(data)
          .filter((k) => !skip.has(k) && String(data[k]).trim() !== "")
          .map((k) => `${clean(k)}:\n${String(data[k]).slice(0, 20000)}`)
          .join("\n\n");
        title = clean(data.title || data.name_fa || "درخواست جدید ثبت پادکست");
        rss = clean(data.rss || "");
        replyTo = clean(data.email || "");
      }
    } catch { return json({ success: false, message: "Bad form data" }, 400); }
    if (!body) return json({ success: false, message: "Empty" }, 400);
    if (body.length > MAX_BYTES) return json({ success: false, message: "Too large" }, 413);

    // Additive inbox copy: failure here must never block the existing email/Telegram notifications.
    let inboxStored = false;
    if (env.DB) {
      try {
        await env.DB.prepare(`CREATE TABLE IF NOT EXISTS registration_submissions (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          received_at INTEGER NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending',
          title TEXT NOT NULL DEFAULT '',
          rss TEXT NOT NULL DEFAULT '',
          email TEXT NOT NULL DEFAULT '',
          markdown TEXT NOT NULL,
          logo BLOB,
          logo_mime TEXT NOT NULL DEFAULT '',
          email_status TEXT NOT NULL DEFAULT 'pending'
        )`).run();
        await env.DB.prepare("CREATE INDEX IF NOT EXISTS idx_registration_received ON registration_submissions(received_at DESC)").run();
        await env.DB.prepare("CREATE INDEX IF NOT EXISTS idx_registration_status ON registration_submissions(status, received_at DESC)").run();
        await env.DB.prepare("INSERT INTO registration_submissions(received_at,status,title,rss,email,markdown,logo,logo_mime,email_status) VALUES(?,?,?,?,?,?,?,?,?)")
          .bind(Date.now(), "pending", title.slice(0,300), rss.slice(0,1000), replyTo.slice(0,320), body.slice(0,190000), logoBytes, logoMime, "pending").run();
        inboxStored = true;
      } catch (e) {
        console.error("PersianPod registration inbox insert failed:", e && e.message ? e.message : e);
      }
    }

    const subject = clean(data.subject || "پرسشنامه‌ی جدید معرفی پادکست — PersianPod");
    const raw = buildRaw({ subject, body, replyTo, to: recipient });

    try {
      await env.EMAIL.send(new EmailMessage(FROM, recipient, raw));
    } catch (e) {
      return json({ success: false, message: "Send failed" }, 502);
    }
    return json({ success: true, inboxStored });
  },
};
