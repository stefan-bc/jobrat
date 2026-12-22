// Home page (jobs table) and the job panel.
import { useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { Table as T, TableHeader, TableBody, TableHead, TableRow, TableCell } from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { STATUS, ROUTE, OUTCOME, VIEWS, COLS, BOARD, WORKPLACES, JOBTYPES, host, isoDay, day, monthFmt, ago, when, richHTML, IV_RE, copyText, link, plain } from "./lib.js";
import { Ic, StatusTag, RouteTag, OutcomeTag, CoAvatar, CompanyChip, CompanyPick, noCompany, SoftChip, Pick, Menu, EditText, DatePick, useAsk } from "./ui.jsx";
import { Page, Header, Toolbar, Pills, SearchBox, Empty, Muted, Panel, PanelHead, Fields, Field, FText, FTextIcon, fval, DateText, AutoNotes, MCards, MCard, Nil, blank, PanelTabs, PanelTab } from "./parts.jsx";

const statusOpts = Object.keys(STATUS).map((s) => ({ value: s, label: STATUS[s][0], node: <StatusTag s={s} /> }));
const outcomeOpts = Object.keys(OUTCOME).map((o) => ({ value: o, label: OUTCOME[o][0], node: <OutcomeTag o={o} /> }));
const listOpts = (a) => a.map((v) => ({ value: v, label: v }));
const STAGE_TYPES = ["Recruiter call", "Screening interview", "Interview", "Technical interview", "Final interview", "Assessment", "Offer", "Note"];
const FILTER_KEYS = { route: ["IconArrowsSplit2", "Route", (v) => ROUTE[v]?.[0] || v], source: ["IconWorld", "Source"], cv: ["IconFileText", "CV"], month: ["IconCalendarMonth", "Month", monthFmt], industry: ["IconTag", "Industry"] };

export function JobsPage({ counts, openCompany, rows, jobs, view, setView, sort, setSort, q, setQ, filters, setFilters, sel, setSel, focus, setFocus, patch, openJob, newJob, openId, call, list, board, setBoard }) {
  const V = VIEWS.find((v) => v.id === view) || VIEWS[0];
  const pills = useRef(null);
  useEffect(() => { pills.current?.querySelector('[aria-pressed="true"]')?.scrollIntoView({ inline: "center", block: "nearest" }); }, [view, board]);
  const uniq = (f) => [...new Set(jobs.map(f))].filter(Boolean).sort();
  const sources = useMemo(() => uniq((j) => j.channel), [jobs]); // eslint-disable-line react-hooks/exhaustive-deps
  const cvs = useMemo(() => uniq((j) => j.cv), [jobs]); // eslint-disable-line react-hooks/exhaustive-deps
  const industries = useMemo(() => uniq((j) => j.industry || "Uncategorised"), [jobs]); // eslint-disable-line react-hooks/exhaustive-deps
  const allSel = rows.length > 0 && rows.every((j) => sel.has(j.id));
  const toggle = (id) => setSel((p) => { const x = new Set(p); x.has(id) ? x.delete(id) : x.add(id); return x; });
  const active = Object.entries(filters).filter(([, v]) => v);
  const empty = !list.rows ? blank(list, [], "jobs") : !rows.length && <Empty>{!jobs.length ? "No jobs yet." : q || active.length ? "No jobs match your search." : view === "applied" && counts.drafts
    ? <><p>You haven't applied for any jobs yet. {counts.drafts} {counts.drafts === 1 ? "job is" : "jobs are"} in Review.</p><Button variant="outline" size="sm" className="mt-4 max-md:h-11" onClick={() => setView("drafts")}><Ic name="IconPencil" />Open Review</Button></>
    : "No jobs in this view."}</Empty>;
  return (
    <Page>
      <Header icon="IconHome" title="Home">
        {view !== "drafts" && <Button variant="ghost" size="sm" className="md:hidden" onClick={() => setBoard(!board)}><Ic name={board ? "IconList" : "IconBoard"} />{board ? "List" : "Board"}</Button>}
        <Button size="sm" onClick={() => newJob()}><Ic name="IconPlus" />New job</Button>
      </Header>
      {!board && <Pills ref={pills} className="shrink-0 pt-2! pb-0! md:hidden" style={{ margin: 0 }}>
        {VIEWS.map((v) => (
          <Button key={v.id} variant={view === v.id ? "secondary" : "ghost"} size="sm" aria-pressed={view === v.id} className={cn(view !== v.id && "text-muted-foreground")} onClick={() => setView(v.id)}>
            {v.label}{counts[v.id] ? <span className="font-normal text-muted-foreground tabular-nums">{counts[v.id]}</span> : null}
          </Button>
        ))}
      </Pills>}
      <Toolbar>
        {view !== "drafts" && (
          <div className="hidden rounded-lg border p-0.5 md:flex" role="group" aria-label="Show jobs as">
            {[[false, "IconList", "List"], [true, "IconBoard", "Board"]].map(([on, icon, label]) => (
              <Button key={label} variant={board === on ? "secondary" : "ghost"} className="h-6.5 px-2.5" aria-pressed={board === on} onClick={() => setBoard(on)}><Ic name={icon} />{label}</Button>
            ))}
          </div>
        )}
        {!board && <span className="hidden md:inline-flex">
          <Pick trigger={<Button variant="ghost" size="sm" className="-ml-2 font-medium"><Ic name={V.icon} />{V.label}<span className="font-normal text-muted-foreground">{rows.length}</span><Ic name="IconChevronDown" className="text-muted-foreground" /></Button>}
            options={VIEWS.map((v) => ({ value: v.id, label: v.label, icon: v.icon }))} value={view} onPick={setView} />
        </span>}
        <Pick search width={260} trigger={<Button variant="ghost" size="sm" className="max-md:h-10"><Ic name="IconFilter" />Filter</Button>}
          options={[...Object.keys(ROUTE).map((r) => ({ value: "route:" + r, label: "Route is " + ROUTE[r][0], icon: "IconArrowsSplit2" })),
            ...sources.map((s) => ({ value: "source:" + s, label: "Source is " + s, icon: "IconWorld" })),
            ...cvs.map((c) => ({ value: "cv:" + c, label: "CV is " + c, icon: "IconFileText" })),
            ...industries.map((x) => ({ value: "industry:" + x, label: "Industry is " + x, icon: "IconTag" }))]}
          onPick={(v) => { const i = v.indexOf(":"); setFilters((o) => ({ ...o, [v.slice(0, i)]: v.slice(i + 1) })); }} />
        {active.length > 0 && <span className="order-last basis-full md:hidden" />}
        {active.map(([k, v]) => {
          const [i, l, f] = FILTER_KEYS[k];
          return <Button key={k} variant="secondary" size="sm" className="max-md:order-last" onClick={() => setFilters((o) => ({ ...o, [k]: null }))}><Ic name={i} />{l}: {f ? f(v) : v}<Ic name="IconX" className="text-muted-foreground" /></Button>;
        })}
        <Pick search trigger={<Button variant="ghost" size="sm" className="max-md:h-10"><Ic name="IconArrowsSort" />Sort</Button>}
          options={COLS.map((c) => ({ value: c.k, label: c.n, icon: c.icon }))} value={sort.k} onPick={(k) => setSort({ k, d: k === "applied_at" ? -1 : 1 })} />
        <span className="hidden flex-1 md:block" />
        <div data-search className="order-first min-w-0 flex-1 md:order-none md:flex-none"><SearchBox value={q} onChange={setQ} placeholder="Search jobs" /></div>
      </Toolbar>

      {board ? (list.rows && jobs.length ? <Board {...{ rows, openJob, openId, patch, newJob }} /> : empty) : <>
      <div className="hidden min-h-0 flex-1 overflow-auto md:block">
        <T className="table-fixed [&_:is(td,th)]:border-r [&_:is(td,th):last-child]:border-r-0 [&_:is(td,th):first-child]:border-r-0">
          <TableHeader className="sticky top-0 z-10 bg-background">
            <TableRow className="hover:bg-transparent">
              <TableHead className="w-10 px-3"><Checkbox checked={allSel} onCheckedChange={() => setSel(allSel ? new Set() : new Set(rows.map((j) => j.id)))} aria-label="Select all" /></TableHead>
              {COLS.map((c) => (
                <TableHead key={c.k} style={{ width: c.w }} className="h-8 px-2">
                  <button type="button" className="flex items-center gap-1.5 rounded-md px-1 py-0.5 font-normal text-muted-foreground hover:text-foreground"
                    onClick={() => setSort((s) => ({ k: c.k, d: s.k === c.k ? -s.d : (c.k === "applied_at" ? -1 : 1) }))}>
                    <Ic name={c.icon} size={14} />{c.n}{sort.k === c.k && <Ic name={sort.d > 0 ? "IconArrowUp" : "IconArrowDown"} size={12} />}
                  </button>
                </TableHead>
              ))}
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((j, i) => (
              <TableRow key={j.id} data-state={sel.has(j.id) || openId === j.id ? "selected" : undefined} className={cn(i === focus && "shadow-[inset_2px_0_0_var(--link)]")} onMouseDown={() => setFocus(i)}>
                <TableCell className="px-3"><Checkbox checked={sel.has(j.id)} onCheckedChange={() => toggle(j.id)} aria-label="Select" /></TableCell>
                {COLS.map((c) => <TableCell key={c.k} className="px-1 py-0.5"><Cell j={j} c={c} patch={patch} openJob={openJob} openCompany={openCompany} /></TableCell>)}
                <TableCell />
              </TableRow>
            ))}
          </TableBody>
        </T>
        {empty}
      </div>
      <MCards>
        {rows.map((j) => (
          <MCard key={j.id} open={openId === j.id} onClick={() => openJob(j.id)}>
            <div className="flex items-start gap-2.5"><CoAvatar name={j.company} /><span className="line-clamp-2 flex-1 font-medium">{j.title}</span>{j.applied_at && <span className="text-xs text-muted-foreground">{ago(j.applied_at)}</span>}</div>
            <div className="flex items-center gap-2"><span className="truncate text-muted-foreground">{j.company}</span><span className="flex-1" />{j.ghosted && <Ic name="IconEyeOff" size={14} className="text-muted-foreground" />}<StatusTag s={j.status} /></div>
          </MCard>
        ))}
        {empty}
      </MCards>
      </>}
    </Page>
  );
}

// Jobs as cards in status columns. Drag a card, or use its menu, to change the status.
const CARDS = 30;
function Board({ rows, openJob, openId, patch, newJob }) {
  const [drag, show] = useState(null); // the job being dragged
  const held = useRef(null); // the same, there at once: a quick drop can come before the redraw
  const setDrag = (j) => { held.current = j; show(j); };
  const [over, setOver] = useState(null); // the column under it
  const [max, setMax] = useState({});
  const move = (j, c) => { if (!c.has.includes(j.status)) patch(j.id, { status: c.to }, `Status set to ${STATUS[c.to][0]}`).catch(() => {}); };
  return (
    <div className="flex min-h-0 flex-1 snap-x snap-mandatory gap-3 overflow-x-auto p-3 md:snap-none md:px-4">
      {BOARD.map((c) => {
        const all = rows.filter((j) => c.has.includes(j.status)), n = max[c.to] || CARDS;
        return (
          <section key={c.to} aria-label={`${c.label}, ${all.length} ${all.length === 1 ? "job" : "jobs"}`} className={cn("flex min-h-0 w-[82vw] shrink-0 snap-center flex-col rounded-lg border bg-muted/30 md:w-auto md:min-w-52 md:flex-1 md:basis-0", over === c.to && drag && !c.has.includes(drag.status) && "border-link bg-muted")}
            onDragEnter={(e) => { if (held.current) e.preventDefault(); }} onDragOver={(e) => { if (held.current) { e.preventDefault(); setOver(c.to); } }} onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOver(null); }}
            onDrop={(e) => { e.preventDefault(); if (held.current) move(held.current, c); setDrag(null); setOver(null); }}>
            <div className="flex h-11 shrink-0 items-center gap-2 pr-1 pl-3">
              <span className="size-2 rounded-full" style={{ background: `var(--tone-${STATUS[c.to][1]})` }} aria-hidden="true" />
              <h2 className="font-medium">{c.label}</h2><span className="text-muted-foreground tabular-nums">{all.length}</span><span className="flex-1" />
              <Button variant="ghost" className="size-11 text-muted-foreground md:size-8" aria-label={`New job in ${c.label}`} title={`New job in ${c.label}`} onClick={() => newJob(c.to)}><Ic name="IconPlus" /></Button>
            </div>
            <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto px-2 pb-2">
              {all.slice(0, n).map((j) => (
                <div key={j.id} draggable onDragStart={(e) => { e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", j.title); setDrag(j); }} onDragEnd={() => { setDrag(null); setOver(null); }}
                  className={cn("flex shrink-0 items-start rounded-lg border bg-card hover:border-foreground/30", openId === j.id && "border-link", drag?.id === j.id && "opacity-40")}>
                  {/* not a <button>: Firefox will not start a drag from inside one */}
                  <div role="button" tabIndex={0} className="flex min-w-0 flex-1 cursor-pointer flex-col gap-1.5 rounded-lg p-2.5 pr-0" onClick={() => openJob(j.id)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openJob(j.id); } }}>
                    <span className="line-clamp-2 font-medium">{j.title}</span>
                    <span className="flex max-w-full items-center gap-2 text-muted-foreground"><CoAvatar name={j.company} /><span className="truncate">{j.company}</span></span>
                    <span className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                      {j.status !== c.to && <StatusTag s={j.status} />}{j.applied_at && `Applied ${ago(j.applied_at)}`}{j.ghosted && <span className="inline-flex items-center gap-1"><Ic name="IconEyeOff" size={12} />No reply</span>}
                    </span>
                  </div>
                  <Menu align="end" trigger={<Button variant="ghost" className="size-11 shrink-0 text-muted-foreground md:size-8" aria-label={`Move ${j.title}`} title="Move to"><Ic name="IconDotsVertical" /></Button>}
                    items={BOARD.filter((x) => x !== c).map((x) => ({ label: "Move to " + x.label, onClick: () => move(j, x) }))} />
                </div>
              ))}
              {all.length > n && <Button variant="outline" className="h-11 shrink-0 md:h-8" onClick={() => setMax((m) => ({ ...m, [c.to]: n + CARDS }))}>Show {Math.min(CARDS, all.length - n)} more</Button>}
              {!all.length && <p className="py-4 text-center text-xs text-muted-foreground">No jobs</p>}
            </div>
          </section>
        );
      })}
    </div>
  );
}

const cellCls = "cell flex h-7 w-full min-w-0 overflow-hidden cursor-pointer items-center gap-1.5 rounded-md px-2 hover:bg-muted";
function Cell({ j, c, patch, openJob, openCompany }) {
  const [edit, setEdit] = useState(false);
  const k = c.k;
  const save = (v) => { setEdit(false); patch(j.id, { [k]: v }); };
  if (c.ed === "date") return <DatePick className={cellCls} value={j[k]} onSave={(v) => patch(j.id, { [k]: v ? v + "T12:00:00+00:00" : null })}>{j[k] ? <span className="truncate" title={day(j[k])}>{ago(j[k])}</span> : <Nil />}</DatePick>;
  if (edit && c.ed === "text") return <EditText onClose={() => setEdit(false)} autoFocus value={j[k]} onSave={save} className="h-7" />;
  const body = (() => {
    switch (k) {
      case "title": return <span className="txt truncate font-medium">{j.title}</span>;
      case "company": return <CompanyChip name={j.company} />;
      case "status": return <>{<StatusTag s={j.status} />}{j.ghosted && <span title="No reply for 21+ days"><Ic name="IconEyeOff" size={14} className="text-muted-foreground" /></span>}</>;
      case "route": return j.applied ? <RouteTag r={j.route} /> : null;
      case "url": return j.url ? <a className="txt truncate text-muted-foreground hover:text-foreground hover:underline" href={link(j.url)} title={j.url} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>{host(j.url)}</a> : <Nil />;
      case "source": return j.source ? <SoftChip className="max-w-full min-w-0 shrink" title={j.source}><span className="truncate">{j.source}</span></SoftChip> : <Nil />;
      default: return j[k] ? <span className="txt truncate">{j[k]}</span> : <Nil />;
    }
  })();
  if (c.ed === "status") return <Pick search trigger={<div className={cellCls}>{body}</div>} options={statusOpts} value={j.status} onPick={(s) => patch(j.id, { status: s }, "Status set to " + STATUS[s][0])} />;
  if (c.ed === "workplace" || c.ed === "jobtype")
    return <Pick trigger={<div className={cellCls}>{body}</div>} options={listOpts(c.ed === "workplace" ? WORKPLACES : JOBTYPES)} value={j[k]} onPick={(v) => patch(j.id, { [k]: v })} />;
  return <div className={cellCls} onClick={() => (c.ed === "company" ? openCompany(j.company) : c.ed ? setEdit(true) : openJob(j.id))}>{body}</div>;
}

// ---------------- job panel ----------------
function EditTitle({ value, onSave }) {
  const ref = useRef();
  return <div ref={ref} className="-mx-1 rounded-md px-1 outline-none hover:bg-muted focus:bg-muted" contentEditable suppressContentEditableWarning spellCheck={false}
    onBlur={() => { const v = ref.current.textContent.trim(); if (v !== value) onSave(v); }}
    onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); e.currentTarget.blur(); } if (e.key === "Escape") { ref.current.textContent = value; e.currentTarget.blur(); } }}>{value}</div>;
}

export function Tags({ tags, set }) {
  const [adding, setAdding] = useState(false);
  return (
    <div className="flex flex-wrap items-center gap-2 px-2 py-1 md:gap-1">
      {tags.map((t) => (
        <SoftChip key={t} className="gap-1 pr-0.5 max-md:h-9 max-md:gap-0 max-md:pr-0 max-md:text-sm">{t}<button type="button" className="rounded-sm p-0.5 max-md:grid max-md:h-9 max-md:w-11 max-md:place-items-center text-muted-foreground hover:text-foreground" aria-label={"Remove " + t} onClick={() => set(tags.filter((x) => x !== t))}><Ic name="IconX" size={11} /></button></SoftChip>
      ))}
      {adding ? <EditText onClose={() => setAdding(false)} autoFocus placeholder="Add tag" className="h-11 w-32 md:h-6" onSave={(v) => { setAdding(false); if (v && !tags.includes(v)) set([...tags, v]); }} />
        : <Button variant="ghost" size="icon-xs" aria-label="Add tag" onClick={() => setAdding(true)}><Ic name="IconPlus" /></Button>}
    </div>
  );
}

export const LinkOut = ({ href, children }) => (
  <a href={href} target="_blank" rel="noreferrer" className="inline-flex min-w-0 items-center gap-1 truncate rounded-md px-2 py-1 text-link hover:bg-muted">{children}<Ic name="IconExternal" size={12} /></a>
);

// Read view by default; Edit swaps in a plain text box. Saved text renders the same way as imported ads.
function Description({ text, save }) {
  const [draft, setDraft] = useState(null);
  if (draft === null) return (
    <div className="flex flex-col gap-2">
      {text ? <div className="rich" dangerouslySetInnerHTML={{ __html: richHTML(text) }} /> : <Muted>No description.</Muted>}
      <div><Button variant="outline" size="sm" onClick={() => setDraft(text || "")}><Ic name="IconPencil" />{text ? "Edit description" : "Add description"}</Button></div>
    </div>
  );
  return (
    <div className="flex flex-col gap-2">
      <Textarea autoFocus rows={14} aria-label="Job description" placeholder="Paste the job ad here" value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => e.key === "Escape" && setDraft(null)} />
      <div className="flex gap-2">
        <Button size="sm" onClick={async () => { await save(draft.trim()); setDraft(null); }}>Save</Button>
        <Button variant="ghost" size="sm" onClick={() => setDraft(null)}>Cancel</Button>
      </div>
    </div>
  );
}

export function JobPanel({ job: j, companies, patch, call, toast, refreshOpen, reload, openCompany, close, questions, rows, openJob, onDelete }) {
  const ask = useAsk();
  const idx = rows.findIndex((r) => r.id === j.id);
  const set = (k) => (v) => patch(j.id, { [k]: k.endsWith("_at") && v ? v + "T12:00:00+00:00" : v });
  const linkedQ = j.questions || [];
  return (
    <Panel icon="IconBriefcase" kind="Job" close={close} actions={<>
      <Button variant="ghost" size="icon-sm" aria-label="Previous" disabled={idx <= 0} onClick={() => openJob(rows[idx - 1].id)}><Ic name="IconChevronUp" /></Button>
      <Button variant="ghost" size="icon-sm" aria-label="Next" disabled={idx < 0 || idx >= rows.length - 1} onClick={() => openJob(rows[idx + 1].id)}><Ic name="IconChevronDown" /></Button>
      <Menu align="end" trigger={<Button variant="ghost" size="icon-sm" aria-label="More"><Ic name="IconDotsVertical" /></Button>}
        items={[{ label: "Copy link", icon: "IconLink", onClick: async () => { try { await copyText(`${location.origin}${location.pathname}#jobs/job/${j.id}`); toast("Link copied"); } catch { toast("Copy failed", true); } } },
          { label: "Delete job", icon: "IconTrash", danger: true, onClick: async () => (await ask("Delete this job?", "Its notes and timeline go too. This can't be undone.", "Delete")) && onDelete() }]} />
    </>}>
      <PanelHead avatar={<CoAvatar name={j.company} size="lg" />} title={<EditTitle value={j.title} onSave={(v) => v && patch(j.id, { title: v })} />}
        sub={<>{j.company} · added {ago(j.created_at)}{j.created_via ? " via " + j.created_via : ""}</>} />
      <Fields>
        <Field icon="IconProgressCheck" label="Status"><Pick search trigger={<div className={cn(fval, "flex items-center gap-2")}><StatusTag s={j.status} />{j.ghosted && <span className="text-muted-foreground">ghosted</span>}</div>} options={statusOpts} value={j.status} onPick={(s) => patch(j.id, { status: s }, "Status set to " + STATUS[s][0])} /></Field>
        <Field icon="IconBuildingSkyscraper" label="Company">
          {noCompany(j.company) ? <CompanyPick names={companies} value={j.company} onPick={set("company")} trigger={<button type="button" className={fval}><Muted>Company</Muted></button>} /> : <>
            <button type="button" className={cn(fval, "w-auto")} onClick={() => openCompany(j.company)}><CompanyChip name={j.company} /></button>
            <CompanyPick names={companies} value={j.company} onPick={set("company")} trigger={<Button variant="ghost" size="icon-xs" className="max-md:size-11" aria-label="Change company"><Ic name="IconPencil" /></Button>} />
          </>}
        </Field>
        <Field icon="IconCalendarEvent" label="Applied"><DatePick className={fval} value={j.applied_at} onSave={set("applied_at")}>{j.applied_at ? <DateText value={j.applied_at} /> : <Muted>Applied</Muted>}</DatePick></Field>
        <Field icon="IconLink" label="Link">{j.url ? <><LinkOut href={link(j.url)}>{host(link(j.url))}</LinkOut><FTextIcon value={j.url} onSave={set("url")} /></> : <FText value={j.url} placeholder="Link to the ad" onSave={set("url")} />}</Field>
        <Field icon="IconWorld" label="Source"><FText value={j.source} placeholder="Source" onSave={set("source")} /></Field>
        <Field icon="IconMapPin" label="Location"><FText value={j.location} placeholder="Location" onSave={set("location")} /></Field>
        <Field icon="IconHome" label="Workplace"><Pick trigger={<div className={fval}>{j.workplace || <Muted>Workplace</Muted>}</div>} options={listOpts(WORKPLACES)} value={j.workplace} onPick={set("workplace")} /></Field>
        <Field icon="IconClock" label="Type"><Pick trigger={<div className={fval}>{j.job_type || <Muted>Type</Muted>}</div>} options={listOpts(JOBTYPES)} value={j.job_type} onPick={set("job_type")} /></Field>
        <Field icon="IconCurrencyEuro" label="Salary"><FText value={j.salary} placeholder="Salary" onSave={set("salary")} /></Field>
        <Field icon="IconCalendarDue" label="Due"><DatePick className={fval} value={j.due_at} onSave={set("due_at")}>{j.due_at ? <DateText value={j.due_at} /> : <Muted>Due</Muted>}</DatePick></Field>
        {j.cv && j.cv !== "untagged" && (
          <>
            <Field icon="IconFileText" label="CV">
              <div className="flex flex-wrap items-center gap-1 px-2">
                <SoftChip>{j.cv_rr_name || j.cv}</SoftChip>
                {j.cv_rr_id && <Button variant="ghost" size="xs" render={<a href={"/api/cvs/" + encodeURIComponent(j.cv) + "/pdf"} target="_blank" rel="noreferrer" />}><Ic name="IconFileText" />PDF</Button>}
                {j.cv_rr_id && j.rr_url && <Button variant="ghost" size="xs" render={<a href={j.rr_url + "/builder/" + j.cv_rr_id} target="_blank" rel="noreferrer" />}><Ic name="IconPencil" />Edit</Button>}
                {!j.cv_rr_id && j.rr_url && <span className="text-xs text-muted-foreground">no Reactive Resume CV named like {j.cv}</span>}
              </div>
            </Field>
            <Field icon="IconClock" label="CV version"><FText value={j.cv_version} placeholder="Auto-stamped or e.g. v2" onSave={set("cv_version")} /></Field>
          </>
        )}
        <Field icon="IconTag" label="Tags"><Tags tags={j.tags} set={(t) => patch(j.id, { tags: t })} /></Field>
      </Fields>
      <Tabs defaultValue="desc">
        <PanelTabs>
          <PanelTab value="desc" icon="IconFileText">Description</PanelTab>
          <PanelTab value="q" icon="IconMessageCircle" n={linkedQ.length}>Questions</PanelTab>
          <PanelTab value="tl" icon="IconTimelineEvent">Timeline</PanelTab>
          <PanelTab value="notes" icon="IconNotes">Notes</PanelTab>
        </PanelTabs>
        <TabsContent value="desc"><Description key={j.id} text={j.description} save={(v) => patch(j.id, { description: v })} /></TabsContent>
        <TabsContent value="q"><JobQuestions j={j} linkedQ={linkedQ} questions={questions} call={call} refresh={refreshOpen} reload={reload} toast={toast} /></TabsContent>
        <TabsContent value="tl"><Timeline j={j} call={call} refresh={refreshOpen} toast={toast} /></TabsContent>
        <TabsContent value="notes"><AutoNotes value={j.notes} placeholder="Write notes…" save={(x) => patch(j.id, { notes: x })} delay={500} /></TabsContent>
      </Tabs>
    </Panel>
  );
}

function JobQuestions({ j, linkedQ, questions, call, refresh, reload, toast }) {
  const [adding, setAdding] = useState(false);
  const [nq, setNq] = useState("");
  const [na, setNa] = useState("");
  const linkedIds = new Set(linkedQ.map((x) => x.id));
  const avail = (questions || []).filter((x) => !linkedIds.has(x.id)).map((x) => ({ value: x.id, label: x.question }));
  const create = async () => {
    const q = nq.trim();
    if (q.length < 5) { toast("Question must be at least 5 characters", true); return; }
    await call("POST", `jobs/${j.id}/questions`, { question: q, answer: na.trim() || null });
    setNq(""); setNa(""); setAdding(false);
    await Promise.all([refresh(), reload()]);
    toast("Question added");
  };
  const link = async (qid) => { await call("POST", `jobs/${j.id}/questions`, { questionId: qid }); await refresh(); toast("Question linked"); };
  const unlink = async (qid) => { await call("DELETE", `jobs/${j.id}/questions/${qid}`); await refresh(); toast("Question removed from job"); };
  const saveQ = async (qid, body) => { await call("PATCH", "questions/" + qid, body); await Promise.all([refresh(), reload()]); toast("Saved"); };
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" size="sm" onClick={() => setAdding((v) => !v)}><Ic name="IconPlus" />Add question</Button>
        {avail.length > 0 && <Pick search width={320} trigger={<Button variant="outline" size="sm"><Ic name="IconLink" />Link existing</Button>} options={avail} onPick={link} />}
      </div>
      {adding && (
        <div className="flex flex-col gap-2 rounded-lg border p-3">
          <Input autoFocus placeholder="Question…" value={nq} onChange={(e) => setNq(e.target.value)} onKeyDown={(e) => e.key === "Escape" && setAdding(false)} />
          <Textarea rows={3} placeholder="Answer (optional)…" value={na} onChange={(e) => setNa(e.target.value)} onKeyDown={(e) => e.key === "Escape" && setAdding(false)} />
          <div className="flex gap-2"><Button size="sm" onClick={create}>Save</Button><Button variant="ghost" size="sm" onClick={() => { setAdding(false); setNq(""); setNa(""); }}>Cancel</Button></div>
        </div>
      )}
      {linkedQ.length ? linkedQ.map((x) => <JobQuestionItem key={x.id} x={x} saveQ={saveQ} unlink={unlink} />) : !adding && <Muted>No questions linked to this job.</Muted>}
    </div>
  );
}

function JobQuestionItem({ x, saveQ, unlink }) {
  const [eq, setEq] = useState(false);
  const [ea, setEa] = useState(false);
  return (
    <div className="flex flex-col gap-1.5 rounded-lg border p-3">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          {eq ? <EditText autoFocus value={x.question} onClose={() => setEq(false)} onSave={(v) => { setEq(false); if (v && v.length >= 5) saveQ(x.id, { question: v }); }} />
            : <div className="cursor-pointer font-medium" onClick={() => setEq(true)}>{x.question}</div>}
        </div>
        <Button variant="ghost" size="icon-xs" aria-label="Remove from job" onClick={() => unlink(x.id)}><Ic name="IconX" /></Button>
      </div>
      {ea ? <EditText multiline autoFocus value={plain(x.answer)} placeholder="Write an answer…" onClose={() => setEa(false)} onSave={(v) => { setEa(false); saveQ(x.id, { answer: v || "" }); }} />
        : x.answer ? <div className="rich cursor-pointer text-muted-foreground" onClick={() => setEa(true)} dangerouslySetInnerHTML={{ __html: richHTML(x.answer) }} />
          : <div className="cursor-pointer max-md:py-3" onClick={() => setEa(true)}><Muted>Add answer</Muted></div>}
    </div>
  );
}

function Timeline({ j, call, refresh, toast }) {
  const ask = useAsk();
  const stages = [...(j.stages || [])].sort((a, b) => ((b.occurred_at || b.created_at) > (a.occurred_at || a.created_at) ? 1 : -1));
  const upd = async (id, body, msg) => { await call("PATCH", "stages/" + id, body); await refresh(); if (msg) toast(msg); };
  const isIv = (t) => IV_RE.test(t || "");
  return (
    <div className="flex flex-col gap-1">
      <div className="mb-2"><Pick search trigger={<Button variant="outline" size="sm"><Ic name="IconPlus" />Add stage</Button>} options={listOpts(STAGE_TYPES)}
        onPick={async (type) => { await call("POST", `jobs/${j.id}/stages`, { type }); await refresh(); toast("Stage added"); }} /></div>
      {stages.map((s) => (
        <div key={s.id} className="relative flex gap-3 pb-3 before:absolute before:top-7 before:bottom-0 max-md:before:top-9.5 max-md:before:-bottom-2.5 before:left-[11px] before:w-px before:bg-border last:before:hidden">
          <div className="grid size-6 shrink-0 place-items-center rounded-full border bg-card text-muted-foreground max-md:mt-2.5"><Ic name={isIv(s.type) ? "IconCalendarEvent" : "IconPoint"} size={13} /></div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium max-md:leading-11">{s.type}</span>{s.is_current ? <span className="text-xs text-muted-foreground">current</span> : null}
              {isIv(s.type) && <Pick trigger={<button type="button" className="max-md:flex max-md:min-h-11 max-md:items-center"><OutcomeTag o={s.outcome} /></button>} options={outcomeOpts} value={s.outcome || "pending"} onPick={(o) => upd(s.id, { outcome: o }, "Outcome set to " + OUTCOME[o][0])} />}
              <span className="flex-1" />
              <Button variant="ghost" size="icon-xs" aria-label="Delete stage" onClick={async () => { if (await ask("Delete this stage?", null, "Delete")) { await call("DELETE", "stages/" + s.id); refresh(); } }}><Ic name="IconTrash" /></Button>
            </div>
            <div className="flex flex-wrap items-center gap-x-3 text-muted-foreground">
              <StageDate s={s} upd={upd} />
              {isIv(s.type) && <InlineMeta icon="IconVideo" value={s.format ? s.format + (s.duration_mins ? ` · ${s.duration_mins} min` : "") : ""} placeholder="Format"
                edit={s.format || ""} onSave={(v) => { const m = v.match(/^(.*?)(?:\s*·\s*(\d+)\s*min)?$/); upd(s.id, { format: m[1].trim() || null, duration_mins: m[2] ? +m[2] : s.duration_mins }); }} />}
              {isIv(s.type) && (s.location && /^https?:/.test(s.location) ? <a href={s.location} target="_blank" rel="noreferrer" className="flex min-h-11 items-center gap-1 text-link hover:underline md:min-h-0"><Ic name="IconLink" size={13} />link</a>
                : <InlineMeta icon="IconMapPin" value={s.location || ""} placeholder="Location or link" edit={s.location || ""} onSave={(v) => upd(s.id, { location: v || null })} />)}
            </div>
            <StageNote s={s} upd={upd} />
          </div>
        </div>
      ))}
    </div>
  );
}
const metaBtn = "flex min-h-11 items-center gap-1 rounded-md py-0.5 md:min-h-0 hover:text-foreground";
function StageDate({ s, upd }) {
  const [e, setE] = useState(false);
  const local = s.occurred_at ? new Date(s.occurred_at).toLocaleString("sv-SE").slice(0, 16).replace(" ", "T") : "";
  if (e) return <input className="rounded-md border bg-transparent px-2 py-0.5 text-foreground" type="datetime-local" autoFocus defaultValue={local} onBlur={(ev) => { setE(false); const v = ev.target.value; if (v !== local) upd(s.id, { occurred_at: v ? new Date(v).toISOString() : null }); }} onKeyDown={(ev) => ev.key === "Enter" && ev.currentTarget.blur()} />;
  return <button type="button" className={metaBtn} onClick={() => setE(true)}><Ic name="IconCalendarEvent" size={13} />{s.occurred_at ? when(s.occurred_at) : "Set date"}</button>;
}
function InlineMeta({ icon, value, placeholder, edit, onSave }) {
  const [e, setE] = useState(false);
  if (e) return <EditText onClose={() => setE(false)} autoFocus value={edit} placeholder={placeholder} className="h-11 w-40 md:h-6" onSave={(v) => { setE(false); onSave(v || ""); }} />;
  return <button type="button" className={metaBtn} onClick={() => setE(true)}><Ic name={icon} size={13} />{value || <Muted>{placeholder}</Muted>}</button>;
}
function StageNote({ s, upd }) {
  const [e, setE] = useState(false);
  if (e) return <EditText onClose={() => setE(false)} multiline autoFocus value={s.notes || ""} placeholder="Add a note" onSave={(v) => { setE(false); upd(s.id, { notes: v }); }} />;
  return <div className="mt-1 cursor-pointer whitespace-pre-wrap max-md:py-3" onClick={() => setE(true)}>{s.notes || <Muted>Add a note</Muted>}</div>;
}
