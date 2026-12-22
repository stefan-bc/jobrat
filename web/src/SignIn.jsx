// The sign-in page, and the password and two-step rows in Settings.
import { useEffect, useId, useRef, useState } from "react";
import { encode } from "uqr";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import { api } from "./lib.js";
import { Ic, useAsk } from "./ui.jsx";

const MIN_PASSWORD = 12; // same as login.py
const LONG = `At least ${MIN_PASSWORD} characters`;

// A labelled input with its error underneath. Passwords get a show button.
export function FormField({ label, note, error, type, value, onChange, ...p }) {
  const id = useId();
  const [seen, setSeen] = useState(false);
  const secret = type === "password";
  return (
    <div className="flex w-full flex-col gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      <div className="relative">
        <Input id={id} type={secret && seen ? "text" : type} value={value} onChange={(e) => onChange(e.target.value)} className={cn(secret && "pr-11 md:pr-9")}
          aria-invalid={!!error || undefined} aria-describedby={error || note ? id + "-n" : undefined} autoCapitalize="none" spellCheck={false} {...p} />
        {secret && <Button variant="ghost" size="icon-sm" className="absolute top-0 right-0 md:top-0.5 md:right-0.5" aria-label={seen ? "Hide password" : "Show password"} onClick={() => setSeen(!seen)}><Ic name={seen ? "IconEyeOff" : "IconEye"} /></Button>}
      </div>
      {(error || note) && <div id={id + "-n"} className="text-xs">
        {error && <p role="alert" className="text-destructive">{error}</p>}
        {note && !(error && note === LONG) && <p className="text-muted-foreground">{note}</p>}
      </div>}
    </div>
  );
}
const Failure = ({ children }) => children ? <p role="alert" className="text-sm text-destructive">{children}</p> : null;

// One form: values, errors by field, and a send that puts the server's answer next to the field it is about.
function useForm(start) {
  const [v, setV] = useState(start);
  const [err, setErr] = useState({});
  const [busy, setBusy] = useState(false);
  const form = useRef(null);
  const field = (k) => ({ name: k, value: v[k], error: err[k], onChange: (x) => { setV((o) => ({ ...o, [k]: x })); setErr({}); } });
  const send = (check, run) => async (e) => {
    e.preventDefault();
    if (busy) return;
    const fail = (x) => { setErr(x); requestAnimationFrame(() => form.current?.querySelector("[aria-invalid]")?.focus()); };
    const bad = Object.fromEntries(Object.entries(check(v)).filter(([, m]) => m));
    if (Object.keys(bad).length) return fail(bad);
    setBusy(true); setErr({});
    try { await run(v); } catch (x) { fail({ [x.data?.field in v ? x.data.field : "form"]: x.message }); } finally { setBusy(false); }
  };
  return { v, setV, err, busy, form, field, send };
}
const emailOk = (x) => (x.includes("@") ? "" : "Enter your full email address");
const passwordOk = (x) => (x.length < MIN_PASSWORD ? `Use a password of at least ${MIN_PASSWORD} characters` : "");

const Card = ({ logo, children }) => (
  <div className="grid h-full place-items-center overflow-y-auto p-6">
    <main className="flex w-full max-w-sm flex-col gap-4 rounded-xl border bg-card p-6 shadow-sm">
      <div className="flex items-center gap-2 font-semibold">{logo}JobRat</div>
      {children}
    </main>
  </div>
);

// Google's own mark, as its sign-in rules ask.
export const GoogleMark = () => (
  <svg viewBox="0 0 48 48" width="16" height="16" aria-hidden="true">
    <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
    <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
    <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
    <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
  </svg>
);
function Google() {
  const back = location.pathname === "/oauth/authorize" ? "?" + new URLSearchParams({ back: location.pathname + location.search }) : "";
  return (
    <>
      <Button variant="outline" size="sm" className="w-full" render={<a href={"/auth/google" + back} />}><GoogleMark />Continue with Google</Button>
      <div className="flex items-center gap-3 text-xs text-muted-foreground before:h-px before:flex-1 before:bg-border after:h-px after:flex-1 after:bg-border">or</div>
    </>
  );
}

// The way across between signing in and signing up. What was typed as the email goes along.
const Swap = ({ ask, go, onClick }) => <p className="text-center text-sm text-muted-foreground">{ask} <Button variant="link" size="sm" className="px-1 text-foreground underline" onClick={onClick}>{go}</Button></p>;

// Asks for a link by email: for a new account, or for a new password.
function LinkForm({ fresh, email, meta, onBack }) {
  const f = useForm({ email });
  const [sent, setSent] = useState(false);
  const submit = f.send((v) => ({ email: emailOk(v.email) }), async (v) => { await api("POST", "link", { ...v, fresh }); setSent(true); });
  if (sent) return (
    <>
      <h1 className="text-lg font-semibold">Check your email</h1>
      <p className="break-words text-muted-foreground">We sent a link to <b className="font-medium text-foreground">{f.v.email}</b>. Open it within an hour to choose {fresh ? "a" : "your new"} password. {meta.signUp && !meta.signUpFull ? "If nothing arrives, look in your spam folder." : "Nothing arrives if there is no account for that email."}</p>
      <Button variant="outline" size="sm" className="w-full" onClick={() => setSent(false)}>Use a different email</Button>
      <Button variant="ghost" size="sm" className="w-full" onClick={() => onBack(f.v.email)}>Back to sign in</Button>
    </>
  );
  if (fresh && meta.signUpFull) return (
    <>
      <h1 className="text-lg font-semibold">Sign-up is closed</h1>
      <p className="text-muted-foreground">This JobRat is not taking new accounts. If you already have one, you can still sign in.</p>
      <p className="text-muted-foreground">You can run your own copy instead. See <a className="text-foreground underline underline-offset-2" href="https://jobrat.app">jobrat.app</a>.</p>
      <Button size="sm" className="w-full" onClick={() => onBack(email)}>Back to sign in</Button>
    </>
  );
  return (
    <form ref={f.form} onSubmit={submit} noValidate className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">{fresh ? "Create your account" : "Get a new password"}</h1>
      {fresh && meta.google && <Google />}
      <FormField label="Email" note="We send you a link to choose a password" type="email" autoComplete="username" autoFocus={!fresh} {...f.field("email")} />
      <Failure>{f.err.form}</Failure>
      <Button type="submit" size="sm" className="w-full" disabled={f.busy}>{f.busy ? "Sending…" : "Send me the link"}</Button>
      {fresh && meta.privacyUrl && <p className="text-xs text-muted-foreground">What we store and why is in the <a className="underline underline-offset-2" href={meta.privacyUrl} target="_blank" rel="noreferrer">privacy policy</a>.</p>}
      {fresh ? <Swap ask="Already have an account?" go="Sign in" onClick={() => onBack(f.v.email)} />
        : <Button variant="ghost" size="sm" className="w-full" onClick={() => onBack(f.v.email)}>Back to sign in</Button>}
    </form>
  );
}

// The pages an emailed link (/password) and Google with two-step on (/code) open. The token leaves the address bar at once.
export const fromLink = (() => {
  const kind = location.pathname.slice(1);
  if (!["password", "code"].includes(kind) || location.hash.length < 20) return null;
  const token = location.hash.slice(1);
  history.replaceState(null, "", "/" + kind);
  return { kind, token };
})();
export function LinkPage({ logo }) {
  const { kind, token } = fromLink, code = kind === "code";
  const [who, setWho] = useState(code ? {} : null);
  const [problem, setProblem] = useState(null);
  const [done, setDone] = useState(false);
  const f = useForm({ password: "", code: "" });
  useEffect(() => { if (!code) api("POST", "link/look", { token }).then(setWho).catch(setProblem); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const submit = f.send((v) => (code ? { code: v.code.trim() ? "" : "Enter the code" } : { password: passwordOk(v.password) }), async (v) => {
    const r = await api("POST", code ? "google/code" : "link/use", { token, ...(code ? { code: v.code } : { password: v.password }) });
    if (r.signedIn) location.replace("/"); else setDone(true);
  });
  if (problem) return <Card logo={logo}><h1 className="text-lg font-semibold">{problem.data?.full ? "Sign-up is closed" : "This link doesn't work"}</h1><p role="alert" className="text-muted-foreground">{problem.data?.full ? "This JobRat is not taking new accounts" : problem.message}.</p><Button size="sm" className="w-full" render={<a href="/" />}>Go to sign in</Button></Card>;
  if (done) return <Card logo={logo}><h1 className="text-lg font-semibold">Your password is changed</h1><p className="text-muted-foreground">Sign in with it and the code from your authenticator app.</p><Button size="sm" className="w-full" render={<a href="/" />}>Go to sign in</Button></Card>;
  if (!who) return null;
  return (
    <Card logo={logo}>
      <form ref={f.form} onSubmit={submit} noValidate className="flex flex-col gap-4">
        <div>
          <h1 className="text-lg font-semibold">{code ? "Enter your code" : who.new ? "Choose a password" : "Choose a new password"}</h1>
          {!code && <p className="mt-1 text-sm break-words text-muted-foreground">For {who.email}</p>}
        </div>
        {code ? <FormField label="6-digit code from your authenticator app" note="Or one of your recovery codes" autoFocus autoComplete="one-time-code" {...f.field("code")} />
          : <><Whose email={who.email} /><FormField label="Password" note={LONG} type="password" autoComplete="new-password" autoFocus {...f.field("password")} /></>}
        <Failure>{f.err.form}</Failure>
        <Button type="submit" size="sm" className="w-full" disabled={f.busy}>{f.busy ? "Saving…" : code ? "Sign in" : who.new ? "Open my account" : "Save password"}</Button>
      </form>
    </Card>
  );
}

export function SignInPage({ logo, meta, onDone, retry }) {
  const { password, setup, auto } = meta.signIn || {};
  const [link, setLink] = useState(null); // {fresh}: asking for a link instead of signing in
  const [email, setEmail] = useState(""); // kept when moving between the forms
  const [problem] = useState(() => new URLSearchParams(location.search).get("problem")); // from a Google sign-in that failed
  useEffect(() => { if (problem) history.replaceState(null, "", location.pathname + location.hash); }, [problem]);
  const [waiting, setWaiting] = useState(!!auto); // one account without a password: nothing to ask
  useEffect(() => { if (auto) api("POST", "login", {}).then(onDone).catch(() => {}).finally(() => setWaiting(false)); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  if (waiting) return null;
  return (
    <Card logo={logo}>
        {meta.failed ? <><p className="text-muted-foreground">JobRat did not answer.</p><Button size="sm" className="w-full" onClick={retry}>Try again</Button></>
          : !password ? <p className="text-muted-foreground">You are not signed in.</p>
          : setup ? <SetupForm onDone={onDone} />
          : link ? <LinkForm {...link} email={email} meta={meta.signIn} onBack={(e) => { setEmail(e); setLink(null); }} />
          : <PasswordForm onDone={onDone} meta={meta.signIn} problem={problem} email={email} askLink={(fresh, e) => { setEmail(e); setLink({ fresh }); }} />}
    </Card>
  );
}

// The demo has no sign-in: it asks for a copy of the made-up data and opens it.
export function DemoStart({ logo, onDone }) {
  const [problem, setProblem] = useState("");
  const start = async () => { setProblem(""); try { await api("POST", "demo", {}); await onDone(); } catch (e) { setProblem(e.message); } };
  useEffect(() => { start(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  if (!problem) return null;
  return <Card logo={logo}><h1 className="text-lg font-semibold">The demo didn't open</h1><p role="alert" className="text-muted-foreground">{problem}.</p><Button size="sm" className="w-full" onClick={start}>Try again</Button></Card>;
}

// Email, then the password if that account has one, then the code if two-step sign-in is on.
function PasswordForm({ onDone, meta, problem, email, askLink }) {
  const f = useForm({ email, password: "", code: "" });
  const [step, setStep] = useState("email");
  const [lost, setLost] = useState(false); // typing a recovery code instead
  const back = (to) => { setStep(to); setLost(false); f.setV((o) => ({ ...o, code: "", ...(to === "email" && { password: "" }) })); };
  const submit = f.send(
    (v) => ({ email: emailOk(v.email), password: step !== "email" && !v.password ? "Enter your password" : "", code: step === "code" && !v.code.trim() ? "Enter the code" : "" }),
    async (v) => {
      try { await api("POST", "login", v); } catch (e) {
        if (e.data?.needPassword) return setStep("password");
        if (e.data?.needCode && step !== "code") return setStep("code");
        // the server never says whether the email has an account, so name both ways on
        if (step === "password" && e.status === 401 && meta.signUp && !meta.signUpFull) e.message += ". No account yet? Create one below";
        if (e.data?.needCode) e.data.field = "code";
        else if (step === "code" && e.status === 401) back("password"); // the password was changed meanwhile
        throw e;
      }
      await onDone();
    });
  return (
    <form ref={f.form} onSubmit={submit} noValidate className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">{step === "code" ? "Enter your code" : "Sign in"}</h1>
      {step === "email" && problem && <p role="alert" className="text-sm text-destructive">{problem}.</p>}
      {step !== "code" && meta.google && <Google />}
      {step !== "code" && <FormField label="Email" type="email" autoComplete="username" autoFocus {...f.field("email")} />}
      {step === "password" && <FormField label="Password" note={!meta.email && "Lost it? Ask the person who runs this server"} type="password" autoComplete="current-password" autoFocus {...f.field("password")} />}
      {step === "code" && <FormField key={lost ? "lost" : "code"} label={lost ? "Recovery code" : "6-digit code from your authenticator app"} autoFocus
        autoComplete={lost ? "off" : "one-time-code"} inputMode={lost ? "text" : "numeric"} {...f.field("code")} />}
      <Failure>{f.err.form}</Failure>
      <Button type="submit" size="sm" className="w-full" disabled={f.busy}>{f.busy ? "Signing in…" : step === "email" ? "Continue" : "Sign in"}</Button>
      {step === "password" && meta.email && <Button variant="ghost" size="sm" className="w-full" onClick={() => askLink(false, f.v.email)}>Forgot your password?</Button>}
      {step !== "code" && meta.signUp && <Swap ask="New to JobRat?" go="Create an account" onClick={() => askLink(true, f.v.email)} />}
      {step === "code" && (
        <div className="flex flex-wrap justify-between gap-2">
          <Button variant="ghost" size="sm" onClick={() => back("email")}>Back</Button>
          <Button variant="ghost" size="sm" onClick={() => { setLost(!lost); f.field("code").onChange(""); }}>{lost ? "Use my app instead" : "Use a recovery code"}</Button>
        </div>
      )}
    </form>
  );
}

function SetupForm({ onDone }) {
  const f = useForm({ email: "", password: "" });
  const submit = f.send((v) => ({ email: emailOk(v.email), password: v.password ? passwordOk(v.password) : "" }), async (v) => { await api("POST", "setup", v); await onDone(); });
  return (
    <form ref={f.form} onSubmit={submit} noValidate className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">Create your account</h1>
      <FormField label="Email" type="email" autoComplete="username" autoFocus {...f.field("email")} />
      <FormField label="Password (optional)" note={`${LONG}. Leave it empty to open JobRat without a password`} type="password" autoComplete="new-password" {...f.field("password")} />
      <Failure>{f.err.form}</Failure>
      <Button type="submit" size="sm" className="w-full" disabled={f.busy}>{f.busy ? "Saving…" : "Create account"}</Button>
    </form>
  );
}

// Lets a password manager know which account a password form is for.
const Whose = ({ email }) => <input type="text" autoComplete="username" value={email} readOnly hidden />;

// Google signs this person in: a password is set through the same link as a forgotten one.
export function FirstPassword({ email }) {
  const [sent, setSent] = useState(false);
  const [err, setErr] = useState("");
  const send = () => api("POST", "link", { email }).then(() => setSent(true)).catch((e) => setErr(e.message));
  return sent ? <p>We sent a link to {email}. Open it within an hour to choose a password.</p> : (
    <>
      <p className="text-muted-foreground">You sign in with Google. With a password you can also sign in with your email, and turn on two-step sign-in.</p>
      <Failure>{err}</Failure>
      <div><Button size="sm" onClick={send}>Email me a link to set a password</Button></div>
    </>
  );
}

export function DeleteAccount({ email, on }) {
  const ask = useAsk();
  const f = useForm({ current: "", email: "" });
  const submit = f.send((v) => (on ? { current: v.current ? "" : "Enter your password" } : { email: v.email.trim().toLowerCase() === email ? "" : "Type your email exactly as shown" }), async (v) => {
    if (!(await ask("Delete your account?", "Your jobs, interviews, CVs, letters and keys are removed now. This can't be undone.", "Delete my account"))) return;
    await api("POST", "account/delete", v);
    try { const s = JSON.parse(localStorage.getItem("jobrat") || "{}"); delete s.page; localStorage.setItem("jobrat", JSON.stringify(s)); } catch { /* ignore */ }
    location.replace("/");
  });
  return (
    <form ref={f.form} onSubmit={submit} noValidate className="flex max-w-sm flex-col gap-3">
      <p className="text-muted-foreground">This removes everything in this account. Download your data first if you want to keep it: the buttons are in Settings, under Preferences.</p>
      <Whose email={email} />
      {on ? <FormField label="Your password" type="password" autoComplete="current-password" {...f.field("current")} />
        : <FormField label={`Type ${email} to confirm`} type="email" autoComplete="off" {...f.field("email")} />}
      <Failure>{f.err.form}</Failure>
      <div><Button type="submit" size="sm" variant="destructive" disabled={f.busy}>{f.busy ? "Deleting…" : "Delete my account"}</Button></div>
    </form>
  );
}

export function PasswordSettings({ email, on, must, refresh, toast }) {
  const ask = useAsk();
  const f = useForm({ current: "", password: "" });
  const current = (v) => (on && !v.current ? "Enter your current password" : "");
  const done = async (msg) => { f.setV({ current: "", password: "" }); await refresh(); toast(msg); };
  const save = f.send((v) => ({ current: current(v), password: passwordOk(v.password) }), async (v) => {
    await api("POST", "account/password", v);
    await done(on ? "Password changed. Other browsers are signed out" : "Password is on. Other browsers are signed out");
  });
  const off = f.send((v) => ({ current: current(v) }), async (v) => {
    if (!(await ask("Turn off your password?", "Anyone who can open this site and knows your email can then see and change your jobs. Two-step sign-in goes off too.", "Turn off"))) return;
    await api("POST", "account/password/off", { current: v.current });
    await done("Password is off");
  });
  return (
    <form ref={f.form} onSubmit={save} noValidate className="flex max-w-sm flex-col gap-3">
      <Whose email={email} />
      {on ? <FormField label="Current password" type="password" autoComplete="current-password" {...f.field("current")} />
        : <p className="text-xs text-muted-foreground">Anyone who can open this site and knows your email can see and change your jobs.</p>}
      <FormField label="New password" note={LONG} type="password" autoComplete="new-password" {...f.field("password")} />
      <Failure>{f.err.form}</Failure>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" disabled={f.busy}>{on ? "Change password" : "Turn on password"}</Button>
        {on && !must && <Button variant="ghost" size="sm" disabled={f.busy} onClick={off}>Turn off password</Button>}
      </div>
    </form>
  );
}

function Qr({ text }) {
  const { data, size } = encode(text, { border: 3 });
  const d = data.flatMap((row, y) => row.map((on, x) => (on ? `M${x} ${y}h1v1h-1z` : ""))).join("");
  return <svg viewBox={`0 0 ${size} ${size}`} role="img" aria-label="QR code for your authenticator app" shapeRendering="crispEdges" className="size-44 rounded-md"><path fill="#fff" d={`M0 0h${size}v${size}H0z`} /><path fill="#000" d={d} /></svg>;
}

export function TwoStepSettings({ email, on, left, refresh, toast, Code }) {
  const [offer, setOffer] = useState(null); // {secret, uri} while setting up
  const [codes, setCodes] = useState(null); // recovery codes, shown once
  const f = useForm({ current: "", code: "" });
  const clear = () => f.setV({ current: "", code: "" });
  const askPassword = f.send((v) => ({ current: v.current ? "" : "Enter your current password" }), async (v) => {
    if (on) { await api("POST", "account/two-step/off", { current: v.current }); toast("Two-step sign-in is off"); await refresh(); } else setOffer(await api("POST", "account/two-step", { current: v.current }));
    clear();
  });
  const confirm = f.send((v) => ({ code: v.code.trim() ? "" : "Enter the code your app shows" }), async (v) => {
    setCodes((await api("POST", "account/two-step/confirm", { code: v.code })).recoveryCodes);
    setOffer(null); clear(); await refresh();
  });
  if (codes) return (
    <>
      <p>Two-step sign-in is on. Save these recovery codes now: they won't be shown again.</p>
      <p className="text-xs text-muted-foreground">Each one signs you in once if you lose your phone.</p>
      <Code text={codes.join("\n")} />
      <div><Button size="sm" onClick={() => setCodes(null)}>I saved them</Button></div>
    </>
  );
  if (offer) return (
    <form key="code" ref={f.form} onSubmit={confirm} noValidate className="flex flex-col gap-3">
      <p>Scan this with an authenticator app, such as Google Authenticator or 1Password.</p>
      <Qr text={offer.uri} />
      <div><Button variant="outline" size="sm" render={<a href={offer.uri} />}><Ic name="IconExternal" />Open in an app on this device</Button></div>
      <div className="flex flex-col gap-1.5"><span className="text-xs text-muted-foreground">Or type this key into the app</span><Code text={offer.secret.match(/.{4}/g).join(" ")} /></div>
      <div className="max-w-sm"><FormField label="6-digit code from the app" inputMode="numeric" autoComplete="one-time-code" {...f.field("code")} /></div>
      <Failure>{f.err.form}</Failure>
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={f.busy}>{f.busy ? "Checking…" : "Turn on"}</Button>
        <Button variant="ghost" size="sm" onClick={() => { setOffer(null); clear(); }}>Cancel</Button>
      </div>
    </form>
  );
  return (
    <form key="password" ref={f.form} onSubmit={askPassword} noValidate className="flex max-w-sm flex-col gap-3">
      <Whose email={email} />
      {on && <p className="text-xs text-muted-foreground">{left} of 8 recovery codes left. For new ones, turn two-step sign-in off and on again.</p>}
      <FormField label="Current password" type="password" autoComplete="current-password" {...f.field("current")} />
      <Failure>{f.err.form}</Failure>
      <div><Button type="submit" size="sm" variant={on ? "outline" : "default"} disabled={f.busy}>{f.busy ? "Checking…" : on ? "Turn off" : "Set up"}</Button></div>
    </form>
  );
}

export function useAccount(own) {
  const [state, setState] = useState(null);
  const refresh = () => api("GET", "account").then(setState).catch(() => {});
  useEffect(() => { if (own) refresh(); }, [own]);
  return [state, refresh];
}
