// Questions, Interviews, Companies, CVs, History and Stats pages, with their panels.
import { useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";
import { STATUS, STS, OUTCOME, host, isoDay, day, monthFmt, ago, when, pct, plain, link } from "./lib.js";
import { Ic, StatusTag, RouteTag, OutcomeTag, CoAvatar, CompanyChip, SoftChip, Pick, Menu, useAsk } from "./ui.jsx";
import { Page, Header, Toolbar, Pills, Count, SearchBox, Empty, Muted, Panel, PanelHead, Fields, Field, FText, FTextIcon, fval, Ago, DateText, AutoNotes, Table, MCards, MCard, MGroup, Desk, Sect, Nil, useList, blank, PanelTabs, PanelTab, TitleArea } from "./parts.jsx";
import { Tags, LinkOut } from "./Jobs.jsx";

const dead = (r) => r.outcome === "failed" || r.outcome === "cancelled";
const outcomeOpts = Object.keys(OUTCOME).map((o) => ({ value: o, label: OUTCOME[o][0], node: <OutcomeTag o={o} /> }));
const strip = (h) => plain(h).replace(/\s+/g, " ").trim();
const applied = (j) => (j.applied_at ? <Ago value={j.applied_at} /> : <Muted>{j.applied ? "no date" : "not applied"}</Muted>);
const ivs = (n) => `${n} interview${n === 1 ? "" : "s"}`;
const Row = ({ onClick, children }) => <div className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 max-md:min-h-11 hover:bg-muted" onClick={onClick}>{children}</div>;

// ---------------- questions ----------------
export function QuestionsPage({ questions, list, openQuestion, openId, newQ, remove }) {
  const [q, setQ] = useState("");
  const del = (x) => <Button variant="ghost" size="icon-sm" aria-label="Delete question" title="Delete question" className="-my-3 -mr-2 text-muted-foreground hover:text-destructive md:m-0" onClick={(e) => { e.stopPropagation(); remove(x); }}><Ic name="IconTrash" /></Button>;
  const a = questions.filter((x) => !q || (x.question + " " + (x.answer || "") + " " + x.tags.join(" ")).toLowerCase().includes(q.toLowerCase()));
  const empty = blank(list, a, "questions");
  return (
    <Page>
      <Header icon="IconMessageCircle" title="Questions" n={a.length}><Button size="sm" onClick={newQ}><Ic name="IconPlus" />New question</Button></Header>
      <Toolbar><Count label="All questions" n={a.length} /><span className="hidden flex-1 md:block" /><SearchBox value={q} onChange={setQ} placeholder="Search questions" /></Toolbar>
      <Desk>
        <Table empty={empty} cols={[["IconMessageCircle", "Question", 370], ["IconTag", "Tags", 180], ["IconNotes", "Answer", 320], ["IconCalendarEvent", "Added", 110], [null, "", 60]]}
          rows={a.map((x) => ({ id: x.id, open: openId === x.id, onClick: () => openQuestion(x), cells: [<span className="font-medium">{x.question}</span>, <span className="flex gap-1">{x.tags.map((t) => <SoftChip key={t}>{t}</SoftChip>)}</span>, x.answer ? <span className="text-muted-foreground">{strip(x.answer)}</span> : <Muted>No answer yet</Muted>, <Ago value={x.created_at} />, del(x)] }))} />
      </Desk>
      <MCards>
        {a.map((x) => (
          <MCard key={x.id} open={openId === x.id} onClick={() => openQuestion(x)}>
            <div className="flex items-start gap-2"><span className="flex-1 font-medium">{x.question}</span>{del(x)}</div>
            {x.answer ? <div className="line-clamp-2 text-muted-foreground">{strip(x.answer)}</div> : <Muted>No answer yet</Muted>}
            {x.tags.length > 0 && <div className="flex flex-wrap gap-1">{x.tags.map((t) => <SoftChip key={t}>{t}</SoftChip>)}</div>}
          </MCard>
        ))}
        {empty}
      </MCards>
    </Page>
  );
}

export function QuestionPanel({ x, call, toast, close, reload }) {
  const ask = useAsk();
  const del = async () => { if (await ask("Delete this question?", `“${x.question}” will be deleted. This can't be undone.`, "Delete")) { await call("DELETE", "questions/" + x.id); reload(); close(); toast("Question deleted"); } };
  const [qv, setQv] = useState(x.question);
  const [av, setAv] = useState(plain(x.answer));
  const [tags, setTags] = useState(x.tags);
  const saved = useRef(av);
  const save = async (body) => { await call("PATCH", "questions/" + x.id, body); reload(); toast("Saved"); };
  return (
    <Panel icon="IconMessageCircle" kind="Question" close={close} actions={
      <Menu align="end" trigger={<Button variant="ghost" size="icon-sm" aria-label="More"><Ic name="IconDotsVertical" /></Button>} items={[{ label: "Delete question", icon: "IconTrash", danger: true, onClick: del }]} />}>
      <TitleArea rows={2} aria-label="Question" value={qv} onChange={(e) => setQv(e.target.value)} onBlur={() => qv !== x.question && save({ question: qv })} />
      <Fields><Field icon="IconTag" label="Tags"><Tags tags={tags} set={(n) => { setTags(n); save({ tags: n }); }} /></Field></Fields>
      <Sect icon="IconNotes">Answer</Sect>
      <Textarea className="min-h-64 bg-transparent" value={av} placeholder="Write the answer…" onChange={(e) => setAv(e.target.value)}
        onBlur={() => av !== saved.current && (saved.current = av, save({ answer: av.split(/\n{2,}/).map((p) => "<p>" + p.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/\n/g, "<br>") + "</p>").join("") }))} />
    </Panel>
  );
}

// ---------------- interviews ----------------
export function InterviewsPage({ call, rev, openJob, toast, bump }) {
  const list = useList(call, "interviews", rev);
  const [q, setQ] = useState("");
  const d = (list.rows || []).filter((r) => !q || [r.company, r.title, r.type, r.format || ""].join(" ").toLowerCase().includes(q.toLowerCase()));
  const empty = blank(list, d, "interviews", "No interviews yet. Add a stage to a job's timeline.");
  const now = new Date().toISOString();
  const up = d.filter((r) => (r.occurred_at || "") >= now).sort((a, b) => (a.occurred_at > b.occurred_at ? 1 : -1)), past = d.filter((r) => (r.occurred_at || "") < now);
  const setOutcome = async (r, o) => { await call("PATCH", "stages/" + r.id, { outcome: o }); toast("Outcome set to " + OUTCOME[o][0]); bump(); };
  const outcome = (r) => <span data-pick onClick={(e) => e.stopPropagation()}><Pick trigger={<button type="button" className="max-md:-my-3 max-md:flex max-md:min-h-11 max-md:items-center max-md:pl-3"><OutcomeTag o={r.outcome} /></button>} options={outcomeOpts} value={r.outcome || "pending"} onPick={(o) => setOutcome(r, o)} /></span>;
  const row = (r) => ({ id: r.id, past: past.includes(r), dim: dead(r), onClick: (e) => !e.target.closest("[data-pick]") && openJob(r.job_id), cells: [
    r.occurred_at ? when(r.occurred_at) : <Nil />, <CompanyChip name={r.company} />, <span className="font-medium">{r.title}</span>, r.type,
    r.format ? <span className="text-muted-foreground">{r.format}{r.duration_mins ? ` · ${r.duration_mins} min` : ""}</span> : <Nil />, outcome(r)] });
  return (
    <Page>
      <Header icon="IconCalendarEvent" title="Interviews" n={d.length} />
      <Toolbar><Count label="All interviews" n={d.length} /><span className="hidden flex-1 md:block" /><SearchBox value={q} onChange={setQ} placeholder="Search interviews" /></Toolbar>
      <Desk>
        <Table empty={empty} cols={[["IconCalendarEvent", "When", 155], ["IconBuildingSkyscraper", "Company", 170], ["IconBriefcase", "Job", 225], ["IconTargetArrow", "Stage", 175], ["IconVideo", "Format", 160], ["IconProgressCheck", "Outcome", 155]]}
          rows={d.length ? [{ group: `Upcoming · ${up.length}` }, ...up.map(row), { group: `Past · ${past.length}` }, ...past.map(row)] : []} />
      </Desk>
      <MCards>
        {empty || [[`Upcoming · ${up.length}`, up], [`Past · ${past.length}`, past]].map(([g, items]) => (
          <div key={g}>
            <MGroup>{g}</MGroup>
            {items.map((r) => (
              <MCard key={r.id} past={items === past} dim={dead(r)} onClick={(e) => !e.target.closest("[data-pick]") && openJob(r.job_id)}>
                <div className="flex items-start gap-2.5"><CoAvatar name={r.company} /><span className="line-clamp-2 flex-1 font-medium">{r.title}</span><span className="text-xs text-muted-foreground">{r.occurred_at ? when(r.occurred_at) : "No date"}</span></div>
                <div className="flex items-center gap-2"><span className="truncate text-muted-foreground">{r.company} · {r.type}</span><span className="flex-1" />{outcome(r)}</div>
              </MCard>
            ))}
          </div>
        ))}
      </MCards>
    </Page>
  );
}

// ---------------- companies ----------------
export function CompaniesPage({ call, rev, openCompany, openId }) {
  const [q, setQ] = useState("");
  const list = useList(call, "companies", rev);
  const a = (list.rows || []).filter((c) => !q || (c.name + " " + (c.industry || "") + " " + (c.website || "")).toLowerCase().includes(q.toLowerCase()));
  const empty = blank(list, a, "companies");
  const z = (n) => <span className={cn("tabular-nums", !n && "text-muted-foreground/60")}>{n || 0}</span>;
  return (
    <Page>
      <Header icon="IconBuildingSkyscraper" title="Companies" n={a.length} />
      <Toolbar><Count label="All companies" n={a.length} /><span className="hidden flex-1 md:block" /><SearchBox value={q} onChange={setQ} placeholder="Search companies" /></Toolbar>
      <Desk>
        <Table empty={empty} cols={[["IconBuildingSkyscraper", "Company", 165], ["IconWorld", "Website", 125], ["IconTag", "Industry", 105], ["IconMapPin", "HQ", 125], ["IconBriefcase", "Jobs", 80], ["IconSend", "Applied", 95], ["IconTargetArrow", "Interviews", 115], ["IconTrashX", "Rejected", 110], ["IconCalendarEvent", "Last applied", 125]]}
          rows={a.map((c) => ({ id: c.key, open: openId === c.key, onClick: () => openCompany(c.key), cells: [
            <CompanyChip name={c.name} bold />, c.website ? <span className="text-muted-foreground">{host(c.website)}</span> : <Nil />,
            c.industry || <Nil />, c.hq || <Nil />, z(c.jobs), z(c.applied), z(c.interviews), z(c.rejected), c.last_applied ? <Ago value={c.last_applied} /> : <Nil />] }))} />
      </Desk>
      <MCards>
        {a.map((c) => (
          <MCard key={c.key} open={openId === c.key} onClick={() => openCompany(c.key)}>
            <div className="flex items-center gap-2.5"><CoAvatar name={c.name} /><span className="flex-1 truncate font-medium">{c.name}</span><span className="text-xs text-muted-foreground">{c.jobs} job{c.jobs === 1 ? "" : "s"}</span></div>
            <div className="flex items-center gap-2 text-muted-foreground"><span className="truncate">{[c.industry, c.hq].filter(Boolean).join(" · ") || (c.website ? host(c.website) : "")}</span><span className="flex-1" />{c.applied} applied{c.interviews ? ` · ${ivs(c.interviews)}` : ""}</div>
          </MCard>
        ))}
        {empty}
      </MCards>
    </Page>
  );
}

export function CompanyPanel({ c, call, close, openJob, setC, bump }) {
  const save = async (body) => { const n = await call("PATCH", "companies/" + encodeURIComponent(c.key), body); setC(n); bump(); };
  const set = (k) => (v) => save({ [k]: v });
  const jobs = [...c.jobs].sort((a, b) => ((b.applied_at || b.created_at) > (a.applied_at || a.created_at) ? 1 : -1));
  return (
    <Panel icon="IconBuildingSkyscraper" kind="Company" close={close}>
      <PanelHead avatar={<CoAvatar name={c.name} size="lg" />} title={c.name}
        sub={<>{c.jobs.length} job{c.jobs.length === 1 ? "" : "s"}{c.jobs.some((j) => j.applied_at) ? " · last applied " + ago(jobs.find((j) => j.applied_at)?.applied_at) : ""}</>} />
      <Fields>
        {[["IconWorld", "Website", "website"], ["IconBrandLinkedin", "LinkedIn", "linkedin"]].map(([i, l, k]) => (
          <Field key={k} icon={i} label={l}>{c[k] ? <><LinkOut href={link(c[k])}>{host(link(c[k]))}</LinkOut><FTextIcon value={c[k]} onSave={set(k)} /></> : <FText value={c[k]} placeholder={l} onSave={set(k)} />}</Field>
        ))}
        <Field icon="IconTag" label="Industry"><FText value={c.industry} placeholder="Industry" onSave={set("industry")} /></Field>
        <Field icon="IconUsers" label="Size"><FText value={c.size} placeholder="Employees" onSave={set("size")} /></Field>
        <Field icon="IconMapPin" label="HQ"><FText value={c.hq} placeholder="Headquarters" onSave={set("hq")} /></Field>
      </Fields>
      <Tabs defaultValue="jobs">
        <PanelTabs><PanelTab value="jobs" icon="IconBriefcase" n={c.jobs.length}>Jobs</PanelTab><PanelTab value="notes" icon="IconNotes">Notes</PanelTab><PanelTab value="about" icon="IconInfoCircle">About</PanelTab></PanelTabs>
        <TabsContent value="jobs" className="-mx-2">{jobs.map((j) => (
          <Row key={j.id} onClick={() => openJob(j.id)}><span className="flex-1 truncate font-medium">{j.title}</span>{applied(j)}<StatusTag s={j.status} /></Row>))}</TabsContent>
        <TabsContent value="notes"><AutoNotes value={c.notes} placeholder="Notes about this company: people, culture, what they asked…" save={(x) => save({ notes: x })} /></TabsContent>
        <TabsContent value="about"><AutoNotes value={c.description} placeholder="What the company does" save={(x) => save({ description: x })} /></TabsContent>
      </Tabs>
    </Panel>
  );
}

// ---------------- cvs ----------------
const Stat = ({ n, of }) => <span className="tabular-nums">{n}<span className="ml-1.5 text-xs text-muted-foreground">{pct(n, of)}</span></span>;
export function CvsPage({ call, rev, openCv, openId }) {
  const list = useList(call, "cvs", rev);
  const [q, setQ] = useState("");
  const all = (list.rows || []).filter((c) => !q || [c.key, c.label || "", c.target_role || ""].join(" ").toLowerCase().includes(q.toLowerCase()));
  const empty = blank(list, all, "CVs", "No CVs yet. Add a tag like cv-data to a job.");
  return (
    <Page>
      <Header icon="IconFileText" title="CVs" n={all.length} />
      <Toolbar><Count label="All CVs" n={all.length} /><span className="hidden flex-1 md:block" /><SearchBox value={q} onChange={setQ} placeholder="Search CVs" /></Toolbar>
      <Desk>
        <Table empty={empty} cols={[["IconFileText", "CV", 200], ["IconTargetArrow", "Target role", 200], ["IconSend", "Applied", 90], ["IconCalendarEvent", "Interviews", 120], ["IconTrashX", "Rejected", 110], ["IconHourglassHigh", "Waiting", 100], ["IconEyeOff", "Ghosted", 100], ["IconClock", "Last used", 110]]}
          rows={all.map((c) => ({ id: c.key, open: openId === c.key, onClick: () => openCv(c.key), cells: [
            <span className="flex items-center gap-2"><SoftChip>{c.key}</SoftChip>{c.label && <span className="truncate text-muted-foreground">{c.label}</span>}</span>,
            c.target_role || <Nil />, <span className="tabular-nums">{c.applied}</span>, <Stat n={c.interview} of={c.applied} />, <Stat n={c.rejected} of={c.applied} />, <Stat n={c.waiting} of={c.applied} />, <Stat n={c.ghosted} of={c.applied} />,
            c.last_applied ? <Ago value={c.last_applied} /> : <Nil />] }))} />
      </Desk>
      <MCards>
        {all.map((c) => (
          <MCard key={c.key} open={openId === c.key} onClick={() => openCv(c.key)}>
            <div className="flex items-center gap-2"><SoftChip>{c.key}</SoftChip><span className="flex-1 truncate font-medium">{c.label || c.target_role || ""}</span><span className="text-xs text-muted-foreground">{c.applied} applied</span></div>
            <div className="text-muted-foreground">{ivs(c.interview)} ({pct(c.interview, c.applied)}) · {c.rejected} rejected · {c.ghosted} ghosted</div>
          </MCard>
        ))}
        {empty}
      </MCards>
    </Page>
  );
}

export function CvPanel({ cv, call, toast, close, openJob, setCv, bump }) {
  const [snapBusy, setSnapBusy] = useState(false);
  const [rr, setRr] = useState({ configured: false, url: "", resumes: [] });
  useEffect(() => {
    call("GET", "integrations/reactive-resume").then(async (cfg) => {
      if (!cfg.configured) return setRr({ configured: false, url: "", resumes: [] });
      const resumes = await call("GET", "integrations/reactive-resume/resumes").catch(() => []);
      setRr({ configured: true, url: cfg.url, resumes });
    }).catch(() => {});
  }, [call]);
  const save = async (body) => { const n = await call("PATCH", "cvs/" + encodeURIComponent(cv.key), body); setCv(n); bump(); };
  const set = (k) => (v) => save({ [k]: v });
  const jobs = [...cv.jobs].sort((a, b) => ((b.applied_at || b.created_at) > (a.applied_at || a.created_at) ? 1 : -1));
  const sorted = (d) => Object.entries(d || {}).sort((a, b) => b[1].applied - a[1].applied);
  const linkedRr = rr.resumes.find((r) => r.id === cv.rr_id) || (cv.rr_id && cv.rr_name ? { id: cv.rr_id, name: cv.rr_name } : null);
  const editUrl = rr.url && cv.rr_id ? rr.url + "/builder/" + cv.rr_id : null;
  const rrOpts = [{ value: "", label: "None" }, ...rr.resumes.map((r) => ({ value: r.id, label: r.name, icon: "IconFileText" }))];
  const pdfUrl = "/api/cvs/" + encodeURIComponent(cv.key) + "/pdf";
  const snapUrl = (v) => `/api/cvs/${encodeURIComponent(cv.key)}/snapshots/${encodeURIComponent(v)}.pdf`;
  const takeSnap = async () => { setSnapBusy(true); try { const r = await call("POST", "cvs/" + encodeURIComponent(cv.key) + "/snapshot", {}); setCv(r.cv); toast("Saved PDF snapshot " + r.version); } finally { setSnapBusy(false); } };
  const snaps = new Set(cv.snapshots || []);
  const kpi = (l, v, sub) => <div key={l} className="rounded-lg border p-3"><div className="text-xs text-muted-foreground">{l}</div><div className="text-xl font-semibold tabular-nums">{v}</div><div className="text-xs text-muted-foreground">{sub}</div></div>;
  const line = (key, head, v) => <div key={key} className="flex flex-wrap items-center gap-x-2 gap-y-1 border-b py-1.5 last:border-0">{head}<span className="ml-auto text-muted-foreground tabular-nums">{v.applied} applied · {ivs(v.interview)} ({pct(v.interview, v.applied)}) · {v.rejected} rejected</span></div>;
  const ext = (href, icon, label, more) => <Button variant="outline" size="sm" render={<a href={href} target="_blank" rel="noreferrer" {...more} />}><Ic name={icon} />{label}</Button>;
  return (
    <Panel icon="IconFileText" kind="CV" close={close}>
      <PanelHead title={<span className="flex items-center gap-2"><SoftChip>{cv.key}</SoftChip>{cv.label}</span>}
        sub={<>{cv.applied} applied · {ivs(cv.interview)} ({pct(cv.interview, cv.applied)}){cv.last_applied ? " · last used " + ago(cv.last_applied) : ""}</>}>
        {cv.rr_id && <div className="mt-2 flex gap-2">{ext(pdfUrl, "IconFileText", "Open PDF")}{editUrl && ext(editUrl, "IconPencil", "Edit in Reactive Resume")}</div>}
      </PanelHead>
      <Fields>
        <Field icon="IconTag" label="Label"><FText value={cv.label} placeholder="Short name, e.g. AI Engineering v3" onSave={set("label")} /></Field>
        <Field icon="IconTargetArrow" label="Target role"><FText value={cv.target_role} placeholder="e.g. Senior AI / LLM Engineer" onSave={set("target_role")} /></Field>
        <Field icon="IconPlug" label="Resume">
          {rr.configured ? <Pick search trigger={<div className={fval}>{linkedRr ? <SoftChip>{linkedRr.name}</SoftChip> : cv.rr_id ? <SoftChip>{cv.rr_id.slice(0, 8)}…</SoftChip> : <Muted>No resume named like {cv.key}</Muted>}</div>}
            options={rrOpts} value={cv.rr_id || ""} onPick={(v) => set("rr_id")(v || null)} /> : <span className="px-2"><Muted>Connect in Settings</Muted></span>}
        </Field>
        <Field icon="IconLink" label="Link">{cv.url ? <><LinkOut href={link(cv.url)}>{host(link(cv.url))}</LinkOut><FTextIcon value={cv.url} onSave={set("url")} /></> : <FText value={cv.url} placeholder="Link to CV doc or PDF" onSave={set("url")} />}</Field>
      </Fields>
      <Tabs defaultValue="stats">
        <PanelTabs><PanelTab value="stats" icon="IconChartBar">Stats</PanelTab>{cv.rr_id && <PanelTab value="preview" icon="IconFileText">Preview</PanelTab>}<PanelTab value="jobs" icon="IconBriefcase" n={cv.jobs.length}>Jobs</PanelTab><PanelTab value="notes" icon="IconNotes">Notes</PanelTab></PanelTabs>
        {cv.rr_id && (
          <TabsContent value="preview" className="flex flex-col gap-2">
            <div className="flex flex-wrap gap-2">
              {ext(pdfUrl, "IconFileText", "Download PDF", { download: cv.key + ".pdf" })}
              <Button variant="outline" size="sm" disabled={snapBusy} onClick={takeSnap}><Ic name="IconCopy" />Save snapshot{cv.rr_updated_at ? ` (${cv.rr_updated_at})` : ""}</Button>
              {rr.url && ext(rr.url + "/builder/" + cv.rr_id, "IconPencil", "Edit")}
            </div>
            {(cv.snapshots || []).length > 0 && <div className="flex flex-wrap items-center gap-1.5"><span className="text-muted-foreground">Snapshots</span>{cv.snapshots.map((v) => <LinkOut key={v} href={snapUrl(v)}>{v}</LinkOut>)}</div>}
            <iframe className="h-[70vh] w-full rounded-lg border bg-white" title={cv.key + " preview"} src={pdfUrl} />
          </TabsContent>
        )}
        <TabsContent value="stats">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {kpi("Applied", cv.applied, `${cv.jobsCount} tracked`)}{kpi("Interviews", cv.interview, pct(cv.interview, cv.applied))}{kpi("Rejected", cv.rejected, pct(cv.rejected, cv.applied))}{kpi("Ghosted", cv.ghosted, pct(cv.ghosted, cv.applied))}
          </div>
          {Object.keys(cv.byVersion || {}).length > 0 && (<><Sect>By version</Sect>{Object.entries(cv.byVersion).sort((a, b) => (a[0] === "unversioned" ? 1 : b[0] === "unversioned" ? -1 : b[0].localeCompare(a[0]))).map(([ver, v]) =>
            line(ver, <span className="flex items-center gap-1.5"><SoftChip>{ver}</SoftChip>{snaps.has(ver) && <LinkOut href={snapUrl(ver)}>PDF</LinkOut>}</span>, v))}</>)}
          <Sect>By route</Sect>
          {sorted(cv.byRoute).map(([r, v]) => line(r, <RouteTag r={r} />, v))}
          {!Object.keys(cv.byRoute || {}).length && <Muted>No applications yet.</Muted>}
          <Sect>By source</Sect>
          {sorted(cv.bySource).map(([s, v]) => line(s, <span className="font-medium">{s}</span>, v))}
        </TabsContent>
        <TabsContent value="jobs" className="-mx-2">{jobs.map((j) => (
          <Row key={j.id} onClick={() => openJob(j.id)}><CoAvatar name={j.company} /><span className="truncate font-medium">{j.title}</span><span className="truncate text-muted-foreground">{j.company}</span><span className="flex-1" />{applied(j)}<StatusTag s={j.status} /></Row>))}</TabsContent>
        <TabsContent value="notes"><AutoNotes value={cv.notes} placeholder="What this CV emphasises, changes between versions, feedback from recruiters…" save={(x) => save({ notes: x })} /></TabsContent>
      </Tabs>
    </Panel>
  );
}

// ---------------- history ----------------
const HIST_KINDS = [["all", "All"], ["applied", "Applied"], ["interview", "Interviews"], ["rejected", "Rejections"], ["offer", "Offers"], ["other", "Other"]];
export function HistoryPage({ call, rev, openJob }) {
  const list = useList(call, "history", rev);
  const [kind, setKind] = useState("all");
  const [q, setQ] = useState("");
  const items = useMemo(() => list.rows || [], [list.rows]);
  const ql = q.toLowerCase();
  const shown = useMemo(() => items.filter((r) => (kind === "all" || r.kind === kind) && (!ql || [r.company, r.title, r.type, r.notes || ""].join(" ").toLowerCase().includes(ql))), [items, kind, ql]);
  const grouped = useMemo(() => {
    const out = [];
    for (const r of shown) {
      const d = isoDay(r.occurred_at || r.created_at);
      if (out.length && out[out.length - 1][0] === d) out[out.length - 1][1].push(r); else out.push([d, [r]]);
    }
    return out;
  }, [shown]);
  const empty = blank(list, shown, "history entries", "No history yet.");
  const dhead = (d) => (d ? <DateText value={d} /> : "Undated");
  const badge = (r) => { const k = (r.type || "").toLowerCase().replace(/\s+/g, "-"); return STATUS[k] ? <StatusTag s={k} /> : <SoftChip>{r.type}</SoftChip>; };
  return (
    <Page>
      <Header icon="IconTimelineEvent" title="History" />
      <Toolbar>
        <Pills>{HIST_KINDS.map(([k, l]) => <Button key={k} variant={kind === k ? "secondary" : "ghost"} size="sm" onClick={() => setKind(k)}>{l}</Button>)}</Pills>
        <span className="hidden flex-1 md:block" />
        <SearchBox value={q} onChange={setQ} placeholder="Search history" />
      </Toolbar>
      <Desk>
        <Table empty={empty} cols={[["IconTimelineEvent", "Event", 190], ["IconBuildingSkyscraper", "Company", 190], ["IconBriefcase", "Job", 270], ["IconProgressCheck", "Outcome", 180], ["IconNotes", "Notes", 280]]}
          rows={grouped.flatMap(([d, list]) => [{ id: d || "none", group: dhead(d) }, ...list.map((r) => ({ id: r.id, dim: dead(r), onClick: () => openJob(r.job_id), cells: [
            badge(r), <CompanyChip name={r.company} />, <span className="font-medium">{r.title}</span>, r.outcome ? <OutcomeTag o={r.outcome} /> : <Nil />, r.notes ? <span className="text-muted-foreground">{r.notes}</span> : <Nil />] }))])} />
      </Desk>
      <MCards>
        {grouped.map(([d, list]) => (
          <div key={d || "none"}>
            <MGroup>{dhead(d)}</MGroup>
            {list.map((r) => (
              <MCard key={r.id} dim={dead(r)} onClick={() => openJob(r.job_id)}>
                <div className="flex items-start gap-2.5"><CoAvatar name={r.company} /><span className="line-clamp-2 flex-1 font-medium">{r.title}</span>{badge(r)}</div>
                <div className="flex items-center gap-2 text-muted-foreground"><span className="truncate">{r.company}{r.notes ? " · " + r.notes : ""}</span><span className="flex-1" />{r.outcome && <OutcomeTag o={r.outcome} />}</div>
              </MCard>
            ))}
          </div>
        ))}
        {empty}
      </MCards>
    </Page>
  );
}

// ---------------- stats ----------------
export function StatsPage({ call, rev, onFilter }) {
  const [s, setS] = useState(null);
  // Folded sections, remembered on this device; CV, source and industry start folded.
  const [folded, setFolded] = useState(() => { try { return JSON.parse(localStorage.getItem("jobrat-stats-folded")) || ["cv", "source", "industry"]; } catch { return ["cv", "source", "industry"]; } });
  const fold = (k) => setFolded((f) => { const n = f.includes(k) ? f.filter((x) => x !== k) : [...f, k]; localStorage.setItem("jobrat-stats-folded", JSON.stringify(n)); return n; });
  useEffect(() => { call("GET", "stats").then(setS).catch(() => {}); }, [call, rev]);
  if (!s) return <Page><Header icon="IconChartBar" title="Stats" /></Page>;
  const dys = Object.entries(s.byDay), mx = Math.max(1, ...dys.map((w) => w[1]));
  const ms = Object.entries(s.byMonth || {}), mxM = Math.max(1, ...ms.map(([, v]) => v.applied));
  const card = (i, l, v, sub) => (
    <div key={l} className="rounded-lg border bg-card p-3">
      <div className="flex items-center gap-1.5 text-xs text-muted-foreground"><Ic name={i} size={13} />{l}</div>
      <div className="mt-1 text-2xl font-semibold tabular-nums">{v}</div>
      <div className="text-xs text-muted-foreground">{sub}</div>
    </div>
  );
  const rc = [["applied", "Applied"], ["interview", "Interviews"], ["rejected", "Rejected"], ["waiting", "Waiting"], ["ghosted", "Ghosted"]];
  const breakdown = (kind, label, entries, head) => (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full text-[11px] max-sm:**:data-[slot=badge]:px-1.5 max-sm:**:data-[slot=badge]:text-[11px] sm:text-sm">
        <thead><tr className="border-b text-muted-foreground"><th className="py-2 pl-1.5 text-left font-normal sm:px-3">{label}</th>{rc.map(([k, n]) => <th key={k} className="px-0.5 py-2 text-right font-normal last:pr-1.5 sm:w-28 sm:px-3 sm:last:pr-3">{n}</th>)}</tr></thead>
        <tbody>{entries.map(([key, v]) => (
          <tr key={key} className="cursor-pointer border-b last:border-0 hover:bg-muted/50" onClick={() => onFilter(kind, key)}>
            <td className="py-1.5 pl-1.5 whitespace-nowrap sm:px-3">{head(key)}</td>
            {rc.map(([k]) => <td key={k} className="px-0.5 py-1.5 text-right tabular-nums last:pr-1.5 sm:px-3 sm:last:pr-3">{v[k]}{k !== "applied" && <span className="ml-1.5 hidden w-9 text-xs sm:inline-block text-muted-foreground">{pct(v[k], v.applied)}</span>}</td>)}
          </tr>))}</tbody>
      </table>
    </div>
  );
  const byApplied = (d) => Object.entries(d).sort((a, b) => b[1].applied - a[1].applied);
  const bar = (n, max) => <div className="flex h-24 items-end"><div className="w-full rounded-t-sm bg-foreground/25" style={{ height: n ? Math.max(4, (100 * n) / max) + "%" : "2px" }} /></div>;
  return (
    <Page>
      <Header icon="IconChartBar" title="Stats" />
      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4">
        <div className="mx-auto max-w-5xl">
          <div className="grid grid-cols-2 gap-2">
            {card("IconSend", "Applied", s.applied, `${s.total} jobs tracked`)}
            {card("IconTargetArrow", "Reached interview", s.interviewed, pct(s.interviewed, s.applied) + " of applications")}
          </div>
          <Sect icon="IconArrowsSplit2">By route</Sect>{breakdown("route", "Route", byApplied(s.byRoute), (r) => <RouteTag r={r} />)}
          <Sect icon="IconFileText" open={!folded.includes("cv")} onToggle={() => fold("cv")}>By CV</Sect>{!folded.includes("cv") && breakdown("cv", "CV", byApplied(s.byCv), (c) => <SoftChip>{c}</SoftChip>)}
          <Sect icon="IconWorld" open={!folded.includes("source")} onToggle={() => fold("source")}>By source</Sect>{!folded.includes("source") && breakdown("source", "Source", byApplied(s.bySource), (c) => c)}
          {Object.keys(s.byIndustry || {}).length > 0 && <><Sect icon="IconTag" open={!folded.includes("industry")} onToggle={() => fold("industry")}>By industry</Sect>{!folded.includes("industry") && breakdown("industry", "Industry", byApplied(s.byIndustry), (c) => c)}</>}
          {ms.length > 0 && (
            <>
              <Sect icon="IconCalendarMonth">By month · {ms.length} {ms.length === 1 ? "month" : "months"}</Sect>
              <div className="flex gap-1 overflow-x-auto md:gap-2">{ms.map(([ym, v]) => (
                <div key={ym} className="flex max-w-14 min-w-6 flex-1 cursor-pointer flex-col items-center gap-1" title={`${monthFmt(ym)}: ${v.applied} applied, ${v.interview} interviews`} onClick={() => onFilter("month", ym)}>
                  <span className="text-xs tabular-nums">{v.applied || ""}</span><div className="w-full">{bar(v.applied, mxM)}</div><span className="text-center text-[11px] text-muted-foreground">{monthFmt(ym)}</span>
                </div>))}</div>
              <div className="mt-3">{breakdown("month", "Month", [...ms].reverse(), (ym) => monthFmt(ym))}</div>
            </>
          )}
          <Sect icon="IconCalendarEvent">Applications per day, last 30 days · {dys.reduce((n, d) => n + d[1], 0)} total</Sect>
          <div className="grid gap-0.5" style={{ gridTemplateColumns: `repeat(${dys.length}, 1fr)` }}>
            {dys.map(([d, n]) => <div key={d} title={`${day(d)}: ${n}`} className={cn([0, 6].includes(new Date(d + "T12:00:00").getDay()) && "opacity-60")}>{bar(n, mx)}</div>)}
          </div>
          <div className="mt-1 grid text-[11px] text-muted-foreground" style={{ gridTemplateColumns: `repeat(${dys.length}, 1fr)` }}>{dys.map(([d], i) => <span key={d} className="whitespace-nowrap">{(dys.length - 1 - i) % 7 === 0 ? day(d) : ""}</span>)}</div>
          <Sect icon="IconProgressCheck">By status</Sect>
          <div className="flex flex-wrap gap-3">{STS.filter((k) => s.byStatus[k]).map((k) => <span key={k} className="flex items-center gap-1.5"><StatusTag s={k} /><span className="text-muted-foreground tabular-nums">{s.byStatus[k]}</span></span>)}</div>
        </div>
      </div>
    </Page>
  );
}
