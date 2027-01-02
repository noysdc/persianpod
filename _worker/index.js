// Cloudflare Worker: receives the PersianPod questionnaire (POST /api/form)
// and emails it to your verified inbox through Cloudflare Email Routing.
// No third-party form service and no API key.
import { EmailMessage } from "cloudflare:email";

const FROM = "form@persianpod.ir";            // any address on persianpod.ir (Email Routing must be enabled)
const MAX_BYTES = 3 * 1024 * 1024;
const MAX_LOGO_BYTES = 2 * 1024 * 1024;

const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });

function b64utf8(str) {
  const bytes = new TextEncoder().encode(str);
  let bin = "";
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin);
}
const wrap = (b) => b.replace(/.{1,76}/g, "$&\r\n").trimEnd();
const clean = (s) => String(s).replace(/[\r\n]+/g, " ").trim();

function b64bytes(bytes) {
  let bin = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    bin += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(bin);
}
function buildRaw({ subject, body, replyTo, to, logoBytes, logoMime, title }) {
  const boundary = "persianpod-" + crypto.randomUUID().replace(/-/g, "");
  const headers = [
    `From: ${b64word("پرشین‌پاد")} <${FROM}>`,
    `To: ${to}`,
    `Subject: =?UTF-8?B?${b64utf8(subject)}?=`,
    `Date: ${new Date().toUTCString()}`,
    `Message-ID: <${crypto.randomUUID()}@persianpod.ir>`,
    "MIME-Version: 1.0",
    `Content-Type: multipart/mixed; boundary="${boundary}"`,
  ];
  if (replyTo && /^\S+@\S+\.\S+$/.test(replyTo)) headers.push(`Reply-To: ${replyTo}`);
  let raw = headers.join("\r\n") + "\r\n\r\n";
  raw += `--${boundary}\r\nContent-Type: text/plain; charset=UTF-8\r\nContent-Transfer-Encoding: base64\r\n\r\n${wrap(b64utf8((title ? title + "\n\n" : "") + body))}\r\n`;
  if (logoBytes && logoBytes.length) {
    const ext = logoMime === "image/png" ? "png" : logoMime === "image/webp" ? "webp" : "jpg";
    const filename = "persianpod-cover." + ext;
    raw += `--${boundary}\r\nContent-Type: ${logoMime}; name="${filename}"\r\nContent-Disposition: attachment; filename="${filename}"\r\nContent-Transfer-Encoding: base64\r\n\r\n${wrap(b64bytes(logoBytes))}\r\n`;
  }
  return raw + `--${boundary}--\r\n`;
}
async function sendTelegram(env, { title, body, logoBytes, logoMime }) {
  const token = clean(env.TELEGRAM_BOT_TOKEN || "");
  // Keep registration forms on the configured private group; never use the public channel.
  const chatId = clean(env.TELEGRAM_TARGET_CHAT_ID || "");
  if (!token || !chatId) {
    return { configured: false, documentSent: false, photoSent: false, documentError: "", photoError: "" };
  }

  const api = "https://api.telegram.org/bot" + token + "/";
  const safeTitle = clean(title || "درخواست جدید ثبت پادکست").slice(0, 180);
  const safeName = (safeTitle.normalize("NFKD").replace(/[^\p{L}\p{N}-]+/gu, "-").replace(/^-+|-+$/g, "").slice(0, 70) || "podcast-registration");
  const markdown = (body || "").replace(/\r\n/g, "\n");
  const document = new Blob([markdown], { type: "text/markdown; charset=utf-8" });
  let documentSent = false;
  let photoSent = !logoBytes || !logoBytes.length;
  let documentError = "";
  let photoError = "";

  // Historical delivery format: the complete form is a real Markdown file.
  try {
    const fd = new FormData();
    fd.set("chat_id", chatId);
    fd.set("caption", "درخواست جدید ثبت پادکست: " + safeTitle);
    fd.set("document", document, safeName + ".md");
    const response = await fetch(api + "sendDocument", { method: "POST", body: fd });
    const result = await response.json().catch(() => ({}));
    documentSent = response.ok && result.ok === true;
    if (!documentSent) {
      documentError = String(result.description || ("HTTP " + response.status)).slice(0, 300);
      console.error("PersianPod Telegram Markdown delivery failed:", documentError);
    }
  } catch (e) {
    documentError = String(e && e.message ? e.message : e).slice(0, 300);
    console.error("PersianPod Telegram Markdown delivery failed:", documentError);
  }

  // Send the submitted cover separately as an original file; preserve WebP without photo compression.
  if (logoBytes && logoBytes.length) {
    try {
      const ext = logoMime === "image/png" ? "png" : logoMime === "image/webp" ? "webp" : "jpg";
      const fd = new FormData();
      fd.set("chat_id", chatId);
      fd.set("caption", "فایل کاور درخواست: " + safeTitle);
      fd.set("document", new Blob([logoBytes], { type: logoMime }), safeName + "-cover." + ext);
      const response = await fetch(api + "sendDocument", { method: "POST", body: fd });
      const result = await response.json().catch(() => ({}));
      photoSent = response.ok && result.ok === true;
      if (!photoSent) {
        photoError = String(result.description || ("HTTP " + response.status)).slice(0, 300);
        console.error("PersianPod Telegram cover document delivery failed:", photoError);
      }
    } catch (e) {
      photoError = String(e && e.message ? e.message : e).slice(0, 300);
      console.error("PersianPod Telegram cover document delivery failed:", photoError);
    }
  }

  return { configured: true, documentSent, photoSent, documentError, photoError };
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

      // Verify the live Telegram credentials without exposing the token or chat ID.
      let telegramBotIdentityOk = false;
      let telegramBotUsername = "";
      let telegramBotId = null;
      let telegramChatAccessible = false;
      let telegramBotError = "";
      let telegramChatError = "";
      const telegramToken = clean(env.TELEGRAM_BOT_TOKEN || "");
      const telegramChatId = clean(env.TELEGRAM_TARGET_CHAT_ID || "");
      if (telegramToken) {
        const telegramApi = "https://api.telegram.org/bot" + telegramToken + "/";
        try {
          const meResponse = await fetch(telegramApi + "getMe");
          const me = await meResponse.json().catch(() => ({}));
          telegramBotIdentityOk = meResponse.ok && me.ok === true && me.result?.is_bot === true;
          if (telegramBotIdentityOk) {
            telegramBotUsername = String(me.result?.username || "");
            telegramBotId = Number.isSafeInteger(me.result?.id) ? me.result.id : null;
          }
          if (!telegramBotIdentityOk) telegramBotError = String(me.description || (me.ok === true ? "The configured token did not identify a Telegram bot." : ("HTTP " + meResponse.status))).slice(0, 160);
        } catch (e) {
          telegramBotError = String(e && e.message ? e.message : e).slice(0, 160);
        }
        if (telegramBotIdentityOk && telegramChatId) {
          try {
            const chatResponse = await fetch(telegramApi + "getChat", {
              method: "POST",
              headers: { "content-type": "application/json" },
              body: JSON.stringify({ chat_id: telegramChatId })
            });
            const chat = await chatResponse.json().catch(() => ({}));
            telegramChatAccessible = chatResponse.ok && chat.ok === true;
            if (!telegramChatAccessible) telegramChatError = String(chat.description || ("HTTP " + chatResponse.status)).slice(0, 160);
          } catch (e) {
            telegramChatError = String(e && e.message ? e.message : e).slice(0, 160);
          }
        }
      }
      return json({
        ok: true,
        service: "persianpod-form",
        dbBindingConfigured: !!env.DB,
        inboxTableReady,
        telegramConfigured: !!telegramToken,
        telegramChatConfigured: !!telegramChatId,
        telegramBotIdentityOk,
        telegramBotUsername,
        telegramBotId,
        telegramChatAccessible,
        telegramBotError,
        telegramChatError
      });
    }
    if (url.pathname !== "/api/form") return new Response("Not found", { status: 404 });
    if (request.method !== "POST") return json({ success: false, message: "Method not allowed" }, 405);
    const recipient = clean(env.FORM_TO || "");
    const emailConfigured = /^\S+@\S+\.\S+$/.test(recipient);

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
        const fm = (key) => { const m = body.match(new RegExp("^" + key + ":\\s*[\\\"']?([^\\\"'\r\n]+)", "m")); return m ? m[1].trim() : ""; };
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
    let submissionId = null;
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
        const saved = await env.DB.prepare("INSERT INTO registration_submissions(received_at,status,title,rss,email,markdown,logo,logo_mime,email_status) VALUES(?,?,?,?,?,?,?,?,?)")
          .bind(Date.now(), "pending", title.slice(0,300), rss.slice(0,1000), replyTo.slice(0,320), body.slice(0,190000), logoBytes, logoMime, "pending").run();
        submissionId = Number(saved?.meta?.last_row_id || 0) || null;
        inboxStored = true;
      } catch (e) {
        console.error("PersianPod registration inbox insert failed:", e && e.message ? e.message : e);
      }
    }

    const subject = clean(data.subject || "پرسشنامه‌ی جدید معرفی پادکست — PersianPod");
    let emailSent = false;
    if (emailConfigured && env.EMAIL) {
      try {
        const raw = buildRaw({ subject, body, replyTo, to: recipient, logoBytes, logoMime, title });
        await env.EMAIL.send(new EmailMessage(FROM, recipient, raw));
        emailSent = true;
      } catch (e) {
        console.error("PersianPod registration email delivery failed:", e && e.message ? e.message : e);
      }
    } else {
      console.error("PersianPod registration email delivery skipped: FORM_TO or EMAIL binding is not configured.");
    }

    const telegram = await sendTelegram(env, { title, body, logoBytes, logoMime });
    if (env.DB && submissionId) {
      try {
        await env.DB.prepare(`CREATE TABLE IF NOT EXISTS registration_telegram_delivery (
          submission_id INTEGER PRIMARY KEY,
          attempted_at INTEGER NOT NULL,
          configured INTEGER NOT NULL DEFAULT 0,
          document_sent INTEGER NOT NULL DEFAULT 0,
          photo_sent INTEGER NOT NULL DEFAULT 0,
          document_error TEXT NOT NULL DEFAULT '',
          photo_error TEXT NOT NULL DEFAULT ''
        )`).run();
        await env.DB.prepare("INSERT OR REPLACE INTO registration_telegram_delivery(submission_id,attempted_at,configured,document_sent,photo_sent,document_error,photo_error) VALUES(?,?,?,?,?,?,?)")
          .bind(submissionId, Date.now(), telegram.configured ? 1 : 0, telegram.documentSent ? 1 : 0, telegram.photoSent ? 1 : 0, telegram.documentError || "", telegram.photoError || "").run();
      } catch (e) {
        console.error("PersianPod Telegram delivery diagnostics could not be stored:", e && e.message ? e.message : e);
      }
    }
    const success = inboxStored || emailSent || telegram.documentSent || telegram.photoSent;
    return json({
      success,
      inboxStored,
      emailConfigured,
      emailSent,
      telegramConfigured: telegram.configured,
      telegramDocumentSent: telegram.documentSent,
      telegramPhotoSent: telegram.photoSent,
      telegramDocumentError: telegram.documentError || "",
      telegramPhotoError: telegram.photoError || "",
    }, success ? 200 : 502);
  },
};
