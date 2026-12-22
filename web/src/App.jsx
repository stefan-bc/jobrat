import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast as sonner } from "sonner";
import { Button } from "@/components/ui/button";
import { CommandDialog, Command, CommandInput, CommandList, CommandEmpty, CommandGroup, CommandItem } from "@/components/ui/command";
import { Tooltip, TooltipTrigger, TooltipContent } from "@/components/ui/tooltip";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { cn } from "@/lib/utils";
import { api, STATUS, VIEWS, getFmt, setFmt, day } from "./lib.js";
import { Ic, StatusTag, CoAvatar, useAsk, noCompany } from "./ui.jsx";
import { JobsPage, JobPanel } from "./Jobs.jsx";
import { QuestionsPage, QuestionPanel, InterviewsPage, CompaniesPage, CompanyPanel, CvsPage, CvPanel, HistoryPage, StatsPage } from "./Pages.jsx";
import { SettingsPage } from "./Settings.jsx";
import { DemoStart, SignInPage } from "./SignIn.jsx";
import { MenuContext } from "./parts.jsx";
import { ConnectPage, connecting } from "./Connect.jsx";
import { LettersPage, SnippetPanel } from "./Letters.jsx";

const saved = (() => { try { return JSON.parse(localStorage.getItem("jobrat")) || {}; } catch { return {}; } })();
const PAGES = ["jobs", "interviews", "companies", "cvs", "letters", "history", "questions", "stats", "settings"];
const NAV = [["jobs", "IconHome", "Home"], ["interviews", "IconCalendarEvent", "Interviews"], ["companies", "IconBuildingSkyscraper", "Companies"], ["cvs", "IconFileText", "CVs"], ["letters", "IconScroll", "Cover letters"], ["history", "IconTimelineEvent", "History"], ["questions", "IconMessageCircle", "Questions"], ["stats", "IconChartBar", "Stats"]];
// Sidebar groups below Home; the phone tab bar has NAV's first four and the phone menu the rest.
const APPLYING = ["drafts", "interviews", "cvs", "letters", "questions"], INSIGHTS = ["companies", "history", "stats"];

export default function App() {
  const ask = useAsk();
  const toast = useCallback((m, err) => (err ? sonner.error(m) : sonner.success(m)), []);
  const [unauth, setUnauth] = useState(false);
  const [me, setMe] = useState(null);
  const [failed, setFailed] = useState(false); // the last load of jobs and questions
  const [fmt, setFmtState] = useState(getFmt); // {date, time}: a change redraws every date
  const call = useCallback(async (...a) => {
    try { return await api(...a); } catch (e) {
      if (e.status === 401) { setUnauth(true); throw e; }
      toast(e.message, true); throw e;
    }
  }, [toast]);
  const updateFmt = async (k, v) => {
    setFmtState(setFmt({ ...getFmt(), [k]: v }));
    await call("PATCH", "me", { [k + "Format"]: v });
    toast(k === "date" ? "Date format updated" : "Time format updated");
  };

  const [jobs, setJobs] = useState([]);
  const [questions, setQuestions] = useState([]);
  const [page, setPage] = useState(PAGES.includes(saved.page) ? saved.page : "jobs");
  const [setting, setSetting] = useState(null); // the one setting open on its own, from "#settings/<section>"
  const [view, setView] = useState(saved.view || "applied");
  const [asBoard, setAsBoard] = useState(!!saved.board); // Home as columns by status
  const board = asBoard && view !== "drafts";
  const [sort, setSort] = useState(saved.sort || { k: "applied_at", d: -1 });
  const [q, setQ] = useState("");
  const [filters, setFilters] = useState({}); // route, source, cv, month, industry
  const [sel, setSel] = useState(new Set());
  const [focus, setFocus] = useState(0);
  const [openJ, setOpenJ] = useState(null); // full job record in the panel
  const [openQ, setOpenQ] = useState(null);
  const [openC, setOpenC] = useState(null); // company profile in the panel
  const [openV, setOpenV] = useState(null); // cv profile in the panel
  const [openS, setOpenS] = useState(null); // cover-letter snippet in the panel
  const [cm, setCm] = useState(false);
  const [navOpen, setNavOpen] = useState(false);
  const [mini, setMini] = useState(!!saved.mini); // desktop sidebar collapsed to icons
  const [activeIvs, setActiveIvs] = useState(0);
  const [rev, setRev] = useState(0); // bumps to refresh interviews/stats

  useEffect(() => localStorage.setItem("jobrat", JSON.stringify({ ...(page !== "settings" && { page }), view, sort, mini, board: asBoard })), [page, view, sort, mini, asBoard]);
  useEffect(() => {
    if (unauth) return;
    api("GET", "interviews").then((rows) => {
      setActiveIvs(rows.filter((r) => (!r.outcome || r.outcome === "pending") && !["rejected", "withdrawn"].includes(r.status)).length);
    }).catch(() => {});
  }, [rev, unauth]);

  const load = useCallback(async () => {
    try {
      const [m, j, qs] = await Promise.all([api("GET", "me"), api("GET", "jobs"), api("GET", "questions")]);
      setFmtState(setFmt({ date: m.dateFormat, time: m.timeFormat }));
      setMe(m); setJobs(j); setQuestions(qs); setUnauth(false); setFailed(false);
    } catch (e) {
      if (e.status === 401) setUnauth(true); else setFailed(true);
    }
  }, []);
  useEffect(() => { load(); const t = setInterval(() => { if (!document.hidden && !document.activeElement?.matches("input,textarea")) load(); }, 60000); return () => clearInterval(t); }, [load]);

  // Browser history holds pages. On desktop the side panel is an info window and never adds an entry.
  // On a phone the panel and the menu fill the screen, so opening either adds one entry ("overlay") and Back closes it.
  // A page change closes the panel. A "#page/job/<id>" (or older "#job/<id>") link still opens the panel on load.
  const nav = useRef(page);
  const pendingQ = useRef(null);
  const pendingGo = useRef(null); // page to push once the overlay entry has been popped
  const overlay = useRef(null); // "panel" | "menu" while a phone-only entry sits on top
  const pushOverlay = (kind) => {
    if (overlay.current) { overlay.current = kind; return; }
    if (!matchMedia("(max-width: 767px)").matches) return;
    overlay.current = kind; history.pushState({ overlay: true }, "", location.hash);
  };
  const popOverlay = (kind) => { if (overlay.current && (!kind || overlay.current === kind)) { overlay.current = null; history.back(); } };
  const clearPanel = () => { setOpenJ(null); setOpenQ(null); setOpenC(null); setOpenV(null); setOpenS(null); };
  const openSnippet = (x) => { clearPanel(); setOpenS(x); setNavOpen(false); pushOverlay("panel"); };
  const openJob = useCallback(async (id) => { const j = await call("GET", "jobs/" + id); setOpenQ(null); setOpenC(null); setOpenV(null); setOpenS(null); setOpenJ(j); setNavOpen(false); pushOverlay("panel"); }, [call]);
  const openCompany = useCallback(async (key) => { const c = await call("GET", "companies/" + encodeURIComponent(key)); setOpenJ(null); setOpenQ(null); setOpenV(null); setOpenS(null); setOpenC(c); setNavOpen(false); pushOverlay("panel"); }, [call]);
  const openCv = useCallback(async (key) => { const v = await call("GET", "cvs/" + encodeURIComponent(key)); setOpenJ(null); setOpenQ(null); setOpenC(null); setOpenS(null); setOpenV(v); setNavOpen(false); pushOverlay("panel"); }, [call]);
  const openQuestion = (x) => { setOpenJ(null); setOpenC(null); setOpenV(null); setOpenS(null); setOpenQ(x); setNavOpen(false); pushOverlay("panel"); };
  const closePanel = () => { clearPanel(); popOverlay("panel"); };
  const openMenu = () => { setNavOpen(true); pushOverlay("menu"); };
  const closeMenu = () => { setNavOpen(false); popOverlay("menu"); };
  const pathOf = (p, sub) => (sub ? p + "/" + sub : p);
  const parseHash = () => {
    const [a, b, ...rest] = decodeURIComponent(location.hash.slice(1)).split("/");
    const kinds = ["job", "company", "cv", "question"];
    if (a === "settings") return { p: a, sub: b || null, pan: null };
    if (kinds.includes(a)) return { p: null, pan: b ? [a, [b, ...rest].join("/")] : null };
    return { p: PAGES.includes(a) ? a : null, pan: kinds.includes(b) && rest.length ? [b, rest.join("/")] : null };
  };
  useEffect(() => {
    const { p, sub, pan } = parseHash();
    if (p) { setPage(p); setSetting(sub || null); nav.current = pathOf(p, sub); }
    if (pan?.[0] === "job") openJob(pan[1]); else if (pan?.[0] === "company") openCompany(pan[1]); else if (pan?.[0] === "cv") openCv(pan[1]); else if (pan) pendingQ.current = pan[1];
    history.replaceState(null, "", "#" + nav.current);
    const h = () => {
      if (pendingGo.current) { history.pushState(null, "", "#" + pendingGo.current); pendingGo.current = null; return; }
      if (overlay.current) { overlay.current = null; clearPanel(); setNavOpen(false); return; } // Back closed the panel or menu
      if (history.state?.overlay) { history.back(); return; } // Forward onto a closed overlay: skip it
      const { p, sub } = parseHash();
      if (!p || pathOf(p, sub) === nav.current) return;
      nav.current = pathOf(p, sub); setPage(p); setSetting(sub || null); setSel(new Set()); setFocus(0); setNavOpen(false); clearPanel();
    };
    addEventListener("popstate", h); return () => removeEventListener("popstate", h);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const id = pendingQ.current; if (!id || !questions.length) return;
    pendingQ.current = null; const x = questions.find((y) => y.id === id); if (x) openQuestion(x);
  }, [questions]); // eslint-disable-line react-hooks/exhaustive-deps

  const upsert = (j) => setJobs((a) => { const s = { ...j }; delete s.stages; delete s.questions; delete s.description; const i = a.findIndex((x) => x.id === j.id); return i < 0 ? [s, ...a] : a.map((x) => (x.id === j.id ? { ...x, ...s } : x)); });
  const patch = useCallback(async (id, body, msg) => {
    const j = await call("PATCH", "jobs/" + id, body);
    upsert(j); setOpenJ((o) => (o && o.id === id ? j : o)); setRev((r) => r + 1);
    if (msg) toast(msg);
    return j;
  }, [call, toast]);
  const refreshOpen = async () => { if (openJ) { const j = await call("GET", "jobs/" + openJ.id); setOpenJ(j); upsert(j); setRev((r) => r + 1); } };

  const go = (p, v, sub) => {
    const to = pathOf(p, sub), up = to.startsWith(nav.current + "/"); // up: the page above is one step back
    setPage(p); setSetting(sub || null); if (v) setView(v); setSel(new Set()); setFocus(0); setQ(""); setFilters({}); setNavOpen(false);
    if (to === nav.current) { popOverlay("menu"); return; }
    nav.current = to; clearPanel();
    if (overlay.current) { overlay.current = null; pendingGo.current = to; history.back(); } // drop the overlay entry, then push the page
    else history.pushState({ up }, "", "#" + to);
  };

  const rows = useMemo(() => {
    const V = VIEWS.find((v) => v.id === view) || VIEWS[0], ql = q.toLowerCase(), f = filters;
    const val = (j, k) => (k === "tags" ? j.tags.join(",") : j[k] ?? "");
    return jobs.filter((j) => (board || V.f(j)) && (!f.route || j.route === f.route) && (!f.source || j.channel === f.source) && (!f.cv || j.cv === f.cv) && (!f.month || (j.applied_at || "").slice(0, 7) === f.month) && (!f.industry || (j.industry || "Uncategorised") === f.industry) &&
      (!ql || [j.title, j.company, j.industry, j.location, j.source, j.tags.join(" ")].join(" ").toLowerCase().includes(ql)))
      .sort((a, b) => { const A = val(a, sort.k), B = val(b, sort.k); return (A < B ? -1 : A > B ? 1 : 0) * sort.d || (b.created_at > a.created_at ? 1 : -1); });
  }, [jobs, view, board, q, filters, sort]);

  const newJob = async (status = "draft") => {
    const j = await call("POST", "jobs", { title: "Untitled job", company: "Unknown", status });
    upsert(j); setOpenQ(null); setOpenC(null); setOpenV(null); setOpenS(null); setOpenJ(j); pushOverlay("panel"); toast("Job created");
  };
  // An unused "New question" is opened again; one with an answer is left alone and the next gets a number.
  const newQ = async () => {
    const unused = questions.find((x) => /^New question( \d+)?$/.test(x.question) && !x.answer && !x.tags.length);
    if (unused) return openQuestion(unused);
    let question = "New question";
    for (let n = 2; questions.some((x) => x.question.toLowerCase() === question.toLowerCase()); n++) question = `New question ${n}`;
    const x = await call("POST", "questions", { question, notSameAs: questions.map((y) => y.id) });
    await load(); openQuestion({ id: x.questionId || x.id, question, answer: "", tags: [] });
  };
  const bulkDelete = async () => {
    const n = sel.size, what = n === 1 ? "this job" : `these ${n} jobs`;
    if (!(await ask(`Delete ${what}?`, "Their notes and timeline go too. This can't be undone.", "Delete"))) return;
    closePanel();
    try { for (const id of sel) await call("DELETE", "jobs/" + id); toast(`${n} ${n === 1 ? "job" : "jobs"} deleted`); } finally { setSel(new Set()); load(); }
  };
  const bulk = async (s) => { for (const id of sel) await patch(id, { status: s }); toast(`${sel.size} job${sel.size === 1 ? "" : "s"} set to ${STATUS[s][0]}`); setSel(new Set()); };

  // keyboard: ⌘K, j/k, Enter, x, n, /, Esc
  const st = useRef(); st.current = { rows, focus, page, sel, openJ, openQ, cm };
  useEffect(() => {
    const h = (e) => {
      const s = st.current;
      if ((e.metaKey || e.ctrlKey) && e.key === "k") { e.preventDefault(); setCm((c) => !c); return; }
      if ((e.metaKey || e.ctrlKey) && e.key === "b") { e.preventDefault(); setMini((m) => !m); return; }
      if (e.target.closest("input,textarea,[contenteditable=true],[role=dialog],[role=alertdialog],[role=menu],[role=listbox]")) return;
      if (e.key === "Escape") { if (s.sel.size) setSel(new Set()); else closePanel(); return; }
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "/") {
        if (s.page === "jobs") { e.preventDefault(); document.querySelector("[data-search] input")?.focus(); }
        return;
      }
      if (s.page !== "jobs") return;
      if (board && e.key !== "n") return; // row keys belong to the list
      const n = s.rows.length;
      if (e.key === "j" || e.key === "ArrowDown") { e.preventDefault(); setFocus((f) => Math.min(f + 1, n - 1)); if (s.openJ && s.rows[Math.min(s.focus + 1, n - 1)]) openJob(s.rows[Math.min(s.focus + 1, n - 1)].id); }
      else if (e.key === "k" || e.key === "ArrowUp") { e.preventDefault(); setFocus((f) => Math.max(f - 1, 0)); if (s.openJ && s.rows[Math.max(s.focus - 1, 0)]) openJob(s.rows[Math.max(s.focus - 1, 0)].id); }
      else if (e.key === "Enter" && s.rows[s.focus]) openJob(s.rows[s.focus].id);
      else if (e.key === "x" && s.rows[s.focus]) { const id = s.rows[s.focus].id; setSel((p) => { const x = new Set(p); x.has(id) ? x.delete(id) : x.add(id); return x; }); }
      else if (e.key === "n") { e.preventDefault(); newJob(); }
    };
    addEventListener("keydown", h); return () => removeEventListener("keydown", h);
  });

  const companies = useMemo(() => [...new Set(jobs.map((j) => j.company))].filter((n) => !noCompany(n)).sort((a, b) => a.localeCompare(b)), [jobs]);
  const counts = useMemo(() => Object.fromEntries(VIEWS.map((v) => [v.id, jobs.filter(v.f).length])), [jobs]);

  const [meta, setMeta] = useState(null);
  const loadMeta = useCallback(() => api("GET", "meta").then(setMeta).catch(() => setMeta({ failed: true })), []);
  useEffect(() => { if (unauth) loadMeta(); }, [unauth, loadMeta]);
  if (unauth && meta?.demo) return <DemoStart logo={<Logo />} onDone={load} />;
  if (unauth) return meta && <SignInPage logo={<Logo />} meta={meta} onDone={load} retry={loadMeta} />;
  // Nothing of the app is drawn until the server says who is signed in.
  if (!me) return failed ? <SignInPage key="failed" logo={<Logo />} meta={{ failed: true }} retry={load} /> : null;
  if (connecting()) return <ConnectPage logo={<Logo />} email={me.email} />;

  // Collapsed (desktop only): icon alone, label in a tooltip and kept for screen readers.
  const item = (key, icon, label, on, onClick, end, hideLabel) => {
    const btn = (
      <button key={key} type="button" onClick={onClick}
        className={cn("flex h-8 w-full shrink-0 items-center gap-2 rounded-md px-2 text-left text-sidebar-foreground/80 hover:bg-sidebar-accent hover:text-sidebar-foreground", mini && "justify-center px-0", on && "bg-sidebar-accent font-medium text-sidebar-foreground")}>
        <Ic name={icon} size={15} className="shrink-0 text-muted-foreground" /><span className={cn(hideLabel ? "sr-only" : "flex-1 truncate", mini && "sr-only")}>{label}</span>
        {hideLabel ? <span className={cn("flex-1 text-muted-foreground", mini && "hidden")}>{end}</span>
          : end ? <span className={cn("text-xs text-muted-foreground tabular-nums", mini && "hidden")}>{end}</span> : null}
      </button>
    );
    return mini ? <Tooltip key={key}><TooltipTrigger render={btn} /><TooltipContent side="right">{label}{end && typeof end === "number" ? ` (${end})` : ""}</TooltipContent></Tooltip> : btn;
  };
  const line = <div className={cn("my-1 flex h-5 shrink-0 items-center px-2", mini && "px-1")}><div className="flex-1 border-t" /></div>;

  return (
    <MenuContext value={openMenu}>
    <div className="flex h-full flex-col md:bg-sidebar">
      {me.signedInBy === "demo" && <p className="shrink-0 border-b bg-muted px-4 py-2 text-center text-xs text-pretty max-md:flex max-md:h-10 max-md:items-center max-md:justify-between max-md:py-0"><span className="max-md:hidden">This is a demo with made-up jobs. Only you see your changes, and they are deleted after 2 hours without use. </span><span className="md:hidden">Demo, cleared after 2 hours unused</span><a className="font-medium underline underline-offset-2 max-md:py-3" href="https://jobrat.app/#run">Get your own JobRat</a></p>}
      <div className="flex min-h-0 flex-1">
      <nav className={cn("hidden w-55 flex-col gap-0.5 overflow-y-auto bg-sidebar px-2 py-3 transition-[width] md:flex", mini && "w-12 px-1.5")}>
        <div className={cn("mb-1 flex h-9 shrink-0 items-center gap-2 px-1", mini && "justify-center px-0")}>
          <button type="button" className={cn("flex items-center gap-2 rounded-md px-1 py-1 font-semibold hover:bg-sidebar-accent", mini && "hidden")} onClick={() => go("jobs", "applied")}><Logo />JobRat</button>
          <span className={cn("flex-1", mini && "hidden")} />
          <Button variant="ghost" size="icon-sm" className="text-muted-foreground" aria-label={mini ? "Expand sidebar" : "Collapse sidebar"} title={(mini ? "Expand" : "Collapse") + " sidebar (⌘B)"}
            onClick={() => setMini((m) => !m)}><Ic name={mini ? "IconSidebarOpen" : "IconSidebarClose"} /></Button>
        </div>
        {item("search", "IconSearch", "Search", false, () => setCm(true), "⌘K", true)}
        {item("jobs", "IconHome", "Home", page === "jobs" && view === "applied", () => go("jobs", "applied"))}
        {(() => {
          const all = Object.fromEntries(NAV.slice(1).map(([p, i, l]) => [p, [p, i, l, page === p, () => go(p), p === "interviews" ? activeIvs || null : null]]));
          all.drafts = ["drafts", "IconPencil", "Review", page === "jobs" && view === "drafts", () => go("jobs", "drafts"), counts.drafts || null];
          return <>{line}{APPLYING.map((k) => item(...all[k]))}{line}{INSIGHTS.map((k) => item(...all[k]))}</>;
        })()}
        <span className="flex-1" />
        {item("settings", "IconSettings", "Settings", page === "settings", () => go("settings"))}
      </nav>

      <main className="relative flex min-w-0 flex-1 flex-col bg-background pb-[calc(56px+env(safe-area-inset-bottom))] md:my-3 md:mr-3 md:overflow-hidden md:rounded-lg md:border md:pb-0">
        {page === "jobs" && <JobsPage {...{ counts, openCompany, rows, jobs, view, setView: (v) => go("jobs", v), sort, setSort, q, setQ, filters, setFilters, sel, setSel, focus, setFocus, patch, openJob, newJob, board, setBoard: (b) => { setAsBoard(b); setSel(new Set()); setFocus(0); }, openId: openJ?.id, call, list: { rows: me && jobs, failed, retry: load } }} />}
        {page === "interviews" && <InterviewsPage {...{ call, rev, openJob, toast, bump: () => setRev((r) => r + 1) }} />}
        {page === "companies" && <CompaniesPage {...{ call, rev, openCompany, openId: openC?.key }} />}
        {page === "cvs" && <CvsPage {...{ call, rev, openCv, openId: openV?.key }} />}
        {page === "history" && <HistoryPage {...{ call, rev, openJob }} />}
        {page === "questions" && <QuestionsPage {...{ questions, list: { rows: me && questions, failed, retry: load }, openQuestion, openId: openQ?.id, remove: async (x) => { if (!(await ask("Delete this question?", `“${x.question}” will be deleted. This can't be undone.`, "Delete"))) return; await call("DELETE", "questions/" + x.id); if (openQ?.id === x.id) closePanel(); load(); toast("Question deleted"); }, newQ }} />}
        {page === "letters" && <LettersPage {...{ call, rev, toast, openSnippet, openId: openS?.id, remove: async (x) => { if (!(await ask("Delete this snippet?", `“${x.title}” will be deleted. This can't be undone.`, "Delete"))) return; await call("DELETE", "snippets/" + x.id); if (openS?.id === x.id) closePanel(); setRev((r) => r + 1); toast("Snippet deleted"); } }} />}
        {page === "stats" && <StatsPage {...{ call, rev, onFilter: (k, v) => { go("jobs", "all"); setTimeout(() => setFilters({ [k]: v })); } }} />}
        {page === "settings" && <SettingsPage {...{ section: setting, openSection: (s) => go("settings", null, s), back: () => (history.state?.up ? history.back() : go("settings")), call, toast, me, fmt, updateFmt, reload: load }} />}

        {sel.size > 0 && page === "jobs" && (
          <div className="absolute bottom-4 left-1/2 z-20 flex -translate-x-1/2 items-center gap-1 rounded-xl border bg-popover p-1.5 pl-3 shadow-lg">
            <span className="mr-2 font-medium whitespace-nowrap tabular-nums">{sel.size} selected</span>
            {["applied", "interview", "rejected", "withdrawn"].map((s) => <Button key={s} variant="ghost" size="sm" onClick={() => bulk(s)}><StatusTag s={s} /></Button>)}
            <Button variant="ghost" size="sm" onClick={bulkDelete}><Ic name="IconTrash" />Delete</Button>
            <Button variant="ghost" size="icon-sm" aria-label="Clear selection" onClick={() => setSel(new Set())}><Ic name="IconX" /></Button>
          </div>
        )}
      </main>

      <nav className="fixed inset-x-0 bottom-0 z-20 flex h-[calc(56px+env(safe-area-inset-bottom))] border-t bg-background px-1 pb-[env(safe-area-inset-bottom)] md:hidden" aria-label="Primary navigation">
        {NAV.slice(0, 4).map(([p, i, l]) => (
          <button key={p} type="button" aria-current={page === p ? "page" : undefined} className={cn("flex flex-1 flex-col items-center justify-center gap-0.5 text-[11px] text-muted-foreground", page === p && "text-foreground")}
            onClick={() => go(p, p === "jobs" ? "applied" : null)}>
            <Ic name={i} size={20} />{l}
          </button>
        ))}
      </nav>

      {openC && <CompanyPanel key={openC.key} c={openC} {...{ call, toast, close: closePanel, openJob, setC: setOpenC, bump: () => { setRev((r) => r + 1); load(); } }} />}
      {openV && <CvPanel key={openV.key} cv={openV} {...{ call, toast, close: closePanel, openJob, setCv: setOpenV, bump: () => setRev((r) => r + 1) }} />}
      {openJ && <JobPanel key={openJ.id} job={openJ} companies={companies} {...{ patch, call, toast, refreshOpen, reload: load, openCompany, close: closePanel, questions, rows, openJob, onDelete: async () => { await call("DELETE", "jobs/" + openJ.id); setJobs((a) => a.filter((x) => x.id !== openJ.id)); closePanel(); toast("Job deleted"); } }} />}
      {openS && <SnippetPanel key={openS.id} x={openS} {...{ call, toast, close: closePanel, bump: () => setRev((r) => r + 1) }} />}
      {openQ && <QuestionPanel key={openQ.id} x={openQ} {...{ call, toast, close: closePanel, reload: load }} />}
      <Sheet open={navOpen} onOpenChange={(o) => { if (!o) closeMenu(); }}>
        <SheetContent side="left" showCloseButton={false} className="gap-0 overflow-y-auto bg-sidebar px-2 pt-[calc(4px+env(safe-area-inset-top))] pb-[calc(8px+env(safe-area-inset-bottom))] md:hidden">
          <div className="mb-1 flex h-11 shrink-0 items-center justify-between pl-2.5"><SheetTitle className="flex items-center gap-2 text-sm font-semibold"><Logo />JobRat</SheetTitle><Button variant="ghost" size="icon-sm" aria-label="Close" onClick={closeMenu}><Ic name="IconX" /></Button></div>
          {[["search", "IconSearch", "Search everything"], ["drafts", "IconPencil", "Review"], ...NAV.slice(4), ["settings", "IconSettings", "Settings"]].map(([p, i, l]) => {
            const on = p === "drafts" ? page === "jobs" && view === "drafts" : page === p;
            return (
              <button key={p} type="button" aria-current={on ? "page" : undefined} className={cn("flex h-12 shrink-0 items-center gap-3 rounded-md px-3 text-left text-[15px] active:bg-muted", on && "bg-muted font-medium")}
                onClick={() => (p === "search" ? (closeMenu(), setCm(true)) : p === "drafts" ? go("jobs", "drafts") : go(p))}>
                <Ic name={i} size={18} className="text-muted-foreground" /><span className="flex-1">{l}</span>{p === "drafts" && counts.drafts > 0 && <span className="text-muted-foreground tabular-nums">{counts.drafts}</span>}
              </button>
            );
          })}
        </SheetContent>
      </Sheet>
      <CommandMenu open={cm} {...{ jobs, questions, call, close: () => setCm(false), openJob, openQuestion, openCompany, go, newJob }} />
      </div>
    </div>
    </MenuContext>
  );
}

// Your rat, drawn in the text colour so it shows in every theme.
export const Logo = () => <span aria-hidden="true" className="size-6 shrink-0 bg-current" style={{ mask: "url(/rat.png) center/contain no-repeat", WebkitMask: "url(/rat.png) center/contain no-repeat" }} />;

// ---------------- command menu ----------------
function CommandMenu({ open, jobs, questions, call, close, openJob, openQuestion, openCompany, go, newJob }) {
  const [companies, setCompanies] = useState([]);
  const [q, setQ] = useState("");
  useEffect(() => { if (open) call("GET", "companies").then(setCompanies).catch(() => {}); else setQ(""); }, [open, call]);
  const ql = q.trim().toLowerCase();
  const navs = [["IconPlus", "New job", newJob], ...NAV.map(([p, i, l]) => [i, "Go to " + l, () => go(p, p === "jobs" ? "applied" : null)]), ["IconSettings", "Go to Settings", () => go("settings")]];
  const run = (fn) => { close(); fn(); };
  const recent = (a, b) => ((b.applied_at || b.created_at) > (a.applied_at || a.created_at) ? 1 : -1);
  const fj = ql ? jobs.filter((j) => (j.title + " " + j.company).toLowerCase().includes(ql)).sort(recent).slice(0, 12) : [];
  const fc = ql ? companies.filter((c) => (c.name + " " + (c.website || "")).toLowerCase().includes(ql)).slice(0, 6) : [];
  const fq = ql ? questions.filter((x) => x.question.toLowerCase().includes(ql)).slice(0, 6) : [];
  return (
    <CommandDialog open={open} onOpenChange={(o) => !o && close()} title="Search" description="Search jobs, companies and questions">
      <Command shouldFilter={false}>
        <CommandInput placeholder="Search jobs, questions, or type a command" value={q} onValueChange={setQ} />
        <CommandList className="max-h-[420px]">
          <CommandEmpty>No results</CommandEmpty>
          <CommandGroup heading="Navigate">
            {navs.filter((n) => !ql || n[1].toLowerCase().includes(ql)).map(([i, l, fn]) => <CommandItem key={l} value={"nav " + l} onSelect={() => run(fn)}><Ic name={i} />{l}</CommandItem>)}
          </CommandGroup>
          {fj.length > 0 && <CommandGroup heading="Jobs">{fj.map((j) => (
            <CommandItem key={j.id} value={"job " + j.id} onSelect={() => run(() => openJob(j.id))}>
              <CoAvatar name={j.company} /><span className="truncate">{j.title}</span>
              <span className="ml-auto shrink-0 truncate text-xs text-muted-foreground">{j.company} · {j.applied_at ? day(j.applied_at) : "not applied"} · {STATUS[j.status]?.[0] || j.status}</span>
            </CommandItem>))}</CommandGroup>}
          {fc.length > 0 && <CommandGroup heading="Companies">{fc.map((c) => (
            <CommandItem key={c.key} value={"co " + c.key} onSelect={() => run(() => openCompany(c.key))}>
              <CoAvatar name={c.name} />{c.name}<span className="ml-auto text-xs text-muted-foreground">{c.jobs} job{c.jobs === 1 ? "" : "s"}{c.industry ? " · " + c.industry : ""}</span>
            </CommandItem>))}</CommandGroup>}
          {fq.length > 0 && <CommandGroup heading="Questions">{fq.map((x) => (
            <CommandItem key={x.id} value={"q " + x.id} onSelect={() => run(() => openQuestion(x))}><Ic name="IconMessageCircle" /><span className="truncate">{x.question}</span></CommandItem>))}</CommandGroup>}
        </CommandList>
      </Command>
    </CommandDialog>
  );
}
