// Cover letters: reusable story snippets for cover letters and form answers, with their panel.
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { copyText } from "./lib.js";
import { Ic, SoftChip, Menu, useAsk } from "./ui.jsx";
import { Page, Header, Toolbar, Pills, Count, SearchBox, Empty, Muted, Panel, Fields, Field, DateText, Ago, Table, MCards, MCard, Desk, Sect, Nil, useList, blank, TitleArea } from "./parts.jsx";
import { Tags } from "./Jobs.jsx";

const words = (s) => (s.trim().match(/\S+/g) || []).length;

export function LettersPage({ call, rev, toast, openSnippet, openId, remove }) {
  const list = useList(call, "snippets", rev);
  const rows = list.rows || [];
  const [q, setQ] = useState("");
  const [tag, setTag] = useState(null);
  const allTags = [...new Set(rows.flatMap((x) => x.tags))].sort();
  const a = rows.filter((x) => (!tag || x.tags.includes(tag)) && (!q || (x.title + " " + x.body + " " + x.tags.join(" ")).toLowerCase().includes(q.toLowerCase())));
  const copy = (x) => async (e) => { e.stopPropagation(); try { await copyText(x.body); toast("Copied"); } catch { toast("Copy failed", true); } };
  const acts = (x) => (
    <span className="-my-3 -mr-2 flex md:m-0">
      <Button variant="ghost" size="icon-sm" aria-label="Copy text" title="Copy text" className="text-muted-foreground" onClick={copy(x)}><Ic name="IconCopy" /></Button>
      <Button variant="ghost" size="icon-sm" aria-label="Delete snippet" title="Delete snippet" className="text-muted-foreground hover:text-destructive" onClick={(e) => { e.stopPropagation(); remove(x); }}><Ic name="IconTrash" /></Button>
    </span>
  );
  const chip = (t) => <SoftChip key={t}>{t}</SoftChip>;
  const empty = blank(list, a, "snippets");
  return (
    <Page>
      <Header icon="IconScroll" title="Cover letters" n={a.length}><Button size="sm" onClick={async () => { const x = await call("POST", "snippets", { title: "New snippet", body: "" }); list.setRows((r) => [x, ...(r || [])]); openSnippet(x); }}><Ic name="IconPlus" />New snippet</Button></Header>
      <Toolbar>
        <Count label="All snippets" n={a.length} />
        {allTags.length > 0 && <Pills>
          {allTags.map((t) => <Button key={t} variant={tag === t ? "secondary" : "ghost"} size="sm" aria-pressed={tag === t} onClick={() => setTag(tag === t ? null : t)}>{t}</Button>)}
        </Pills>}
        <span className="hidden flex-1 md:block" /><SearchBox value={q} onChange={setQ} placeholder="Search snippets" />
      </Toolbar>
      <Desk>
        <Table empty={empty} cols={[["IconScroll", "Snippet", 260], ["IconTag", "Tags", 200], ["IconNotes", "Text", 390], ["IconCalendarEvent", "Edited", 110], [null, "", 80]]}
          rows={a.map((x) => ({ id: x.id, open: openId === x.id, onClick: () => openSnippet(x), cells: [<span className="font-medium">{x.title}</span>, <span className="flex gap-1">{x.tags.map(chip)}</span>, x.body ? <span className="text-muted-foreground">{x.body}</span> : <Nil />, <Ago value={x.updated_at} />, acts(x)] }))} />
      </Desk>
      <MCards>
        {a.map((x) => (
          <MCard key={x.id} open={openId === x.id} onClick={() => openSnippet(x)}>
            <div className="flex items-start gap-2"><span className="flex-1 font-medium">{x.title}</span>{acts(x)}</div>
            {x.body ? <div className="line-clamp-2 text-muted-foreground">{x.body}</div> : <Muted>Empty</Muted>}
            {x.tags.length > 0 && <div className="flex flex-wrap gap-1">{x.tags.map(chip)}</div>}
          </MCard>
        ))}
        {empty}
      </MCards>
    </Page>
  );
}

export function SnippetPanel({ x, call, toast, close, bump }) {
  const ask = useAsk();
  const [s, setS] = useState(x);
  const [title, setTitle] = useState(x.title);
  const [body, setBody] = useState(x.body);
  const save = async (b) => { setS(await call("PATCH", "snippets/" + x.id, b)); bump(); toast("Saved"); };
  const del = async () => { if (await ask("Delete this snippet?", `“${s.title}” will be deleted. This can't be undone.`, "Delete")) { await call("DELETE", "snippets/" + x.id); bump(); close(); toast("Snippet deleted"); } };
  return (
    <Panel icon="IconScroll" kind="Snippet" close={close} actions={<>
      <Button variant="ghost" size="icon-sm" aria-label="Copy text" title="Copy text" className="text-muted-foreground" onClick={async () => { try { await copyText(body); toast("Copied"); } catch { toast("Copy failed", true); } }}><Ic name="IconCopy" /></Button>
      <Menu align="end" trigger={<Button variant="ghost" size="icon-sm" aria-label="More"><Ic name="IconDotsVertical" /></Button>} items={[{ label: "Delete snippet", icon: "IconTrash", danger: true, onClick: del }]} />
    </>}>
      <TitleArea rows={2} aria-label="Title" value={title} onChange={(e) => setTitle(e.target.value)} onBlur={() => title.trim() && title !== s.title && save({ title })} />
      <Fields>
        <Field icon="IconTag" label="Tags"><Tags tags={s.tags} set={(n) => save({ tags: n })} /></Field>
        <Field icon="IconCalendarEvent" label="Last edited"><span className="px-2"><DateText value={s.updated_at} /></span></Field>
      </Fields>
      <Sect icon="IconNotes">Text <span className="ml-auto font-normal normal-case tracking-normal">{words(body)} words</span></Sect>
      <Textarea className="min-h-72 bg-transparent" value={body} placeholder="Write the paragraph…" onChange={(e) => setBody(e.target.value)} onBlur={() => body !== s.body && save({ body })} />
    </Panel>
  );
}
