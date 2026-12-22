"""Sign-in for Claude and other AI apps: OAuth 2.1 with PKCE and dynamic client registration. Standard library only.

An app registers, sends the person to /oauth/authorize, and swaps the one-time code for a short access token.
Access tokens open /api/mcp and nothing else. The database holds only hashes.
A phone app comes back to its own address (com.example.app:/path, as RFC 8252 describes) and swaps its access token once
for a JobRat key, the same as one made under Settings, at /api/app-key.
"""
import base64, hashlib, hmac, json, re, secrets, time
from urllib.parse import urlencode, urlsplit

SCHEMA = """
CREATE TABLE IF NOT EXISTS oauth_clients (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, redirects TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS oauth_codes (
  hash TEXT PRIMARY KEY, client_id TEXT NOT NULL, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  redirect TEXT NOT NULL, challenge TEXT NOT NULL, expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS oauth_grants (
  id TEXT PRIMARY KEY, client_id TEXT NOT NULL, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at INTEGER NOT NULL, used_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS oauth_tokens (
  hash TEXT PRIMARY KEY, kind TEXT NOT NULL,  -- access or refresh
  grant_id TEXT NOT NULL REFERENCES oauth_grants(id) ON DELETE CASCADE,
  expires_at INTEGER NOT NULL, spent_at INTEGER  -- spent: a refresh token already swapped for a new one
);
"""
CODE_LIFE, ACCESS_LIFE, REFRESH_LIFE = 300, 3600, 90 * 86400
GRACE = 60           # a refresh token still works this long after use, in case the reply was lost on the way
MAX_CLIENTS = 5000   # registration is open to anyone, so unused entries are cleared, and the oldest of them make room at this many
LOOPBACK = ("localhost", "127.0.0.1", "::1")
OWN_SCHEME = re.compile(r"[a-z][a-z0-9+-]*(\.[a-z0-9+-]+)+")  # reverse domain name, such as com.stefan-bc.jobrat


class OAuthError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code, self.status = code, status


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def _redirect_ok(url):
    if not isinstance(url, str) or len(url) > 500 or any(c <= " " for c in url):
        return False
    try:
        p = urlsplit(url)
        p.port
    except ValueError:
        return False
    if OWN_SCHEME.fullmatch(p.scheme):
        return not p.netloc and p.path.startswith("/") and not p.fragment
    if p.fragment or p.username or p.password or not p.hostname:
        return False
    return p.scheme == "https" or (p.scheme == "http" and p.hostname in LOOPBACK)


def _same_redirect(asked, registered):
    """Exact match, except that an app on the person's own computer may use any port."""
    if asked == registered:
        return True
    a, r = urlsplit(asked), urlsplit(registered)
    return a.scheme == r.scheme == "http" and a.hostname in LOOPBACK and a.hostname == r.hostname and (a.path, a.query) == (r.path, r.query)


class OAuth:
    def __init__(self, conn, lock):
        self.db, self.lock = conn, lock
        with lock:
            conn.executescript(SCHEMA)

    # --- addresses that apps read first
    @staticmethod
    def resource_metadata(base):
        return {"resource": base + "/api/mcp", "authorization_servers": [base], "bearer_methods_supported": ["header"], "resource_name": "JobRat"}

    @staticmethod
    def server_metadata(base):
        return {"issuer": base, "authorization_endpoint": base + "/oauth/authorize", "token_endpoint": base + "/oauth/token",
                "registration_endpoint": base + "/oauth/register", "revocation_endpoint": base + "/oauth/revoke",
                "response_types_supported": ["code"], "grant_types_supported": ["authorization_code", "refresh_token"],
                "code_challenge_methods_supported": ["S256"], "token_endpoint_auth_methods_supported": ["none"]}

    # --- registration
    def register(self, b):
        redirects = b.get("redirect_uris") if isinstance(b, dict) else None
        if not isinstance(redirects, list) or not 1 <= len(redirects) <= 10 or not all(_redirect_ok(r) for r in redirects):
            raise OAuthError("invalid_redirect_uri", "redirect_uris must be https addresses, http on localhost, or an app's own address such as com.example.app:/back")
        name = "".join(c for c in str(b.get("client_name") or "") if c.isprintable()).strip()[:60] or "An app"
        cid, t = secrets.token_urlsafe(16), int(time.time())
        with self.lock:
            self.db.execute("DELETE FROM oauth_clients WHERE created_at<? AND id NOT IN (SELECT client_id FROM oauth_grants)", (t - 86400,))
            over = self.db.execute("SELECT COUNT(*) FROM oauth_clients").fetchone()[0] - MAX_CLIENTS + 1
            if over > 0 and self.db.execute("DELETE FROM oauth_clients WHERE id IN (SELECT id FROM oauth_clients WHERE id NOT IN (SELECT client_id FROM oauth_grants) "
                                            "AND id NOT IN (SELECT client_id FROM oauth_codes) ORDER BY created_at, rowid LIMIT ?)", (over,)).rowcount < over:
                raise OAuthError("temporarily_unavailable", "Too many apps registered. Try again later", 503)
            self.db.execute("INSERT INTO oauth_clients VALUES(?,?,?,?)", (cid, name, json.dumps(redirects), t))
        return {"client_id": cid, "client_id_issued_at": t, "client_name": name, "redirect_uris": redirects,
                "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"], "token_endpoint_auth_method": "none"}

    # --- the page where the person says yes or no
    def check(self, a, base):
        """What the page shows. Errors here are never sent on to the redirect address: it is not trusted yet."""
        with self.lock:
            c = self.db.execute("SELECT * FROM oauth_clients WHERE id=?", (str(a.get("client_id") or ""),)).fetchone()
        if not c:
            raise OAuthError("invalid_client", "JobRat doesn't know this app. Remove the connection in the app and add it again")
        redirect = str(a.get("redirect_uri") or "")
        if not _redirect_ok(redirect) or not any(_same_redirect(redirect, r) for r in json.loads(c["redirects"])):
            raise OAuthError("invalid_redirect_uri", "This app asked to be sent to an address it didn't register")
        if a.get("response_type") != "code":
            raise OAuthError("unsupported_response_type", "response_type must be code")
        challenge = str(a.get("code_challenge") or "")
        if a.get("code_challenge_method") != "S256" or not 43 <= len(challenge) <= 128:
            raise OAuthError("invalid_request", "PKCE with S256 is required")
        if a.get("resource") and str(a["resource"]).rstrip("/") not in (base, base + "/api/mcp"):
            raise OAuthError("invalid_target", "This app asked for a different server")
        return {"client": c["id"], "name": c["name"], "redirect": redirect, "host": urlsplit(redirect).hostname or "", "challenge": challenge}

    def answer(self, a, base, user_id, allow):
        ok = self.check(a, base)
        out = {"state": str(a["state"])} if a.get("state") else {}
        if allow:
            code = secrets.token_urlsafe(32)
            with self.lock:
                self.db.execute("DELETE FROM oauth_codes WHERE expires_at<?", (int(time.time()),))
                self.db.execute("INSERT INTO oauth_codes VALUES(?,?,?,?,?,?)",
                                (digest(code), ok["client"], user_id, ok["redirect"], ok["challenge"], int(time.time()) + CODE_LIFE))
            out = {"code": code, "iss": base, **out}
        else:
            out = {"error": "access_denied", **out}
        return ok["redirect"] + ("&" if "?" in ok["redirect"] else "?") + urlencode(out)

    # --- tokens
    def token(self, f, base):
        if f.get("resource") and f["resource"].rstrip("/") not in (base, base + "/api/mcp"):
            raise OAuthError("invalid_target", "Wrong resource")
        if f.get("grant_type") == "authorization_code":
            return self._from_code(f)
        if f.get("grant_type") == "refresh_token":
            return self._from_refresh(f)
        raise OAuthError("unsupported_grant_type", "Use authorization_code or refresh_token")

    def _from_code(self, f):
        t, bad = int(time.time()), OAuthError("invalid_grant", "The code is wrong, used or too old")
        h = digest(f.get("code", ""))
        with self.lock:
            row = self.db.execute("SELECT * FROM oauth_codes WHERE hash=?", (h,)).fetchone()
            if not row or not self.db.execute("DELETE FROM oauth_codes WHERE hash=?", (h,)).rowcount:  # one try each
                raise bad
            made = base64.urlsafe_b64encode(hashlib.sha256(f.get("code_verifier", "").encode()).digest()).rstrip(b"=").decode()
            if row["expires_at"] < t or row["client_id"] != f.get("client_id") or row["redirect"] != f.get("redirect_uri") \
                    or not hmac.compare_digest(made, row["challenge"]):
                raise bad
            gid = secrets.token_hex(8)
            self.db.execute("INSERT INTO oauth_grants VALUES(?,?,?,?,?)", (gid, row["client_id"], row["user_id"], t, t))
            return self._issue(gid, t)

    def _from_refresh(self, f):
        t, bad = int(time.time()), OAuthError("invalid_grant", "Connect the app again")
        with self.lock:
            row = self.db.execute("SELECT t.*, g.client_id FROM oauth_tokens t JOIN oauth_grants g ON g.id=t.grant_id JOIN users u ON u.id=g.user_id "
                                  "WHERE t.hash=? AND t.kind='refresh' AND u.disabled=0", (digest(f.get("refresh_token", "")),)).fetchone()
            if not row or row["expires_at"] < t or row["client_id"] != f.get("client_id"):
                raise bad
            if row["spent_at"] and row["spent_at"] < t - GRACE:  # an old one came back: someone may have copied it
                self.db.execute("DELETE FROM oauth_grants WHERE id=?", (row["grant_id"],))
                raise bad
            self.db.execute("UPDATE oauth_tokens SET spent_at=coalesce(spent_at,?) WHERE hash=?", (t, row["hash"]))
            return self._issue(row["grant_id"], t)

    def _issue(self, gid, t):
        access, refresh = "jra_" + secrets.token_urlsafe(32), "jrr_" + secrets.token_urlsafe(32)
        self.db.execute("DELETE FROM oauth_tokens WHERE expires_at<?", (t,))
        self.db.execute("DELETE FROM oauth_grants WHERE created_at<? AND id NOT IN (SELECT grant_id FROM oauth_tokens)", (t - CODE_LIFE,))
        self.db.executemany("INSERT INTO oauth_tokens VALUES(?,?,?,?,NULL)",
                            [(digest(access), "access", gid, t + ACCESS_LIFE), (digest(refresh), "refresh", gid, t + REFRESH_LIFE)])
        return {"access_token": access, "token_type": "Bearer", "expires_in": ACCESS_LIFE, "refresh_token": refresh}

    def user(self, access):
        t = int(time.time())
        with self.lock:
            row = self.db.execute("SELECT u.*, g.id AS grant_id, g.used_at FROM oauth_tokens t JOIN oauth_grants g ON g.id=t.grant_id JOIN users u ON u.id=g.user_id "
                                  "WHERE t.hash=? AND t.kind='access' AND t.expires_at>=? AND u.disabled=0", (digest(access), t)).fetchone()
            if not row:
                return None
            if row["used_at"] < t - 60:
                self.db.execute("UPDATE oauth_grants SET used_at=? WHERE id=?", (t, row["grant_id"]))
        return {k: row[k] for k in row.keys() if k not in ("grant_id", "used_at")}

    def hand_over(self, access):
        """(user, app name) for a phone app swapping its access token for a key. The sign-in is used up by this."""
        with self.lock:
            row = self.db.execute("SELECT g.id AS gid, g.user_id, c.name, c.redirects FROM oauth_tokens t JOIN oauth_grants g ON g.id=t.grant_id JOIN oauth_clients c ON c.id=g.client_id "
                                  "WHERE t.hash=? AND t.kind='access' AND t.expires_at>=?", (digest(access or ""), int(time.time()))).fetchone()
            if not row or not OWN_SCHEME.fullmatch(urlsplit(json.loads(row["redirects"])[0]).scheme):
                return None
            self.db.execute("DELETE FROM oauth_grants WHERE id=?", (row["gid"],))
        return row["user_id"], row["name"]

    def revoke(self, token):
        with self.lock:
            self.db.execute("DELETE FROM oauth_grants WHERE id=(SELECT grant_id FROM oauth_tokens WHERE hash=?)", (digest(token or ""),))

    # --- Settings
    def grants(self, user_id):
        with self.lock:
            rows = self.db.execute("SELECT g.id, c.name, c.redirects, g.created_at, g.used_at FROM oauth_grants g JOIN oauth_clients c ON c.id=g.client_id "
                                   "WHERE g.user_id=? ORDER BY g.created_at DESC", (user_id,)).fetchall()
        return [{"id": r["id"], "name": r["name"], "host": urlsplit(json.loads(r["redirects"])[0]).hostname or "", "created_at": r["created_at"], "used_at": r["used_at"]} for r in rows]

    def disconnect(self, user_id, gid):
        with self.lock:
            if not self.db.execute("DELETE FROM oauth_grants WHERE id=? AND user_id=?", (gid, user_id)).rowcount:
                raise ValueError("That app is already disconnected")
