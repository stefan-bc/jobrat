"""JobRat: multi-user job tracker. Python stdlib only: HTTP server, SQLite, JSON API, MCP endpoint."""
import collections, contextlib, contextvars, csv, functools, hashlib, http.client, io, ipaddress, json, os, queue, re, secrets, shutil, socket, sqlite3, ssl, sys, threading, time, uuid, urllib.error, urllib.request, datetime as dt
from html import unescape as html_unescape
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from types import SimpleNamespace
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode, urljoin, unquote

import accounts, demo
import login
import mail
import oauth

DATA = os.environ.get("DATA_DIR", "/data")
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
LEGACY_DB_PATH = os.path.join(DATA, "jobs.db")
AUTH_DB_PATH = os.path.join(DATA, "auth.db")
USERS_DIR = os.path.join(DATA, "users")
TOKEN_FILE = os.environ.get("MCP_TOKEN_FILE", "/run/secrets/mcp-token")
PORT = int(os.environ.get("PORT", "2412"))
DEV_USER = os.environ.get("DEV_USER", "").strip().lower()
PUBLIC_URL = os.environ.get("PUBLIC_URL", "").strip().rstrip("/")  # the address people use; shown in the key examples
CONTACT_TO = os.environ.get("CONTACT_TO", "").strip()  # turns on POST /api/contact: messages from a website's form, sent to this address
OWNER_EMAIL = os.environ.get("OWNER_EMAIL", "").strip().lower()
# A sign-in proxy (Authelia, Authentik, Tailscale) passes the person's email in this header; only these addresses may send it.
PROXY_AUTH_HEADER = os.environ.get("PROXY_AUTH_HEADER", "").strip()
PROXY_AUTH_FROM = [ipaddress.ip_network(x.strip()) for x in os.environ.get("PROXY_AUTH_FROM", "").split(",") if x.strip()]
if PROXY_AUTH_HEADER and not PROXY_AUTH_FROM:
    raise SystemExit("PROXY_AUTH_HEADER needs PROXY_AUTH_FROM, the proxy's address, e.g. 172.18.0.2. Without it anyone could send the header.")
# Built-in passwords: on unless something else signs people in. PASSWORD_LOGIN=on or off decides it outright.
_pw = os.environ.get("PASSWORD_LOGIN", "").strip().lower()
PASSWORD_LOGIN = _pw in ("on", "1", "true", "yes") if _pw else not (DEV_USER or PROXY_AUTH_HEADER)
# A server open to anyone: people sign up with their email or Google, and each account has limits.
SIGN_UP = os.environ.get("SIGN_UP", "").strip().lower() in ("on", "1", "true", "yes")
GOOGLE = (os.environ.get("GOOGLE_CLIENT_ID", "").strip(), os.environ.get("GOOGLE_CLIENT_SECRET", "").strip())
PRIVACY_URL = os.environ.get("PRIVACY_URL", "").strip()
CLIENT_IP_HEADER = os.environ.get("CLIENT_IP_HEADER", "").strip()  # set by the proxy in front, e.g. CF-Connecting-IP
if SIGN_UP and not (PASSWORD_LOGIN and mail.on and PUBLIC_URL.startswith("https://")):
    raise SystemExit("SIGN_UP needs PUBLIC_URL (https), RESEND_API_KEY and MAIL_FROM, and JobRat's own sign-in.")
if any(GOOGLE) and not (all(GOOGLE) and PUBLIC_URL and PASSWORD_LOGIN):
    raise SystemExit("Google sign-in needs GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, PUBLIC_URL and JobRat's own sign-in.")
# For trying JobRat out: no accounts, a throwaway copy of made-up data for each visitor. See demo.py.
DEMO = os.environ.get("DEMO", "").strip().lower() in ("on", "1", "true", "yes")
if DEMO and (SIGN_UP or DEV_USER or PROXY_AUTH_HEADER or _pw in ("on", "1", "true", "yes")):
    raise SystemExit("DEMO has no sign-in. Run it on its own, with its own data folder.")
if DEMO:
    PASSWORD_LOGIN = False
OPEN = SIGN_UP or DEMO  # strangers use this server, so each account has limits and can't reach the server's own network
BACKUP_DAYS = max(1, int(os.environ.get("BACKUP_DAYS", "14")))
ACCOUNT_MB = int(os.environ.get("ACCOUNT_MB", "200"))  # most one account may store, when SIGN_UP or DEMO is on
MAX_ACCOUNTS = int(os.environ.get("MAX_ACCOUNTS", "0"))  # sign-up closes at this many, when SIGN_UP is on. 0: no limit
GHOST_DAYS = 21
DATE_FORMATS = ("auto", "ie", "dots", "dashes", "us", "iso", "slashes", "short", "us-short")  # drawn by web/src/lib.js
TIME_FORMATS = ("auto", "24", "12")
DEDUPE_DAYS = 60
MAX_OPEN_DBS = 32

STATUSES = ["new", "draft", "applied", "interview", "offer", "offer-accepted", "offer-declined",
            "rejected", "expired", "archived", "withdrawn"]
SENT = ("applied", "interview", "offer", "offer-accepted", "offer-declined", "rejected")  # statuses only an application can have
STATUS_LABEL = {s: s.replace("-", " ").capitalize() for s in STATUSES}
JOB_TYPES = {"FT": "Full-time", "PT": "Part-time", "C": "Contract"}
WORKPLACES = {"REMOTE": "Remote", "HYBRID": "Hybrid", "ONSITE": "Onsite"}
# Agency company names, one per line, used for the route when a job has no route- tag. Kept with the data, not the code.
try:
    AGENCIES = {l.strip() for l in open(os.path.join(DATA, "agencies.txt")) if l.strip()}
except OSError:
    AGENCIES = set()

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, title TEXT NOT NULL, company TEXT NOT NULL, location TEXT,
  source TEXT, url TEXT, description TEXT, job_type TEXT, workplace TEXT, salary TEXT, status TEXT NOT NULL DEFAULT 'draft',
  applied INTEGER NOT NULL DEFAULT 0, applied_at TEXT, due_at TEXT, notes TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_via TEXT, cv_version TEXT);
CREATE TABLE IF NOT EXISTS job_tags(job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE, tag TEXT NOT NULL, PRIMARY KEY(job_id, tag));
CREATE TABLE IF NOT EXISTS stages(id TEXT PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
  type TEXT NOT NULL, occurred_at TEXT, is_current INTEGER NOT NULL DEFAULT 0, outcome TEXT, notes TEXT,
  duration_mins INTEGER, format TEXT, location TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS questions(id TEXT PRIMARY KEY, question TEXT NOT NULL, answer TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_via TEXT);
CREATE TABLE IF NOT EXISTS question_tags(question_id TEXT NOT NULL REFERENCES questions(id) ON DELETE CASCADE, tag TEXT NOT NULL, PRIMARY KEY(question_id, tag));
CREATE TABLE IF NOT EXISTS stage_questions(stage_id TEXT NOT NULL REFERENCES stages(id) ON DELETE CASCADE,
  question_id TEXT NOT NULL REFERENCES questions(id) ON DELETE CASCADE, asked INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(stage_id, question_id));
CREATE TABLE IF NOT EXISTS job_questions(job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
  question_id TEXT NOT NULL REFERENCES questions(id) ON DELETE CASCADE, PRIMARY KEY(job_id, question_id));
CREATE INDEX IF NOT EXISTS stages_job ON stages(job_id);
CREATE TABLE IF NOT EXISTS companies(key TEXT PRIMARY KEY, name TEXT NOT NULL, website TEXT, linkedin TEXT, industry TEXT,
  size TEXT, hq TEXT, description TEXT, notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cvs(key TEXT PRIMARY KEY, label TEXT, target_role TEXT, url TEXT, rr_id TEXT,
  notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS snippets(id TEXT PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_via TEXT);
CREATE TABLE IF NOT EXISTS snippet_tags(snippet_id TEXT NOT NULL REFERENCES snippets(id) ON DELETE CASCADE, tag TEXT NOT NULL, PRIMARY KEY(snippet_id, tag));
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

AUTH_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  created_at TEXT NOT NULL,
  last_seen_at TEXT,
  disabled INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS tokens (
  hash TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  label TEXT NOT NULL,
  created_at TEXT NOT NULL,
  last_used_at TEXT,
  revoked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS user_emails (
  email TEXT PRIMARY KEY,       -- extra sign-in emails for one account
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE
);
"""

_cur_ctx = contextvars.ContextVar("jobrat_user_ctx", default=None)


class _DBProxy:
    def __getattr__(self, name):
        ctx = _cur_ctx.get()
        if ctx is None:
            raise RuntimeError("no active user database context")
        return getattr(ctx[1], name)


class _LockProxy:
    def __enter__(self):
        ctx = _cur_ctx.get()
        if ctx is None:
            raise RuntimeError("no active user database context")
        return ctx[2].__enter__()

    def __exit__(self, *a):
        return _cur_ctx.get()[2].__exit__(*a)


db = _DBProxy()
lock = _LockProxy()
_auth_db = None
_auth_lock = threading.RLock()
_login = None  # login.Login, when PASSWORD_LOGIN is on
_accounts = None  # accounts.Accounts: links by email, Google, deleting an account
_demo = None  # demo.Demo, when DEMO is on
_oauth = None  # oauth.OAuth: sign-in for Claude and other AI apps


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _fix_applied(conn):
    """Older jobs can have the wrong "applied" mark. A date is dropped only where the timeline still has it."""
    conn.execute(f"UPDATE jobs SET applied=1 WHERE applied=0 AND status IN ({','.join('?' * len(SENT))})", SENT)
    conn.execute("UPDATE jobs SET applied_at=NULL WHERE applied=1 AND status IN ('new','draft') AND EXISTS "
                 "(SELECT 1 FROM stages s WHERE s.job_id=jobs.id AND s.type='Applied' AND s.occurred_at IS NOT NULL)")
    conn.execute("UPDATE jobs SET applied=0 WHERE applied=1 AND status IN ('new','draft')")


def _forget_unknown(conn):
    """Jobs without a company got the logo, website and text of a stranger's site called "unknown". Typed notes stay."""
    conn.execute("UPDATE companies SET website=NULL, description=NULL WHERE key='unknown'")


SCHEMA_VERSION = 3
MIGRATIONS = {2: _fix_applied, 3: _forget_unknown}


def migrate_db(conn):
    ver = conn.execute("PRAGMA user_version").fetchone()[0]
    for target in range(ver + 1, SCHEMA_VERSION + 1):
        fn = MIGRATIONS.get(target)
        if fn:
            fn(conn)
        conn.execute(f"PRAGMA user_version = {target}")


class UserDBPool:
    def __init__(self, max_open=MAX_OPEN_DBS):
        self._max = max_open
        self._lock = threading.Lock()
        self._pool = collections.OrderedDict()
        self._busy = collections.Counter()  # requests using each database right now
        self._gone = set()  # deleted accounts: a background job must not make their folder again

    def _open_conn(self, user_id):
        udir = os.path.join(USERS_DIR, user_id)
        os.makedirs(udir, exist_ok=True)
        conn = sqlite3.connect(os.path.join(udir, "jobs.db"), check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        if OPEN:
            conn.execute(f"PRAGMA max_page_count={ACCOUNT_MB * 256}")  # pages are 4 KB
        conn.executescript(SCHEMA)
        if "rr_id" not in [r[1] for r in conn.execute("PRAGMA table_info(cvs)")]:
            conn.execute("ALTER TABLE cvs ADD COLUMN rr_id TEXT")
        if "cv_version" not in [r[1] for r in conn.execute("PRAGMA table_info(jobs)")]:
            conn.execute("ALTER TABLE jobs ADD COLUMN cv_version TEXT")
        migrate_db(conn)
        conn.create_function("ckey", 1, company_key, deterministic=True)
        return conn

    def forget(self, user_id):
        """Closes the account's database and removes its files."""
        with self._lock:
            self._gone.add(user_id)
            conn, ulock = self._pool.pop(user_id, (None, None))
        if conn:
            with ulock:
                conn.close()
        shutil.rmtree(os.path.join(USERS_DIR, user_id), ignore_errors=True)

    def welcome(self, user_id):
        with self._lock:
            self._gone.discard(user_id)

    def acquire(self, user_id):
        with self._lock:
            if user_id in self._gone:
                raise ValueError("This account was deleted")
            if user_id in self._pool:
                self._pool.move_to_end(user_id)
            else:
                idle = [u for u in self._pool if not self._busy[u]]  # with every one in use, the pool grows for a while
                for old in idle[:max(0, len(self._pool) - self._max + 1)]:
                    self._pool.pop(old)[0].close()
                self._pool[user_id] = (self._open_conn(user_id), threading.RLock())
            self._busy[user_id] += 1
            return self._pool[user_id]

    def release(self, user_id):
        with self._lock:
            self._busy[user_id] -= 1
            if self._busy[user_id] <= 0:
                del self._busy[user_id]


_user_pool = UserDBPool()


@contextlib.contextmanager
def user_ctx(user_id):
    conn, ulock = _user_pool.acquire(user_id)
    tok = _cur_ctx.set((user_id, conn, ulock))
    try:
        yield
    finally:
        _cur_ctx.reset(tok)
        _user_pool.release(user_id)


def current_user_id():
    ctx = _cur_ctx.get()
    return ctx[0] if ctx else None


def _slug_for(email):
    base = re.sub(r"[^a-z0-9]+", "-", email.split("@", 1)[0].lower()).strip("-") or "user"
    cand, i = base, 2
    while _auth_db.execute("SELECT 1 FROM users WHERE id=?", (cand,)).fetchone():
        cand = f"{base}-{i}"
        i += 1
    return cand


def _sha256(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def open_auth():
    global _auth_db, _login, _oauth, _accounts
    os.makedirs(DATA, exist_ok=True)
    os.makedirs(USERS_DIR, exist_ok=True)
    if not os.path.exists(AUTH_DB_PATH):  # a new one: only for the user JobRat runs as, since it holds the authenticator secrets
        with contextlib.suppress(OSError):
            os.chmod(DATA, 0o700)
    migrating = os.path.exists(LEGACY_DB_PATH) and not os.path.exists(AUTH_DB_PATH)
    if migrating and not OWNER_EMAIL:
        raise RuntimeError("Legacy data/jobs.db found without auth.db; set OWNER_EMAIL to migrate.")
    _auth_db = sqlite3.connect(AUTH_DB_PATH, check_same_thread=False, isolation_level=None)
    _auth_db.row_factory = sqlite3.Row
    _auth_db.execute("PRAGMA journal_mode=WAL")
    _auth_db.execute("PRAGMA foreign_keys=ON")
    _auth_db.executescript(AUTH_SCHEMA)
    if "hint" not in [r[1] for r in _auth_db.execute("PRAGMA table_info(tokens)")]:
        _auth_db.execute("ALTER TABLE tokens ADD COLUMN hint TEXT")  # last 4 characters, to tell keys apart
    if migrating:
        _migrate_legacy_owner()
    _seed_users()
    if PASSWORD_LOGIN:
        _login = login.Login(_auth_db, _auth_lock, find_user, get_or_create_user, SIGN_UP)
        _accounts = accounts.Accounts(_auth_db, _auth_lock, _login, mail.send if mail.on and PUBLIC_URL else None, PUBLIC_URL, SIGN_UP, GOOGLE, MAX_ACCOUNTS)
    _oauth = oauth.OAuth(_auth_db, _auth_lock)


def _users_file():
    """data/users.txt: `id = email, email, ...` per line. Every email signs in to that one account."""
    out = []
    try:
        for line in open(os.path.join(DATA, "users.txt")):
            line = line.split("#", 1)[0].strip()
            if "=" in line:
                uid, emails = line.split("=", 1)
                uid = re.sub(r"[^a-z0-9-]+", "-", uid.strip().lower()).strip("-")
                emails = [e.strip().lower() for e in emails.split(",") if "@" in e]
                if uid and emails:
                    out.append((uid, emails))
    except OSError:
        pass
    return out


def _seed_users():
    with _auth_lock:
        ts = now()
        for uid, emails in _users_file():
            marks = ",".join("?" * len(emails))
            # an account that already has one of these emails keeps its id (its data folder is named after it)
            row = _auth_db.execute(f"SELECT id FROM users WHERE id=? OR email IN ({marks}) UNION SELECT user_id FROM user_emails WHERE email IN ({marks})",
                                   (uid, *emails, *emails)).fetchone()
            if row:
                uid = row[0]
            else:
                _auth_db.execute("INSERT INTO users(id,email,created_at) VALUES(?,?,?)", (uid, emails[0], ts))
            for e in emails:
                _auth_db.execute("INSERT OR REPLACE INTO user_emails(email,user_id) VALUES(?,?)", (e, uid))


def _migrate_legacy_owner():
    with _auth_lock:
        ts = now()
        uid = next((u for u, es in _users_file() if OWNER_EMAIL in es), None) or _slug_for(OWNER_EMAIL)
        _auth_db.execute("INSERT INTO users(id,email,created_at,last_seen_at) VALUES(?,?,?,?)", (uid, OWNER_EMAIL, ts, ts))
        udir = os.path.join(USERS_DIR, uid)
        os.makedirs(udir, exist_ok=True)
        for suf in ("", "-wal", "-shm"):
            src = LEGACY_DB_PATH + suf
            if os.path.exists(src):
                shutil.move(src, os.path.join(udir, "jobs.db" + suf))
        try:
            legacy_tok = open(TOKEN_FILE).read().strip()
        except OSError:
            legacy_tok = ""
        if legacy_tok:
            _auth_db.execute("INSERT OR IGNORE INTO tokens(hash,user_id,label,created_at) VALUES(?,?,?,?)",
                             (_sha256(legacy_tok), uid, "claude-code", ts))
        print(f"Migrated legacy jobs.db to user '{uid}' ({OWNER_EMAIL})", flush=True)


def find_user(email):
    with _auth_lock:
        return _auth_db.execute("SELECT u.* FROM user_emails e JOIN users u ON u.id=e.user_id WHERE e.email=?", (email,)).fetchone() \
            or _auth_db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()


def delete_user(uid):
    with _auth_lock:
        _auth_db.execute("DELETE FROM users WHERE id=?", (uid,))  # keys, sessions, links and connected apps go with it
    _user_pool.forget(uid)


def get_or_create_user(email, uid=None):
    email = email.strip().lower()
    with _auth_lock:
        row = find_user(email)
        ts = now()
        if row:
            if row["disabled"]:
                return None
            _auth_db.execute("UPDATE users SET last_seen_at=? WHERE id=?", (ts, row["id"]))
            return dict(row) | {"email": email}
        uid = uid or _slug_for(email)
        _user_pool.welcome(uid)
        _auth_db.execute("INSERT INTO users(id,email,created_at,last_seen_at) VALUES(?,?,?,?)", (uid, email, ts, ts))
        return {"id": uid, "email": email, "created_at": ts, "last_seen_at": ts, "disabled": 0}


def resolve_bearer(token):
    if not token:
        return None
    h = _sha256(token)
    with _auth_lock:
        row = _auth_db.execute(
            "SELECT u.* FROM tokens t JOIN users u ON u.id=t.user_id WHERE t.hash=? AND t.revoked=0 AND u.disabled=0",
            (h,),
        ).fetchone()
        if not row:
            return None
        ts = now()
        _auth_db.execute("UPDATE tokens SET last_used_at=? WHERE hash=?", (ts, h))
        _auth_db.execute("UPDATE users SET last_seen_at=? WHERE id=?", (ts, row["id"]))
        return dict(row)


def list_user_tokens(user_id):
    with _auth_lock:
        rows = _auth_db.execute(
            "SELECT substr(hash,1,8) AS prefix, label, hint, created_at, last_used_at FROM tokens WHERE user_id=? AND revoked=0 ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def create_user_token(user_id, label):
    label = (label or "").strip() or "Token"
    tok = secrets.token_urlsafe(32)
    h = _sha256(tok)
    ts = now()
    with _auth_lock:
        _auth_db.execute("INSERT INTO tokens(hash,user_id,label,created_at,hint) VALUES(?,?,?,?,?)", (h, user_id, label, ts, tok[-4:]))
    return {"token": tok, "prefix": h[:8], "label": label, "hint": tok[-4:], "created_at": ts}


def revoke_user_token(user_id, prefix):
    prefix = (prefix or "").strip().lower()
    if len(prefix) < 8 or not re.fullmatch(r"[0-9a-f]+", prefix):
        raise ValueError("invalid token prefix")
    with _auth_lock:
        cur = _auth_db.execute("UPDATE tokens SET revoked=1 WHERE user_id=? AND hash LIKE ? AND revoked=0", (user_id, prefix + "%"))
        if cur.rowcount == 0:
            raise ValueError("token not found")


def all_user_ids():
    with _auth_lock:
        return [r[0] for r in _auth_db.execute("SELECT id FROM users WHERE disabled=0").fetchall()]


def company_key(name):
    return re.sub(r"[^a-z0-9]+", "-", norm_company(name)).strip("-")


NO_COMPANY = "unknown"  # the key of "Unknown", written when a job has no company: no profile to list, no logo to look for
COMPANY_COLS = ("website", "linkedin", "industry", "size", "hq", "description", "notes")


def sync_companies():
    """One companies row per distinct (normalised) company name in jobs."""
    with lock:
        have = {r[0] for r in db.execute("SELECT key FROM companies")}
        ts = now()
        for (name,) in db.execute("SELECT company FROM jobs GROUP BY company ORDER BY count(*) DESC").fetchall():
            k = company_key(name)
            if k and k not in have:
                have.add(k)
                db.execute("INSERT INTO companies(key,name,created_at,updated_at) VALUES(?,?,?,?)", (k, name, ts, ts))


def list_companies(query=None):
    sync_companies()
    rows = q("""SELECT c.*, count(j.id) AS jobs, coalesce(sum(j.applied),0) AS applied,
      coalesce(sum(j.status='rejected'),0) AS rejected, max(j.applied_at) AS last_applied
      FROM companies c LEFT JOIN jobs j ON ckey(j.company)=c.key GROUP BY c.key ORDER BY jobs DESC, last_applied DESC""")
    rows = [r for r in rows if r["jobs"] and r["key"] != NO_COMPANY]
    reached = _reached_ids()  # as in Stats: a job turned down after its interview still had one
    had = collections.Counter(company_key(j["company"]) for j in q("SELECT id, company FROM jobs") if j["id"] in reached)
    for r in rows:
        r["interviews"] = had[r["key"]]
    if query:
        ql = query.lower()
        rows = [r for r in rows if ql in (r["name"] + " " + (r["industry"] or "") + " " + (r["website"] or "")).lower()]
    return rows


def get_company(name_or_key):
    sync_companies()
    k = name_or_key if q("SELECT 1 FROM companies WHERE key=?", (name_or_key,)) else company_key(name_or_key)
    rows = q("SELECT * FROM companies WHERE key=?", (k,))
    if not rows:
        return None
    c = rows[0]
    c["jobs"] = [j for j in list_all_jobs() if company_key(j["company"]) == k]
    return c


def update_company(name_or_key, a):
    c = get_company(name_or_key)
    if not c:
        raise ValueError(f"no company {name_or_key}")
    cols = {k: v for k, v in a.items() if k in COMPANY_COLS}
    if a.get("appendNote"):
        cols["notes"] = ((c["notes"] or "").rstrip() + "\n\n" + a["appendNote"]).strip()
    if cols:
        cols["updated_at"] = now()
        db.execute(f"UPDATE companies SET {','.join(k + '=?' for k in cols)} WHERE key=?", (*cols.values(), c["key"]))
    if "website" in cols and not DEMO:  # new site: forget the cached logo so the next request fetches it from there. The demo's logos are shared by all visitors
        for ext in (".img", ".none"):
            try:
                os.remove(os.path.join(LOGO_DIR, c["key"] + ext))
            except OSError:
                pass
    return c["key"]


def q(sql, args=()):
    with lock:
        return [dict(r) for r in db.execute(sql, args).fetchall()]


def tx(fn):
    with lock:
        db.execute("BEGIN IMMEDIATE")
        try:
            out = fn()
            db.execute("COMMIT")
            return out
        except Exception:
            db.execute("ROLLBACK")
            raise


# ---------- normalising ----------
LEGAL = re.compile(r"\b(inc|ltd|limited|llc|plc|gmbh|dac|uc|ag|sa|bv|corp|corporation|co|unlimited company)\b\.?", re.I)
KEEP_PARAMS = {"gh_jid", "jk", "currentjobid", "id", "jobid", "job_id", "vjk", "jl"}


def norm_company(s):
    return re.sub(r"[^a-z0-9]+", " ", LEGAL.sub("", (s or "").lower())).strip()


def norm_title(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def canon_url(u):
    if not u:
        return ""
    p = urlsplit(u.strip())
    host = re.sub(r"^(?:job-)?boards(?:\.eu)?\.greenhouse\.io$", "boards.greenhouse.io", p.netloc.lower().removeprefix("www."))
    path = re.sub(r"/(?:application|apply|overview)$", "", p.path.rstrip("/").lower())  # the ad and its form are one job
    keep = [(k, v) for k, v in parse_qsl(p.query) if k.lower() in KEEP_PARAMS]
    return urlunsplit(("https", host, path, urlencode(sorted(keep)), ""))


def job_type(v):
    if not v:
        return None
    v2 = JOB_TYPES.get(v.upper(), v)
    return {"full-time": "Full-time", "part-time": "Part-time", "contract": "Contract"}.get(v2.lower(), v2)


def workplace(v):
    if not v:
        return None
    return WORKPLACES.get(v.upper().replace("-", ""), v.capitalize())


def route_of(job, tags):
    for t in tags:
        if t.startswith("route-"):
            return t[6:]
    src = (job.get("source") or "").lower()
    if src == "linkedin" or src.startswith("linkedin easy apply"):
        return "easy-apply"
    if "recruit" in (job.get("company") or "").lower() or job.get("company") in AGENCIES:
        return "agency"
    return "company-ats"


# Source is free text ("Ashby (via hiring.cafe)", "LinkedIn Easy Apply (job 123)"); group it by where the job was found.
CHANNELS = [("linkedin", "LinkedIn"), ("hiring.cafe", "hiring.cafe"), ("hiringcafe", "hiring.cafe"), ("indeed", "Indeed"),
            ("himalayas", "Himalayas")]
ATS_WORDS = ("company", "career", "site", "greenhouse", "ashby", "lever", "workable", "workday", "smartrecruiters", "bamboohr",
             "rippling", "pinpoint", "teamtailor", "recruitee", "personio", "icims", "successfactors", "cezanne", "dayforce",
             "oracle", "jobvite", "hirehive", ".jobs")


def channel_of(job):
    src = (job.get("source") or "").strip()
    low = src.lower()
    if not low:
        return "Unknown"
    for k, name in CHANNELS:
        if k in low:
            return name
    if "agency" in low or low == "cpl" or ("recruit" in low and "recruitee" not in low) or any(a.lower() in low for a in AGENCIES):
        return "Agency"
    if any(w in low for w in ATS_WORDS):
        return "Company site"
    return src.split(" (")[0]


def cv_of(tags):
    return next((t for t in tags if t.startswith("cv-")), "untagged")


# ---------- jobs ----------
def tags_for(ids):
    out = {i: [] for i in ids}
    if ids:
        for r in q(f"SELECT job_id, tag FROM job_tags WHERE job_id IN ({','.join('?' * len(ids))}) ORDER BY tag", ids):
            out[r["job_id"]].append(r["tag"])
    return out


def job_row(j, tags=None):
    j = dict(j)
    j["tags"] = tags if tags is not None else tags_for([j["id"]])[j["id"]]
    j["route"] = route_of(j, j["tags"])
    j["channel"] = channel_of(j)
    j["cv"] = cv_of(j["tags"])
    j["ghosted"] = is_ghosted(j)
    return j


def is_ghosted(j):
    if j["status"] != "applied" or not j.get("applied_at"):
        return False
    try:
        t = dt.datetime.fromisoformat(j["applied_at"].replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return False
    return (dt.datetime.now(dt.timezone.utc) - t).days >= GHOST_DAYS


def list_all_jobs():
    rows = q("SELECT j.id,j.title,j.company,c.industry AS industry,j.location,j.source,j.url,j.job_type,j.workplace,j.salary,j.status,j.applied,j.applied_at,j.due_at,"
             "j.created_at,j.updated_at,j.created_via,j.cv_version, length(j.notes) AS notes_len "
             "FROM jobs j LEFT JOIN companies c ON c.key=ckey(j.company) ORDER BY coalesce(j.applied_at,j.created_at) DESC")
    t = tags_for([r["id"] for r in rows])
    return [job_row(r, t[r["id"]]) for r in rows]


def get_job(jid):
    rows = q("SELECT j.*, c.industry AS industry FROM jobs j LEFT JOIN companies c ON c.key=ckey(j.company) WHERE j.id=?", (jid,))
    if not rows:
        return None
    j = job_row(rows[0])
    if j["cv"] != "untagged":
        m = q("SELECT rr_id FROM cvs WHERE key=?", (j["cv"],))
        j["cv_rr_id"], j["cv_rr_name"] = rr_link(j["cv"], m[0] if m else {})
        j["rr_url"] = rr_config()[0] or None
    j["stages"] = q("SELECT * FROM stages WHERE job_id=? ORDER BY coalesce(occurred_at,created_at), created_at", (jid,))
    sids = [s["id"] for s in j["stages"]]
    seen = {}
    for r in q("SELECT NULL AS stage_id, 0 AS asked, qu.id, qu.question, qu.answer FROM job_questions jq "
               "JOIN questions qu ON qu.id=jq.question_id WHERE jq.job_id=? ORDER BY qu.created_at DESC", (jid,)):
        seen[r["id"]] = r
    if sids:
        for r in q(f"SELECT sq.stage_id, sq.asked, qu.id, qu.question, qu.answer FROM stage_questions sq JOIN questions qu "
                   f"ON qu.id=sq.question_id WHERE sq.stage_id IN ({','.join('?' * len(sids))}) ORDER BY qu.created_at DESC", sids):
            seen[r["id"]] = r
    j["questions"] = list(seen.values())
    return j


def set_tags(jid, tags):
    db.execute("DELETE FROM job_tags WHERE job_id=?", (jid,))
    for t in dict.fromkeys(x.strip() for x in tags if x and x.strip()):
        db.execute("INSERT OR IGNORE INTO job_tags VALUES(?,?)", (jid, t))


STAGE_COLS = {"type": "type", "occurredAt": "occurred_at", "occurred_at": "occurred_at", "notes": "notes", "outcome": "outcome",
              "format": "format", "durationMins": "duration_mins", "duration_mins": "duration_mins", "location": "location"}
OUTCOMES = ("passed", "failed", "pending", "cancelled")


INTERVIEW_RE = "interview|assessment|screen|call|case study|panel|onsite"  # same list as IV_RE in web/src/lib.js


def _is_bare_interview(r):
    return (r["type"] or "").strip().lower() == "interview" and not any(r[k] for k in ("format", "notes", "location", "duration_mins")) and r["outcome"] in (None, "", "pending")


def add_stage(jid, typ, occurred=None, notes=None, extra=None):
    ts = now()
    check_year(occurred)
    db.execute("UPDATE stages SET is_current=0 WHERE job_id=?", (jid,))
    if re.search(INTERVIEW_RE, typ or "", re.I) and ((typ or "").strip().lower() != "interview" or notes or extra):
        for r in db.execute("SELECT * FROM stages WHERE job_id=? ORDER BY created_at DESC", (jid,)).fetchall():
            if _is_bare_interview(r):
                db.execute("UPDATE stages SET type=?, occurred_at=?, is_current=1, notes=?, updated_at=? WHERE id=?",
                           (typ, occurred or ts, notes, ts, r["id"]))
                if extra:
                    update_stage(r["id"], extra)
                return r["id"]
    sid = str(uuid.uuid4())
    db.execute("INSERT INTO stages(id,job_id,type,occurred_at,is_current,notes,created_at,updated_at) VALUES(?,?,?,?,1,?,?,?)",
               (sid, jid, typ, occurred or ts, notes, ts, ts))
    if extra:
        update_stage(sid, extra)
    return sid


def update_stage(sid, a):
    if not db.execute("SELECT 1 FROM stages WHERE id=?", (sid,)).fetchone():
        raise ValueError(f"no stage with id {sid}")
    cols = {STAGE_COLS[k]: v for k, v in a.items() if k in STAGE_COLS}
    check_year(cols.get("occurred_at"))
    if cols.get("outcome") and cols["outcome"] not in OUTCOMES:
        raise ValueError(f"outcome must be one of {', '.join(OUTCOMES)}")
    if cols:
        cols["updated_at"] = now()
        db.execute(f"UPDATE stages SET {','.join(c + '=?' for c in cols)} WHERE id=?", (*cols.values(), sid))


def interviews():
    rows = q("SELECT s.*, j.title, j.company, j.status FROM stages s JOIN jobs j ON j.id=s.job_id ORDER BY coalesce(s.occurred_at, s.created_at) DESC")
    ivs = [r for r in rows if re.search(INTERVIEW_RE, r["type"], re.I)]
    detailed = {r["job_id"] for r in ivs if not _is_bare_interview(r)}
    return [r for r in ivs if not (_is_bare_interview(r) and r["job_id"] in detailed)]


def _stage_kind(typ):
    low = (typ or "").lower()
    if re.search(INTERVIEW_RE, low, re.I):
        return "interview"
    if low == "applied":
        return "applied"
    if low == "rejected":
        return "rejected"
    if low.startswith("offer"):
        return "offer"
    return "other"


def history(limit=1000):
    rows = q("SELECT s.*, j.title, j.company, j.status FROM stages s JOIN jobs j ON j.id=s.job_id "
             "ORDER BY coalesce(s.occurred_at, s.created_at) DESC, s.created_at DESC LIMIT ?", (limit,))
    for r in rows:
        r["kind"] = _stage_kind(r["type"])
    return rows


CV_COLS = ("label", "target_role", "url", "rr_id", "notes")


def kv_get(key, default=""):
    rows = q("SELECT value FROM kv WHERE key=?", (key,))
    return rows[0]["value"] if rows else default


def kv_set(key, value):
    db.execute("INSERT OR REPLACE INTO kv(key,value) VALUES(?,?)", (key, value))


def kv_del(key):
    db.execute("DELETE FROM kv WHERE key=?", (key,))


# ---------- Reactive Resume integration ----------
def rr_config():
    return (kv_get("rr_url").strip().rstrip("/"), kv_get("rr_key").strip(),
            kv_get("rr_cf_id").strip(), kv_get("rr_cf_secret").strip())


def _several():
    """More than one account: what one person types must not open the server's network to them."""
    if OPEN:
        return True
    with _auth_lock:
        return _auth_db is not None and _auth_db.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 1


def _rr_opener(url):
    """For a server with several accounts. A Reactive Resume on the home network is fine, but only at the address typed:
    it can't send JobRat on to another machine there."""
    p = urlsplit(url)
    infos = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80), type=socket.SOCK_STREAM)
    if OPEN or all(_public(i[4][0]) for i in infos):
        return _safe_opener

    def connect(address, timeout=15, source_address=None):  # the addresses looked up above, so a second lookup can't swap them
        for n, i in enumerate(infos, 1):
            try:
                return socket.create_connection((i[4][0], address[1]), timeout, source_address)
            except OSError:
                if n == len(infos):
                    raise

    def pinned(kind):
        def make(*a, **k):
            c = kind(*a, **k)
            c._create_connection = connect
            return c
        return make

    class SameHost(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            to = urlsplit(newurl)
            if to.scheme not in ("http", "https") or to.hostname != p.hostname:
                raise ValueError(f"Reactive Resume moved JobRat to {to.scheme}://{to.netloc}. Enter that address in Settings instead")
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    class Http(urllib.request.HTTPHandler):
        def http_open(self, req):
            return self.do_open(pinned(http.client.HTTPConnection), req)

    class Https(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(pinned(http.client.HTTPSConnection), req, context=_fetch_tls)
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), SameHost, Http, Https)


def _rr_urlopen(url, headers, timeout=15, opener=None):
    if urlsplit(url).scheme not in ("http", "https"):  # urllib would open file:// too
        raise ValueError("The Reactive Resume address must start with http:// or https://")
    req = urllib.request.Request(url, headers=headers)
    # on a server open to anyone, an address typed by a user must not reach the server's own network
    ctx = ssl.create_default_context() if url.startswith("https://") else None
    opener = opener or (_rr_opener(url) if _several() else None)
    with opener.open(req, timeout=timeout) if opener else urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        return r.geturl(), r.headers.get_content_type(), r.read(10 * 1024 * 1024)


def _rr_headers(key=None, cf_id="", cf_secret="", accept="application/json"):
    h = {"Accept": accept, "User-Agent": "jobrat"}
    if key:
        h["x-api-key"] = key
    if cf_id and cf_secret:
        h["CF-Access-Client-Id"] = cf_id
        h["CF-Access-Client-Secret"] = cf_secret
    return h


def _rr_req(base, key, path, cf_id="", cf_secret="", accept="application/json"):
    if not base or not key:
        raise ValueError("Reactive Resume is not configured")
    if "?" in base or "#" in base:
        raise ValueError("Enter only the address of Reactive Resume, such as https://resume.example.com")
    try:
        final, ct, raw = _rr_urlopen(base.rstrip("/") + path, _rr_headers(key, cf_id, cf_secret, accept))
    except urllib.error.HTTPError:
        raise
    except OSError:
        raise ValueError("Reactive Resume did not answer. Check that it is running and that its address in Settings is right") from None
    if "cloudflareaccess.com" in final or (accept == "application/json" and ct.startswith("text/html")):
        raise ValueError("Blocked by Cloudflare Access — add CF-Access-Client-Id and Secret (Service Token)")
    return ct, raw


def rr_list_resumes(base=None, key=None, cf_id=None, cf_secret=None):
    if base is None or key is None:
        base, key, cf_id, cf_secret = rr_config()
    if not base or not key:
        return []
    last_err = None
    for path in ("/api/openapi/resumes", "/api/openapi/documents"):
        try:
            _, raw = _rr_req(base, key, path, cf_id or "", cf_secret or "")
            data = json.loads(raw.decode("utf-8"))
            items = data if isinstance(data, list) else (data.get("data") or data.get("items") or data.get("resumes") or [])
            out = []
            for it in items:
                if not isinstance(it, dict) or not it.get("id"):
                    continue
                out.append({
                    "id": str(it["id"]),
                    "name": it.get("name") or it.get("title") or it.get("slug") or str(it["id"]),
                    "slug": it.get("slug") or "",
                    "updatedAt": it.get("updatedAt") or it.get("updated_at") or "",
                })
            return out
        except urllib.error.HTTPError as e:
            last_err = f"HTTP {e.code} on {path}"
            if e.code != 404:
                raise ValueError(f"Reactive Resume returned {e.code}") from e
        except ValueError:
            raise
        except Exception as e:
            raise ValueError(f"Reactive Resume request failed: {e}") from e
    raise ValueError(last_err or "Reactive Resume endpoint not found")


_rr_cache = {}


def rr_key(name):
    """CV tag for a Reactive Resume name: "CV AI Automation" -> "cv-ai-automation". Tags and resume names must match."""
    s = re.sub(r"^cv(?=[\s_-])[\s_-]*", "", (name or "").strip(), flags=re.I)
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return "cv-" + s if s else None


def rr_by_key():
    """{cv tag: resume} from Reactive Resume, cached 5 minutes; {} if not configured or unreachable."""
    cfg = rr_config()
    if not cfg[0] or not cfg[1]:
        return {}
    hit = _rr_cache.get(cfg)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    try:
        out = {k: r for r in rr_list_resumes(*cfg) if (k := rr_key(r["name"]))}
    except Exception:
        _rr_cache[cfg] = (time.time(), hit[1] if hit else {})
        return _rr_cache[cfg][1]
    _rr_cache[cfg] = (time.time(), out)
    return out


def rr_link(key, m):
    """The resume linked to a CV tag: an explicit rr_id wins, else the resume whose name matches the tag."""
    rr = rr_by_key()
    if m.get("rr_id"):
        name = next((r["name"] for r in rr.values() if r["id"] == m["rr_id"]), None)
        return m["rr_id"], name
    r = rr.get(key)
    return (r["id"], r["name"]) if r else (None, None)


def rr_version_for(cv_key):
    """Return the linked Reactive Resume's updatedAt date (YYYY-MM-DD), or None if unlinked."""
    if not cv_key or cv_key == "untagged":
        return None
    rows = q("SELECT rr_id FROM cvs WHERE key=?", (cv_key,))
    rid, _ = rr_link(cv_key, rows[0] if rows else {})
    if not rid:
        return None
    r = next((x for x in rr_by_key().values() if x["id"] == rid), None)
    upd = (r or {}).get("updatedAt") or ""
    return upd[:10] if len(upd) >= 10 else None


def _file_name(s):
    return re.sub(r"[^A-Za-z0-9._ -]+", "-", s)


def _snap_dir(cv_key):
    uid = current_user_id()
    safe_k = re.sub(r"[^a-z0-9_-]+", "-", (cv_key or "").lower()).strip("-") or "cv"
    return os.path.join(USERS_DIR, uid, "cv_snapshots", safe_k)


def list_cv_snapshots(cv_key):
    d = _snap_dir(cv_key)
    if not os.path.isdir(d):
        return []
    return sorted((f[:-4] for f in os.listdir(d) if f.endswith(".pdf")), reverse=True)


def save_cv_snapshot(cv_key, ver=None):
    rows = q("SELECT rr_id FROM cvs WHERE key=?", (cv_key,))
    rid, _ = rr_link(cv_key, rows[0] if rows else {})
    if not rid:
        raise ValueError("no Reactive Resume linked to this CV")
    ver = re.sub(r"[^a-zA-Z0-9._-]+", "-", (ver or rr_version_for(cv_key) or dt.date.today().isoformat()).strip()).strip("-")
    pdf = rr_get_pdf(rid)
    d = _snap_dir(cv_key)
    if OPEN and sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(os.path.join(USERS_DIR, current_user_id())) for f in fs) > ACCOUNT_MB << 20:
        raise ValueError(f"Your account is full ({ACCOUNT_MB} MB)")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, ver + ".pdf"), "wb") as f:
        f.write(pdf)
    return ver


def _rr_id(v):
    """Goes into an address, so it may hold nothing that leads elsewhere."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", str(v)):
        raise ValueError("That isn't the id of a CV in Reactive Resume")
    return v


def rr_get_resume(rr_id):
    base, key, cf_id, cf_secret = rr_config()
    if not base or not key or not rr_id:
        return None
    _rr_id(rr_id)
    _, raw = _rr_req(base, key, f"/api/openapi/resumes/{rr_id}", cf_id, cf_secret)
    return json.loads(raw.decode("utf-8"))


def rr_get_pdf(rr_id):
    base, key, cf_id, cf_secret = rr_config()
    if not base or not key or not rr_id:
        raise ValueError("Reactive Resume not linked")
    _rr_id(rr_id)
    for path in (f"/api/openapi/resumes/{rr_id}/pdf", f"/api/openapi/resumes/{rr_id}/exports/pdf"):
        try:
            ct, raw = _rr_req(base, key, path, cf_id, cf_secret, accept="application/pdf, application/json")
            if ct == "application/pdf" or raw[:4] == b"%PDF":
                return raw
            if ct == "application/json":
                obj = json.loads(raw.decode("utf-8"))
                pdf_url = obj.get("url") or (obj.get("data") or {}).get("url")
                if pdf_url:
                    own = urlsplit(pdf_url)[:2] == urlsplit(base)[:2]  # the Cloudflare keys are only for the user's own address
                    # an address its answer names, not one the person typed: with several accounts it must be public
                    only = {"opener": _safe_opener} if not own and _several() else {}
                    _, _, pdf = _rr_urlopen(pdf_url, _rr_headers(cf_id=own and cf_id, cf_secret=own and cf_secret, accept="application/pdf"), **only)
                    if b"%PDF" not in pdf[:1024]:
                        raise ValueError("Reactive Resume did not send a PDF")
                    return pdf
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise ValueError(f"Reactive Resume PDF export failed (HTTP {e.code})") from e
    raise ValueError("Reactive Resume PDF export endpoint not available on this instance")


def _reached_ids():
    """Jobs with an interview-type stage (same test as the Interviews page) or an offer."""
    return {r["job_id"] for r in q("SELECT DISTINCT job_id, type FROM stages") if re.search(INTERVIEW_RE, r["type"] or "", re.I) or (r["type"] or "").lower().startswith("offer")}


def _bump(d, key, j, reached):
    r = d.setdefault(key, {"applied": 0, "interview": 0, "rejected": 0, "waiting": 0, "ghosted": 0})
    r["applied"] += 1
    r["interview"] += j["id"] in reached
    r["rejected"] += j["status"] == "rejected"
    r["waiting"] += j["status"] == "applied" and not j["ghosted"]
    r["ghosted"] += j["ghosted"]


def list_cvs():
    jobs = list_all_jobs()
    reached = _reached_ids()
    meta = {r["key"]: r for r in q("SELECT * FROM cvs")}
    agg = {}
    for k in list(meta) + list(rr_by_key()):
        agg[k] = {"key": k, "jobs": 0, "applied": 0, "interview": 0, "rejected": 0, "waiting": 0, "ghosted": 0, "last_applied": None}
    for j in jobs:
        k = j["cv"]
        r = agg.setdefault(k, {"key": k, "jobs": 0, "applied": 0, "interview": 0, "rejected": 0, "waiting": 0, "ghosted": 0, "last_applied": None})
        r["jobs"] += 1
        if j["applied"]:
            r["applied"] += 1
            r["interview"] += j["id"] in reached
            r["rejected"] += j["status"] == "rejected"
            r["waiting"] += j["status"] == "applied" and not j["ghosted"]
            r["ghosted"] += j["ghosted"]
            if j["applied_at"] and (not r["last_applied"] or j["applied_at"] > r["last_applied"]):
                r["last_applied"] = j["applied_at"]
    out = []
    for k, r in agg.items():
        m = meta.get(k) or {}
        rid, rname = rr_link(k, m) if k != "untagged" else (None, None)
        out.append({**r, "label": m.get("label"), "target_role": m.get("target_role"), "url": m.get("url"), "rr_id": rid, "rr_name": rname, "notes": m.get("notes") or ""})
    out.sort(key=lambda r: (r["applied"], r["jobs"], r["last_applied"] or ""), reverse=True)
    return out


def get_cv(key, include_content=False):
    key = (key or "").strip()
    if not key:
        return None
    all_jobs = [j for j in list_all_jobs() if j["cv"] == key]
    rows = q("SELECT * FROM cvs WHERE key=?", (key,))
    m = rows[0] if rows else {}
    rid, rname = rr_link(key, m)
    if not all_jobs and not rows and not rid:
        return None
    reached = _reached_ids()
    by_route, by_source, by_version = {}, {}, {}
    applied = interview = rejected = waiting = ghosted = 0
    last_applied = None
    for j in all_jobs:
        if not j["applied"]:
            continue
        applied += 1
        interview += j["id"] in reached
        rejected += j["status"] == "rejected"
        waiting += j["status"] == "applied" and not j["ghosted"]
        ghosted += j["ghosted"]
        if j["applied_at"] and (not last_applied or j["applied_at"] > last_applied):
            last_applied = j["applied_at"]
        _bump(by_route, j["route"], j, reached)
        _bump(by_source, j["channel"], j, reached)
        _bump(by_version, j.get("cv_version") or "unversioned", j, reached)
    out = {
        "key": key, "label": m.get("label"), "target_role": m.get("target_role"), "url": m.get("url"), "rr_id": rid, "rr_name": rname, "notes": m.get("notes") or "",
        "rr_updated_at": rr_version_for(key), "snapshots": list_cv_snapshots(key),
        "jobsCount": len(all_jobs), "applied": applied, "interview": interview, "rejected": rejected,
        "waiting": waiting, "ghosted": ghosted, "last_applied": last_applied,
        "byVersion": by_version, "byRoute": by_route, "bySource": by_source, "jobs": all_jobs,
    }
    if include_content and rid:
        try:
            out["resume"] = rr_get_resume(rid)
        except Exception as e:
            out["resumeError"] = str(e)
    return out


def update_cv(key, a):
    key = (key or "").strip()
    if not key:
        raise ValueError("cv key is required")
    ts = now()
    row = db.execute("SELECT * FROM cvs WHERE key=?", (key,)).fetchone()
    if not row:
        db.execute("INSERT INTO cvs(key,created_at,updated_at) VALUES(?,?,?)", (key, ts, ts))
        cur_notes = ""
    else:
        cur_notes = row["notes"] or ""
    cols = {k: v for k, v in a.items() if k in CV_COLS}
    if a.get("appendNote"):
        cols["notes"] = (cur_notes.rstrip() + "\n\n" + a["appendNote"]).strip()
    if cols:
        cols["updated_at"] = ts
        db.execute(f"UPDATE cvs SET {','.join(k + '=?' for k in cols)} WHERE key=?", (*cols.values(), key))
    return key


FIELD_MAP = {"jobTitle": "title", "title": "title", "company": "company", "location": "location", "source": "source",
             "jobUrl": "url", "url": "url", "jobDescription": "description", "description": "description",
             "jobType": "job_type", "job_type": "job_type", "workplaceType": "workplace", "workplace": "workplace",
             "salaryRange": "salary", "salary": "salary", "applied": "applied", "appliedDate": "applied_at",
             "applied_at": "applied_at", "dueDate": "due_at", "due_at": "due_at", "notes": "notes",
             "cvVersion": "cv_version", "cv_version": "cv_version"}


def check_year(v):
    """A slip such as 0026 for 2026 must not be saved."""
    m = re.match(r"(\d+)-", v) if isinstance(v, str) else None
    if m and not 1990 <= int(m[1]) <= 2100:
        raise ValueError(f"The year {m[1]} can't be right. Check the date")
    return v


def apply_fields(jid, args, allow_status=True):
    sets = {}
    for k, v in args.items():
        col = FIELD_MAP.get(k)
        if not col:
            continue
        if col == "job_type":
            v = job_type(v)
        elif col == "workplace":
            v = workplace(v)
        elif col == "applied":
            v = 1 if v else 0
        elif col in ("applied_at", "due_at"):
            check_year(v)
        elif col in ("title", "company") and not (v or "").strip():
            raise ValueError(f"{k} cannot be empty")
        sets[col] = v
    if sets:
        sets["updated_at"] = now()
        db.execute(f"UPDATE jobs SET {','.join(c + '=?' for c in sets)} WHERE id=?", (*sets.values(), jid))
    if "tags" in args and args["tags"] is not None:
        set_tags(jid, args["tags"])
        if "cv_version" not in sets:
            cur_ver = db.execute("SELECT cv_version FROM jobs WHERE id=?", (jid,)).fetchone()["cv_version"]
            if not cur_ver:
                v = rr_version_for(cv_of(args["tags"]))
                if v:
                    db.execute("UPDATE jobs SET cv_version=? WHERE id=?", (v, jid))
    if allow_status and args.get("status"):
        change_status(jid, args["status"], args.get("appliedDate"))
    elif allow_status and sets.get("applied_at"):  # a date applied on a job in Review: it was sent
        if db.execute("SELECT status FROM jobs WHERE id=?", (jid,)).fetchone()["status"] in ("new", "draft"):
            change_status(jid, "applied", sets["applied_at"])


def change_status(jid, status, applied_at=None):
    status = status.lower()
    if status not in STATUSES:
        raise ValueError(f"unknown status {status}; use one of {', '.join(STATUSES)}")
    cur = db.execute("SELECT status, applied, applied_at FROM jobs WHERE id=?", (jid,)).fetchone()
    if cur["status"] == status:
        return
    ts = now()
    db.execute("UPDATE jobs SET status=?, updated_at=? WHERE id=?", (status, ts, jid))
    if status == "applied" and not cur["applied"]:
        applied_at = cur["applied_at"] or applied_at or _undone_date(jid) or ts
        db.execute("UPDATE jobs SET applied=1, applied_at=? WHERE id=?", (applied_at, jid))
    elif status in SENT:
        db.execute("UPDATE jobs SET applied=1 WHERE id=?", (jid,))  # the date stays as it was, or empty: nobody gave one
    elif status in ("new", "draft"):
        db.execute("UPDATE jobs SET applied=0, applied_at=NULL WHERE id=?", (jid,))
    add_stage(jid, STATUS_LABEL[status], applied_at if status == "applied" else None)


def _undone_date(jid):
    """Moved to Review by mistake and back again within a day: the date it was first applied."""
    day_ago = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).isoformat()
    if db.execute("SELECT 1 FROM stages WHERE job_id=? AND type IN ('New','Draft') AND created_at>?", (jid, day_ago)).fetchone():
        row = db.execute("SELECT occurred_at FROM stages WHERE job_id=? AND type='Applied' ORDER BY created_at DESC", (jid,)).fetchone()
        return row and row["occurred_at"]


def find_matches(url=None, company=None, title=None, location=None, window_days=None):
    out, seen = [], set()
    if url:
        cu = canon_url(url)
        for r in q("SELECT id,url FROM jobs WHERE url IS NOT NULL AND url<>''"):
            if canon_url(r["url"]) == cu:
                out.append(r["id"]); seen.add(r["id"])
    if company and title:
        nc, nt = norm_company(company), norm_title(title)
        cutoff = None
        if window_days:
            cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=window_days)).isoformat()
        for r in q("SELECT id,company,title,location,created_at FROM jobs"):
            if r["id"] in seen or norm_company(r["company"]) != nc or norm_title(r["title"]) != nt:
                continue
            if location and r["location"] and location.lower().split(",")[0].strip() not in r["location"].lower():
                continue
            if cutoff and r["created_at"] < cutoff:
                continue
            out.append(r["id"]); seen.add(r["id"])
    return out


def brief(jid):
    j = q("SELECT id,title,company,location,status,url,applied,applied_at,created_at,source FROM jobs WHERE id=?", (jid,))[0]
    j["tags"] = tags_for([jid])[jid]
    return j


def create_job(args, via="web"):
    ts = now()
    jid = str(uuid.uuid4())
    status = (args.get("status") or "draft").lower()
    if status not in STATUSES:
        raise ValueError(f"unknown status {status}")
    given = check_year(args.get("appliedDate") or args.get("applied_at")) or None
    applied = bool(args.get("applied")) or status in SENT or bool(given and status not in ("new", "draft"))
    # today only for a job marked applied here and now; otherwise a missing date stays missing
    applied_at = given or (ts if applied and via != "import" and status in ("new", "draft", "applied") else None)
    company = args.get("company") or "Unknown"
    db.execute("INSERT INTO jobs(id,title,company,status,applied,applied_at,created_at,updated_at,created_via) "
               "VALUES(?,?,?,?,?,?,?,?,?)", (jid, args.get("jobTitle") or args.get("title") or "Untitled",
                                              company, status, int(applied), applied_at, ts, ts, via))
    rest = {k: v for k, v in args.items() if k not in ("status", "applied", "appliedDate", "applied_at")}
    apply_fields(jid, rest, allow_status=False)
    if applied_at and status != "applied":
        add_stage(jid, "Applied", applied_at)
    sid = add_stage(jid, STATUS_LABEL[status], applied_at if status == "applied" else None)
    if via == "import" and not (status == "applied" and applied_at):  # the file doesn't say when this happened
        db.execute("UPDATE stages SET occurred_at=NULL WHERE id=?", (sid,))
    uid = current_user_id()
    if uid and company != "Unknown":
        _want_logo(uid, company)
    return jid


# ---------- questions ----------
def q_tags(ids):
    out = {i: [] for i in ids}
    if ids:
        for r in q(f"SELECT question_id, tag FROM question_tags WHERE question_id IN ({','.join('?' * len(ids))})", ids):
            out[r["question_id"]].append(r["tag"])
    return out


def list_questions():
    rows = q("SELECT * FROM questions ORDER BY created_at DESC")
    t = q_tags([r["id"] for r in rows])
    for r in rows:
        r["tags"] = t[r["id"]]
    return rows


def words(s):
    return set(re.findall(r"[a-z0-9]+", s.lower())) - {"the", "a", "an", "you", "your", "of", "to", "and", "in", "how", "what", "do", "is", "for", "with", "why", "me", "about"}


def add_question(a, via="mcp"):
    text = (a.get("question") or "").strip()
    if len(text) < 5:
        raise ValueError("question must be at least 5 characters")
    m = a.get("mergeInto")
    if m:
        row = db.execute("SELECT answer FROM questions WHERE id=?", (m["questionId"],)).fetchone()
        if not row:
            raise ValueError("mergeInto.questionId not found")
        ans = a.get("answer") or ""
        new = ans if m["mode"] == "replace" else ((row["answer"] or "") + "\n\n" + ans).strip()
        db.execute("UPDATE questions SET answer=?, updated_at=? WHERE id=?", (new, now(), m["questionId"]))
        return {"result": "merged", "questionId": m["questionId"], "mode": m["mode"]}
    norm = " ".join(sorted(words(text)))
    skip = set(a.get("notSameAs") or [])
    similar = []
    for r in db.execute("SELECT id, question FROM questions").fetchall():
        w = words(r["question"])
        if " ".join(sorted(w)) == norm:
            return {"result": "duplicate", "questionId": r["id"], "question": r["question"]}
        if r["id"] in skip:
            continue
        mine = words(text)
        if mine and w and len(mine & w) / len(mine | w) >= 0.6:
            similar.append({"id": r["id"], "question": r["question"]})
    if similar:
        return {"result": "similar", "similar": similar,
                "next": "Ask the user. Re-call with mergeInto {questionId, mode} to merge, or notSameAs [ids] to save as new."}
    ts = now()
    qid = str(uuid.uuid4())
    db.execute("INSERT INTO questions VALUES(?,?,?,?,?,?)", (qid, text, a.get("answer"), ts, ts, via))
    for t in (a.get("tags") or [])[:5]:
        db.execute("INSERT OR IGNORE INTO question_tags VALUES(?,?)", (qid, t.strip()))
    return {"result": "created", "questionId": qid}


# ---------- cover-letter snippets ----------
def list_snippets(tag=None):
    rows = q("SELECT * FROM snippets ORDER BY title COLLATE NOCASE")
    t = {r["id"]: [] for r in rows}
    for r in q("SELECT snippet_id, tag FROM snippet_tags ORDER BY tag"):
        t.setdefault(r["snippet_id"], []).append(r["tag"])
    for r in rows:
        r["tags"] = t[r["id"]]
    if tag:
        rows = [r for r in rows if tag.strip().lower() in (x.lower() for x in r["tags"])]
    return rows


def get_snippet(sid):
    return next((r for r in list_snippets() if r["id"] == sid), None)


def _snippet_tags(sid, tags):
    db.execute("DELETE FROM snippet_tags WHERE snippet_id=?", (sid,))
    for t in tags or []:
        if t.strip():
            db.execute("INSERT OR IGNORE INTO snippet_tags VALUES(?,?)", (sid, t.strip().lower()))


def add_snippet(a, via="mcp"):
    title = (a.get("title") or "").strip()
    if not title:
        raise ValueError("title is required")
    ts, sid = now(), str(uuid.uuid4())
    db.execute("INSERT INTO snippets VALUES(?,?,?,?,?,?)", (sid, title, a.get("body") or "", ts, ts, via))
    _snippet_tags(sid, a.get("tags"))
    return {"result": "created", "snippetId": sid}


def update_snippet(sid, a):
    if not db.execute("SELECT 1 FROM snippets WHERE id=?", (sid,)).fetchone():
        raise ValueError(f"no snippet with id {sid}")
    cols = {k: a[k] for k in ("title", "body") if a.get(k) is not None}
    if "title" in cols and not cols["title"].strip():
        raise ValueError("title cannot be empty")
    if cols or a.get("tags") is not None:
        cols["updated_at"] = now()
        db.execute(f"UPDATE snippets SET {','.join(c + '=?' for c in cols)} WHERE id=?", (*cols.values(), sid))
    if a.get("tags") is not None:
        _snippet_tags(sid, a["tags"])
    return {"result": "updated", "snippetId": sid}


# ---------- stats ----------
def by_day(jobs, days=30):
    """Applications per calendar day (in the container's TZ), last `days` days, zero-filled."""
    today = dt.date.today()
    out = {(today - dt.timedelta(days=i)).isoformat(): 0 for i in range(days - 1, -1, -1)}
    for j in jobs:
        if j["applied"] and j["applied_at"]:
            try:
                d = dt.datetime.fromisoformat(j["applied_at"].replace("Z", "+00:00")).astimezone().date().isoformat()
            except (ValueError, OverflowError):
                d = j["applied_at"][:10]
            if d in out:
                out[d] += 1
    return out


def stats():
    jobs = list_all_jobs()
    reached = _reached_ids()
    by_status, by_route, by_cv, by_channel, by_industry, by_month, by_week = {}, {}, {}, {}, {}, {}, {}

    def bump(d, key, j):
        r = d.setdefault(key, {"applied": 0, "interview": 0, "rejected": 0, "waiting": 0, "ghosted": 0})
        r["applied"] += 1
        r["interview"] += j["id"] in reached
        r["rejected"] += j["status"] == "rejected"
        r["waiting"] += j["status"] == "applied" and not j["ghosted"]
        r["ghosted"] += j["ghosted"]

    for j in jobs:
        by_status[j["status"]] = by_status.get(j["status"], 0) + 1
        if not j["applied"]:
            continue
        bump(by_route, j["route"], j)
        bump(by_cv, j["cv"], j)
        bump(by_channel, j["channel"], j)
        bump(by_industry, j.get("industry") or "Uncategorised", j)
        if j["applied_at"]:
            try:
                d = dt.date.fromisoformat(j["applied_at"][:10])
            except ValueError:
                continue
            if not 1990 <= d.year <= 2100:  # saved before years were checked
                continue
            bump(by_month, f"{d.year:04d}-{d.month:02d}", j)
            wk = (d - dt.timedelta(days=d.weekday())).isoformat()
            by_week[wk] = by_week.get(wk, 0) + 1
    if by_month:
        y, m = (int(x) for x in min(by_month).split("-"))
        end_y, end_m = (int(x) for x in max(by_month).split("-"))
        while (y, m) <= (end_y, end_m):
            by_month.setdefault(f"{y:04d}-{m:02d}", {"applied": 0, "interview": 0, "rejected": 0, "waiting": 0, "ghosted": 0})
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return {"total": len(jobs), "applied": sum(j["applied"] for j in jobs), "interviewed": len(reached),
            "ghosted": sum(j["ghosted"] for j in jobs), "byStatus": by_status, "byRoute": by_route, "byCv": by_cv,
            "bySource": by_channel, "byIndustry": by_industry, "byMonth": dict(sorted(by_month.items())),
            "byWeek": dict(sorted(by_week.items())), "byDay": by_day(jobs)}


def export_json():
    rows = q("SELECT * FROM jobs ORDER BY coalesce(applied_at,created_at) DESC")
    t = tags_for([r["id"] for r in rows])
    stages_by_job, asked, linked = (collections.defaultdict(list) for _ in range(3))
    for x in q("SELECT * FROM stage_questions"):
        asked[x["stage_id"]].append({"id": x["question_id"], "asked": x["asked"]})
    for x in q("SELECT * FROM job_questions"):
        linked[x["job_id"]].append(x["question_id"])
    for s in q("SELECT * FROM stages ORDER BY coalesce(occurred_at,created_at), created_at"):
        s["questions"] = asked[s["id"]]
        stages_by_job[s["job_id"]].append(s)
    jobs = []
    for r in rows:
        j = job_row(r, t[r["id"]])
        j["stages"], j["questions"] = stages_by_job[j["id"]], linked[j["id"]]
        jobs.append(j)
    own = {c["key"]: c["rr_id"] for c in q("SELECT key, rr_id FROM cvs")}  # not the ones matched by name
    return {
        "exportedAt": now(),
        "jobs": jobs,
        "companies": q("SELECT * FROM companies ORDER BY name"),
        "cvs": [{**c, "rr_id": own.get(c["key"])} for c in list_cvs()],
        "questions": list_questions(),
        "snippets": list_snippets(),
        "savedSearches": json.loads(kv_get("saved_searches", "[]")),
    }


class _Preview(Exception):
    pass


FILE_JOB_COLS = ("id", "title", "company", "location", "source", "url", "description", "job_type", "workplace", "salary", "status", "applied",
            "applied_at", "due_at", "notes", "created_at", "updated_at", "created_via", "cv_version")
FILE_STAGE_COLS = ("id", "type", "occurred_at", "is_current", "outcome", "notes", "duration_mins", "format", "location", "created_at", "updated_at")


def restore_json(d, dry=True):
    """Puts a file from export_json back. Only adds: what is here already stays as it is, apart from empty company and CV details."""
    if not isinstance(d, dict) or not isinstance(d.get("jobs"), list) or "exportedAt" not in d:
        raise ValueError("This isn't a JobRat download. Choose the JSON file from Download my data")
    damaged, ts, new, companies = ValueError("The file is damaged, so nothing was restored"), now(), collections.Counter(), set()

    def rows(v):
        if not isinstance(v or [], list) or not all(isinstance(r, dict) for r in v or []):
            raise damaged
        return v or []

    def pick(r, cols, **default):
        out = {}
        for c in cols:
            v = r.get(c)
            if v is not None and not isinstance(v, (str, int, float)) or isinstance(v, int) and abs(v) >= 2 ** 63:
                raise damaged
            if c in ("applied", "is_current") and v is not None:
                if isinstance(v, str):
                    raise damaged
                v = int(bool(v))
            out[c] = default.get(c) if v is None else v
        if "id" in cols and not re.fullmatch(r"[\w.:-]{1,100}", str(out["id"] or "")):
            raise damaged
        return out

    def insert(table, r):
        return db.execute(f"INSERT OR IGNORE INTO {table}({','.join(r)}) VALUES({','.join('?' * len(r))})", tuple(r.values())).rowcount == 1

    def tags(table, col, rid, v):
        for t in v if isinstance(v, list) else []:
            if isinstance(t, str) and t.strip():
                insert(table, {col: rid, "tag": t})

    def details(table, key, r, cols, first):
        fresh = insert(table, {**first, "key": key, "created_at": r.get("created_at") or ts, "updated_at": r.get("updated_at") or ts})
        for c, v in pick(r, cols).items():
            if v:
                db.execute(f"UPDATE {table} SET {c}=? WHERE key=? AND coalesce({c},'')=''", (v, key))
        return fresh

    cvs = [r for r in rows(d.get("cvs")) if any(r.get(c) for c in CV_COLS)]  # the rest are only counts

    def save():
        for r in rows(d.get("companies")):
            name = pick(r, ("name", "created_at", "updated_at"))["name"]
            if name and company_key(str(name)):
                new["companies"] += details("companies", company_key(str(name)), r, COMPANY_COLS, {"name": name})
        for r in cvs:
            key = pick(r, ("key", "created_at", "updated_at"))["key"]
            if key and isinstance(key, str):
                new["cvs"] += details("cvs", key, r, CV_COLS, {})
        added = set()
        for table, tag, col, cols, text in (("questions", "question_tags", "question_id", ("answer",), "question"), ("snippets", "snippet_tags", "snippet_id", ("body",), "title")):
            for r in rows(d.get(table)):
                x = pick(r, ("id", text, *cols, "created_at", "updated_at", "created_via"), created_at=ts, updated_at=ts, body="")
                if not x[text]:
                    raise damaged
                if insert(table, x):
                    new[table] += 1
                    added.add(x["id"])
                    tags(tag, col, x["id"], r.get("tags"))
        links = []
        for r in rows(d["jobs"]):
            x = pick(r, FILE_JOB_COLS, title="Untitled", company="Unknown", applied=0, notes="", created_at=ts, updated_at=ts)
            if x["status"] not in STATUSES:
                raise damaged
            fresh = insert("jobs", x)
            if fresh:
                new["jobs"] += 1
                companies.add(x["company"])
                tags("job_tags", "job_id", x["id"], r.get("tags"))
            links += [("job_questions", "jobs", {"job_id": x["id"], "question_id": i}, fresh) for i in r.get("questions") or []]
            for s in rows(r.get("stages")):
                y = pick(s, FILE_STAGE_COLS, type="Applied", is_current=0, created_at=ts, updated_at=ts)
                if fresh:
                    insert("stages", {**y, "job_id": x["id"]})
                links += [("stage_questions", "stages", {"stage_id": y["id"], "question_id": i["id"], "asked": int(bool(i.get("asked")))}, fresh) for i in rows(s.get("questions")) if "id" in i]
        for table, owner, r, fresh in links:
            oid, qid = list(r.values())[:2]
            if not isinstance(qid, str):
                raise damaged
            if (fresh or qid in added) and db.execute(f"SELECT 1 FROM {owner}, questions WHERE {owner}.id=? AND questions.id=?", (oid, qid)).fetchone():
                insert(table, r)
        if dry:
            raise _Preview
    try:
        tx(save)
    except _Preview:
        pass
    kinds = ("jobs", "companies", "cvs", "questions", "snippets")
    if not dry and current_user_id():
        for c in companies - {"Unknown"}:
            _want_logo(current_user_id(), c)
    return {"exportedAt": d["exportedAt"] if isinstance(d["exportedAt"], str) else None,
            "inFile": {k: len(cvs if k == "cvs" else rows(d.get(k))) for k in kinds}, "new": {k: new[k] for k in kinds}}


CSV_COLS = ["id", "title", "company", "status", "applied", "applied_at", "route", "channel", "cv", "cv_version", "source",
            "location", "workplace", "job_type", "salary", "url", "due_at", "tags", "notes", "created_at", "updated_at"]


def _plain(v):
    """A spreadsheet would run a cell that starts like a formula. The quote in front makes it text; import_rows takes it off again."""
    return "'" + v if isinstance(v, str) and re.match(r"[=@\t\r]|[+-]\S", v) else v


def export_csv():
    rows = q("SELECT * FROM jobs ORDER BY coalesce(applied_at,created_at) DESC")
    t = tags_for([r["id"] for r in rows])
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLS)
    for r in rows:
        j = job_row(r, t[r["id"]])
        w.writerow([_plain(", ".join(j["tags"]) if c == "tags" else ("" if j.get(c) is None else j[c])) for c in CSV_COLS])
    return buf.getvalue().encode("utf-8")


# ---------- import: a CSV from a spreadsheet, another tracker or JobRat itself ----------
IMPORT_FIELDS = {"title": "Job title", "company": "Company", "status": "Status", "applied_at": "Date applied",
                 "created_at": "Date saved", "location": "Location", "salary": "Pay", "url": "Link to the ad",
                 "notes": "Notes", "description": "Job ad text", "tags": "Tags", "source": "Found on",
                 "job_type": "Job type", "workplace": "Remote or office"}
IMPORT_NAMES = {  # column names other trackers and people use, without spaces or punctuation
    "title": "jobtitle position jobposition role job jobname positiontitle vacancy",
    "company": "companyname employer organisation organization org",
    "status": "stage list column state applicationstatus",
    "applied_at": "applied dateapplied applieddate appliedon applicationdate dateofapplication",
    "created_at": "datesaved datecreated created createdat saved dateadded added",
    "location": "city place joblocation",
    "salary": "pay compensation salaryrange wage",
    "url": "link joburl joblink posting postingurl jobposting jobpostingurl website",
    "notes": "note comments comment",
    "description": "jobdescription details",
    "tags": "labels",
    "source": "jobboard site foundon",
    "job_type": "jobtype type employmenttype",
    "workplace": "remote workplacetype worktype"}
IMPORT_MAX = 5000


def _key(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def import_rows(text):
    text = (text or "").lstrip("\ufeff")
    if not text.strip():
        raise ValueError("The file is empty")
    if text.startswith("PK"):
        raise ValueError("This is an Excel file. Save it as CSV first, then choose that")
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = [r for r in csv.reader(io.StringIO(text), dialect) if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise ValueError("The file needs a row of column names and at least one job")
    if len(rows) - 1 > IMPORT_MAX:
        raise ValueError(f"The file has {len(rows) - 1} rows. Import at most {IMPORT_MAX} at a time")
    return [c.strip() for c in rows[0]], [[re.sub(r"^'(?=[=@\t\r]|[+-]\S)", "", c) for c in r] for r in rows[1:]]


def import_guess(columns):
    out, taken = [None] * len(columns), set()
    keys = [_key(c) for c in columns]
    for i, k in enumerate(keys):  # exact names first, so JobRat's own export comes back as it went out
        f = next((f for f in IMPORT_FIELDS if _key(f) == k), None)
        if f and f not in taken:
            out[i] = f; taken.add(f)
    for i, k in enumerate(keys):
        if out[i] is None:
            f = next((f for f, names in IMPORT_NAMES.items() if k in names.split() and f not in taken), None)
            if f:
                out[i] = f; taken.add(f)
    return out


def import_status(value, has_date):
    v = (value or "").strip().lower()
    if v.replace(" ", "-") in STATUSES:
        return v.replace(" ", "-")
    for words, status in ((("accept",), "offer-accepted"), (("offer declin", "declined offer"), "offer-declined"),
                          (("offer",), "offer"), (("reject", "not selected", "unsuccessful", "declin", "turned down"), "rejected"),
                          (("interview", "screen", "assessment", "onsite", "on-site", "technical", "final round"), "interview"),
                          (("withdr",), "withdrawn"), (("expire", "closed"), "expired"), (("archiv",), "archived"),
                          (("applying", "draft", "preparing", "in progress"), "draft"), (("appl", "ghost", "no response", "waiting"), "applied"),
                          (("wish", "saved", "bookmark", "interested", "to apply", "todo", "new"), "new")):
        if any(w in v for w in words):
            return status
    return "applied" if has_date else "new"


def import_dates(values, month_first=False):
    """A value that can only be read one way decides, as in 03/25/2024; otherwise the browser's own date order."""
    parts = [m.groups() for m in (re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-]\d{2,4}", v or "") for v in values) if m]
    if any(int(b) > 12 for a, b in parts):
        month_first = True
    elif any(int(a) > 12 for a, b in parts):
        month_first = False
    return lambda v: import_date(v, month_first)


def import_date(v, month_first=False):
    out = _read_date(v, month_first)
    try:
        return check_year(out)
    except ValueError:
        return None


def _read_date(v, month_first):
    v = (v or "").strip()
    if not v:
        return None
    try:
        d = dt.datetime.fromisoformat(v.replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)).isoformat()
    except ValueError:
        pass
    m = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})", v)
    if m:
        a, b, y = (int(x) for x in m.groups())
        day, month = (b, a) if month_first else (a, b)
        try:
            return dt.datetime(y + 2000 if y < 100 else y, month, day, tzinfo=dt.timezone.utc).isoformat()
        except ValueError:
            return None
    for f in ("%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y"):
        try:
            return dt.datetime.strptime(v, f).replace(tzinfo=dt.timezone.utc).isoformat()
        except ValueError:
            continue
    return None


def import_csv(text, fields=None, dry=True, month_first=False):
    columns, rows = import_rows(text)
    fields = fields if fields is not None else import_guess(columns)
    if len(fields) != len(columns) or any(f and f not in IMPORT_FIELDS for f in fields):
        raise ValueError("The column choices don't match the file. Choose the file again")
    col = {f: i for i, f in enumerate(fields) if f}
    cell = lambda r, f: r[col[f]].strip() if f in col and col[f] < len(r) else ""
    date = {f: import_dates([cell(r, f) for r in rows], month_first) for f in ("applied_at", "created_at")}
    jobs, statuses, missing, bad_dates = [], collections.Counter(), 0, 0
    for r in rows:
        title, company = cell(r, "title"), cell(r, "company")
        if not title and not company:
            missing += 1
            continue
        a = {f: cell(r, f) for f in col if f not in ("status", "applied_at", "created_at", "tags")}
        a["title"], a["company"] = title or "Untitled", company or "Unknown"
        for f in ("applied_at", "created_at"):
            raw = cell(r, f)
            a[f] = date[f](raw)
            bad_dates += bool(raw and not a[f])
        raw = cell(r, "status")
        a["status"] = import_status(raw, bool(a["applied_at"]))
        statuses[(raw, a["status"])] += 1
        a["tags"] = [t.strip() for t in re.split(r"[,;]", cell(r, "tags")) if t.strip()]
        jobs.append(a)
    seen, fresh, dupes = set(), [], 0
    for a in jobs:  # already saved, or twice in the file
        k = (canon_url(a["url"]) if a.get("url") else "", norm_company(a["company"]), norm_title(a["title"]))
        if k in seen or find_matches(a.get("url"), a["company"], a["title"]):
            dupes += 1
        else:
            fresh.append(a)
        seen.add(k)
    out = {"columns": [{"name": c, "field": fields[i], "sample": next((r[i].strip()[:80] for r in rows if i < len(r) and r[i].strip()), "")}
                       for i, c in enumerate(columns)],
           "fields": IMPORT_FIELDS, "rows": len(rows), "new": len(fresh), "duplicates": dupes, "skipped": missing, "badDates": bad_dates,
           "statuses": [{"value": v or "(empty)", "status": s, "count": n} for (v, s), n in statuses.most_common()]}
    if dry:
        return out

    def save():
        for a in fresh:
            saved = a.pop("created_at")
            jid = create_job({k: v for k, v in a.items() if v not in ("", None) or k == "applied_at"}, via="import")
            if saved:
                db.execute("UPDATE jobs SET created_at=? WHERE id=?", (saved, jid))
        return len(fresh)
    out["added"] = tx(save)
    return out


# ---------- MCP ----------
STATUS_ENUM = {"type": "string", "enum": STATUSES}
JOB_PROPS = {
    "jobTitle": {"type": "string"}, "company": {"type": "string"},
    "jobDescription": {"type": "string", "description": "Full posting text, not summarised. 'N/A' if none."},
    "jobUrl": {"type": "string"}, "location": {"type": "string"},
    "source": {"type": "string", "description": "Job board or site, e.g. LinkedIn."},
    "jobType": {"type": "string", "description": "Full-time, Part-time or Contract"},
    "workplaceType": {"type": "string", "enum": ["Remote", "Hybrid", "Onsite"]},
    "salaryRange": {"type": "string"}, "status": STATUS_ENUM, "applied": {"type": "boolean"},
    "appliedDate": {"type": "string", "description": "ISO-8601 date-time"},
    "dueDate": {"type": "string", "description": "ISO-8601 date-time"},
    "tags": {"type": "array", "items": {"type": "string"}},
    "cvVersion": {"type": "string", "description": "Optional CV revision label or date (auto-stamped from linked Reactive Resume updatedAt if omitted)."},
    "upsert": {"type": "boolean", "description": "If already saved (same URL, or company+title within 60 days), update it instead; status is kept."},
    "allowDuplicate": {"type": "boolean", "description": "Create even if a match exists."},
}
Q_PROPS = {"question": {"type": "string"}, "answer": {"type": "string"},
           "tags": {"type": "array", "items": {"type": "string"}, "description": "1 to 5 skills or topics"},
           "mergeInto": {"type": "object", "properties": {"questionId": {"type": "string"}, "mode": {"type": "string", "enum": ["append", "replace"]}}, "required": ["questionId", "mode"]},
           "notSameAs": {"type": "array", "items": {"type": "string"}}}
STAGE_PROPS = {"jobId": {"type": "string"}, "type": {"type": "string"}, "occurredAt": {"type": "string"}, "notes": {"type": "string"},
               "format": {"type": "string", "description": "e.g. Video (Microsoft Teams), first round"}, "durationMins": {"type": "integer"},
               "location": {"type": "string", "description": "address or meeting link"}, "outcome": {"type": "string", "enum": list(OUTCOMES)}}
COMPANY_PROPS = {"company": {"type": "string", "description": "company name as on its jobs"}, "website": {"type": "string"}, "linkedin": {"type": "string"},
                 "industry": {"type": "string"}, "size": {"type": "string", "description": "e.g. 51-200"}, "hq": {"type": "string", "description": "headquarters city, country"},
                 "description": {"type": "string"}, "notes": {"type": "string", "description": "replaces the notes"}, "appendNote": {"type": "string", "description": "added to the end of the notes"}}
SNIPPET_PROPS = {"title": {"type": "string"}, "body": {"type": "string", "description": "the paragraph, plain text"},
                 "tags": {"type": "array", "items": {"type": "string"}, "description": "topics, e.g. ai-agents, automation, uat, migration, gap; replaces the set"}}
TOOLS = [
    {"name": "list_snippets", "description": "Cover-letter snippets: reusable paragraphs about the user's real experience, for cover letters and form answers. Optional tag filter. Adapt the wording to each ad; keep the facts.",
     "inputSchema": {"type": "object", "properties": {"tag": {"type": "string"}}}},
    {"name": "get_snippet", "description": "One cover-letter snippet in full.",
     "inputSchema": {"type": "object", "properties": {"snippetId": {"type": "string"}}, "required": ["snippetId"]}},
    {"name": "add_snippet", "description": "Add a cover-letter snippet. Only the user's real experience, in the user's own wording.",
     "inputSchema": {"type": "object", "properties": SNIPPET_PROPS, "required": ["title", "body"]}},
    {"name": "update_snippet", "description": "Change a snippet's title, body or tags. Only supplied fields change; tags replace the set.",
     "inputSchema": {"type": "object", "properties": {"snippetId": {"type": "string"}, **SNIPPET_PROPS}, "required": ["snippetId"]}},
    {"name": "list_companies", "description": "Companies with job counts (jobs, applied, interviews, rejected, last applied) and profile fields. Optional text filter.",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}}},
    {"name": "get_company", "description": "One company's profile (website, LinkedIn, industry, size, HQ, description, notes) and all its jobs.",
     "inputSchema": {"type": "object", "properties": {"company": {"type": "string"}}, "required": ["company"]}},
    {"name": "update_company", "description": "Fill in or change a company's profile. Only the given fields change.",
     "inputSchema": {"type": "object", "properties": COMPANY_PROPS, "required": ["company"]}},
    {"name": "list_cvs", "description": "CV variants (cv-* tags and untagged) with application counts, interview/rejection/ghosted rates, target role and notes.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "get_cv", "description": "One CV variant's profile, conversion breakdown by route and source, and all its jobs. Set includeContent:true to also fetch the linked Reactive Resume JSON.",
     "inputSchema": {"type": "object", "properties": {"cv": {"type": "string"}, "includeContent": {"type": "boolean"}}, "required": ["cv"]}},
    {"name": "update_cv", "description": "Update a CV variant's label, target_role, url or notes (or appendNote).",
     "inputSchema": {"type": "object", "properties": {"cv": {"type": "string"}, "label": {"type": "string"}, "target_role": {"type": "string"}, "url": {"type": "string"}, "notes": {"type": "string"}, "appendNote": {"type": "string"}}, "required": ["cv"]}},
    {"name": "add_job", "description": "Add a job application to JobRat. Checks for an existing posting by URL or company+title first.",
     "inputSchema": {"type": "object", "properties": JOB_PROPS, "required": ["company", "jobTitle", "jobDescription"]}},
    {"name": "add_jobs_batch", "description": "Add several jobs in one call; same behaviour as add_job per item.",
     "inputSchema": {"type": "object", "properties": {"jobs": {"type": "array", "items": {"type": "object", "properties": JOB_PROPS, "required": ["company", "jobTitle", "jobDescription"]}, "maxItems": 50}}, "required": ["jobs"]}},
    {"name": "find_job", "description": "Find saved jobs by URL and/or company + job title (optionally location). Returns every match of any age and status.",
     "inputSchema": {"type": "object", "properties": {"jobUrl": {"type": "string"}, "company": {"type": "string"}, "jobTitle": {"type": "string"}, "location": {"type": "string"}}}},
    {"name": "list_jobs", "description": "List saved jobs, newest first, filtered by company, status, source or createdAfter, with offset paging.",
     "inputSchema": {"type": "object", "properties": {"company": {"type": "string"}, "status": STATUS_ENUM, "source": {"type": "string"},
                                                      "createdAfter": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": 500}, "offset": {"type": "integer", "minimum": 0}}}},
    {"name": "get_job", "description": "Get one job in full: fields, description, notes, stages and linked questions.",
     "inputSchema": {"type": "object", "properties": {"jobId": {"type": "string"}}, "required": ["jobId"]}},
    {"name": "update_job", "description": "Change any fields of a saved job. Only supplied fields change; tags replace the existing set. A status change adds a stage to the timeline.",
     "inputSchema": {"type": "object", "properties": {"jobId": {"type": "string"}, **{k: v for k, v in JOB_PROPS.items() if k not in ("upsert", "allowDuplicate")}}, "required": ["jobId"]}},
    {"name": "set_note", "description": "Write the job's notes (the Notes tab). mode replace (default) or append.",
     "inputSchema": {"type": "object", "properties": {"jobId": {"type": "string"}, "note": {"type": "string"}, "mode": {"type": "string", "enum": ["replace", "append"]}}, "required": ["jobId", "note"]}},
    {"name": "add_stage", "description": "Add a timeline stage to a job, e.g. '1st Screening Interview', with date (ISO-8601; without an offset it is the user's local time), format, duration, location or link, outcome and notes. Does not change status. Stages whose type mentions interview, assessment, screen or call show on the Interviews page.",
     "inputSchema": {"type": "object", "properties": STAGE_PROPS, "required": ["jobId", "type"]}},
    {"name": "update_stage", "description": "Change a stage (stageId from get_job): date, format, duration, location, outcome (passed, failed, pending, cancelled), notes or type. When a job that reached interview is rejected or dropped, set its interview stages' outcome to failed.",
     "inputSchema": {"type": "object", "properties": {"stageId": {"type": "string"}, **{k: v for k, v in STAGE_PROPS.items() if k != "jobId"}}, "required": ["stageId"]}},
    {"name": "list_interviews", "description": "Every interview-type stage across jobs, newest first, with company, job, date, format and outcome. This is the Interviews page.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "add_question", "description": "Add an interview question (and answer) to the question bank. Exact duplicates are refused; similar ones come back for the user to confirm.",
     "inputSchema": {"type": "object", "properties": Q_PROPS, "required": ["question"]}},
    {"name": "add_questions_batch", "description": "Add up to 20 questions; same behaviour as add_question per item.",
     "inputSchema": {"type": "object", "properties": {"questions": {"type": "array", "items": {"type": "object", "properties": Q_PROPS, "required": ["question"]}, "maxItems": 20}}, "required": ["questions"]}},
    {"name": "stats", "description": "Counts by status, and by route (company-ats, easy-apply, agency), CV (cv-* tag) and source (where the job was found), each with interviews, rejections, waiting and ghosted.",
     "inputSchema": {"type": "object", "properties": {}}},
]


def need_job(jid):
    if not db.execute("SELECT 1 FROM jobs WHERE id=?", (jid,)).fetchone():
        raise ValueError(f"no job with id {jid}")


def t_add_job(a):
    for k in ("company", "jobTitle", "jobDescription"):
        if not (a.get(k) or "").strip():
            raise ValueError(f"{k} is required")
    if not a.get("allowDuplicate"):
        m = find_matches(a.get("jobUrl"), a["company"], a["jobTitle"], a.get("location"), DEDUPE_DAYS)
        if m:
            if a.get("upsert"):
                apply_fields(m[0], {k: v for k, v in a.items() if k != "status"}, allow_status=False)
                return {"result": "updated", "jobId": m[0], "job": brief(m[0]), "note": "status kept; use update_job to change it"}
            return {"result": "duplicate", "matches": [brief(i) for i in m],
                    "next": "Pass upsert:true to update, or allowDuplicate:true for a genuinely different posting."}
    jid = create_job(a, via="mcp")
    return {"result": "created", "jobId": jid, "job": brief(jid)}


def t_list_jobs(a):
    rows = list_all_jobs()
    if a.get("company"):
        rows = [r for r in rows if norm_company(r["company"]) == norm_company(a["company"])]
    if a.get("status"):
        rows = [r for r in rows if r["status"] == a["status"]]
    if a.get("source"):
        rows = [r for r in rows if (r["source"] or "").lower() == a["source"].lower()]
    if a.get("createdAfter"):
        rows = [r for r in rows if r["created_at"] >= a["createdAfter"]]
    off, lim = int(a.get("offset") or 0), int(a.get("limit") or 50)
    page = rows[off:off + lim]
    return {"total": len(rows), "jobs": [{k: r[k] for k in ("id", "company", "title", "location", "status", "applied_at", "created_at", "source")} for r in page],
            "nextOffset": off + lim if off + lim < len(rows) else None}


def t_set_note(a):
    need_job(a["jobId"])
    if a.get("mode") == "append":
        db.execute("UPDATE jobs SET notes=trim(notes || char(10) || char(10) || ?, char(10, 13, 32)), updated_at=? WHERE id=?", (a["note"], now(), a["jobId"]))
    else:
        db.execute("UPDATE jobs SET notes=?, updated_at=? WHERE id=?", (a["note"], now(), a["jobId"]))
    return {"result": "saved", "jobId": a["jobId"]}


def t_update_job(a):
    need_job(a["jobId"])
    apply_fields(a["jobId"], a)
    return {"result": "updated", "job": brief(a["jobId"])}


def t_add_stage(a):
    need_job(a["jobId"])
    sid = add_stage(a["jobId"], a["type"], a.get("occurredAt"), a.get("notes"),
                    {k: v for k, v in a.items() if k in ("format", "durationMins", "location", "outcome")})
    return {"result": "created", "stageId": sid}


# Title and behaviour hints on every tool, as Claude and ChatGPT directory review require.
# Adds are not destructive; any change to existing data counts as destructive even if it can be undone.
_ADDS = {"add_snippet", "add_stage"}  # adding a job or question can also update one that exists
for _t in TOOLS:
    _n = _t["name"]
    _read = _n.startswith(("list_", "get_", "find_")) or _n == "stats"
    _t["title"] = re.sub(r"\bcv(s?)\b", r"CV\1", _n.replace("_", " ").capitalize(), flags=re.I)
    _t["annotations"] = {"title": _t["title"], "readOnlyHint": _read, "destructiveHint": not _read and _n not in _ADDS,
                         "openWorldHint": False}

TOOL_FN = {
    "add_job": lambda a: tx(lambda: t_add_job(a)),
    "add_jobs_batch": lambda a: [{"item": i + 1, **call_safe(lambda x=x: tx(lambda: t_add_job(x)))} for i, x in enumerate(a.get("jobs") or [])],
    "find_job": lambda a: {"matches": [brief(i) for i in find_matches(a.get("jobUrl"), a.get("company"), a.get("jobTitle"), a.get("location"))]}
    if a.get("jobUrl") or (a.get("company") and a.get("jobTitle")) else (_ for _ in ()).throw(ValueError("give jobUrl, or company and jobTitle")),
    "list_jobs": t_list_jobs,
    "get_job": lambda a: get_job(a["jobId"]) or (_ for _ in ()).throw(ValueError("no such job")),
    "update_job": lambda a: tx(lambda: t_update_job(a)),
    "set_note": lambda a: tx(lambda: t_set_note(a)),
    "add_stage": lambda a: tx(lambda: t_add_stage(a)),
    "update_stage": lambda a: tx(lambda: (update_stage(a["stageId"], {k: v for k, v in a.items() if k != "stageId"}), {"result": "updated", "stageId": a["stageId"]})[1]),
    "list_interviews": lambda a: [{k: r[k] for k in ("id", "job_id", "company", "title", "type", "occurred_at", "format", "duration_mins", "location", "outcome", "notes")} for r in interviews()],
    "add_question": lambda a: tx(lambda: add_question(a)),
    "add_questions_batch": lambda a: [{"item": i + 1, **call_safe(lambda x=x: tx(lambda: add_question(x)))} for i, x in enumerate(a.get("questions") or [])],
    "stats": lambda a: stats(),
    "list_snippets": lambda a: list_snippets(a.get("tag")),
    "get_snippet": lambda a: get_snippet(a["snippetId"]) or (_ for _ in ()).throw(ValueError("no such snippet")),
    "add_snippet": lambda a: tx(lambda: add_snippet(a)),
    "update_snippet": lambda a: tx(lambda: update_snippet(a["snippetId"], a)),
    "list_companies": lambda a: list_companies(a.get("query")),
    "get_company": lambda a: get_company(a["company"]) or (_ for _ in ()).throw(ValueError("no such company")),
    "update_company": lambda a: {"result": "updated", "key": tx(lambda: update_company(a["company"], a))},
    "list_cvs": lambda a: list_cvs(),
    "get_cv": lambda a: get_cv(a["cv"], include_content=bool(a.get("includeContent"))) or (_ for _ in ()).throw(ValueError("no such cv")),
    "update_cv": lambda a: {"result": "updated", "key": tx(lambda: update_cv(a["cv"], a))},
}


def call_safe(fn):
    try:
        return fn()
    except (ValueError, KeyError) as e:
        return {"result": "error", "error": str(e)}


def mcp_handle(msg):
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:
        return None
    ok = lambda r: {"jsonrpc": "2.0", "id": mid, "result": r}
    if method == "initialize":
        pv = params.get("protocolVersion") or "2025-06-18"
        return ok({"protocolVersion": pv, "capabilities": {"tools": {"listChanged": False}},
                   "serverInfo": {"name": "jobrat", "version": "1.0"},
                   "instructions": "JobRat is the user's job application tracker. Use find_job before add_job on re-runs; tags route-<x> and cv-<y> drive the stats."})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        if name not in TOOL_FN:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {name}"}}
        try:
            out = TOOL_FN[name](args)
            return ok({"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, default=str)}]})
        except (ValueError, KeyError, TypeError) as e:
            return ok({"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True})
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def mcp_token():
    try:
        return open(TOKEN_FILE).read().strip()
    except OSError:
        return ""


# ---------- web API ----------
def api_patch_job(jid, body):
    def run():
        need_job(jid)
        apply_fields(jid, body)
        return get_job(jid)
    return tx(run)


def api_patch_stage(sid, body):
    return tx(lambda: (update_stage(sid, body), {"ok": True})[1])


def api_patch_question(qid, body):
    def run():
        cols = {k: body[k] for k in ("question", "answer") if k in body}
        if cols:
            cols["updated_at"] = now()
            db.execute(f"UPDATE questions SET {','.join(c + '=?' for c in cols)} WHERE id=?", (*cols.values(), qid))
        if "tags" in body:
            db.execute("DELETE FROM question_tags WHERE question_id=?", (qid,))
            for t in body["tags"]:
                db.execute("INSERT OR IGNORE INTO question_tags VALUES(?,?)", (qid, t))
        return {"ok": True}
    return tx(run)


# ---------- company logos ----------
# Find the company's own website (from its job links, else a likely domain whose page title names the company),
# fetch that site's icon directly and cache it under DATA/logos. Google's icon service is asked only when the site refuses or has just an SVG.
LOGO_DIR = os.path.join(DATA, "logos")
LOGO_RETRY = 30 * 86400
JOB_HOSTS = re.compile(r"(^|\.)(linkedin|indeed|greenhouse|lever|ashbyhq|workable|myworkdayjobs|workday|smartrecruiters|bamboohr|personio|"
                       r"peopleforce|teamtailor|recruitee|jobvite|icims|taleo|successfactors|oraclecloud|rippling|dover|pinpointhq|talentclue|"
                       r"talent-soft|cezannehr|candidatemanager|irishjobs|jobs\.ie|himalayas|welcometothejungle|breezy|hibob|comeet|zohorecruit|"
                       r"jazzhr|eightfold|gem|remote|deel|otta|glassdoor|wellfound|ycombinator|google)\.", re.I)
_logo_lock = threading.Lock()
_logo_sem = threading.BoundedSemaphore(6)
_orig_gai = socket.getaddrinfo


def _gai_v4_first(*a, **k):  # the host has no IPv6 route: try IPv4 addresses first
    return sorted(_orig_gai(*a, **k), key=lambda r: r[0] != socket.AF_INET)


socket.getaddrinfo = _gai_v4_first


def _public(addr):
    ip = ipaddress.ip_address(addr.split("%")[0])
    if ip.version == 6:  # an IPv6 address can carry an IPv4 one: judge that
        nat64 = ipaddress.ip_address(int(ip) & 0xFFFFFFFF) if ip in ipaddress.ip_network("64:ff9b::/96") else None
        ip = ip.ipv4_mapped or ip.sixtofour or nat64 or ip
    return ip.is_global and not ip.is_multicast


def _connect_public(address, timeout=5, source_address=None):
    """Looks the name up once and connects to the very address that was checked, so a second lookup can't swap in a private one."""
    infos = socket.getaddrinfo(*address, type=socket.SOCK_STREAM)
    if not infos or not all(_public(i[4][0]) for i in infos):
        raise ValueError("blocked host")
    for n, i in enumerate(infos, 1):
        try:
            return socket.create_connection(i[4][:2], timeout, source_address)
        except OSError:
            if n == len(infos):
                raise


class _PublicHTTP(http.client.HTTPConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = _connect_public


class _PublicHTTPS(http.client.HTTPSConnection):  # the certificate is still checked against the name
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = _connect_public


class _PublicHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_PublicHTTP, req)


class _PublicHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_PublicHTTPS, req, context=_fetch_tls)


def _web_url(url):
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("blocked url")


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _web_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


# No proxy: it would make the connection itself, past the address check.
_fetch_tls = ssl.create_default_context()
_safe_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SafeRedirect, _PublicHTTPHandler, _PublicHTTPSHandler)


def _fetch(url, limit=400_000):
    """For addresses that come from users or from other sites: public hosts only, redirects included."""
    _web_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh) jobrat-logo", "Accept": "*/*"})
    end, data = time.monotonic() + 15, b""
    with _safe_opener.open(req, timeout=5) as r:
        while len(data) < limit and (part := r.read1(min(65536, limit - len(data)))):
            data += part
            if time.monotonic() > end:  # a site that sends a few bytes at a time would hold up everyone's logos
                raise ValueError("too slow")
        return r.geturl(), r.headers.get_content_type(), data


def _site_of(host):
    parts = host.lower().removeprefix("www.").split(".")
    while len(parts) > 2 and parts[0] in ("careers", "career", "jobs", "job", "apply", "work", "join", "hiring", "en", "ie"):
        parts = parts[1:]
    return ".".join(parts)


def _manual_domains():
    try:
        return {norm_company(a): b.strip() for a, b in (l.split("=", 1) for l in open(os.path.join(DATA, "domains.txt")) if "=" in l)}
    except OSError:
        return {}


@functools.lru_cache(1)
def known_sites():
    """Company name to website, from the list the company field offers (from Wikidata, CC0)."""
    try:
        with open(os.path.join(STATIC, "companies.json"), encoding="utf-8") as f:
            return {norm_company(n): site for n, *rest in json.load(f) if (site := rest and rest[0])}
    except (OSError, ValueError):
        return {}


def _candidates(company):
    key = norm_company(company)
    if key in (m := _manual_domains()):
        return [(m[key], False)]
    out = []
    rows = q("SELECT website FROM companies WHERE key=?", (company_key(company),))
    if rows and rows[0]["website"]:
        w = rows[0]["website"]
        out.append((_site_of(urlsplit(w if "//" in w else "https://" + w).hostname or ""), False))
    if known_sites().get(key):
        out.append((known_sites()[key], False))
    for r in q("SELECT url FROM jobs WHERE company=? AND url IS NOT NULL", (company,)):
        h = urlsplit(r["url"]).hostname or ""
        if h and not JOB_HOSTS.search(h + "."):
            out.append((_site_of(h), False))
    slug = key.replace(" ", "")
    if len(slug) >= 5:  # short names (ICON, Cpl) match unrelated sites too often to guess
        out += [(slug + t, True) for t in (".com", ".ie", ".io", ".ai", ".co")]
    seen = set()
    return [c for c in out if not (c[0] in seen or seen.add(c[0]))]


def _google_favicon(site):
    """Server-side PNG fallback when a site blocks direct scraping (WAF 403) or only serves SVG."""
    try:
        _, ct, data = _fetch(f"https://www.google.com/s2/favicons?domain={urllib.parse.quote(site)}&sz=128")
    except Exception:
        return None
    if len(data) > 100 and (ct.startswith("image/") or data[:4] == b"\x89PNG"):
        return ct if ct.startswith("image/") else "image/png", data
    return None


# These read pages written by strangers. No pattern may go over the same text twice: Python can do nothing else while one runs.
_TITLE = re.compile(r"<title\b[^<>]*>([^<]*)", re.I)
_HEAD_TAG = re.compile(r"<(meta|link)\b([^<>]*)>", re.I)
_ATTR = re.compile(r"""\b(name|property|content|rel|href|sizes)=(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""", re.I)


def _page_head(html):
    """(title, description, icon links with their size and whether they are SVG)"""
    title, about, links = _TITLE.search(html), None, []
    for kind, inside in _HEAD_TAG.findall(html):
        a = {}
        for k, *v in _ATTR.findall(inside):
            a.setdefault(k.lower(), "".join(v))
        if kind.lower() == "meta":
            if not about and (a.get("name") or a.get("property") or "").lower() in ("description", "og:description") and 10 <= len(a.get("content", "")) <= 600:
                about = html_unescape(a["content"]).strip()
        elif "icon" in a.get("rel", "").lower() and a.get("href") and len(links) < 20:
            size = re.match(r"\d{1,5}", a.get("sizes", ""))
            links.append((html_unescape(a["href"]), int(size[0]) if size else 180 if "apple" in a["rel"].lower() else 32, "svg" in inside.lower()))
    return html_unescape(title[1]) if title else "", about, links


def _icon_from(site, company, verify):
    info = None
    links = []
    final = "https://" + site + "/"
    blocked = False
    try:
        final, ctype, html = _fetch(final)
    except urllib.error.HTTPError as e:
        if e.code != 403:
            return None
        blocked = True
        html = None
    except Exception:
        if verify:
            return None
        html = None

    if html is not None:
        html = html.decode("utf-8", "replace")
        title, about, icons = _page_head(html)
        if verify:
            t, name = norm_company(title[:1000]), norm_company(company)
            if not t or not name or not (name.split(" ")[0] in t.split(" ") or name.replace(" ", "") in t.replace(" ", "")):
                return None
        info = {"website": "https://" + (urlsplit(final).hostname or site), "description": about}
        for href, score, is_svg in icons:
            try:
                u = urljoin(final, href)
            except ValueError:
                continue
            # Prefer raster icons (PNG/ICO/WebP) over SVG so iOS UIImage decodes them too.
            links.append((0 if is_svg else 1, score if score <= 256 else 100, u))
        links = sorted(links, reverse=True)[:6]

    svg_fallback = None
    extra = [(1, 180, urljoin(final, "/apple-touch-icon.png")), (1, 0, urljoin(final, "/favicon.ico"))]
    for _, _, u in links + extra:
        try:
            _, ct, data = _fetch(u)
        except Exception:
            continue
        is_svg = "svg" in ct.lower() or data.lstrip()[:4] == b"<svg"
        if len(data) > 100 and (ct.startswith("image/") or data[:4] in (b"\x00\x00\x01\x00", b"\x89PNG") or is_svg):
            if is_svg:
                if not svg_fallback:
                    svg_fallback = ("image/svg+xml", data)
                continue
            return ct if ct.startswith("image/") else "image/x-icon", data, info

    if blocked or not verify or svg_fallback:
        g = _google_favicon(site)
        if g:
            return g[0], g[1], info
    if svg_fallback:
        return svg_fallback[0], svg_fallback[1], info
    return None


_logo_q = queue.Queue()
_logo_wanted, _logo_wanted_lock = {}, threading.Lock()  # (user, company key) waiting in the queue


def _want_logo(uid, company):
    """Asks for a logo once, and for so many at a time. The rest are asked for again when the page shows them."""
    k = (uid, company_key(company))
    with _logo_wanted_lock:
        if k in _logo_wanted or len(_logo_wanted) >= 2000 or sum(1 for u, _ in _logo_wanted if u == uid) >= 300:
            return
        _logo_wanted[k] = True
    _logo_q.put((uid, company))


def logo_worker():
    """Fetches logos one company at a time, so a page load never waits on a remote site."""
    for uid in all_user_ids():
        try:
            with user_ctx(uid):
                for r in q("SELECT DISTINCT company FROM jobs"):
                    _want_logo(uid, r["company"])
        except Exception:
            pass
    while True:
        try:
            uid, company = _logo_q.get()
            with _logo_wanted_lock:
                _logo_wanted.pop((uid, company_key(company)), None)
            with user_ctx(uid):
                company_logo(company)
        except Exception:
            pass


def cached_logo(company):
    """Cached icon or None; queues a background fetch when nothing is cached yet."""
    key = company_key(company)
    if key == NO_COMPANY:
        return None
    path = os.path.join(LOGO_DIR, key)
    if os.path.exists(path + ".img"):
        with open(path + ".img", "rb") as f:
            ct, _, data = f.read().partition(b"\n")
        return ct.decode(), data
    uid = current_user_id()
    if uid and key and not os.path.exists(path + ".none"):
        _want_logo(uid, company)
    return None


def company_logo(company):
    key = company_key(company)
    if not key or key == NO_COMPANY:
        return None
    os.makedirs(LOGO_DIR, exist_ok=True)
    path = os.path.join(LOGO_DIR, key)
    for _ in range(2):
        if os.path.exists(path + ".none") and time.time() - os.path.getmtime(path + ".none") < LOGO_RETRY:
            return None
        if os.path.exists(path + ".img"):
            with open(path + ".img", "rb") as f:
                ct, _, data = f.read().partition(b"\n")
            return ct.decode(), data
        with _logo_sem:
            if os.path.exists(path + ".img") or os.path.exists(path + ".none"):
                continue
            with _logo_lock:
                cands = _candidates(company)
            found = None
            for site, verify in cands:
                found = _icon_from(site, company, verify)
                if found:
                    break
            if found:
                tmp = path + ".img.tmp"
                with open(tmp, "wb") as f:
                    f.write(found[0].encode() + b"\n" + found[1])
                os.replace(tmp, path + ".img")
                info = found[2]
                if info:  # none when the site refused the visit and the icon came from elsewhere
                    tx(lambda: db.execute("UPDATE companies SET website=coalesce(website,?), description=coalesce(description,?) WHERE key=?",
                                          (info["website"], info["description"], company_key(company))))
            else:
                open(path + ".none", "w").close()
    return None


MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
        ".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf", ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon"}


MAX_BODY = 10 * 1024 * 1024
RESTORE_BODY = MAX_BODY * (2 if OPEN else 10)  # everything one person has, in one file


_asked = {}  # user: (minute, requests in it)


def _allow(uid, most=600):
    """So one account can't slow a shared server down for everyone."""
    m = int(time.time() // 60)
    with _auth_lock:
        if len(_asked) > 10000:
            _asked.clear()
        at, n = _asked.get(uid, (m, 0))
        _asked[uid] = (m, n + 1 if at == m else 1)
    if at == m and n >= most:
        raise login.Denied("Too many requests. Wait a minute, then try again", 429)


_wrote, _wrote_lock = collections.deque(), threading.Lock()  # (time, address) of the last day's contact messages


def contact(b, ip):
    """A message from the website's form. Few a day, so it can't use up the mail that sign-in needs."""
    if not isinstance(b, dict):
        raise ValueError("expected an object")
    email, text = str(b.get("email") or "").strip(), str(b.get("message") or "").strip()
    if len(email) > 254 or not login.EMAIL.fullmatch(email):
        raise login.Denied("Check your email address", 400)
    if not 5 <= len(text) <= 4000:
        raise login.Denied("Write a message of up to 4000 characters", 400)
    if b.get("website"):  # hidden on the page, so only a robot fills it in
        return
    t = time.time()
    with _wrote_lock:
        while _wrote and _wrote[0][0] < t - 86400:
            _wrote.popleft()
        if len(_wrote) >= 20 or sum(1 for at, who in _wrote if who == ip and at > t - 3600) >= 3:
            raise login.Denied(f"Too many messages for now. Write to {CONTACT_TO} instead", 429)
        _wrote.append((t, ip))
    if not mail.send(CONTACT_TO, "JobRat: message from the website", f"{text}\n\nFrom {email}", email):
        raise login.Denied(f"This can't be sent right now. Write to {CONTACT_TO} instead", 503)


_joined, _joined_lock = collections.deque(), threading.Lock()  # (time, address) of the last hour's app registrations


def _registering(ip):
    t = time.time()
    with _joined_lock:
        while _joined and _joined[0][0] < t - 3600:
            _joined.popleft()
        if sum(1 for _, who in _joined if who == ip) >= 60:
            raise oauth.OAuthError("temporarily_unavailable", "Too many apps registered from your address. Try again in an hour", 429)
        _joined.append((t, ip))


class PayloadTooLarge(Exception):
    pass


BIG = 1024 * 1024
_big = threading.Semaphore(1)  # a large file takes about 30 times its size in memory, so one at a time


class _Steady:
    """Sends in pieces, so the time limit is on a stalled piece and not on the whole download."""
    def __init__(self, sock):
        self.sock = sock

    def write(self, data):
        for i in range(0, len(data), 65536):
            self.sock.sendall(memoryview(data)[i:i + 65536])
        return len(data)

    def flush(self):
        pass

    closed = False

    def close(self):
        self.closed = True


PAGE_RULES = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"


class H(BaseHTTPRequestHandler):
    server_version = "jobrat"
    timeout = 30  # seconds without a byte, reading or sending

    def setup(self):
        super().setup()
        self.wfile = _Steady(self.connection)

    def send_header(self, name, value):
        """Nothing that ends a line may get into a header: what follows would count as another one."""
        super().send_header(name, re.sub(r"[\r\n\0]+", " ", str(value)))

    def log_message(self, fmt, *a):
        if os.environ.get("ACCESS_LOG"):
            super().log_message(fmt, *a)

    def send(self, code, obj=None, ctype="application/json", raw=None, cache="no-cache", cookie=None, headers=()):
        body = raw if raw is not None else (b"" if obj is None else json.dumps(obj, ensure_ascii=False, default=str).encode())
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        for h in headers:
            self.send_header(*h)
        if cookie is not None:
            self.send_header("Set-Cookie", self.set_cookie(login.COOKIE, cookie, login.COOKIE_AGE))
        self.end_headers()
        self.wfile.write(body)

    def set_cookie(self, name, value, age):
        here = self.headers.get("Host") == urlsplit(PUBLIC_URL).netloc and PUBLIC_URL.startswith("https:")
        secure = "; Secure" if here or (self.headers.get("Origin") or "").startswith("https:") else ""  # plain http on a home network must still work
        return f"{name}={value}; Path=/; Max-Age={age if value else 0}; HttpOnly; SameSite=Lax{secure}"

    def ip(self):
        return (self.headers.get(CLIENT_IP_HEADER) if CLIENT_IP_HEADER else None) or self.client_address[0]

    def visitor(self):
        """(address, whether it is this visitor's alone). Behind a proxy without CLIENT_IP_HEADER everyone has the proxy's address,
        and a limit on that would let one visitor shut out the rest."""
        ip = self.ip().strip()[:64]
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            return ip, False
        if a.version == 6 and not a.ipv4_mapped:
            ip = str(ipaddress.ip_network((a, 64), strict=False))  # one connection at home gets this whole range
        passed_on = any(self.headers.get(h) for h in ("X-Forwarded-For", "X-Real-IP", "Forwarded", "CF-Connecting-IP"))
        return ip, bool(CLIENT_IP_HEADER) or (a.is_global and not passed_on)

    def length(self, limit):
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0:  # read(-1) would read without end
            raise ValueError("bad Content-Length")
        if n > limit:
            raise PayloadTooLarge("payload too large")
        return n

    def body(self, limit=MAX_BODY):
        n = self.length(min(limit, 1024 * 1024) if DEMO else limit)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def in_turn(self):
        """Around a request with a large body, from reading it until the answer."""
        if self.length(RESTORE_BODY) <= BIG:
            return contextlib.nullcontext()
        if not _big.acquire(timeout=30):
            raise login.Denied("Another large file is being read. Try again in a minute", 503)
        return contextlib.closing(SimpleNamespace(close=_big.release))

    def cookie(self, name):
        # by hand: SimpleCookie gives up at the first odd cookie, and other apps on the same host set cookies too
        pairs = (x.strip().partition("=") for x in (self.headers.get("Cookie") or "").split(";"))
        return next((v for k, _, v in pairs if k == name), "")

    def foreign(self):
        """A write sent by another site's page. Browsers always say where a request comes from; scripts and apps say nothing."""
        site = self.headers.get("Sec-Fetch-Site")
        if site:
            return site not in ("same-origin", "none")
        origin = self.headers.get("Origin")
        if not origin:
            return False
        host = urlsplit(origin).netloc
        return not host or host not in (self.headers.get("Host"), urlsplit(PUBLIC_URL).netloc)

    def proxy_user(self):
        got = self.headers.get_all(PROXY_AUTH_HEADER) or []
        ip = ipaddress.ip_address(self.client_address[0])
        if len(got) != 1 or "@" not in got[0] or not any(ip in net for net in PROXY_AUTH_FROM):
            return None
        return get_or_create_user(got[0])

    def authenticate(self):
        if _demo:
            self.signed_in_by = "demo"
            return _demo.user(self.cookie(demo.COOKIE))
        self.signed_in_by = "key"
        auth = self.headers.get("Authorization") or ""
        if auth.startswith("Bearer "):
            tok = auth[7:].strip()
            if tok.startswith("jra_"):  # from an app that signed in: the MCP address only
                self.signed_in_by = "app"
                return _oauth.user(tok) if urlsplit(self.path).path.rstrip("/") == "/api/mcp" else None
            return resolve_bearer(tok)
        if _login:
            tok = self.cookie(login.COOKIE)
            user = _login.session(tok) if tok else None
            if user:
                self.signed_in_by = "password"
                return user
        if PROXY_AUTH_HEADER:
            self.signed_in_by = "proxy"
            return self.proxy_user()
        if DEV_USER:
            self.signed_in_by = "dev"
            dev_email = (self.headers.get("X-Dev-User") or DEV_USER).strip().lower()
            return get_or_create_user(dev_email)
        return None

    def base(self):
        """The address people use. Without PUBLIC_URL, the one this request came to."""
        return PUBLIC_URL or "http://" + (self.headers.get("Host") or f"localhost:{PORT}")

    def oauth(self, method, path):
        """The addresses an app calls itself, before anyone is signed in. No cookies are read here, so any site may ask."""
        cors = [("Access-Control-Allow-Origin", "*")]
        if method == "GET" and path in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/api/mcp"):
            return self.send(200, _oauth.resource_metadata(self.base()), headers=cors)
        if method == "GET" and path == "/.well-known/oauth-authorization-server":
            return self.send(200, _oauth.server_metadata(self.base()), headers=cors)
        if method != "POST":
            return self.send(405, {"error": "method not allowed"})
        if path == "/oauth/register":
            ip, own = self.visitor()
            if own:
                _registering(ip)
            return self.send(201, _oauth.register(self.body(16384)), cache="no-store", headers=cors)
        form = dict(parse_qsl(self.rfile.read(self.length(16384)).decode("utf-8", "replace")))
        if path == "/oauth/token":
            return self.send(200, _oauth.token(form, self.base()), cache="no-store", headers=cors)
        _oauth.revoke(form.get("token"))
        self.send(200, {}, headers=cors)

    def route(self, method):
        path = urlsplit(self.path).path.rstrip("/") or "/"
        try:
            parts = path.split("/")[1:]
            if _accounts and GOOGLE[0] and method == "GET" and path in ("/auth/google", "/auth/google/callback"):
                return self.google(path)
            if _demo and (path.startswith(("/.well-known/", "/oauth/")) or path in ("/api/mcp", "/api/app-key")):
                return self.send(404, {"error": "The demo can't be connected to apps"})
            if path.startswith("/.well-known/oauth-") or path in ("/oauth/register", "/oauth/token", "/oauth/revoke"):
                return self.oauth(method, path)
            if parts[0] == "api":
                if parts == ["api", "meta"] and method == "GET":
                    return self.send(200, {"statuses": STATUSES, "ghostDays": GHOST_DAYS, "publicUrl": PUBLIC_URL, "demo": DEMO,
                                           "signIn": {"password": bool(_login), "setup": bool(_login and _login.needs_setup), "auto": bool(_login and _login.auto),
                                                      "signUp": SIGN_UP, "signUpFull": bool(_accounts and _accounts.full), "email": bool(_accounts and _accounts.send), "google": bool(_accounts and GOOGLE[0]), "privacyUrl": PRIVACY_URL}})
                if _login and method == "POST" and parts[1:] in (["login"], ["setup"], ["logout"]):
                    return self.sign_in(parts[1])
                if _accounts and method == "POST" and parts[1:] in (["link"], ["link", "look"], ["link", "use"], ["google", "code"]):
                    return self.by_link(parts[1:])
                if CONTACT_TO and mail.on and method == "POST" and parts[1:] == ["contact"]:
                    cors = [("Access-Control-Allow-Origin", "*")]  # no cookie is read, so any page may ask
                    try:
                        contact(self.body(20000), self.ip())
                    except login.Denied as e:
                        return self.send(e.status, {"error": str(e)}, headers=cors)
                    return self.send(200, {"ok": True}, headers=cors)
                if method == "POST" and parts[1:] == ["app-key"]:
                    return self.app_key()
                if _demo and method == "POST" and parts[1:] == ["demo"]:
                    if self.foreign():
                        return self.send(403, {"error": "This request came from another site"})
                    return self.send(200, {"ok": True}, headers=[("Set-Cookie", self.set_cookie(demo.COOKIE, _demo.start(self.ip()), demo.IDLE * 6))])
                user = self.authenticate()
                if user and OPEN:
                    _allow(user["id"], 300 if DEMO else 600)
                if not user:
                    ask = [("WWW-Authenticate", f'Bearer resource_metadata="{self.base()}/.well-known/oauth-protected-resource/api/mcp"')] if path == "/api/mcp" else ()
                    return self.send(401, {"error": "unauthorised"}, headers=ask)
                if method != "GET" and self.signed_in_by in ("password", "proxy", "demo") and self.foreign():
                    return self.send(403, {"error": "This request came from another site"})
                if _demo and not demo.allowed(method, parts[1:]):
                    return self.send(403, {"error": "That is switched off in the demo"})
                if isinstance(self.server, Server):
                    self.server.keep(self.connection)
                with self.in_turn(), user_ctx(user["id"]):
                    if path == "/api/mcp":
                        return self.mcp(method)
                    return self.api(method, parts[1:], user)
            if method == "GET":
                return self.static(path)
            self.send(405, {"error": "method not allowed"})
        except login.Denied as e:
            self.send(e.status, {"error": str(e), **e.extra})
        except oauth.OAuthError as e:
            self.send(e.status, {"error": e.code, "error_description": str(e)}, cache="no-store", headers=[("Access-Control-Allow-Origin", "*")])
        except PayloadTooLarge as e:
            self.send(413, {"error": str(e)})
        except ValueError as e:
            self.send(400, {"error": str(e)})
        except (ConnectionError, TimeoutError, socket.timeout):  # the visitor is gone. Python before 3.10 has its own socket.timeout
            self.close_connection = True
        except Exception as e:
            print(f"{method} {path}: {type(e).__name__}: {e}", flush=True)
            if "disk is full" in str(e):  # SQLite's words, for the account's limit as well
                return self.send(507, {"error": f"Your account is full ({ACCOUNT_MB} MB)" if OPEN else "The server's disk is full"})
            self.send(500, {"error": "Something went wrong. The server's log says what"})

    def sign_in(self, what):
        if self.foreign():
            return self.send(403, {"error": "This request came from another site"})
        b = self.body(8192)
        if not isinstance(b, dict):
            raise ValueError("expected an object")
        if what == "logout":
            _login.sign_out(self.cookie(login.COOKIE))
            return self.send(200, {"ok": True}, cookie="")
        tok = _login.setup(b.get("email"), b.get("password")) if what == "setup" \
            else _login.sign_in(b.get("email"), b.get("password"), b.get("code"), *self.visitor())
        self.send(200, {"ok": True}, cookie=tok)

    def by_link(self, what):
        if self.foreign():
            return self.send(403, {"error": "This request came from another site"})
        b = self.body(8192)
        if not isinstance(b, dict):
            raise ValueError("expected an object")
        if what == ["link"]:
            if not _accounts.send:
                return self.send(404, {"error": "This server does not send email"})
            _accounts.ask(b.get("email"), self.ip(), bool(b.get("fresh")))
            return self.send(200, {"ok": True})
        if what == ["link", "look"]:
            return self.send(200, _accounts.look(b.get("token")), cache="no-store")
        tok = _accounts.google_code(b.get("token"), b.get("code")) if what[0] == "google" else _accounts.use(b.get("token"), b.get("password"))
        self.send(200, {"ok": True, "signedIn": bool(tok)}, cookie=tok)

    def google(self, path):
        """Off to Google and back. A mistake ends on the sign-in page, which says what went wrong."""
        args = dict(parse_qsl(urlsplit(self.path).query))
        if path == "/auth/google":
            to, tie = _accounts.google_start(args.get("back", ""))
            cookies = [self.set_cookie(accounts.GOOGLE_COOKIE, tie, 600)]
        else:
            cookies = [self.set_cookie(accounts.GOOGLE_COOKIE, "", 0)]
            try:
                tok, to = _accounts.google_finish(args, self.cookie(accounts.GOOGLE_COOKIE))
                if tok:
                    cookies.append(self.set_cookie(login.COOKIE, tok, login.COOKIE_AGE))
            except login.Denied as e:
                to = "/?" + urlencode({"problem": str(e)})
        self.send(302, raw=b"", ctype="text/plain", cache="no-store", headers=[("Location", to), *(("Set-Cookie", c) for c in cookies)])

    def account(self, method, p, b, user):
        """Password and two-step sign-in. Only a browser session may change them, never an API key."""
        if self.signed_in_by != "password":
            return self.send(403, {"error": "Sign in with your password to change this"})
        uid = user["id"]
        if p == [] and method == "GET":
            return self.send(200, {**_login.status(uid), "google": _accounts.has_google(uid)})
        if p == ["delete"] and method == "POST":
            _accounts.confirm_delete(user, b)
            delete_user(uid)
            return self.send(200, {"ok": True}, cookie="")
        if p == ["password"] and method == "POST":
            _login.change_password(uid, b.get("current"), b.get("password"), self.cookie(login.COOKIE))
            return self.send(200, {"ok": True})
        if p == ["password", "off"] and method == "POST":
            _login.password_off(uid, b.get("current"), self.cookie(login.COOKIE))
            return self.send(200, {"ok": True})
        if p == ["two-step"] and method == "POST":
            return self.send(200, _login.two_step_start(uid, user["email"], b.get("current")), cache="no-store")
        if p == ["two-step", "confirm"] and method == "POST":
            return self.send(200, {"recoveryCodes": _login.two_step_finish(uid, b.get("code"))}, cache="no-store")
        if p == ["two-step", "off"] and method == "POST":
            _login.two_step_off(uid, b.get("current"))
            return self.send(200, {"ok": True})
        self.send(404, {"error": "not found"})

    def app_key(self):
        """A phone app that signed in through /oauth/authorize swaps its access token for a key of its own."""
        auth = self.headers.get("Authorization") or ""
        got = _oauth.hand_over(auth[7:].strip()) if auth.startswith("Bearer jra_") else None
        if not got:
            return self.send(401, {"error": "unauthorised"})
        with _auth_lock:
            row = _auth_db.execute("SELECT * FROM users WHERE id=? AND disabled=0", (got[0],)).fetchone()
        if not row:
            return self.send(401, {"error": "unauthorised"})
        key = create_user_token(row["id"], got[1])
        return self.send(200, {"token": key["token"], "prefix": key["prefix"], "email": row["email"]}, cache="no-store")

    def apps(self, method, p, b, user):
        """Saying yes to an app, and the list of apps in Settings. Only a person at a browser may do this, never a key."""
        if self.signed_in_by == "key":
            return self.send(403, {"error": "Open JobRat in a browser to do this"})
        if method == "GET" and p == []:
            return self.send(200, _oauth.grants(user["id"]))
        if method == "POST" and p == ["ask"]:
            ok = _oauth.check(b, self.base())
            return self.send(200, {"name": ok["name"], "host": ok["host"]})
        if method == "POST" and p == ["answer"]:
            return self.send(200, {"to": _oauth.answer(b, self.base(), user["id"], b.get("allow") is True)}, cache="no-store")
        if method == "DELETE" and len(p) == 1:
            _oauth.disconnect(user["id"], p[0])
            return self.send(200, {"ok": True})
        self.send(404, {"error": "not found"})

    def mcp(self, method):
        if method != "POST":
            return self.send(405, {"error": "use POST"})
        msg = self.body()
        if isinstance(msg, list):
            out = [r for r in (mcp_handle(m) for m in msg) if r]
        else:
            out = mcp_handle(msg)
        if not out:
            return self.send(202)
        self.send(200, out)

    def api(self, method, p, user):
        b = self.body(RESTORE_BODY if p == ["import", "backup"] else MAX_BODY) if method in ("POST", "PATCH") else {}
        def me_payload():
            av = json.loads(kv_get("avatar", "{}") or "{}")
            return {"id": user["id"], "email": user["email"], "dateFormat": kv_get("date_format", "auto"), "timeFormat": time_format(), "avatar": av, "signedInBy": self.signed_in_by}
        if p[:1] == ["account"]:
            return self.account(method, p[1:], b, user)
        if p[:1] == ["apps"]:
            return self.apps(method, p[1:], b, user)
        if p == ["me"] and method == "GET":
            return self.send(200, me_payload())
        if p == ["me"] and method == "PATCH":
            if "dateFormat" in b:
                fmt = (b.get("dateFormat") or "").strip()
                if fmt not in DATE_FORMATS:
                    raise ValueError("dateFormat must be one of " + ", ".join(DATE_FORMATS))
                clock = time_format()  # as it was, or a new date format could change it
                tx(lambda: (kv_set("date_format", fmt), kv_set("time_format", clock)))
            if "timeFormat" in b:
                clock = str(b.get("timeFormat"))
                if clock not in TIME_FORMATS:
                    raise ValueError("timeFormat must be one of " + ", ".join(TIME_FORMATS))
                tx(lambda: kv_set("time_format", clock))
            if "avatar" in b:
                av = b.get("avatar") or {}
                t = (av.get("type") or "identicon").strip()
                if t not in ("identicon", "initials", "image"):
                    raise ValueError("bad avatar type")
                seed = str(av.get("seed") or "")[:80]
                image = str(av.get("image") or "")
                if t == "image":
                    if not image.startswith("data:image/"):
                        raise ValueError("bad avatar image")
                    if len(image) > 300000:
                        raise ValueError("avatar image too large")
                else:
                    image = ""
                tx(lambda: kv_set("avatar", json.dumps({"type": t, "seed": seed, "image": image}, ensure_ascii=False)))
            return self.send(200, me_payload())
        if p == ["tokens"] and method == "GET":
            return self.send(200, list_user_tokens(user["id"]))
        if p == ["tokens"] and method == "POST":
            if self.signed_in_by == "key":  # or a stolen key could make another that outlives it
                return self.send(403, {"error": "Open JobRat in a browser to make a key"})
            return self.send(201, create_user_token(user["id"], b.get("label")))
        if len(p) == 2 and p[0] == "tokens" and method == "DELETE":
            revoke_user_token(user["id"], p[1])
            return self.send(200, {"ok": True})
        if p == ["jobs"] and method == "GET":
            return self.send(200, list_all_jobs())
        if p == ["jobs"] and method == "POST":
            return self.send(201, get_job(tx(lambda: create_job(b))))
        if len(p) == 2 and p[0] == "jobs":
            if method == "GET":
                j = get_job(p[1])
                return self.send(200 if j else 404, j or {"error": "not found"})
            if method == "PATCH":
                return self.send(200, api_patch_job(p[1], b))
            if method == "DELETE":
                tx(lambda: db.execute("DELETE FROM jobs WHERE id=?", (p[1],)))
                return self.send(200, {"ok": True})
        if len(p) == 3 and p[0] == "jobs" and p[2] == "stages" and method == "POST":
            tx(lambda: (need_job(p[1]), add_stage(p[1], b.get("type") or "Note", b.get("occurred_at"), b.get("notes"))))
            return self.send(201, get_job(p[1]))
        if len(p) == 3 and p[0] == "jobs" and p[2] == "questions" and method == "POST":
            def link_q():
                need_job(p[1])
                qid = b.get("questionId")
                if not qid:
                    res = add_question({**b, "notSameAs": [r["id"] for r in list_questions()]}, via="web")
                    qid = res.get("questionId")
                if not qid:
                    raise ValueError("question could not be linked")
                db.execute("INSERT OR IGNORE INTO job_questions VALUES(?,?)", (p[1], qid))
                return qid
            tx(link_q)
            return self.send(201, get_job(p[1]))
        if len(p) == 4 and p[0] == "jobs" and p[2] == "questions" and method == "DELETE":
            def unlink_q():
                db.execute("DELETE FROM job_questions WHERE job_id=? AND question_id=?", (p[1], p[3]))
                db.execute("DELETE FROM stage_questions WHERE question_id=? AND stage_id IN (SELECT id FROM stages WHERE job_id=?)", (p[3], p[1]))
            tx(unlink_q)
            return self.send(200, get_job(p[1]))
        if len(p) == 2 and p[0] == "stages" and method == "PATCH":
            return self.send(200, api_patch_stage(p[1], b))
        if len(p) == 2 and p[0] == "stages" and method == "DELETE":
            tx(lambda: db.execute("DELETE FROM stages WHERE id=?", (p[1],)))
            return self.send(200, {"ok": True})
        if p == ["questions"] and method == "GET":
            return self.send(200, list_questions())
        if p == ["questions"] and method == "POST":
            return self.send(201, tx(lambda: add_question({**b, "notSameAs": [r["id"] for r in list_questions()]}, via="web")))
        if len(p) == 2 and p[0] == "questions" and method == "PATCH":
            return self.send(200, api_patch_question(p[1], b))
        if len(p) == 2 and p[0] == "questions" and method == "DELETE":
            tx(lambda: db.execute("DELETE FROM questions WHERE id=?", (p[1],)))
            return self.send(200, {"ok": True})
        if p == ["snippets"] and method == "GET":
            return self.send(200, list_snippets())
        if p == ["snippets"] and method == "POST":
            return self.send(201, get_snippet(tx(lambda: add_snippet(b, via="web"))["snippetId"]))
        if len(p) == 2 and p[0] == "snippets" and method == "PATCH":
            tx(lambda: update_snippet(p[1], b))
            return self.send(200, get_snippet(p[1]))
        if len(p) == 2 and p[0] == "snippets" and method == "DELETE":
            tx(lambda: db.execute("DELETE FROM snippets WHERE id=?", (p[1],)))
            return self.send(200, {"ok": True})
        if len(p) == 2 and p[0] == "logo" and method == "GET":
            got = cached_logo(unquote(p[1]))
            if not got:
                return self.send(404, {"error": "no logo"})
            tag = '"' + hashlib.sha256(got[1]).hexdigest()[:16] + '"'
            same = self.headers.get("If-None-Match") == tag
            self.send_response(304 if same else 200)
            self.send_header("ETag", tag)
            self.send_header("Content-Type", got[0])
            # Fetched from other sites: an SVG opened directly must not run script on this origin.
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; sandbox")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "private, max-age=60")  # short, so a changed logo shows soon
            if same:
                return self.end_headers()
            self.send_header("Content-Length", str(len(got[1])))
            self.end_headers()
            self.wfile.write(got[1])
            return
        if p == ["companies"] and method == "GET":
            return self.send(200, list_companies())
        if len(p) == 2 and p[0] == "companies":
            key = unquote(p[1])
            if method == "GET":
                c = get_company(key)
                return self.send(200, c) if c else self.send(404, {"error": "not found"})
            if method == "PATCH":
                tx(lambda: update_company(key, b))
                return self.send(200, get_company(key))
        if p == ["cvs"] and method == "GET":
            return self.send(200, list_cvs())
        if len(p) == 3 and p[0] == "cvs" and p[2] == "pdf" and method == "GET":
            key = unquote(p[1])
            c = get_cv(key)
            if not c or not c.get("rr_id"):
                return self.send(404, {"error": "no Reactive Resume linked to this CV"})
            try:
                pdf = rr_get_pdf(c["rr_id"])
            except ValueError as e:  # opens in a browser tab, so plain words
                return self.send(502, raw=str(e).encode(), ctype="text/plain; charset=utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Disposition", f'inline; filename="{_file_name(key)}.pdf"')
            self.send_header("Content-Length", str(len(pdf)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(pdf)
            return
        if len(p) == 3 and p[0] == "cvs" and p[2] == "snapshot" and method == "POST":
            key = unquote(p[1])
            ver = save_cv_snapshot(key, b.get("version"))
            return self.send(201, {"version": ver, "cv": get_cv(key)})
        if len(p) == 4 and p[0] == "cvs" and p[2] == "snapshots" and method == "GET":
            key, ver = unquote(p[1]), re.sub(r"[^a-zA-Z0-9._-]+", "", unquote(p[3]).removesuffix(".pdf"))
            full = os.path.join(_snap_dir(key), ver + ".pdf")
            if not ver or not os.path.isfile(full):
                return self.send(404, {"error": "snapshot not found"})
            with open(full, "rb") as f:
                pdf = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Disposition", f'inline; filename="{_file_name(key)}-{ver}.pdf"')
            self.send_header("Content-Length", str(len(pdf)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(pdf)
            return
        if len(p) == 2 and p[0] == "cvs":
            key = unquote(p[1])
            if method == "GET":
                c = get_cv(key)
                return self.send(200, c) if c else self.send(404, {"error": "not found"})
            if method == "PATCH":
                tx(lambda: update_cv(key, b))
                return self.send(200, get_cv(key))
        if p == ["integrations", "reactive-resume"]:
            if method == "GET":
                url, key, cf_id, cf_secret = rr_config()
                return self.send(200, {"configured": bool(url and key), "url": url, "hint": key[-4:] if key else None,
                                       "cfConfigured": bool(cf_id and cf_secret), "cfId": cf_id})
            if method == "POST":
                cur_url, cur_key, cur_cf_id, cur_cf_secret = rr_config()
                url = (b.get("url") or cur_url or "").strip().rstrip("/")
                same = url == cur_url  # saved secrets only ever go to the address they were saved for
                key = (b.get("apiKey") or "").strip() or (cur_key if same else "")
                cf_id = b["cfClientId"].strip() if "cfClientId" in b else cur_cf_id
                cf_secret = (b.get("cfClientSecret") or "").strip() or (cur_cf_secret if cf_id and same else "")
                if cf_id and not cf_secret and not same:
                    raise ValueError("Enter the Cloudflare Access secret for this address")
                if not url or not re.match(r"^https?://", url):
                    raise ValueError("Enter a valid http:// or https:// URL")
                if not key:
                    raise ValueError("API key is required" if same else "Enter the API key for this address")
                resumes = rr_list_resumes(url, key, cf_id, cf_secret)
                def _save():
                    kv_set("rr_url", url); kv_set("rr_key", key)
                    if cf_id and cf_secret:
                        kv_set("rr_cf_id", cf_id); kv_set("rr_cf_secret", cf_secret)
                    elif not cf_id:
                        kv_del("rr_cf_id"); kv_del("rr_cf_secret")
                tx(_save)
                return self.send(200, {"configured": True, "url": url, "hint": key[-4:],
                                       "cfConfigured": bool(cf_id and cf_secret), "cfId": cf_id, "resumes": resumes})
            if method == "DELETE":
                tx(lambda: (kv_del("rr_url"), kv_del("rr_key"), kv_del("rr_cf_id"), kv_del("rr_cf_secret")))
                return self.send(200, {"ok": True})
        if p == ["integrations", "reactive-resume", "resumes"] and method == "GET":
            return self.send(200, rr_list_resumes())
        if p == ["history"] and method == "GET":
            return self.send(200, history())
        if p == ["skill"] and method == "GET":
            here = os.path.dirname(os.path.abspath(__file__))
            for cand in (os.path.join(here, "..", "skills", "jobrat", "SKILL.md"), os.path.join(here, "SKILL.md")):
                if os.path.isfile(cand):
                    with open(cand, "rb") as f:
                        raw = f.read()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/markdown; charset=utf-8")
                    self.send_header("Content-Disposition", 'attachment; filename="SKILL.md"')
                    self.send_header("Content-Length", str(len(raw)))
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    self.wfile.write(raw)
                    return
            return self.send(404, {"error": "skill not found"})
        if p == ["import"] and method == "POST":
            return self.send(200, import_csv(b.get("csv"), b.get("fields"), dry=bool(b.get("dry", True)), month_first=bool(b.get("monthFirst"))))
        if p == ["import", "backup"] and method == "POST":
            return self.send(200, restore_json(b.get("backup"), dry=bool(b.get("dry", True))))
        if len(p) == 2 and p[0] == "export" and p[1] in ("json", "csv") and method == "GET":
            day_str = dt.date.today().isoformat()
            if p[1] == "json":
                body = json.dumps(export_json(), ensure_ascii=False, indent=2, default=str).encode("utf-8")
                ctype, fname = "application/json; charset=utf-8", f"jobrat-{day_str}.json"
            else:
                body = export_csv()
                ctype, fname = "text/csv; charset=utf-8", f"jobrat-{day_str}.csv"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if p == ["interviews"]:
            return self.send(200, interviews())
        if p == ["stats"]:
            return self.send(200, stats())
        if p == ["meta"]:
            return self.send(200, {"statuses": STATUSES, "ghostDays": GHOST_DAYS, "publicUrl": PUBLIC_URL})
        self.send(404, {"error": "not found"})

    def static(self, path):
        rel = "index.html" if path == "/" or "." not in path.rsplit("/", 1)[-1] else path.lstrip("/")
        root = os.path.realpath(STATIC)
        full = os.path.realpath(os.path.join(STATIC, rel))
        if os.path.commonpath([root, full]) != root or not os.path.isfile(full):
            return self.send(404, {"error": "not found"})
        cache = "public, max-age=31536000, immutable" if path.startswith("/assets/") else "no-cache"
        with open(full, "rb") as f:
            self.send(200, raw=f.read(), ctype=MIME.get(os.path.splitext(full)[1], "application/octet-stream"), cache=cache,
                      headers=[*([("X-Robots-Tag", "noindex")] if DEMO else []), ("X-Frame-Options", "DENY"), ("Content-Security-Policy", PAGE_RULES), ("Referrer-Policy", "same-origin")])

    def do_GET(self): self.route("GET")
    def do_POST(self): self.route("POST")
    def do_PATCH(self): self.route("PATCH")
    def do_DELETE(self): self.route("DELETE")


def backup_loop():
    """Daily consistent copy of auth.db, every user's jobs.db and CV snapshots to /data/backups/YYYY-MM-DD, keep BACKUP_DAYS days."""
    broot = os.path.join(DATA, "backups")
    os.makedirs(broot, exist_ok=True)
    while True:
        try:
            _backup_once(broot)
        except Exception as e:  # one bad day must not end the thread; the partial copy is removed so the next hour retries
            print("backup failed:", repr(e), flush=True)
            shutil.rmtree(os.path.join(broot, dt.date.today().isoformat() + ".part"), ignore_errors=True)
        time.sleep(3600)


def _backup_once(broot):
    today = dt.date.today().isoformat()
    day_dir = os.path.join(broot, today)
    if not os.path.exists(day_dir):
        done, day_dir = day_dir, day_dir + ".part"  # gets its real name once complete, so a restart halfway starts it again
        shutil.rmtree(day_dir, ignore_errors=True)
        os.makedirs(day_dir)
        with _auth_lock:
            dst = sqlite3.connect(os.path.join(day_dir, "auth.db"))
            _auth_db.backup(dst)
            dst.close()
        for uid in all_user_ids():
            upath = os.path.join(USERS_DIR, uid, "jobs.db")
            if not os.path.exists(upath):
                continue
            with user_ctx(uid):
                with lock:
                    dst = sqlite3.connect(os.path.join(day_dir, f"{uid}.db"))
                    db.backup(dst)
                    dst.close()
            snaps = os.path.join(USERS_DIR, uid, "cv_snapshots")
            if os.path.isdir(snaps):
                shutil.copytree(snaps, os.path.join(day_dir, f"{uid}_files", "cv_snapshots"))
        os.rename(day_dir, done)
        for old in os.listdir(broot):  # left by a restart on an earlier day
            if old.endswith(".part"):
                shutil.rmtree(os.path.join(broot, old), ignore_errors=True)
        dated = sorted(d for d in os.listdir(broot) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) and os.path.isdir(os.path.join(broot, d)))
        for old in dated[:-BACKUP_DAYS]:
            shutil.rmtree(os.path.join(broot, old), ignore_errors=True)


def time_format():
    """Before it was a choice of its own, the clock came with the date format."""
    date = kv_get("date_format", "auto")
    return kv_get("time_format", "auto" if date == "auto" else "12" if date == "us" else "24")


class Server(ThreadingHTTPServer):
    request_queue_size = 128  # the default of 5 makes a page with many logos wait
    MOST = 200  # connections at once, each with a thread. compose.yaml allows the container 300

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._open, self._open_lock = {}, threading.Lock()  # connection: whether it stays when room is needed

    def keep(self, sock):
        """Called once someone is signed in: from here on it isn't closed to make room."""
        with self._open_lock:
            if sock in self._open:
                self._open[sock] = True

    def process_request(self, request, client_address):
        with self._open_lock:
            n = len(self._open)
            if n >= self.MOST:  # the one that has waited longest without signing in makes room
                old = next((s for s, stays in self._open.items() if not stays), None)
                if old:
                    self._open[old] = True
                    with contextlib.suppress(OSError):
                        old.shutdown(socket.SHUT_RDWR)
            if n < self.MOST + 50:
                self._open[request] = False
        if n >= self.MOST + 50:
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except BaseException:
            with self._open_lock:
                self._open.pop(request, None)
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self._open_lock:
                self._open.pop(request, None)

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError, socket.timeout)):  # those are visitors who left
            super().handle_error(request, client_address)


def _works_as(uid, gid):
    """Whether that user can use the data folder as it is. Tried in a process of its own, since there is no way back from it."""
    pid = os.fork()
    if pid:
        return os.waitpid(pid, 0)[1] == 0
    ok = False
    try:
        os.setgroups([])
        os.setgid(gid)
        os.setuid(uid)
        ok = os.access(DATA, os.R_OK | os.W_OK | os.X_OK)
        for d, _, files in os.walk(DATA):
            ok = ok and os.access(d, os.R_OK | os.W_OK | os.X_OK)
            for f in files:
                ok = ok and os.access(os.path.join(d, f), os.R_OK | (0 if f.endswith(".txt") else os.W_OK))
    finally:
        os._exit(0 if ok else 1)


def drop_root():
    """RUN_AS=1000:1000 (set in compose.yaml): hand the data folder to that user, then become it for good."""
    want = os.environ.get("RUN_AS", "").strip()
    if not want or os.getuid() != 0:
        return
    uid, _, gid = want.partition(":")
    uid, gid = int(uid), int(gid or uid)
    failed = None
    for d, _, files in os.walk(DATA):
        for f in (d, *(os.path.join(d, x) for x in files)):
            try:
                if (os.lstat(f).st_uid, os.lstat(f).st_gid) != (uid, gid):
                    os.lchown(f, uid, gid)
            except OSError as e:
                failed = e
    if failed and not _works_as(uid, gid):
        print(f"RUN_AS: can't hand {DATA} to user {uid} ({failed.strerror}), and that user can't write there, so JobRat runs as root. "
              f"Give the folder to user {uid}, or set RUN_AS to the user it belongs to", flush=True)
        return
    os.setgroups([])
    os.setgid(gid)
    os.setuid(uid)


def turn_password_off(args):
    """`server.py no-password EMAIL`: adds a person, or lets one back in who lost their password or phone."""
    if len(args) != 1 or "@" not in args[0]:
        raise SystemExit("usage: server.py no-password EMAIL")
    if not PASSWORD_LOGIN:
        raise SystemExit("JobRat's own sign-in is off on this server. Set PASSWORD_LOGIN=on first.")
    open_auth()
    email = args[0].strip().lower()
    _login.no_password(email)
    print(f"{email} now signs in with the email alone, and so does anyone else who knows it.\nThey can turn a password on in Settings.")


if __name__ == "__main__":
    drop_root()
    if sys.argv[1:2] == ["no-password"]:
        turn_password_off(sys.argv[2:])
        sys.exit()
    open_auth()
    if _login and _login.needs_setup:
        print(f"No account yet. Open {PUBLIC_URL or 'JobRat'} and create yours: the first visitor gets to.", flush=True)
    if DEMO:  # nothing to back up, and a visitor's typing never makes this server visit an address
        _logo_q.put = lambda *_: None
        _demo = demo.Demo(sys.modules[__name__], DATA, USERS_DIR)
        threading.Thread(target=_demo.loop, daemon=True).start()
    else:
        for job in (backup_loop, logo_worker):
            threading.Thread(target=job, daemon=True).start()
    print(f"jobrat on :{PORT}, data {DATA}", flush=True)
    Server(("0.0.0.0", PORT), H).serve_forever()
