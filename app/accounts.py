"""Accounts people open themselves: a link by email, Google sign-in, and deleting an account. Builds on login.py."""
import base64, hashlib, hmac, json, secrets, time, urllib.error, urllib.parse, urllib.request

import login
from login import Denied, digest

SCHEMA = """
CREATE TABLE IF NOT EXISTS links (
  hash TEXT PRIMARY KEY, kind TEXT NOT NULL,  -- password: sets one, opening the account if new. code: Google said yes, the two-step code is left
  email TEXT NOT NULL, user_id TEXT REFERENCES users(id) ON DELETE CASCADE, expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS google (
  sub TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS sign_up_limit (reached INTEGER PRIMARY KEY);  -- each limit that filled up: it stays closed even if people leave, until the limit is raised
"""
LINK_LIFE, CODE_LIFE = 3600, 600
GOOGLE_COOKIE = "jobrat_google"
AUTH, TOKEN = "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token"


def _back(to):
    """Where to go after signing in: only our own "connect an app" page."""
    return to if isinstance(to, str) and to.startswith("/oauth/authorize?") and len(to) < 3000 and to.isprintable() else ""


class Accounts:
    def __init__(self, conn, lock, signin, send, base, sign_up=False, google=("", ""), max_accounts=0):
        """send(to, subject, text) or None without email; base: the public address; google: (client id, secret); max_accounts: 0 is no limit."""
        self.db, self.lock, self.login, self.send, self.base, self.sign_up = conn, lock, signin, send, base, sign_up
        self.client, self.secret = google
        self.max = max_accounts
        with lock:
            conn.executescript(SCHEMA)

    # --- the limit on accounts
    @property
    def full(self):
        if not (self.sign_up and self.max):
            return False
        with self.lock:
            if self.db.execute("SELECT 1 FROM sign_up_limit WHERE reached>=?", (self.max,)).fetchone():
                return True
            if self.db.execute("SELECT COUNT(*) FROM users").fetchone()[0] < self.max:
                return False
            self.db.execute("INSERT INTO sign_up_limit VALUES(?)", (self.max,))
            print(f"sign-up: limit of {self.max} accounts reached", flush=True)
            return True

    def _room(self):
        if self.full:
            raise Denied("Sign-up is closed. This JobRat is not taking new accounts", 403, full=True)

    # --- links by email
    def _link(self, kind, email, uid, life):
        token, t = secrets.token_urlsafe(32), int(time.time())
        with self.lock:
            self.db.execute("DELETE FROM links WHERE expires_at<? OR (kind=? AND email=?)", (t, kind, email))
            self.db.execute("INSERT INTO links VALUES(?,?,?,?,?)", (digest(token), kind, email, uid, t + life))
        return token

    def ask(self, email, ip, fresh=False):
        """Same answer whether or not the email has an account. fresh: sent from the page that opens one."""
        if fresh:
            self._room()
        email = str(email or "").strip().lower()
        if len(email) > 254 or not login.EMAIL.fullmatch(email):
            raise Denied("Enter your full email address", field="email")
        self.login._attempt("link ip " + ip)
        self.login._attempt("link " + email, 3)
        user = self.login.find_user(email)
        if user and not user["disabled"]:
            token = self._link("password", email, user["id"], LINK_LIFE)
            self.send(email, "Choose a new password for JobRat",
                      f"Someone asked for a new password for your JobRat account. If it was you, open this link within an hour:\n\n{self.base}/password#{token}\n\nIf it wasn't you, ignore this email. Your password stays as it is.")
        elif not user and self.sign_up and not self.full:
            token = self._link("password", email, None, LINK_LIFE)
            self.send(email, "Finish opening your JobRat account",
                      f"Open this link within an hour to choose a password:\n\n{self.base}/password#{token}\n\nIf you didn't ask for an account, ignore this email and none is opened.")

    def _find(self, kind, token):
        with self.lock:
            row = self.db.execute("SELECT * FROM links WHERE hash=? AND kind=? AND expires_at>=?", (digest(str(token or "")), kind, int(time.time()))).fetchone()
        if not row:
            raise Denied("This link is used or too old. Ask for a new one", 410)
        return row

    def look(self, token):
        row = self._find("password", token)
        if row["user_id"] is None and not self.login.find_user(row["email"]):
            self._room()
        return {"email": row["email"], "new": row["user_id"] is None}

    def use(self, token, password):
        """Sets the password. Returns a session token, or None when a two-step code is still needed."""
        row = self._find("password", token)
        stored = login.hash_password(login.new_password(password))
        with self.lock:
            if row["user_id"] is None and not self.login.find_user(row["email"]):
                self._room()
            if not self.db.execute("DELETE FROM links WHERE hash=?", (row["hash"],)).rowcount:
                raise Denied("This link is used or too old. Ask for a new one", 410)
            uid = row["user_id"]
            if uid is None:
                had = self.login.find_user(row["email"])  # opened with Google meanwhile
                uid = had["id"] if had else self._open(row["email"])
            self.db.execute("INSERT INTO logins(user_id,password) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET password=excluded.password", (uid, stored))
            self.db.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
            two = self.db.execute("SELECT 1 FROM logins WHERE user_id=? AND totp IS NOT NULL", (uid,)).fetchone()
            self.login._forgive_all(uid)
            return None if two else self.login._start(uid)

    def _open(self, email, welcome=True):
        uid = "u" + secrets.token_hex(6)  # not made from the email, and never used twice
        self.login.make_user(email, uid)
        self.db.execute("INSERT INTO logins(user_id,password) VALUES(?,?)", (uid, login.NO_PASSWORD))
        self.full  # the last place taken closes sign-up for good
        if welcome and self.send:
            self.send(email, "Thank you for joining JobRat",
                      f"Thank you for opening a JobRat account. It is ready to use:\n\n{self.base}\n\nA good first step is to add the jobs you have already applied to, then the date of your next interview.\n\nYou can download everything you put in, or delete the account, in Settings.\n\nYou're getting this because this address was used to open an account at {self.base}.")
        return uid

    # --- Google
    def google_start(self, back=""):
        """(address to send the browser to, cookie that ties the answer to this browser)."""
        state, nonce, verifier = (secrets.token_urlsafe(24) for _ in range(3))
        verifier += secrets.token_urlsafe(24)
        back = _back(back)
        cookie = base64.urlsafe_b64encode(json.dumps([state, nonce, verifier, back]).encode()).decode().rstrip("=")
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        return AUTH + "?" + urllib.parse.urlencode({
            "client_id": self.client, "redirect_uri": self.base + "/auth/google/callback", "response_type": "code", "scope": "openid email",
            "state": state, "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "select_account"}), cookie

    def _claims(self, code, verifier):
        data = urllib.parse.urlencode({"client_id": self.client, "client_secret": self.secret, "code": code, "code_verifier": verifier,
                                       "grant_type": "authorization_code", "redirect_uri": self.base + "/auth/google/callback"}).encode()
        with urllib.request.urlopen(urllib.request.Request(TOKEN, data), timeout=10) as r:
            part = json.loads(r.read(100_000))["id_token"].split(".")[1]
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))  # straight from Google over TLS, so its signature adds nothing

    def google_finish(self, args, cookie):
        """(session token or None, page to open)."""
        try:
            state, nonce, verifier, back = json.loads(base64.urlsafe_b64decode(cookie + "=" * (-len(cookie) % 4)))
        except (ValueError, TypeError):
            raise Denied("Google sign-in took too long. Try again") from None
        if not hmac.compare_digest(str(state).encode(), args.get("state", "").encode()):
            raise Denied("Google sign-in took too long. Try again")
        if "code" not in args:
            raise Denied("Google sign-in was cancelled")
        try:
            c = self._claims(args["code"], verifier)
        except (OSError, KeyError, ValueError, IndexError) as e:
            print(f"google: {type(e).__name__}", flush=True)
            raise Denied("Google did not answer. Try again") from None
        if c.get("iss") not in ("https://accounts.google.com", "accounts.google.com") or c.get("aud") != self.client \
                or not c.get("sub") or c.get("exp", 0) < time.time() or c.get("nonce") != nonce:
            raise Denied("Google's answer was not valid. Try again")
        email = str(c.get("email") or "").strip().lower()
        with self.lock:
            row = self.db.execute("SELECT user_id FROM google WHERE sub=?", (c["sub"],)).fetchone()
            uid = row["user_id"] if row else None
            if not uid:
                if c.get("email_verified") is not True or not login.EMAIL.fullmatch(email):
                    raise Denied("Google has not confirmed your email address")
                user = self.login.find_user(email)
                # Google vouches for who owns the address today only where it runs the mail
                if user and not (email.endswith("@gmail.com") or c.get("hd")):
                    raise Denied("You already have an account with this email. Sign in with your password")
                if not user and not self.sign_up:
                    raise Denied("There is no JobRat account for this Google account")
                if not user:
                    self._room()
                uid = user["id"] if user else self._open(email, welcome=False)  # Google sign-ups asked for no email
                self.db.execute("INSERT INTO google VALUES(?,?)", (c["sub"], uid))
            user = self.db.execute("SELECT u.disabled, l.totp FROM users u LEFT JOIN logins l ON l.user_id=u.id WHERE u.id=?", (uid,)).fetchone()
            if user["disabled"]:
                raise Denied("This account is turned off")
            if user["totp"]:
                return None, "/code#" + self._link("code", uid, uid, CODE_LIFE)
            return self.login._start(uid), _back(back) or "/"

    def has_google(self, user_id):
        with self.lock:
            return bool(self.db.execute("SELECT 1 FROM google WHERE user_id=?", (user_id,)).fetchone())

    def google_code(self, token, code):
        row = self._find("code", token)
        self.login._attempt("code " + row["user_id"])
        who = self.login._one("SELECT * FROM logins WHERE user_id=? AND totp IS NOT NULL", (row["user_id"],))
        if not who or not self.login._second_step(who, code):
            raise Denied("That code is wrong or already used. Enter the newest one", 401, field="code")
        self.login._forgive("code " + row["user_id"])
        with self.lock:
            if not self.db.execute("DELETE FROM links WHERE hash=?", (row["hash"],)).rowcount:
                raise Denied("Sign in again", 410)
            return self.login._start(row["user_id"])

    # --- leaving
    def confirm_delete(self, user, b):
        """The password, or the account's email where there is no password."""
        row = self.login._one("SELECT password FROM logins WHERE user_id=?", (user["id"],))
        if row and row["password"] not in ("", login.NO_PASSWORD):
            self.login._confirm(user["id"], b.get("current"))
        elif str(b.get("email") or "").strip().lower() != user["email"]:
            raise Denied("Type the email shown above", field="email")
