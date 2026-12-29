// Cloudflare Worker: stores incoming PersianPod submissions in the shared D1 inbox
// and keeps the existing email notification. The admin panel reads the same D1 database.
import { EmailMessage } from "cloudflare:email";

const FROM = "form@persianpod.ir";
const TO = "YOUR_VERIFIED_GMAIL@gmail.com";
const MAX_BYTES = 1800 * 1024;
const MAX_LOGO_BYTES = 1200 * 1024;

const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });
const clean = (s) => String(s ?? "").replace(/[\r\n]+/g, " ").trim();
function b64utf8(str) {
  const bytes = new TextEncoder().encode(str);
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}
const wrap = (b) => b.replace(/.{1,76}/g, "$&\r\n").trimEnd();
function b64word(s) { return `=?UTF-8?B?${b64utf8(s)}?=`; }
function buildRaw({ subject, body, replyTo }) {
  const headers = [
    `From: ${b64word("پرشین‌پاد")} <${FROM}>`,
    `To: ${TO}`,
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
function fmValue(markdown, key) {
  const m = String(markdown || "").match(new RegExp("^" + key + ":\\s*[\\\"']?([^\\\"'\\r\\n]+)", "m"));
  return m ? m[1].trim() : "";
}
async function parseSubmission(request) {
  const type = request.headers.get("content-type") || "";
  if (type.includes("multipart/form-data")) {
    const fd = await request.formData();
    if (clean(fd.get("hp_url"))) return { bot: true };
    const md = fd.get("md");
    if (!(md instanceof Blob)) throw new Error("فایل فرم دریافت نشد.");
    const markdown = (await md.text()).slice(0, 190000);
    const title = clean(fd.get("title") || fmValue(markdown, "title") || "درخواست جدید ثبت پادکست");
    const logo = fd.get("logo");
    let logoBytes = null, logoMime = "";
    if (logo instanceof Blob && logo.size) {
      if (!/^image\/(png|jpeg|webp)$/.test(logo.type) || logo.size > MAX_LOGO_BYTES) throw new Error("لوگو باید PNG، JPG یا WebP و حداکثر ۱٫۲ مگابایت باشد.");
      logoBytes = new Uint8Array(await logo.arrayBuffer());
      logoMime = logo.type;
    }
    return { markdown, title, rss: fmValue(markdown, "rss"), email: fmValue(markdown, "email"), logoBytes, logoMime };
  }
  const data = await request.json();
  if (!data || typeof data !== "object") throw new Error("اطلاعات فرم معتبر نیست.");
  if (data.botcheck || data.hp_url) return { bot: true };
  const markdown = String(data.md || data.markdown || "");
  return { markdown, title: clean(data.title || "درخواست جدید ثبت پادکست"), rss: clean(data.rss || fmValue(markdown, "rss")), email: clean(data.email || fmValue(markdown, "email")), logoBytes: null, logoMime: "" };
}
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== "/api/form") return new Response("Not found", { status: 404 });
    if (request.method !== "POST") return json({ success: false, message: "Method not allowed" }, 405);
    if (!env.DB) return json({ success: false, message: "Inbox database is not configured" }, 503);
    const len = Number(request.headers.get("content-length") || 0);
    if (len > MAX_BYTES) return json({ success: false, message: "Too large" }, 413);

    let item;
    try { item = await parseSubmission(request); }
    catch (e) { return json({ success: false, message: e.message || "Bad form data" }, 400); }
    if (item.bot) return json({ success: true });
    if (!item.markdown || item.markdown.length < 50) return json({ success: false, message: "Empty submission" }, 400);
    if (item.markdown.length > 190000) return json({ success: false, message: "Text too large" }, 413);

    let inserted;
    try {
      inserted = await env.DB.prepare(
        "INSERT INTO registration_submissions(received_at,status,title,rss,email,markdown,logo,logo_mime,email_status) VALUES(?,?,?,?,?,?,?,?,?)"
      ).bind(Date.now(), "pending", item.title.slice(0, 300), item.rss.slice(0, 1000), item.email.slice(0, 320), item.markdown, item.logoBytes, item.logoMime, "pending").run();
    } catch (e) {
      return json({ success: false, message: "ذخیره درخواست در صندوق انجام نشد؛ لطفاً دوباره تلاش کنید." }, 503);
    }

    let emailStatus = "sent";
    try {
      const body = "درخواست تازه‌ی ثبت پادکست در صندوق پرشین‌پاد ذخیره شد.\nشناسه: " + inserted.meta.last_row_id + "\nعنوان: " + item.title + "\nRSS: " + item.rss + "\n\n" + item.markdown.slice(0, 12000);
      const raw = buildRaw({ subject: "درخواست جدید ثبت پادکست — " + item.title, body, replyTo: item.email });
      await env.EMAIL.send(new EmailMessage(FROM, TO, raw));
    } catch (e) {
      emailStatus = "failed";
    }
    await env.DB.prepare("UPDATE registration_submissions SET email_status=? WHERE id=?").bind(emailStatus, inserted.meta.last_row_id).run().catch(() => {});
    return json({ success: true, submission_id: inserted.meta.last_row_id, email_notification: emailStatus });
  },
};
