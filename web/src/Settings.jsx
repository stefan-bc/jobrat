// Settings: preferences as compact rows; everything with a form opens on its own.
import { useCallback, useEffect, useRef, useState } from "react";
import { Button, buttonVariants } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuRadioGroup, DropdownMenuRadioItem } from "@/components/ui/dropdown-menu";
import { Collapsible, CollapsibleTrigger, CollapsibleContent } from "@/components/ui/collapsible";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";
import { api, DATE_FORMATS, TIME_FORMATS, day, ago, THEMES, getTheme, applyTheme, copyText, GITHUB_URL, VERSION, SUPPORT_URL } from "./lib.js";
import { Ic, Tone, useAsk } from "./ui.jsx";
import { Page, Header } from "./parts.jsx";
import { FormField, PasswordSettings, FirstPassword, DeleteAccount, TwoStepSettings, useAccount, GoogleMark } from "./SignIn.jsx";

const ChromeMark = ({ size = 14 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" aria-hidden="true">
    <circle cx="24" cy="24" r="9.5" fill="#4285F4" />
    <path fill="#EA4335" d="M24 2C15.5 2 8.1 6.8 4.4 13.8l7.9 13.7A12 12 0 0 1 24 12h20.4A22 22 0 0 0 24 2Z" />
    <path fill="#34A853" d="M4.4 13.8A22 22 0 0 0 24 46l7.9-13.7A12 12 0 0 1 13.6 30L4.4 13.8Z" />
    <path fill="#FBBC05" d="M24 12a12 12 0 0 1 10.4 18L24 46a22 22 0 0 0 20.4-34H24Z" />
    <circle cx="24" cy="24" r="7.5" fill="#4285F4" stroke="#fff" strokeWidth="2.5" />
  </svg>
);

const ClaudeMark = ({ size = 16, className = "" }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" className={className}>
    <path d="m4.7144 15.9555 4.7174-2.6471.079-.2307-.079-.1275h-.2307l-.7893-.0486-2.6956-.0729-2.3375-.0971-2.2646-.1214-.5707-.1215-.5343-.7042.0546-.3522.4797-.3218.686.0608 1.5179.1032 2.2767.1578 1.6514.0972 2.4468.255h.3886l.0546-.1579-.1336-.0971-.1032-.0972L6.973 9.8356l-2.55-1.6879-1.3356-.9714-.7225-.4918-.3643-.4614-.1578-1.0078.6557-.7225.8803.0607.2246.0607.8925.686 1.9064 1.4754 2.4893 1.8336.3643.3035.1457-.1032.0182-.0728-.164-.2733-1.3539-2.4467-1.445-2.4893-.6435-1.032-.17-.6194c-.0607-.255-.1032-.4674-.1032-.7285L6.287.1335 6.6997 0l.9957.1336.419.3642.6192 1.4147 1.0018 2.2282 1.5543 3.0296.4553.8985.2429.8318.091.255h.1579v-.1457l.1275-1.706.2368-2.0947.2307-2.6957.0789-.7589.3764-.9107.7468-.4918.5828.2793.4797.686-.0668.4433-.2853 1.8517-.5586 2.9021-.3643 1.9429h.2125l.2429-.2429.9835-1.3053 1.6514-2.0643.7286-.8196.85-.9046.5464-.4311h1.0321l.759 1.1293-.34 1.1657-1.0625 1.3478-.8804 1.1414-1.2628 1.7-.7893 1.36.0729.1093.1882-.0183 2.8535-.607 1.5421-.2794 1.8396-.3157.8318.3886.091.3946-.3278.8075-1.967.4857-2.3072.4614-3.4364.8136-.0425.0304.0486.0607 1.5482.1457.6618.0364h1.621l3.0175.2247.7892.522.4736.6376-.079.4857-1.2142.6193-1.6393-.3886-3.825-.9107-1.3113-.3279h-.1822v.1093l1.0929 1.0686 2.0035 1.8092 2.5075 2.3314.1275.5768-.3218.4554-.34-.0486-2.2039-1.6575-.85-.7468-1.9246-1.621h-.1275v.17l.4432.6496 2.3436 3.5214.1214 1.0807-.17.3521-.6071.2125-.6679-.1214-1.3721-1.9246L14.38 17.959l-1.1414-1.9428-.1397.079-.674 7.2552-.3156.3703-.7286.2793-.6071-.4614-.3218-.7468.3218-1.4753.3886-1.9246.3157-1.53.2853-1.9004.17-.6314-.0121-.0425-.1397.0182-1.4328 1.9672-2.1796 2.9446-1.7243 1.8456-.4128.164-.7164-.3704.0667-.6618.4008-.5889 2.386-3.0357 1.4389-1.882.929-1.0868-.0062-.1579h-.0546l-6.3385 4.1164-1.1293.1457-.4857-.4554.0608-.7467.2307-.2429 1.9064-1.3114Z" />
  </svg>
);

const SECTIONS = { password: "Password", "two-step": "Two-step sign-in", delete: "Delete account", import: "Import jobs", restore: "Restore my data", "reactive-resume": "Reactive Resume", keys: "Claude and other apps" };

// at: the setting open on its own; ids: the ones in this group.
const Group = ({ title, at, ids = [], children }) => (
  <section className={cn("mb-6", at && !ids.includes(at) && "hidden")}>
    {!at && <h2 className="mb-2 px-1 text-xs font-medium tracking-wide text-muted-foreground uppercase">{title}</h2>}
    <div className={cn("rounded-lg border bg-card", !at && "divide-y")}>{children}</div>
  </section>
);
const Row = ({ label, hint, children }) => (
  <div className="flex min-h-11 flex-wrap items-center gap-x-4 gap-y-1 px-3 py-2">
    <div className="min-w-0 flex-1"><div>{label}</div>{hint && <div className="text-xs text-muted-foreground">{hint}</div>}</div>
    <div className="flex items-center gap-1.5">{children}</div>
  </div>
);
const LinkRow = ({ href, icon, label, to }) => (
  <a href={href} target="_blank" rel="noopener noreferrer" className="flex min-h-11 items-center gap-2 px-3 py-2 first:rounded-t-lg last:rounded-b-lg hover:bg-accent">
    <Ic name={icon} className="text-muted-foreground" /><span className="flex-1">{label}</span><span className="text-xs text-muted-foreground">{to}</span><Ic name="IconExternal" size={14} className="text-muted-foreground" />
  </a>
);
const KEEP = "Leave blank to keep the current one";
const Hint = ({ children }) => <p className="text-xs text-muted-foreground">{children}</p>;
const Mono = ({ children }) => <code className="rounded bg-muted px-1 py-0.5 font-mono text-[12px]">{children}</code>;

function Choice({ value, options, onPick, icon }) {
  const cur = options.find((o) => o.value === value) || options[0];
  return (
    <DropdownMenu>
      <DropdownMenuTrigger render={<Button variant="outline" size="sm" />}><Ic name={icon} />{cur.label}<Ic name="IconChevronDown" className="text-muted-foreground" /></DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-auto min-w-44">
        <DropdownMenuRadioGroup value={value} onValueChange={onPick}>
          {options.map((o) => <DropdownMenuRadioItem key={o.value} value={o.value} closeOnClick><span className="w-24">{o.label}</span><span className="text-xs text-muted-foreground">{o.hint}</span></DropdownMenuRadioItem>)}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

// A setting with its own page: a row in the list, or just its form once opened.
// keep: the form stays mounted while hidden, so half-done steps survive.
function Conn({ id, at, open, title, desc, state, keep = false, children }) {
  const active = at === id;
  return (
    <div className={cn(at && !active && "hidden")}>
      {!at && (
        <button type="button" className="flex min-h-11 w-full items-center gap-2 px-3 py-2 text-left hover:bg-muted/50" onClick={() => open(id)}>
          <span className="min-w-0 flex-1"><span className="block">{title}</span><span className="block text-xs text-muted-foreground">{desc}</span></span>
          {state}
          <Ic name="IconChevronDown" size={14} className="-rotate-90 text-muted-foreground" />
        </button>
      )}
      {(active || keep) && (
        <div className={cn("flex flex-col gap-4 p-4", !active && "hidden")}>
          <div className="flex items-center justify-between gap-3"><span className="text-muted-foreground">{desc}</span>{state}</div>
          {children}
        </div>
      )}
    </div>
  );
}
const Off = ({ children = "Not set up" }) => <span className="text-xs text-muted-foreground">{children}</span>;
const Grid = ({ children }) => <div className="grid gap-2 sm:grid-cols-2">{children}</div>;
const Sub = ({ title, children }) => {
  const [on, setOn] = useState(false);
  return (
    <Collapsible open={on} onOpenChange={setOn} className="flex flex-col gap-2">
      <CollapsibleTrigger className="flex w-fit items-center gap-1 text-muted-foreground hover:text-foreground"><Ic name="IconChevronDown" size={13} className={cn("transition-transform", !on && "-rotate-90")} />{title}</CollapsibleTrigger>
      <CollapsibleContent className="flex flex-col gap-2 pl-4">{children}</CollapsibleContent>
    </Collapsible>
  );
};

// A CSV from a spreadsheet or another tracker: the server guesses which column is which, and each guess can be changed.
const monthFirst = () => new Intl.DateTimeFormat().formatToParts(new Date(2000, 0, 2)).find((x) => x.type === "month" || x.type === "day")?.type === "month";
const statusName = (s) => s.charAt(0).toUpperCase() + s.slice(1).replace("-", " ");
function FieldPick({ value, fields, onPick }) {
  const label = value ? fields[value] : "Leave out";
  return (
    <DropdownMenu>
      <DropdownMenuTrigger render={<Button variant="outline" size="sm" className={cn("w-40 justify-between", !value && "text-muted-foreground")} />}>{label}<Ic name="IconChevronDown" className="text-muted-foreground" /></DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-auto min-w-44">
        <DropdownMenuRadioGroup value={value || "skip"} onValueChange={(v) => onPick(v === "skip" ? null : v)}>
          <DropdownMenuRadioItem value="skip" closeOnClick>Leave out</DropdownMenuRadioItem>
          {Object.entries(fields).map(([k, l]) => <DropdownMenuRadioItem key={k} value={k} closeOnClick>{l}</DropdownMenuRadioItem>)}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
const KINDS = [["jobs", "Jobs"], ["companies", "Companies"], ["cvs", "CVs"], ["questions", "Questions"], ["snippets", "Cover letter snippets"]];
function RestoreData({ call, toast, reload }) {
  const [file, setFile] = useState(null); // {name, backup}
  const [pre, setPre] = useState(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [done, setDone] = useState(false);
  const choose = async (e) => {
    const f = e.target.files[0]; e.target.value = "";
    if (!f) return;
    setPre(null); setFile(null); setProblem(""); setDone(false); setBusy(true);
    try {
      const text = await f.text();
      let backup;
      try { backup = JSON.parse(text); } catch { throw new Error("This isn't a Jobrat download. Choose the JSON file from Download my data"); }
      setPre(await api("POST", "import/backup", { backup })); setFile({ name: f.name, backup });
    } catch (x) { setProblem(x.status === 413 ? "This file is too large to restore" : x.message); } finally { setBusy(false); }
  };
  const save = async () => {
    setBusy(true);
    try { await call("POST", "import/backup", { backup: file.backup, dry: false }); setPre(null); setFile(null); setDone(true); reload(); toast("Your data is restored"); } catch { /* call has shown why */ } finally { setBusy(false); }
  };
  const kinds = pre ? KINDS.filter(([k]) => pre.inFile[k]) : [], any = kinds.some(([k]) => pre.new[k]);
  return (
    <>
      <label className={cn(buttonVariants({ variant: pre ? "outline" : "default", size: "sm" }), "w-fit cursor-pointer", busy && "pointer-events-none opacity-50")}>
        <Ic name="IconUpload" />{busy && !pre ? "Reading the file…" : pre ? "Choose another file" : "Choose a JSON file"}
        <input type="file" accept=".json,application/json" className="sr-only" disabled={busy} onChange={choose} />
      </label>
      {problem && <p role="alert" className="text-sm text-destructive">{problem}.</p>}
      {!pre && !done && <Hint>Puts back what is missing. Nothing you have now is deleted or replaced. Saved CV PDFs, API keys and settings aren't in the file.</Hint>}
      {done && <p>Your data is restored.</p>}
      {pre && <>
        <p><b className="break-all">{file.name}</b>{pre.exportedAt && `, downloaded ${day(pre.exportedAt)}`}</p>
        <div className="flex flex-col divide-y rounded-lg border">
          <div className="grid grid-cols-[1fr_4rem_5rem] gap-3 px-3 py-2 text-xs text-muted-foreground"><span /><span className="text-right">In the file</span><span className="text-right">To restore</span></div>
          {kinds.map(([k, l]) => <div key={k} className="grid grid-cols-[1fr_4rem_5rem] gap-3 px-3 py-2 tabular-nums"><span>{l}</span><span className="text-right text-muted-foreground">{pre.inFile[k]}</span><span className="text-right">{pre.new[k]}</span></div>)}
        </div>
        <Hint>{any ? "The rest is already in Jobrat and stays as it is." : "Everything in this file is already in Jobrat. Restoring only fills in empty company and CV details."}</Hint>
        <Button className="w-fit" disabled={busy} onClick={save}>{busy ? "Restoring…" : "Restore"}</Button>
      </>}
    </>
  );
}
function ImportJobs({ call, toast, reload }) {
  const [file, setFile] = useState(null); // {name, text}
  const [pre, setPre] = useState(null);
  const [busy, setBusy] = useState(false);
  const [added, setAdded] = useState(null);
  const run = async (text, fields, dry = true) => {
    setBusy(true);
    try { return await call("POST", "import", { csv: text, fields, dry, monthFirst: monthFirst() }); } finally { setBusy(false); }
  };
  const choose = async (e) => {
    const f = e.target.files[0]; e.target.value = "";
    if (!f) return;
    const text = await f.text();
    setAdded(null); setPre(null); setFile({ name: f.name, text });
    try { setPre(await run(text)); } catch { setFile(null); }
  };
  const pick = async (i, field) => {
    const fields = pre.columns.map((c, j) => (j === i ? field : c.field === field && field ? null : c.field)); // a field goes to one column only
    setPre(await run(file.text, fields));
  };
  const save = async () => {
    const r = await run(file.text, pre.columns.map((c) => c.field), false);
    setAdded(r.added); setPre(null); setFile(null); reload(); toast(r.added === 1 ? "1 job imported" : `${r.added} jobs imported`);
  };
  const missing = pre && ["title", "company"].filter((f) => !pre.columns.some((c) => c.field === f));
  return (
    <>
      <label className={cn(buttonVariants({ variant: pre ? "outline" : "default", size: "sm" }), "w-fit cursor-pointer")}>
        <Ic name="IconUpload" />{pre ? "Choose another file" : "Choose a CSV file"}
        <input type="file" accept=".csv,.tsv,.txt,text/csv" className="sr-only" onChange={choose} />
      </label>
      {!pre && <Hint>From a spreadsheet saved as CSV, or a Jobrat download. Jobs you've already saved are skipped.</Hint>}
      {added !== null && !pre && <p>{added === 1 ? "1 job" : `${added} jobs`} imported. They're on Home.</p>}
      {pre && <>
        <p>
          <b>{file.name}</b>: {pre.rows} {pre.rows === 1 ? "row" : "rows"}. {pre.new} new{pre.duplicates > 0 && `, ${pre.duplicates} already saved and skipped`}.
          {pre.skipped > 0 && ` ${pre.skipped} without a job title or company are left out.`}
          {pre.badDates > 0 && ` ${pre.badDates} ${pre.badDates === 1 ? "date" : "dates"} couldn't be read and stay empty.`}
        </p>
        <div className="flex flex-col gap-1">
          <h3 className="text-xs font-medium text-muted-foreground uppercase">Columns</h3>
          {pre.columns.map((c, i) => (
            <div key={i} className="flex min-h-11 items-center gap-3 border-b py-1 last:border-0">
              <div className="min-w-0 flex-1"><div className="truncate">{c.name || `Column ${i + 1}`}</div><div className="truncate text-xs text-muted-foreground">{c.sample || "Empty"}</div></div>
              <FieldPick value={c.field} fields={pre.fields} onPick={(f) => pick(i, f)} />
            </div>
          ))}
        </div>
        {pre.statuses.length > 0 && pre.columns.some((c) => c.field === "status") && (
          <div className="flex flex-col gap-1">
            <h3 className="text-xs font-medium text-muted-foreground uppercase">How statuses are saved</h3>
            {pre.statuses.map((s) => <div key={s.value + s.status} className="grid grid-cols-[1fr_auto_1fr] items-center gap-3 text-sm"><span>{s.value} <span className="text-muted-foreground">({s.count})</span></span><Ic name="IconChevronDown" size={14} className="-rotate-90 text-muted-foreground" /><span>{statusName(s.status)}</span></div>)}
          </div>
        )}
        {missing.length > 0 && <p className="text-sm text-destructive">Pick the column for {missing.map((f) => pre.fields[f].toLowerCase()).join(" and ")}.</p>}
        <Button className="w-fit" disabled={busy || !pre.new || missing.length > 0} onClick={save}>{pre.new ? `Import ${pre.new === 1 ? "1 job" : pre.new + " jobs"}` : "Nothing new to import"}</Button>
      </>}
    </>
  );
}

export function SettingsPage({ section, openSection, back, call, toast, me, fmt, updateFmt, reload }) {
  const ask = useAsk();
  const demo = me?.signedInBy === "demo"; // nothing to connect, download or sign in to
  const own = me?.signedInBy === "password"; // Jobrat's own sign-in, not a proxy's
  const [account, refreshAccount] = useAccount(own);
  const at = SECTIONS[section] && (!["password", "two-step", "delete"].includes(section) || (own && account && (section !== "two-step" || account.password))) ? section : null;
  const [theme, setTheme] = useState(getTheme);
  const scroller = useRef(null);
  useEffect(() => { scroller.current?.scrollTo(0, 0); }, [at]);
  const conn = (id) => ({ id, at, open: openSection, title: SECTIONS[id] });
  const signOut = async () => {
    await call("POST", "logout");
    try { const s = JSON.parse(localStorage.getItem("jobrat") || "{}"); delete s.page; localStorage.setItem("jobrat", JSON.stringify(s)); } catch { /* ignore */ }
    location.replace("/");
  };
  const [tokens, setTokens] = useState([]);
  const [created, setCreated] = useState(null);
  const [busy, setBusy] = useState(false);
  const [label, setLabel] = useState("");
  const [ex, setEx] = useState("Claude Code");
  const loadTokens = useCallback(() => { call("GET", "tokens").then(setTokens).catch(() => {}); }, [call]);
  useEffect(() => { loadTokens(); }, [loadTokens]);
  const [apps, setApps] = useState([]); // apps that signed in, such as Claude
  const loadApps = useCallback(() => { call("GET", "apps").then(setApps).catch(() => {}); }, [call]);
  useEffect(() => { loadApps(); }, [loadApps]);
  const disconnect = async (a) => {
    if (!(await ask(`Remove ${a.name}?`, "It loses access to your Jobrat now. You can connect it again later.", "Remove"))) return;
    await call("DELETE", "apps/" + a.id); loadApps(); toast(`${a.name} removed`);
  };

  const [rr, setRr] = useState({ configured: false, url: "", hint: null, cfConfigured: false, cfId: "" });
  const [rrUrl, setRrUrl] = useState("");
  const [rrKey, setRrKey] = useState("");
  const [rrCfId, setRrCfId] = useState("");
  const [rrCfSecret, setRrCfSecret] = useState("");
  const [rrBusy, setRrBusy] = useState(false);
  const [rrCount, setRrCount] = useState(null);
  useEffect(() => { call("GET", "integrations/reactive-resume").then((x) => { setRr(x); if (x.url) setRrUrl(x.url); if (x.cfId) setRrCfId(x.cfId); }).catch(() => {}); }, [call]);
  const saveRr = async () => {
    setRrBusy(true);
    try {
      const r = await call("POST", "integrations/reactive-resume", { url: rrUrl, apiKey: rrKey, cfClientId: rrCfId, cfClientSecret: rrCfSecret });
      setRr({ configured: true, url: r.url, hint: r.hint, cfConfigured: r.cfConfigured, cfId: r.cfId });
      setRrKey(""); setRrCfSecret(""); setRrCount(r.resumes?.length ?? 0);
      toast(`Connected · ${r.resumes?.length ?? 0} resumes found`);
    } finally { setRrBusy(false); }
  };
  const disconnectRr = async () => {
    await call("DELETE", "integrations/reactive-resume");
    setRr({ configured: false, url: "", hint: null, cfConfigured: false, cfId: "" }); setRrCfId(""); setRrCfSecret(""); setRrCount(null);
    toast("Reactive Resume disconnected");
  };


  const [base, setBase] = useState(location.origin);
  useEffect(() => { fetch("/api/meta").then((r) => r.json()).then((m) => m.publicUrl && setBase(m.publicUrl)).catch(() => {}); }, []);
  const mcpUrl = base + "/api/mcp";
  const hosted = base === "https://cloud.jobrat.app"; // the one listed in Claude's directory
  // One example per way of using a key; the key goes in as a Bearer header everywhere.
  const EXAMPLES = {
    "Claude Code": { icon: "IconTerminal2", note: "Run once in a terminal.", text: (k) => `claude mcp add --transport http --scope user jobrat ${mcpUrl} --header "Authorization: Bearer ${k}"` },
    "Other apps": { icon: "IconPlug", note: "Add this to the app's MCP settings. Most apps use this format.", text: (k) => JSON.stringify({ mcpServers: { jobrat: { type: "http", url: mcpUrl, headers: { Authorization: "Bearer " + k } } } }, null, 2) },
    Scripts: { icon: "IconCode", note: "This example lists your jobs.", text: (k) => `curl -H "Authorization: Bearer ${k}" ${base}/api/jobs` },
  };
  const E = EXAMPLES[ex];
  const copy = async (text, msg) => { try { await copyText(text); toast(msg); } catch { toast("Copy failed", true); } };
  const makeKey = async () => { setBusy(true); try { const res = await call("POST", "tokens", { label: label.trim() || "Unnamed key" }); setCreated(res); setLabel(""); loadTokens(); } finally { setBusy(false); } };
  const revoke = async (t) => {
    if (!(await ask(`Remove ${t.label}?`, "Anything using this key loses access now. The key can't be restored.", "Remove"))) return;
    await call("DELETE", "tokens/" + t.prefix);
    if (created?.prefix === t.prefix) setCreated(null);
    loadTokens(); toast(`${t.label} removed`);
  };
  // Apps that signed in and API keys in one list: both can use the account.
  const access = [
    ...apps.map((a) => {
      const chrome = a.host?.endsWith(".chromiumapp.org");
      return {
        id: "app-" + a.id, name: a.name, remove: () => disconnect(a),
        mark: a.host === "claude.ai" ? <ClaudeMark size={15} className="text-[#D97757]" /> : chrome ? <ChromeMark size={15} /> : <Ic name="IconPlug" size={15} className="text-muted-foreground" />,
        about: [chrome ? "Browser extension" : a.host, "last used " + ago(new Date(a.used_at * 1000).toISOString())].filter(Boolean).join(" · "),
      };
    }),
    ...tokens.map((t) => ({
      id: "key-" + t.prefix, name: t.label, remove: () => revoke(t),
      mark: <Ic name="IconKey" size={15} className="text-muted-foreground" />,
      about: `API key${t.hint ? " ••••" + t.hint : ""} · created ${day(t.created_at)} · ${t.last_used_at ? "last used " + ago(t.last_used_at) : "never used"}`,
    })),
  ];
  const key = created ? created.token : "<your key>";
  const Code = ({ text, muted }) => (
    <div className={cn("relative rounded-md border bg-muted/50 p-2 pr-10 font-mono text-[12px] break-all whitespace-pre-wrap", muted && "text-muted-foreground")}>
      {text}<Button variant="ghost" size="icon-xs" className="absolute top-1.5 right-1.5" aria-label="Copy" onClick={() => copy(text, "Copied")}><Ic name="IconCopy" /></Button>
    </div>
  );
  const on = (hint) => <Tone c="green">Connected · ••••{hint}</Tone>;
  return (
    <Page>
      <Header icon="IconSettings" title={at ? SECTIONS[at] : "Settings"} back={at && ["Settings", back]} />
      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto px-4 py-5">
        <div className="mx-auto max-w-2xl">
          <Group title="Preferences" at={at} ids={["import", "restore"]}>
            {!at && me && !demo && <Row label={<span className="inline-flex items-center gap-2">{account?.google && <GoogleMark />}{me.email}</span>} hint={<>Account <Mono>{me.id}</Mono>{account?.google && " · Signed in with Google"}</>}>{own && account && !account.auto && <Button variant="ghost" size="sm" onClick={signOut}><Ic name="IconLogout" />Sign out</Button>}</Row>}
            {!at && <>
            <Row label="Theme"><Choice value={theme} icon={theme === "Dark" ? "IconMoon" : "IconSun"} options={THEMES} onPick={(t) => { setTheme(t); applyTheme(t, true); }} /></Row>
            <Row label="Date format"><Choice value={fmt.date} icon="IconCalendarEvent" options={DATE_FORMATS} onPick={(v) => updateFmt("date", v)} /></Row>
            <Row label="Time format"><Choice value={fmt.time} icon="IconClock" options={TIME_FORMATS} onPick={(v) => updateFmt("time", v)} /></Row>
            {!demo && <Row label="Download my data" hint="JSON has all your records and can be restored. CSV is only the jobs table">
              <Button variant="outline" size="sm" render={<a href="/api/export/json" download />}><Ic name="IconCode" />JSON</Button>
              <Button variant="outline" size="sm" render={<a href="/api/export/csv" download />}><Ic name="IconFileText" />CSV</Button>
            </Row>}
            </>}
            <Conn {...conn("import")} desc="From a spreadsheet or another tracker"><ImportJobs call={call} toast={toast} reload={reload} /></Conn>
            {!demo && <Conn {...conn("restore")} desc="From a JSON file you downloaded from Jobrat"><RestoreData call={call} toast={toast} reload={reload} /></Conn>}
          </Group>

          {own && account && (
            <Group title="Sign-in" at={at} ids={["password", "two-step", "delete"]}>
              {!at && account.google && <Row label={<span className="inline-flex items-center gap-2"><GoogleMark />Google</span>} hint="Linked to your Google account"><Tone c="green">Connected</Tone></Row>}
              <Conn {...conn("password")} desc="Asked for when you sign in" state={account.password ? <Tone c="green">On</Tone> : <Off>{account.mustHavePassword ? "Not set" : "Off"}</Off>}>{account.mustHavePassword && !account.password ? <FirstPassword email={me.email} /> : <PasswordSettings email={me.email} on={account.password} must={account.mustHavePassword} refresh={refreshAccount} toast={toast} />}</Conn>
              {account.password && <Conn keep {...conn("two-step")} desc="Also asks for a code from your phone" state={account.twoStep ? <Tone c="green">On</Tone> : <Off>Off</Off>}>
                <TwoStepSettings email={me.email} on={account.twoStep} left={account.recoveryLeft} refresh={refreshAccount} toast={toast} Code={Code} />
              </Conn>}
              <Conn {...conn("delete")} desc="Removes the account and everything in it"><DeleteAccount email={me.email} on={account.password} /></Conn>
            </Group>
          )}

          {!demo && <Group title="Connections" at={at} ids={["reactive-resume", "keys"]}>
            <Conn {...conn("reactive-resume")} desc="Shows your CVs on the CVs page" state={rr.configured ? on(rr.hint) : <Off />}>
              <Grid>
                <FormField label="Address" placeholder="https://rxresu.me" value={rrUrl} onChange={setRrUrl} />
                <FormField label="API key" type="password" autoComplete="off" note={rr.configured && KEEP} value={rrKey} onChange={setRrKey} onKeyDown={(e) => e.key === "Enter" && !rrBusy && saveRr()} />
              </Grid>
              <Sub title="Behind Cloudflare Access">
                <Grid>
                  <FormField label="CF-Access-Client-Id" value={rrCfId} onChange={setRrCfId} />
                  <FormField label="CF-Access-Client-Secret" type="password" autoComplete="off" note={rr.cfConfigured && KEEP} value={rrCfSecret} onChange={setRrCfSecret} onKeyDown={(e) => e.key === "Enter" && !rrBusy && saveRr()} />
                </Grid>
              </Sub>
              <div className="flex items-center gap-2">
                <Button size="sm" disabled={rrBusy} onClick={saveRr}><Ic name="IconPlug" />{rr.configured ? "Update & test" : "Connect"}</Button>
                {rr.configured && <Button variant="ghost" size="sm" onClick={disconnectRr}>Disconnect</Button>}
                {rrCount !== null && <span className="text-xs text-muted-foreground">{rrCount} resumes</span>}
              </div>
            </Conn>

            <Conn {...conn("keys")} desc="Apps and scripts that can use your Jobrat" state={!at && <Off>{access.length ? `${access.length} with access` : "None"}</Off>}>
              {access.length > 0 && (
                <section className="flex flex-col gap-2">
                  <h3 className="font-medium">Has access now</h3>
                  <ul className="divide-y rounded-md border">
                    {access.map((x) => (
                      <li key={x.id} className="flex items-center gap-3 px-3 py-2">
                        <span className="grid w-4 shrink-0 place-items-center">{x.mark}</span>
                        <div className="min-w-0 flex-1"><div className="font-medium break-words">{x.name}</div><Hint>{x.about}</Hint></div>
                        <Button variant="ghost" size="sm" aria-label={`Remove ${x.name}`} onClick={x.remove}>Remove</Button>
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              <section className="flex flex-col gap-2">
                <h3 className="font-medium">Connect an app</h3>
                <Hint>You sign in to Jobrat and press Allow. No API key needed.</Hint>
                <div className="divide-y rounded-md border">
                  {hosted && (
                    <div className="flex items-center gap-3 px-3 py-2.5">
                      <span className="grid w-4 shrink-0 place-items-center"><ClaudeMark size={15} className="text-[#D97757]" /></span>
                      <div className="min-w-0 flex-1"><div className="font-medium">Claude</div><Hint>Opens Jobrat's page in Claude's directory</Hint></div>
                      <Button variant="outline" size="sm" render={<a href="https://claude.ai/directory/e4bf6ce4-d33b-46f8-a76b-0990a6e2da02" target="_blank" rel="noreferrer" />}>Connect<Ic name="IconExternal" /></Button>
                    </div>
                  )}
                  <div className="flex gap-3 px-3 py-2.5">
                    <span className="grid h-5 w-4 shrink-0 place-items-center"><Ic name="IconPlug" size={15} className="text-muted-foreground" /></span>
                    <div className="flex min-w-0 flex-1 flex-col gap-2">
                      <div>
                        <div className="font-medium">{hosted ? "Other AI apps" : "Claude and other AI apps"}</div>
                        <Hint>{hosted ? "Paste this address where the app asks for an MCP server" : "In Claude, open Settings → Connectors → Add custom connector and paste this address. In other apps, paste it where they ask for an MCP server."}{!base.startsWith("https://") && " Claude on the web needs an https:// address; Claude Code works with this one."}</Hint>
                      </div>
                      <Code text={mcpUrl} />
                    </div>
                  </div>
                </div>
              </section>

              <section className="flex flex-col gap-2 border-t pt-4">
                <h3 className="font-medium">API keys</h3>
                {created ? (
                  <>
                    <Hint>Copy this key now. It won't be shown again.</Hint>
                    <Code text={created.token} />
                    <div><Button variant="outline" size="sm" onClick={() => setCreated(null)}>Done</Button></div>
                  </>
                ) : (
                  <>
                    <Hint>For scripts, and apps that can't sign in. A key can read, change and delete your jobs, letters and other data, so keep it private.</Hint>
                    <div className="flex items-end gap-2">
                      <FormField label="Key name" placeholder="Backup script" value={label} maxLength={60} onChange={setLabel} onKeyDown={(e) => e.key === "Enter" && !busy && makeKey()} />
                      <Button size="sm" disabled={busy} onClick={makeKey}><Ic name="IconPlus" />Create key</Button>
                    </div>
                  </>
                )}
                <Sub title="How to use a key" key={created ? "new" : "old"}>
                  <Tabs value={ex} onValueChange={setEx}>
                    <TabsList>{Object.entries(EXAMPLES).map(([n, x]) => <TabsTrigger key={n} value={n}><Ic name={x.icon} className="max-sm:hidden" />{n}</TabsTrigger>)}</TabsList>
                  </Tabs>
                  <Hint>{E.note} {created ? "Your new key is already filled in." : <>Replace <Mono>&lt;your key&gt;</Mono> with your key.</>}</Hint>
                  <Code text={E.text(key)} muted={!created} />
                  {ex === "Claude Code" && (
                    <div className="flex flex-wrap items-center gap-2">
                      <Button variant="outline" size="sm" render={<a href="/api/skill" download="SKILL.md" />}><Ic name="IconFileText" />Download SKILL.md</Button>
                      <Hint>Optional: save to <Mono>~/.claude/skills/jobrat/SKILL.md</Mono> so Claude follows tagging and stage rules.</Hint>
                    </div>
                  )}
                </Sub>
              </section>
            </Conn>
          </Group>}
          <Group title="About Jobrat" at={at}>
            <LinkRow href={GITHUB_URL + "/releases"} icon="IconTag" label="Version" to={VERSION} />
            <LinkRow href="https://jobrat.app" icon="IconWorld" label="Website" to="jobrat.app" />
            {GITHUB_URL && <LinkRow href={GITHUB_URL} icon="IconCode" label="Source code" to="GitHub" />}
            {SUPPORT_URL && <LinkRow href={SUPPORT_URL} icon="IconHeart" label="Support Jobrat" to="GitHub Sponsors" />}
          </Group>
        </div>
      </div>
    </Page>
  );
}
