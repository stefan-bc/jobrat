// /oauth/authorize: an app such as Claude asks to use this account. The person says yes or no here.
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { api } from "./lib.js";
import { Ic } from "./ui.jsx";

export const connecting = () => location.pathname.replace(/\/$/, "") === "/oauth/authorize";

export function ConnectPage({ logo, email }) {
  const [asked] = useState(() => Object.fromEntries(new URLSearchParams(location.search)));
  const [app, setApp] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const say = (e) => setError(e.data?.error_description || e.message);
  useEffect(() => { api("POST", "apps/ask", asked).then(setApp).catch(say); }, [asked]);
  const answer = async (allow) => {
    setBusy(true); setError("");
    try { location.href = (await api("POST", "apps/answer", { ...asked, allow })).to; setSent(true); } catch (e) { say(e); setBusy(false); }
  };
  if (!app && !error) return null;
  return (
    <div className="grid h-full place-items-center overflow-y-auto p-6">
      <main className="flex w-full max-w-sm flex-col gap-4 rounded-xl border bg-card p-6 shadow-sm">
        <div className="flex items-center gap-2 font-semibold">{logo}JobRat</div>
        {sent ? <><h1 className="text-lg font-semibold">Going back to {app.name}</h1><p className="text-muted-foreground">You can close this page if it stays open.</p></>
          : !app ? <><h1 className="text-lg font-semibold">This app can't connect</h1><p role="alert" className="text-muted-foreground">{error}.</p><Button size="sm" className="w-full" render={<a href="/" />}>Open JobRat</Button></>
          : (
            <>
              <div>
                <h1 className="text-lg font-semibold break-words">Let {app.name} use your JobRat?</h1>
                <p className="mt-1 text-sm break-words text-muted-foreground">Signed in as {email}</p>
              </div>
              <ul className="flex flex-col gap-2 text-sm">
                <li className="flex gap-2"><Ic name="IconCheck" className="mt-0.5 text-muted-foreground" />See your jobs, interviews, answers, letters and CVs</li>
                <li className="flex gap-2"><Ic name="IconCheck" className="mt-0.5 text-muted-foreground" />Add and change them</li>
                <li className="flex gap-2"><Ic name="IconX" className="mt-0.5 text-muted-foreground" />It can't see or change your password</li>
              </ul>
              <p className="text-xs break-words text-muted-foreground">
                {!app.host ? "The request comes from an app on your phone or computer." : app.host === "localhost" || app.host === "127.0.0.1" ? "The request comes from an app on this computer." : app.host.endsWith(".chromiumapp.org") ? "The request comes from an extension in your browser." : <>The request comes from <b className="font-medium text-foreground">{app.host}</b>.</>} Only allow it if you started this. You can disconnect it in Settings.
              </p>
              {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
              <div className="grid grid-cols-2 gap-2">
                <Button variant="outline" size="sm" disabled={busy} onClick={() => answer(false)}>Cancel</Button>
                <Button size="sm" disabled={busy} onClick={() => answer(true)}>{busy ? "Connecting…" : "Allow"}</Button>
              </div>
            </>
          )}
      </main>
    </div>
  );
}
