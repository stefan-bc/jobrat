// Shared constants, API calls and small formatters.
export async function api(method, path, body) {
  const r = await fetch("/api/" + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  }).catch(() => { throw new Error("Could not reach Jobrat. Check your connection, then reload the page"); });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) {
    const err = new Error(j.error || r.statusText || (r.status >= 502 ? "Jobrat did not answer in time. Try again in a minute" : `Request failed (${r.status})`));
    err.status = r.status;
    err.data = j;
    throw err;
  }
  return j;
}

export const STATUS = {
  new: ["New", "gray"], draft: ["Draft", "gray"], applied: ["Applied", "blue"], interview: ["Interview", "green"],
  offer: ["Offer", "purple"], "offer-accepted": ["Offer accepted", "jade"], "offer-declined": ["Offer declined", "orange"],
  rejected: ["Rejected", "red"], expired: ["Expired", "gray"], archived: ["Archived", "gray"], withdrawn: ["Withdrawn", "amber"],
};
export const STS = Object.keys(STATUS);
// Stage types that count as an interview; keep in step with INTERVIEW_RE in app/server.py.
export const IV_RE = /interview|assessment|screen|call|case study|panel|onsite/i;
export const ROUTE = { "company-ats": ["Company site"], "easy-apply": ["Easy Apply"], agency: ["Agency"] };
export const OUTCOME = { passed: ["Passed", "green"], failed: ["Failed", "red"], pending: ["Awaiting outcome", "gray"], cancelled: ["Cancelled", "orange"] };
export const WORKPLACES = ["Remote", "Hybrid", "Onsite"];
export const JOBTYPES = ["Full-time", "Part-time", "Contract"];

export const VIEWS = [
  { id: "all", icon: "IconList", label: "All jobs", f: () => true },
  // Everything sent off, whatever happened next; excludes jobs not applied to yet (Review) and dead postings.
  { id: "applied", icon: "IconSend", label: "Applied", f: (j) => !!j.applied },
  { id: "active", icon: "IconBolt", label: "Active", f: (j) => ["applied", "interview", "offer"].includes(j.status) },
  { id: "interview", icon: "IconTargetArrow", label: "Interviewing", f: (j) => j.status === "interview" },
  { id: "ghosted", icon: "IconEyeOff", label: "Ghosted", f: (j) => j.ghosted },
  { id: "rejected", icon: "IconTrashX", label: "Rejected", f: (j) => j.status === "rejected" },
  { id: "drafts", icon: "IconPencil", label: "Review", f: (j) => ["new", "draft"].includes(j.status) },
];

// Board columns; "to" is the status a job gets when moved there.
export const BOARD = [
  { label: "Review", to: "new", has: ["new", "draft"] }, { label: "Applied", to: "applied", has: ["applied"] }, { label: "Interview", to: "interview", has: ["interview"] },
  { label: "Offer", to: "offer", has: ["offer", "offer-accepted"] }, { label: "Rejected", to: "rejected", has: ["rejected"] }, { label: "Not going ahead", to: "withdrawn", has: ["withdrawn", "offer-declined", "expired", "archived"] },
];

// ed: how the cell is edited inline; none = opens the record
export const COLS = [
  { k: "title", icon: "IconBriefcase", n: "Title", w: 260 },
  { k: "company", icon: "IconBuildingSkyscraper", n: "Company", w: 180, ed: "company" },
  { k: "industry", icon: "IconTag", n: "Industry", w: 160 },
  { k: "status", icon: "IconProgressCheck", n: "Status", w: 140, ed: "status" },
  { k: "applied_at", icon: "IconCalendarEvent", n: "Applied", w: 135, ed: "date" },
  { k: "url", icon: "IconLink", n: "Link", w: 180, ed: "text" },
  { k: "source", icon: "IconWorld", n: "Source", w: 140, ed: "text" },
  { k: "location", icon: "IconMapPin", n: "Location", w: 150, ed: "text" },
  { k: "workplace", icon: "IconHome", n: "Workplace", w: 120, ed: "workplace" },
  { k: "job_type", icon: "IconClock", n: "Type", w: 110, ed: "jobtype" },
  { k: "salary", icon: "IconCurrencyEuro", n: "Salary", w: 120, ed: "text" },
];

// Date and time are separate choices, saved with the account. The example is a day no format can misread.
const LANG = navigator.language || "en-GB";
const named = (order) => (d, weekday) => {
  const day = d.getDate(), month = d.toLocaleDateString("en-GB", { month: "short" }), md = order === "md" ? `${month} ${day}` : `${day} ${month}`;
  return weekday ? `${d.toLocaleDateString("en-GB", { weekday: "short" })}, ${md}` : md + (order === "md" ? ", " : " ") + d.getFullYear();
};
const numeric = (order, sep) => (d) => [...order].map((k) => (k === "y" ? d.getFullYear() : String(k === "m" ? d.getMonth() + 1 : d.getDate()).padStart(2, "0"))).join(sep);
const DATES = {
  auto: (d) => d.toLocaleDateString(LANG, { day: "2-digit", month: "2-digit", year: "numeric", calendar: "gregory", numberingSystem: "latn" }),
  ie: numeric("dmy", "/"), dots: numeric("dmy", "."), dashes: numeric("dmy", "-"), us: numeric("mdy", "/"),
  iso: numeric("ymd", "-"), slashes: numeric("ymd", "/"), short: named("dm"), "us-short": named("md"),
};
const clock = (h12) => (d) => {
  const h = d.getHours(), m = String(d.getMinutes()).padStart(2, "0");
  return h12 ? `${h % 12 || 12}:${m} ${h < 12 ? "AM" : "PM"}` : `${String(h).padStart(2, "0")}:${m}`;
};
const TIMES = { auto: clock(new Intl.DateTimeFormat(LANG, { hour: "numeric" }).resolvedOptions().hour12), 24: clock(false), 12: clock(true) };
const EXAMPLE = new Date(2026, 11, 31, 13, 45);
export const DATE_FORMATS = [
  ["auto", "Automatic", `From your browser: ${DATES.auto(EXAMPLE)}`],
  ["ie", "", "UK, Ireland, France, Spain, Brazil"], ["dots", "", "Germany, Poland, Norway, Turkey"], ["dashes", "", "Netherlands, India"],
  ["us", "", "United States"], ["iso", "", "Sweden, Canada, ISO 8601"], ["slashes", "", "Japan, South Africa"],
  ["short", "", "Day first, month as a word"], ["us-short", "", "Month first, month as a word"],
].map(([value, label, hint]) => ({ value, label: label || DATES[value](EXAMPLE), hint }));
export const TIME_FORMATS = [
  { value: "auto", label: "Automatic", hint: `From your browser: ${TIMES.auto(EXAMPLE)}` },
  { value: "24", label: "13:45", hint: "24-hour" }, { value: "12", label: "1:45 PM", hint: "12-hour" },
];
let _fmt = { date: localStorage.getItem("jobrat_date_fmt"), time: localStorage.getItem("jobrat_time_fmt") };
export const getFmt = () => _fmt;
export const setFmt = (f) => {
  _fmt = { date: DATES[f.date] ? f.date : "auto", time: TIMES[f.time] ? f.time : "auto" };
  localStorage.setItem("jobrat_date_fmt", _fmt.date); localStorage.setItem("jobrat_time_fmt", _fmt.time);
  return _fmt;
};
setFmt(_fmt);

// An address as typed, ready for a link: always http or https.
export const link = (u) => (u ? (/^https?:\/\//i.test(u) ? u : "https://" + u) : null);
export const host = (u) => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return u; } };
export const isoDay = (s) => (s ? s.slice(0, 10) : "");
export const day = (s) => {
  const iso = isoDay(s), d = new Date(iso + "T12:00:00");
  return !iso || isNaN(d) ? iso : DATES[_fmt.date](d);
};
export const monthFmt = (ym) => {
  if (!ym || _fmt.date === "iso") return ym || "";
  const d = new Date(ym + "-15T12:00:00");
  return isNaN(d) ? ym : d.toLocaleDateString("en-GB", { month: "short", year: "numeric" });
};
export const ago = (s) => {
  if (!s) return "";
  const d = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(isoDay(s) + "T00:00:00")) / 864e5);
  if (isNaN(d)) return day(s);
  const past = (n, unit) => `${n} ${unit}${n === 1 ? "" : "s"} ago`;
  if (d < 2) return d === 1 ? "yesterday" : d === 0 ? "today" : d === -1 ? "tomorrow" : `in ${-d} days`;
  return d < 14 ? past(d, "day") : d < 56 ? past(Math.floor(d / 7), "week") : d < 365 ? past(Math.round(d / 30.4), "month") : past(Math.floor(d / 365), "year");
};
// In the time zone of the person looking.
export const when = (s) => {
  if (!s) return "";
  const d = new Date(s);
  return isNaN(d) ? s : DATES[_fmt.date](d, true) + (_fmt.date.endsWith("short") ? ", " : " ") + TIMES[_fmt.time](d);
};
export const pct = (a, b) => (b ? Math.round((100 * a) / b) + "%" : "–");

// Descriptions can hold HTML; keep only harmless tags.
const SAFE = new Set(["H1", "H2", "H3", "H4", "H5", "P", "UL", "OL", "LI", "B", "STRONG", "I", "EM", "BR", "A", "CODE", "PRE", "BLOCKQUOTE", "HR", "TABLE", "TR", "TD", "TH", "THEAD", "TBODY"]);
function clean(node) {
  for (const c of [...node.childNodes]) {
    if (c.nodeType === 3) continue;
    if (c.nodeType !== 1 || !SAFE.has(c.tagName)) {
      if (c.nodeType === 1 && !["SCRIPT", "STYLE", "IFRAME", "OBJECT"].includes(c.tagName)) { clean(c); c.replaceWith(...c.childNodes); } else c.remove();
      continue;
    }
    const href = c.tagName === "A" ? c.getAttribute("href") : null;
    for (const a of [...c.attributes]) c.removeAttribute(a.name);
    if (href && /^https?:/i.test(href)) { c.setAttribute("href", href); c.setAttribute("target", "_blank"); c.setAttribute("rel", "noreferrer"); }
    clean(c);
  }
  return node;
}
export function richHTML(s) {
  if (/<\/?(p|ul|li|h[1-5]|br|strong|div)\b/i.test(s)) return clean(new DOMParser().parseFromString(s, "text/html").body).innerHTML;
  const esc = s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  return esc.replace(/^#{1,4} (.*)$/gm, "<h4>$1</h4>").replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\n/g, "<br>");
}

// ---------- theme: Dark or Light, kept on this device; the colours are in index.css ----------
export const THEMES = [{ value: "Dark", label: "Dark" }, { value: "Light", label: "Light" }];
export function getTheme() {
  const t = localStorage.getItem("jobrat-theme");
  if (t === "Dark" || t === "Light") return t;
  // colours saved before there were only two themes: a light background becomes Light
  const m = /"bg":"#(..)(..)(..)"/.exec(localStorage.getItem("jobrat-colours") || "");
  return m && m.slice(1).every((x) => parseInt(x, 16) > 150) ? "Light" : "Dark";
}
export function applyTheme(t, save) {
  const el = document.documentElement;
  el.classList.toggle("dark", t === "Dark");
  el.style.colorScheme = t.toLowerCase();
  dispatchEvent(new Event("jobrat-theme"));
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", t === "Dark" ? "#171717" : "#ffffff");
  if (!save) return;
  localStorage.setItem("jobrat-theme", t);
  localStorage.removeItem("jobrat-colours"); localStorage.removeItem("jobrat-custom");
}

// The Clipboard API needs https or localhost (the LAN address is plain http) and may be refused, so fall back to execCommand.
export async function copyText(text) {
  try { if (navigator.clipboard && window.isSecureContext) return await navigator.clipboard.writeText(text); } catch { /* fall back */ }
  const t = Object.assign(document.createElement("textarea"), { value: text });
  t.style.cssText = "position:fixed;opacity:0";
  document.body.appendChild(t); t.select();
  const ok = document.execCommand("copy");
  t.remove();
  if (!ok) throw new Error("Copy failed");
}

// Saved answers are simple HTML; this gives back the text as typed.
const ENT = { lt: "<", gt: ">", quot: '"', amp: "&", nbsp: " ", "#39": "'", "#x27": "'" };
export const plain = (h) => (h || "").replace(/<\/p>\s*<p>/g, "\n\n").replace(/<br\s*\/?>|<\/(li|div|h\d)>/g, "\n").replace(/<[^>]+>/g, "").replace(/&(lt|gt|quot|amp|nbsp|#39|#x27);/g, (_, e) => ENT[e]);

// Settings, About Jobrat. Empty = not shown. VERSION goes up with every tag.
export const VERSION = "1.0.4";
export const GITHUB_URL = "https://github.com/stefan-bc/jobrat";
export const SUPPORT_URL = "";
