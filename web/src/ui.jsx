// Small shared pieces over shadcn/ui, used by every page.
import { createContext, useContext, useEffect, useRef, useState } from "react";
import {
  Heart,
  ArrowDown, ArrowUp, ArrowUpDown, Bookmark, Split, Zap, Briefcase, Building2, CalendarClock, Calendar as CalendarIcon, CalendarDays,
  ChartColumn, Check, ChevronDown, ChevronUp, Circle, Clock, Code, Copy, Plug, Terminal, Euro, EllipsisVertical, EyeOff,
  FileText, ListFilter, House, Hourglass, Info, Key, PanelLeft, PanelLeftClose, PanelLeftOpen, Link, List, Lock, LogOut, MapPin, MessageCircle, Moon,
  NotebookPen, Pencil, Plus, Dot, CircleDot, Search, Send, Settings, Sun, SunMoon, Tag, Target, History, Trash2, CircleX,
  Users, Video, Globe, X, Columns3, Ellipsis, ExternalLink, ScrollText, Star,
  Eye as EyeIcon, Upload, Menu as MenuIcon,
} from "lucide-react";
import { Avatar, AvatarImage, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverTrigger, PopoverContent } from "@/components/ui/popover";
import { Command, CommandInput, CommandList, CommandEmpty, CommandItem, CommandGroup } from "@/components/ui/command";
import { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuItem } from "@/components/ui/dropdown-menu";
import { AlertDialog, AlertDialogContent, AlertDialogHeader, AlertDialogTitle, AlertDialogDescription, AlertDialogFooter, AlertDialogCancel, AlertDialogAction } from "@/components/ui/alert-dialog";
import { cn } from "@/lib/utils";
import { STATUS, ROUTE, OUTCOME } from "./lib.js";

const Linkedin = (p) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" width={p.size} height={p.size} className={p.className}>
    <rect x="2" y="2" width="20" height="20" rx="3" /><path d="M8 11v5M8 8v.01M12 16v-5M16 16v-3a2 2 0 0 0-4 0" />
  </svg>
);

// Icon names from the old set, kept so pages read the same.
const ICONS = {
  IconArrowDown: ArrowDown, IconArrowUp: ArrowUp, IconArrowsSort: ArrowUpDown, IconArrowsSplit2: Split, IconBolt: Zap,
  IconBrandLinkedin: Linkedin, IconBriefcase: Briefcase, IconBuildingSkyscraper: Building2, IconCalendarDue: CalendarClock,
  IconCalendarEvent: CalendarIcon, IconCalendarMonth: CalendarDays, IconChartBar: ChartColumn, IconCheck: Check,
  IconChevronDown: ChevronDown, IconChevronUp: ChevronUp, IconCircle: Circle, IconClock: Clock, IconCode: Code, IconCopy: Copy, IconScroll: ScrollText, IconStar: Star, IconBookmark: Bookmark,
  IconPlug: Plug, IconTerminal2: Terminal, IconCurrencyEuro: Euro, IconDotsVertical: EllipsisVertical, IconEyeOff: EyeOff, IconEye: EyeIcon,
  IconFileText: FileText, IconFilter: ListFilter, IconHeart: Heart, IconHome: House, IconHourglassHigh: Hourglass, IconInfoCircle: Info,
  IconKey: Key, IconLayoutSidebar: PanelLeft, IconSidebarClose: PanelLeftClose, IconSidebarOpen: PanelLeftOpen, IconLink: Link, IconList: List, IconLock: Lock, IconLogout: LogOut,
  IconMapPin: MapPin, IconMessageCircle: MessageCircle, IconMoon: Moon, IconNotes: NotebookPen, IconPencil: Pencil,
  IconPlus: Plus, IconPoint: Dot, IconProgressCheck: CircleDot, IconSearch: Search, IconSend: Send, IconSettings: Settings,
  IconSun: Sun, IconSunMoon: SunMoon, IconTag: Tag, IconTargetArrow: Target, IconTimelineEvent: History, IconTrash: Trash2,
  IconTrashX: CircleX, IconUsers: Users, IconVideo: Video, IconWorld: Globe, IconX: X, IconExternal: ExternalLink, IconBoard: Columns3, IconDots: Ellipsis, IconMenu: MenuIcon, IconUpload: Upload,
};

export const Ic = ({ name, size = 16, className, ...p }) => {
  const C = ICONS[name] || Circle;
  return <C size={size} strokeWidth={1.75} className={cn("shrink-0", className)} {...p} />;
};

// A tag in one of the status tones (index.css --tone-*). Colour means a status or an outcome; anything else is a grey SoftChip.
export const Tone = ({ c = "gray", className, children }) => {
  return <Badge className={cn("h-5.5 rounded-sm text-[13px] font-normal", className)} style={{ color: `var(--tone-${c})`, background: `var(--tone-${c}-bg)` }}>{children}</Badge>;
};
export const StatusTag = ({ s }) => { const [l, c] = STATUS[s] || [s, "gray"]; return <Tone c={c}>{l}</Tone>; };
export const OutcomeTag = ({ o }) => { const [l, c] = OUTCOME[o || "pending"] || [o, "gray"]; return <Tone c={c}>{l}</Tone>; };
export const SoftChip = ({ children, className, ...rest }) => <Badge variant="secondary" className={cn("h-5.5 rounded-sm text-[13px] font-normal", className)} {...rest}>{children}</Badge>;
export const RouteTag = ({ r }) => <SoftChip>{r === "easy-apply" && <Ic name="IconBrandLinkedin" size={12} />}{ROUTE[r]?.[0] || r.charAt(0).toUpperCase() + r.slice(1)}</SoftChip>;

export const noCompany = (name) => !name || /^unknown$/i.test(name.trim());
// Logo from the server (cached company favicon); the first letter shows when there is none.
// letter: never ask for the logo, for companies the user has no job at.
// "Unknown" means no company was given: a plain building, and the server is never asked.
export const CoAvatar = ({ name, size = "sm", letter }) => { const none = noCompany(name); return (
  <Avatar size={size} className={cn("rounded-md after:rounded-md", size === "sm" && "size-4! rounded-[4px] after:rounded-[4px]")}>
    {!none && !letter && <AvatarImage className={size === "sm" ? "rounded-[4px]" : "rounded-md"} src={"/api/logo/" + encodeURIComponent(name)} alt="" />}
    <AvatarFallback className={cn("rounded-md font-medium", size === "sm" ? "rounded-[4px] text-[9px]" : size === "lg" ? "text-lg" : "text-sm")}>{none ? <Ic name="IconBuildingSkyscraper" size={size === "sm" ? 11 : size === "lg" ? 20 : 16} /> : name.slice(0, 1).toUpperCase()}</AvatarFallback>
  </Avatar>
); };
export const CompanyChip = ({ name, bold, children }) => (
  <span className="flex min-w-0 max-w-full items-center gap-2"><CoAvatar name={name} /><span className={cn("truncate", bold && "font-medium")}>{children ?? name}</span></span>
);

// Pick one of your companies or type a new one.
export function CompanyPick({ trigger, names, value, onPick }) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const text = q.trim(), low = text.toLowerCase();
  const starts = (n) => !n.toLowerCase().startsWith(low);
  const found = names.filter((n) => n.toLowerCase().includes(low)).sort((a, b) => starts(a) - starts(b));
  const [known, setKnown] = useState([]); // well-known names, best known first; loaded on first use
  useEffect(() => { if (open && !known.length) fetch("/companies.json").then((r) => r.json()).then((d) => setKnown(d.map((c) => c[0]))).catch(() => {}); }, [open]);
  const mine = new Set(names.map((n) => n.toLowerCase()));
  const more = !text ? [] : known.filter((n) => n.toLowerCase().includes(low) && !mine.has(n.toLowerCase())).sort((a, b) => starts(a) - starts(b)).slice(0, 30);
  const pick = (n) => { setOpen(false); if (n !== value) onPick(n); };
  return (
    <Popover open={open} onOpenChange={(o) => { setOpen(o); if (o) setQ(""); }}>
      <PopoverTrigger render={trigger} />
      <PopoverContent align="start" className="w-65 p-0">
        <Command shouldFilter={false}>
          <CommandInput placeholder="Find or add a company" aria-label="Find or add a company" value={q} onValueChange={setQ} maxLength={200} className="max-md:text-base" />
          <CommandList>
            {!found.length && !text && <p className="px-3 py-4 text-center text-sm text-muted-foreground">Type a company name</p>}
            <CommandGroup>
              {found.map((n) => <CommandItem key={n} value={"pick " + n} data-checked={n === value} className="max-md:min-h-11" onSelect={() => pick(n)}><CoAvatar name={n} /><span className="min-w-0 flex-1 truncate">{n}</span></CommandItem>)}
              {more.map((n) => <CommandItem key={n} value={"known " + n} className="max-md:min-h-11" onSelect={() => pick(n)}><CoAvatar name={n} letter /><span className="min-w-0 flex-1 truncate">{n}</span></CommandItem>)}
              {text && ![...names, ...more].some((n) => n.toLowerCase() === low) && <CommandItem value={"add " + text} className="max-md:min-h-11" onSelect={() => pick(text)}><Ic name="IconPlus" className="text-muted-foreground" /><span className="min-w-0 flex-1 truncate">Add "{text}"</span></CommandItem>}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}

// A searchable picker: trigger element + list of {value, label, node, icon}.
export function Pick({ trigger, options, value, onPick, search, width = 220, align = "start" }) {
  const [open, setOpen] = useState(false);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger render={trigger} nativeButton={trigger.type === "button" || trigger.type === Button} />
      <PopoverContent align={align} className="p-0" style={{ width }}>
        <Command>
          {search && <CommandInput placeholder="Search" />}
          <CommandList>
            <CommandEmpty>No results</CommandEmpty>
            <CommandGroup>
              {options.map((o) => (
                <CommandItem key={o.value} value={String(o.label) + " " + o.value} data-checked={value !== undefined && value === o.value} onSelect={() => { setOpen(false); onPick(o.value); }}>
                  {o.icon && <Ic name={o.icon} className="text-muted-foreground" />}
                  <span className="min-w-0 flex-1 truncate">{o.node ?? o.label}</span>
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}

// A plain action menu.
export function Menu({ trigger, items, align = "start" }) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger render={trigger} />
      <DropdownMenuContent align={align} className="w-48">
        {items.map((it) => (
          <DropdownMenuItem key={it.label} variant={it.danger ? "destructive" : "default"} onClick={it.onClick}>
            {it.icon && <Ic name={it.icon} />}{it.label}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

// Date picker: a button showing the date, a calendar in a popover. value/onSave use YYYY-MM-DD.
export function DatePick({ value, placeholder, onSave, className, children }) {
  const [open, setOpen] = useState(false);
  const d = value ? new Date(value.slice(0, 10) + "T12:00:00") : undefined;
  const iso = (x) => `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`;
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger render={<button type="button" className={cn("text-left", className)} />}>{children ?? (value || <span className="text-muted-foreground">{placeholder}</span>)}</PopoverTrigger>
      <PopoverContent align="start" className="w-auto p-0">
        <Calendar mode="single" selected={d} defaultMonth={d} onSelect={(x) => { setOpen(false); onSave(x ? iso(x) : null); }} />
        {value && <div className="border-t p-1"><Button variant="ghost" size="sm" className="w-full" onClick={() => { setOpen(false); onSave(null); }}>Clear date</Button></div>}
      </PopoverContent>
    </Popover>
  );
}

// confirm() as an AlertDialog: const ok = await ask("Delete this job?", "It can't be undone.", "Delete")
const AskCtx = createContext(null);
export const useAsk = () => useContext(AskCtx);
export function AskProvider({ children }) {
  const [q, setQ] = useState(null);
  const ask = (title, body, action = "Continue") => new Promise((resolve) => setQ({ title, body, action, resolve }));
  const done = (v) => { q?.resolve(v); setQ(null); };
  return (
    <AskCtx.Provider value={ask}>
      {children}
      <AlertDialog open={!!q} onOpenChange={(o) => !o && done(false)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{q?.title}</AlertDialogTitle>
            {q?.body && <AlertDialogDescription>{q.body}</AlertDialogDescription>}
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel onClick={() => done(false)}>Cancel</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={() => done(true)}>{q?.action}</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </AskCtx.Provider>
  );
}

// Click-to-edit text cell/field. Focuses itself and closes on blur or on any click outside it.
export function EditText({ value, placeholder, onSave, onClose, type = "text", multiline, autoFocus, className }) {
  const [v, setV] = useState(value ?? "");
  const ref = useRef(), vRef = useRef(v), closed = useRef(false);
  vRef.current = v;
  const done = () => {
    if (closed.current) return;
    closed.current = true;
    const x = vRef.current || "";
    if (x !== (value || "")) onSave(x.trim() || null);
    onClose?.();
  };
  useEffect(() => {
    if (autoFocus) ref.current?.focus();
    const out = (e) => { if (ref.current && !ref.current.contains(e.target)) done(); };
    document.addEventListener("mousedown", out, true);
    return () => document.removeEventListener("mousedown", out, true);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const p = {
    ref, value: v, placeholder,
    className: cn("w-full min-w-0 rounded-md border border-input bg-transparent px-2 py-1 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/40", className),
    onChange: (e) => setV(e.target.value), onBlur: done,
    onKeyDown: (e) => {
      if (e.key === "Enter" && !(multiline && e.shiftKey)) { e.preventDefault(); done(); }
      if (e.key === "Escape") { e.stopPropagation(); vRef.current = value ?? ""; done(); }
    },
  };
  return multiline ? <textarea rows={3} {...p} /> : <input type={type} {...p} />;
}
