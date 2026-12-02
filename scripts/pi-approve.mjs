/* PersianPod: تأیید — انتقال _drafts/ به _podcasts/ (فقط _drafts، نه _blocked) */
import fs from "node:fs/promises";
import path from "node:path";
import { loadIndex, findDuplicate, identityFromFm, addIdentity } from "./lib/dedupe.mjs";

const PODCASTS_DIR = process.env.PI_PODCASTS || "_podcasts";
const DRAFTS_DIR = process.env.PI_DRAFTS || "_drafts";
const BLOCKED_DIR = process.env.PI_BLOCKED || "_blocked";   // فقط برای نمایش
const DATA = process.env.PI_OUT || "_data/pi";
const FORCE = process.env.FORCE === "1";
const CATS_FILE = process.env.PI_CATS || "_data/categories.yml";
const CATEGORY_MAP = new Map();
for (const line of (await fs.readFile(CATS_FILE, "utf8")).split("\n")) {
  let m;
  if ((m = line.match(/^- name:\s*(.+?)\s*$/))) CATEGORY_MAP.set(m[1], new Set());
  else if ((m = line.match(/^\s+- (.+?)\s*$/)) && CATEGORY_MAP.size) CATEGORY_MAP.get([...CATEGORY_MAP.keys()].at(-1)).add(m[1]);
}
function scalar(value) {
  const s = String(value || "").trim();
  if (s.startsWith('"')) { try { return JSON.parse(s); } catch { return s.slice(1, -1); } }
  if (s.startsWith("'") && s.endsWith("'")) return s.slice(1, -1).replace(/''/g, "'");
  return s;
}
function categoryProblem(content) {
  const fm = (content.match(/^---\s*\n([\s\S]*?)\n---/) || [, ""])[1];
  const catLine = fm.match(/^category:\s*(.*?)\s*$/m);
  const category = catLine ? scalar(catLine[1]) : "";
  if (!CATEGORY_MAP.has(category)) return `دسته‌ی «${category || "خالی"}» در categories.yml تعریف نشده`;
  const subLine = fm.match(/^subcategories:\s*(.*?)\s*$/m);
  let subs = [];
  if (subLine && subLine[1]) {
    try { subs = JSON.parse(subLine[1]); }
    catch { subs = subLine[1].replace(/^\[|\]$/g, "").split(",").map(scalar).filter(Boolean); }
  } else {
    const lines = fm.split("\n");
    const i = lines.findIndex((line) => /^subcategories:\s*$/.test(line));
    if (i >= 0) for (let j = i + 1; j < lines.length && /^\s+-/.test(lines[j]); j++) subs.push(scalar(lines[j].replace(/^\s+-\s*/, "")));
  }
  if (!Array.isArray(subs)) return "subcategories باید فهرست باشد";
  if (subs.length > 3) return "حداکثر سه زیردسته مجاز است";
  const allowed = CATEGORY_MAP.get(category);
  const invalid = subs.find((s) => !allowed.has(s));
  return invalid ? `زیردسته‌ی «${invalid}» زیر دسته‌ی «${category}» تعریف نشده` : "";
}

const allDrafts = (await fs.readdir(DRAFTS_DIR).catch(() => [])).filter((n) => n.endsWith(".md"));
/* SLUGS: «all» (یا خالی) = همه‌ی پیش‌نویس‌ها؛ وگرنه نام فایل‌ها با ویرگول (مثلاً: zangetarikh,noys). قبلاً این ورودی خوانده نمی‌شد و هر بار همه‌ی پیش‌نویس‌ها تأیید می‌شدند. */
const WANT = (process.env.SLUGS || "all").split(/[,\s،]+/).map((x) => x.trim().replace(/\.md$/, "")).filter(Boolean);
const approveAll = !WANT.length || WANT.some((x) => x.toLowerCase() === "all");
const drafts = approveAll ? allDrafts : allDrafts.filter((n) => WANT.includes(n.replace(/\.md$/, "")));
const unknown = approveAll ? [] : WANT.filter((x) => !allDrafts.includes(x + ".md"));
if (unknown.length) console.warn("در _drafts پیدا نشد: " + unknown.join(", "));
const blocked = (await fs.readdir(BLOCKED_DIR).catch(() => [])).filter((n) => n.endsWith(".md"));

if (!drafts.length) {
  const emptyRep = `## گزارش تأیید\n\n- پوشه‌ی \`_drafts/\` خالی است. چیزی برای انتقال نیست.\n- فایل‌های در \`_blocked/\`: ${blocked.length}\n`;
  await fs.mkdir(DATA, { recursive: true });
  await fs.writeFile(path.join(DATA, "approve-report.md"), emptyRep);
  console.log(emptyRep);
  process.exit(0);
}

await fs.mkdir(PODCASTS_DIR, { recursive: true });
const moved = [], skipped = [];
const PUBIDX = await loadIndex([PODCASTS_DIR]);   // پادکست‌های منتشرشده؛ هر پیش‌نویس با آن‌ها و با پیش‌نویس‌های همین اجرا سنجیده می‌شود

for (const name of drafts) {
  const src = path.join(DRAFTS_DIR, name);
  let dst = path.join(PODCASTS_DIR, name);
  if (await fs.stat(dst).catch(() => null)) {
    if (!FORCE) { skipped.push(`${name} — در _podcasts از قبل هست`); continue; }
    const base = name.replace(/\.md$/, "");
    let v = 2;
    while (await fs.stat(path.join(PODCASTS_DIR, `${base}-v${v}.md`)).catch(() => null)) v++;
    dst = path.join(PODCASTS_DIR, `${base}-v${v}.md`);
  }
  let content = await fs.readFile(src, "utf8");
  const categoryError = categoryProblem(content);
  if (categoryError) { skipped.push(`${name} — ${categoryError}؛ در _drafts ماند`); continue; }
  const ident = identityFromFm((content.match(/^---\s*\n([\s\S]*?)\n---/) || [, ""])[1], name, PODCASTS_DIR);
  const dup = findDuplicate(ident, PUBIDX);
  if (dup && !FORCE) { skipped.push(`${name} — تکراری (${dup.kind}) با \`${dup.with.file}\`؛ در _drafts ماند. اگر مطمئنی تکراری نیست FORCE=1`); continue; }
  content = content.replace(/^published:\s*false\s*$/m, "published: true");
  content = content.replace(/^reviewed:\s*false\s*$/m, "reviewed: true");
  await fs.writeFile(dst, content);
  await fs.unlink(src);
  addIdentity(PUBIDX, { ...ident, file: path.basename(dst), dir: PODCASTS_DIR });
  moved.push(path.basename(dst));
}

const rep = `## گزارش تأیید و انتقال

- منتقل‌شده از \`_drafts/\` به \`_podcasts/\`: **${moved.length}**
- ردشده (تکراری یا از قبل موجود): ${skipped.length}${typeof unknown !== "undefined" && unknown.length ? `\n- نام‌هایی که در _drafts نبودند: ${unknown.join("، ")}` : ""}
- در \`_blocked/\` (دست‌نخورده، منتشر نمی‌شود): **${blocked.length}**

${moved.length ? "### منتقل‌شده\n" + moved.map((n) => `- \`${n}\``).join("\n") : ""}
${skipped.length ? "\n### ردشده\n" + skipped.map((n) => `- ${n}`).join("\n") : ""}
`;
await fs.mkdir(DATA, { recursive: true });
await fs.writeFile(path.join(DATA, "approve-report.md"), rep);
console.log(rep);