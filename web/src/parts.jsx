// Layout pieces shared by the pages: header, toolbar, search box, panel, fields, tables, cards.
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Table as T, TableHeader, TableBody, TableHead, TableRow, TableCell } from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { Ic, EditText } from "./ui.jsx";
import { day, ago, isoDay } from "./lib.js";

export const Page = ({ children }) => <div className="flex min-h-0 flex-1 flex-col">{children}</div>;

// Opens the menu on a phone, where there is no sidebar.
export const MenuContext = createContext(null);

// back: [label, onClick] of the page above, shown in place of the icon. n: how many are listed, on a phone only (Count has it on desktop).
export const Header = ({ icon, title, n, back, children }) => {
  const openMenu = useContext(MenuContext);
  return <header className="flex h-12 shrink-0 items-center justify-between gap-2 border-b px-4">
    <div className="flex min-w-0 items-center gap-2 font-medium">
      {back ? <><Button variant="ghost" size="sm" className="-ml-2 text-muted-foreground" onClick={back[1]}><Ic name="IconChevronDown" className="rotate-90" />{back[0]}</Button><span className="text-muted-foreground/50">/</span></> : <>
        <Button variant="ghost" size="icon-sm" className="-ml-3 md:hidden" aria-label="Menu" onClick={openMenu}><Ic name="IconMenu" size={20} /></Button>
        <Ic name={icon} className="text-muted-foreground max-md:hidden" /></>}
      <span className="truncate">{title}</span>{n > 0 && <span className="font-normal text-muted-foreground tabular-nums md:hidden">{n}</span>}</div>
    <div className="flex items-center gap-2">{children}</div>
  </header>;
};

export const Toolbar = ({ children, className }) => (
  <div className={cn("flex min-h-11 shrink-0 flex-wrap items-center gap-2 border-b px-4 py-2 md:py-1.5", className)}>{children}</div>
);

export const Count = ({ icon = "IconList", label, n }) => (
  <span className="hidden items-center gap-1.5 font-medium md:flex"><Ic name={icon} size={14} className="text-muted-foreground" />{label}<span className="font-normal text-muted-foreground">{n}</span></span>
);

// field: an input to use in place of the plain one, e.g. one with suggestions.
export const SearchBox = ({ value, onChange, placeholder = "Search", className, field }) => (
  <div className={cn("relative w-full sm:w-56", className)}>
    <Ic name="IconSearch" size={14} className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-muted-foreground" />
    {field || <Input className="px-8 max-md:h-10" placeholder={placeholder} aria-label={placeholder} value={value} onChange={(e) => onChange(e.target.value)} />}
    {value && <button type="button" aria-label="Clear search" className="absolute inset-y-0 right-0 grid w-11 place-items-center text-muted-foreground hover:text-foreground md:w-8" onClick={() => onChange("")}><Ic name="IconX" size={14} /></button>}
  </div>
);

// Choices in one row. On a phone it scrolls sideways, to the edge of the screen.
export const Pills = ({ children, className, ...p }) => <div className={cn("no-bar flex gap-1 max-md:-mx-4 max-md:w-screen max-md:overflow-x-auto max-md:px-4 max-md:py-1 md:flex-wrap", className)} {...p}>{children}</div>;

export const Empty = ({ children }) => <div className="px-4 py-10 text-center text-sm text-muted-foreground">{children}</div>;
export const Muted = ({ children }) => <span className="text-muted-foreground/70">{children}</span>;
export const Nil = () => <Muted>–</Muted>; // an empty table cell

export const Skeleton = () => (
  <div className="flex flex-col gap-4 p-4" role="status" aria-label="Loading">
    {[0, 1, 2, 3, 4].map((i) => <div key={i} className="flex animate-pulse flex-col gap-2 motion-reduce:animate-none"><div className="h-4 w-64 rounded-md bg-muted" /><div className="h-3 w-40 rounded-md bg-muted" /></div>)}
  </div>
);

// A list from the server: rows stay null until the first answer.
export function useList(call, path, rev) {
  const [rows, setRows] = useState(null);
  const [failed, setFailed] = useState(false);
  const [n, setN] = useState(0);
  useEffect(() => { setFailed(false); call("GET", path).then(setRows).catch(() => setFailed(true)); }, [call, path, rev, n]);
  return { rows, setRows, failed, retry: () => setN((x) => x + 1) };
}

// What a list page shows in place of rows: loading, failed, nothing yet, or nothing matching. Null when there are rows.
export function blank(list, shown, what, none) {
  if (list.failed && !list.rows) return <Empty>Could not load {what}.<div className="mt-4"><Button variant="outline" size="sm" onClick={list.retry}>Try again</Button></div></Empty>;
  if (!list.rows) return <Skeleton />;
  if (shown.length) return null;
  return <Empty>{list.rows.length ? `No ${what} match your search.` : none || `No ${what} yet.`}</Empty>;
}

// Tabs inside a panel. On a phone the icons are dropped so every tab fits, and the tabs move to the top so what they open is on screen.
export const PanelTabs = ({ children }) => <TabsList variant="line" className="mb-3 w-full justify-start border-b max-md:h-12!">{children}</TabsList>;
export const PanelTab = ({ value, icon, n, children }) => (
  <TabsTrigger value={value} onClick={(e) => { const t = e.currentTarget.parentElement; if (innerWidth < 768) requestAnimationFrame(() => t.scrollIntoView({ block: "start" })); }} className="flex-none [&_svg]:hidden sm:[&_svg]:block"><Ic name={icon} />{children}{n ? <span className="text-muted-foreground">{n}</span> : null}</TabsTrigger>
);

// The editable title of a panel whose record is one piece of text.
export const TitleArea = (p) => <Textarea className="-mx-1 mb-3 w-[calc(100%+0.5rem)] resize-none border-transparent px-1 text-base font-semibold hover:bg-muted md:text-base dark:bg-transparent dark:hover:bg-muted" {...p} />;

// Right-hand record panel. Non-modal on desktop (the list stays usable); full screen on a phone.
export function Panel({ icon, kind, actions, close, children }) {
  return (
    <aside className="fixed inset-0 z-30 flex flex-col bg-background md:static md:z-auto md:my-3 md:mr-3 md:w-[460px] md:shrink-0 md:overflow-hidden md:rounded-lg md:border">
      <div className="flex h-12 shrink-0 items-center justify-between border-b px-3">
        <span className="flex items-center gap-2 text-muted-foreground"><Ic name={icon} size={15} />{kind}</span>
        <div className="flex items-center gap-0.5 [&_button]:size-11 md:[&_button]:size-8">{actions}<Button variant="ghost" size="icon-sm" aria-label="Close" onClick={close}><Ic name="IconX" /></Button></div>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto scroll-pt-1 px-4 pt-4 pb-[calc(40px+env(safe-area-inset-bottom))]">{children}</div>
    </aside>
  );
}

export const PanelHead = ({ avatar, title, sub, children }) => (
  <div className="mb-4 flex items-start gap-3">
    {avatar}
    <div className="min-w-0 flex-1">
      <div className="text-[17px] leading-snug font-semibold">{title}</div>
      {sub && <div className="mt-0.5 text-muted-foreground">{sub}</div>}
      {children}
    </div>
  </div>
);

// Label/value rows in a panel.
export const Fields = ({ children }) => <div className="mb-5 grid grid-cols-[112px_1fr] items-center gap-x-2 gap-y-0.5">{children}</div>;
export function Field({ icon, label, children }) {
  return (
    <>
      <div className="flex h-11 items-center gap-2 text-muted-foreground md:h-8"><Ic name={icon} size={14} />{label}</div>
      <div className="flex min-h-11 min-w-0 items-center md:min-h-8">{children}</div>
    </>
  );
}
export const fval = "min-h-7 w-full min-w-0 truncate rounded-md px-2 py-3 md:py-1 text-left hover:bg-muted cursor-pointer";

export function FText({ value, placeholder, onSave }) {
  const [e, setE] = useState(false);
  if (e) return <EditText onClose={() => setE(false)} autoFocus value={value} placeholder={placeholder} onSave={(v) => { setE(false); onSave(v); }} />;
  return <button type="button" className={fval} onClick={() => setE(true)}>{value || <Muted>{placeholder}</Muted>}</button>;
}
export const FTextIcon = ({ value, onSave }) => {
  const [e, setE] = useState(false);
  return e ? <EditText onClose={() => setE(false)} autoFocus value={value} onSave={(v) => { setE(false); onSave(v); }} />
    : <Button variant="ghost" size="icon-xs" aria-label="Edit" onClick={() => setE(true)}><Ic name="IconPencil" /></Button>;
};
export const DateText = ({ value }) => (value ? <>{day(value)} <span className="text-muted-foreground">{ago(value)}</span></> : null);
// How long ago, with the exact date on hover.
export const Ago = ({ value }) => <span className="text-muted-foreground" title={day(value)}>{ago(value)}</span>;
export { isoDay };

// Textarea that saves itself a moment after typing stops.
export function AutoNotes({ value, placeholder, save, delay = 600 }) {
  const [v, setV] = useState(value || "");
  const [st, setSt] = useState("");
  const t = useRef();
  return (
    <div className="flex flex-col gap-1">
      <Textarea className="min-h-48 resize-y bg-transparent" value={v} placeholder={placeholder}
        onChange={(e) => { const x = e.target.value; setV(x); setSt("Saving…"); clearTimeout(t.current); t.current = setTimeout(async () => { try { await save(x); setSt("Saved"); } catch { setSt("Not saved. Type again to retry"); } }, delay); }} />
      <span className="h-4 text-xs text-muted-foreground">{st}</span>
    </div>
  );
}

// Read-only list table: cols [icon, name, width]; rows {id, cells, onClick, open, past} or {group}.
export function Table({ cols, rows, empty }) {
  return (
    <div className="min-h-0 flex-1 overflow-auto">
      <T className="table-fixed [&_:is(td,th)]:border-r [&_:is(td,th):last-child]:border-r-0">
        <TableHeader className="sticky top-0 z-10 bg-background">
          <TableRow className="hover:bg-transparent">
            {cols.map(([i, n, w]) => (
              <TableHead key={n} style={{ width: w }} className="h-8 px-3 font-normal text-muted-foreground">
                <span className="flex items-center gap-1.5">{i && <Ic name={i} size={14} />}{n}</span>
              </TableHead>
            ))}
            <TableHead />
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => r.group ? (
            <TableRow key={"g" + (r.id || r.group)} className="bg-muted/40 hover:bg-muted/40">
              <TableCell colSpan={cols.length + 1} className="px-3 py-1.5 text-xs font-medium text-muted-foreground">{r.group}</TableCell>
            </TableRow>
          ) : (
            <TableRow key={r.id} data-state={r.open ? "selected" : undefined} className={cn("cursor-pointer", r.past && "text-muted-foreground", r.dim && "opacity-70")} onClick={r.onClick}>
              {r.cells.map((c, i) => <TableCell key={i} className="px-3 py-0.5"><div className="flex min-h-7 min-w-0 items-center *:min-w-0 *:truncate">{c}</div></TableCell>)}
              <TableCell />
            </TableRow>
          ))}
        </TableBody>
      </T>
      {empty}
    </div>
  );
}

// Phone list: one card per row.
export const MCards = ({ children }) => <div className="flex min-h-0 flex-1 flex-col overflow-y-auto pb-4 md:hidden">{children}</div>;
export const MCard = ({ open, past, dim, onClick, children }) => (
  <div className={cn("flex cursor-pointer flex-col gap-1.5 border-b px-4 py-3 active:bg-muted", open && "bg-selected", past && "text-muted-foreground", dim && "opacity-70")} onClick={onClick}>{children}</div>
);
export const MGroup = ({ children }) => <div className="sticky top-0 z-[1] border-b bg-muted px-4 py-1.5 text-xs font-medium text-muted-foreground">{children}</div>;
export const Desk = ({ children }) => <div className="hidden min-h-0 flex-1 flex-col md:flex">{children}</div>;

// Section title inside a page or panel.
// With onToggle the heading folds its section: a chevron shows whether it is open.
export const Sect = ({ icon, children, open, onToggle }) => {
  const cls = "mt-6 mb-2 flex items-center gap-1.5 text-xs font-medium tracking-wide text-muted-foreground uppercase";
  if (!onToggle) return <div className={cls}>{icon && <Ic name={icon} size={13} />}{children}</div>;
  return (
    <button type="button" className={cn(cls, "max-md:my-1 min-h-11 md:min-h-6 hover:text-foreground")} aria-expanded={open} onClick={onToggle}>
      {icon && <Ic name={icon} size={13} />}{children}<Ic name="IconChevronDown" size={13} className={cn("transition-transform", !open && "-rotate-90")} />
    </button>
  );
};
