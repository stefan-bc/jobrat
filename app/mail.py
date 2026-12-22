"""Email through Resend. Off until RESEND_API_KEY and MAIL_FROM are set. Standard library only."""
import html, json, os, queue, re, threading, time, urllib.error, urllib.request

KEY = os.environ.get("RESEND_API_KEY", "").strip()
FROM = os.environ.get("MAIL_FROM", "").strip()  # e.g. JobRat <hello@example.com>
DAILY = int(os.environ.get("MAIL_DAILY_LIMIT", "90"))
on = bool(KEY and FROM)
_q, _sent, _started, _count = queue.Queue(500), [], threading.Lock(), threading.Lock()


def _html(text):
    """Paragraphs as typed; a line holding only an address becomes a link."""
    out = []
    for p in text.split("\n\n"):
        safe = html.escape(p).replace("\n", "<br>")
        out.append(f'<p><a href="{safe}">{safe}</a></p>' if re.fullmatch(r"https?://\S+", p) else f"<p>{safe}</p>")
    return '<div style="font:16px/1.5 system-ui,sans-serif;max-width:34em">' + "".join(out) + "</div>"


def deliver(to, subject, text, reply_to=None):
    req = urllib.request.Request("https://api.resend.com/emails", method="POST",
                                 data=json.dumps({"from": FROM, "to": [to], "subject": subject, "text": text, "html": _html(text), **({"reply_to": [reply_to]} if reply_to else {})}).encode(),
                                 headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json", "User-Agent": "jobrat"})
    with urllib.request.urlopen(req, timeout=15) as r:
        r.read()


def _loop():
    while True:
        args = _q.get()
        for wait in (5, 30, None):
            try:
                deliver(*args)
                break
            except Exception as e:  # never log the address
                code = getattr(e, "code", None)
                if wait is None or (code and code != 429 and code < 500):
                    print(f"mail: not sent: {type(e).__name__} {code or ''}", flush=True)
                    break
                time.sleep(wait)


def send(to, subject, text, reply_to=None):
    """Queues it, so the reply takes the same time whether or not there was anything to send. False when the day's limit is reached."""
    t = time.time()
    with _count:
        _sent[:] = [x for x in _sent if x > t - 86400]
        if len(_sent) >= DAILY or _q.full():
            print("mail: daily limit reached", flush=True)
            return False
        _sent.append(t)
    if _started.acquire(blocking=False):
        threading.Thread(target=_loop, daemon=True).start()
    _q.put((to, subject, text, reply_to))
    return True
