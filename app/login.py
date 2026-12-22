"""Built-in sign-in: password, optional authenticator codes, recovery codes and browser sessions. Standard library only."""
import base64, hashlib, hmac, re, secrets, struct, threading, time
from urllib.parse import quote

SCHEMA = """
CREATE TABLE IF NOT EXISTS logins (
  user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  password TEXT NOT NULL,             -- '' once turned off: the email alone signs in. '!' never set: only Google or an emailed link signs in
  totp TEXT,                          -- authenticator secret, set while two-step sign-in is on
  totp_pending TEXT,                  -- offered but not yet confirmed with a code
  totp_step INTEGER NOT NULL DEFAULT 0  -- last code used; a code works once
);
CREATE TABLE IF NOT EXISTS sessions (
  hash TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at INTEGER NOT NULL,
  used_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS recovery_codes (
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  hash TEXT NOT NULL,
  PRIMARY KEY(user_id, hash)
);
DROP TABLE IF EXISTS setup_codes;
"""
COOKIE = "jobrat_session"
IDLE = 30 * 86400        # a session ends after this long unused
COOKIE_AGE = 400 * 86400  # the longest browsers keep a cookie; the server decides the rest
TRIES, WINDOW = 10, 900
MANY = 100  # wrong passwords for one account from everywhere, or from one address for any account
MIN_PASSWORD, MAX_PASSWORD = 12, 256
NO_PASSWORD = "!"
EMAIL = re.compile(r"[^@\s<>\"',;:()\[\]\\]+@[^@\s<>\"',;:()\[\]\\]+\.[^@\s<>\"',;:()\[\]\\]+")


class Denied(Exception):
    def __init__(self, message, status=400, **extra):
        super().__init__(message)
        self.status, self.extra = status, extra


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


# Two at a time: each scrypt run holds 32 MB.
_slots = threading.Semaphore(2)


def _derive(scheme, password, salt):
    if not _slots.acquire(timeout=10):
        raise Denied("Too many people are signing in. Try again in a minute", 503)
    try:
        if scheme == "scrypt":
            return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 15, r=8, p=3, maxmem=64 * 1024 * 1024)
        return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
    finally:
        _slots.release()


def hash_password(password):
    scheme = "scrypt" if hasattr(hashlib, "scrypt") else "pbkdf2"  # Apple's own Python has no scrypt
    salt = secrets.token_bytes(16)
    return f"{scheme}${salt.hex()}${_derive(scheme, password, salt).hex()}"


def check_password(password, stored):
    if stored in ("", NO_PASSWORD):
        return False
    scheme, salt, want = stored.split("$")
    return hmac.compare_digest(_derive(scheme, password, bytes.fromhex(salt)).hex(), want)


def new_password(value):
    if not isinstance(value, str) or len(value) < MIN_PASSWORD:
        raise Denied(f"Use a password of at least {MIN_PASSWORD} characters", field="password")
    if len(value) > MAX_PASSWORD:
        raise Denied(f"Use a password of at most {MAX_PASSWORD} characters", field="password")
    return value


def totp_at(secret, step, digits=6):
    """RFC 6238, SHA-1, 30-second steps: what every authenticator app uses."""
    mac = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    at = mac[-1] & 15
    return str((struct.unpack(">I", mac[at:at + 4])[0] & 0x7FFFFFFF) % 10 ** digits).zfill(digits)


def totp_step(secret, code, now=None):
    """The time step a code belongs to (30 seconds of clock drift allowed either way), or None."""
    cur, found = int((time.time() if now is None else now) // 30), None
    for step in (cur - 1, cur, cur + 1):
        if hmac.compare_digest(totp_at(secret, step), code):
            found = step
    return found


def _tidy(code):
    return "".join(c for c in str(code or "").upper() if c.isascii() and c.isalnum())


def _new_code(groups, size):
    raw = "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(groups * size))
    return "-".join(raw[i:i + size] for i in range(0, len(raw), size))


class Login:
    """`find_user(email)` returns an existing account or None; `make_user(email)` also creates one."""

    def __init__(self, conn, lock, find_user, make_user, open_to_all=False):
        self.open_to_all = open_to_all  # anyone may open an account, so an email alone never signs in
        self.db, self.lock, self.find_user, self.make_user = conn, lock, find_user, make_user
        self.tries, self.tries_lock = {}, threading.Lock()
        self.dummy = hash_password(secrets.token_hex(16))
        with lock:
            conn.executescript(SCHEMA)

    def _one(self, sql, args=()):
        with self.lock:
            return self.db.execute(sql, args).fetchone()

    # --- guessing limit: counted before the check, so parallel guesses cannot slip past it
    def _attempt(self, key, limit=TRIES):
        t = time.time()
        with self.tries_lock:
            for k in [k for k, v in self.tries.items() if v[-1] < t - WINDOW]:
                del self.tries[k]
            seen = [x for x in self.tries.get(key, []) if x >= t - WINDOW]
            if len(seen) >= limit:
                wait = max(1, int((seen[0] + WINDOW - t) // 60) + 1)
                raise Denied(f"Too many tries. Wait {wait} minute{'' if wait == 1 else 's'}, then try again", 429)
            self.tries[key] = seen + [t]

    def _forgive(self, key, every=True):
        with self.tries_lock:
            left = [] if every else self.tries.get(key, [])[:-1]
            if left:
                self.tries[key] = left
            else:
                self.tries.pop(key, None)

    def _forgive_all(self, uid):
        """The account has a new password, or none: earlier wrong ones no longer count, wherever they came from."""
        with self.tries_lock:
            for k in [k for k in self.tries if k in (uid, "all " + uid, "code " + uid) or k.startswith(uid + " ")]:
                del self.tries[k]

    # --- accounts
    @property
    def needs_setup(self):
        # any account counts, not just one with a password: its jobs must not go to whoever types its email first
        return not self.open_to_all and not self._one("SELECT 1 FROM users LIMIT 1")

    @property
    def auto(self):
        """One account, password off: there is nothing to ask, so no sign-in page."""
        if self.open_to_all:
            return None
        with self.lock:
            rows = self.db.execute("SELECT u.email, u.disabled, l.password FROM users u LEFT JOIN logins l ON l.user_id=u.id LIMIT 2").fetchall()
        return rows[0]["email"] if len(rows) == 1 and rows[0]["password"] == "" and not rows[0]["disabled"] else None

    def setup(self, email, password):
        """The first account. An empty password leaves it off."""
        email = str(email or "").strip().lower()
        if "@" not in email or len(email) > 254:
            raise Denied("Enter your full email address", field="email")
        taken = Denied("This server already has an account. Reload the page to sign in", 409)
        if not self.needs_setup:  # before the slow hash, which anyone could ask for otherwise
            raise taken
        stored = hash_password(new_password(password)) if password else ""
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                if not self.needs_setup:
                    raise taken
                uid = self.make_user(email)["id"]
                self.db.execute("INSERT INTO logins(user_id,password) VALUES(?,?)", (uid, stored))
                token = self._start(uid)
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
        return token

    def no_password(self, email):
        """For the person running the server: add someone, or let them back in. Turns password and two-step off."""
        if self.open_to_all:
            raise Denied("Anyone can open an account on this server, so an email alone can't sign in. They can use \"Forgot your password?\"")
        with self.lock:
            user = self.make_user(email)
            if not user:
                raise Denied("This account is turned off", 403)
            self._clear(user["id"])
        self._forgive_all(user["id"])

    def _clear(self, uid, keep=""):
        self.db.execute("INSERT OR REPLACE INTO logins(user_id,password) VALUES(?,'')", (uid,))
        self.db.execute("DELETE FROM recovery_codes WHERE user_id=?", (uid,))
        self.db.execute("DELETE FROM sessions WHERE user_id=? AND hash<>?", (uid, digest(keep)))

    # --- signing in
    def sign_in(self, email, password, code=None, ip="", own_ip=False):
        """ip: where this comes from. own_ip: it is the visitor's own address, not that of a proxy everyone comes through."""
        email = str(email or "").strip().lower()[:254] or self.auto or ""
        password = str(password or "")[:MAX_PASSWORD + 1]
        user = self.find_user(email)
        if not user and "@" not in email:  # a username; only with a password on, as a short name alone is too easy to guess
            user = self._one("SELECT u.* FROM users u JOIN logins l ON l.user_id=u.id WHERE u.id=? AND l.password<>''", (email,))
        row = self._one("SELECT * FROM logins WHERE user_id=?", (user["id"],)) if user else None
        if row and row["password"] == "" and not self.open_to_all:
            return self._start(row["user_id"])
        if not password:
            raise Denied("Enter your password", 401, needPassword=True)
        # Counted per address, so a stranger's wrong guesses don't keep the owner out. The wider limits stop guessing from many places.
        name = user["id"] if user else "?" + email
        keys = [(f"{name} {ip}", TRIES), ("all " + name, MANY)] + ([("ip " + ip, MANY)] if own_ip else [])
        for i, (key, most) in enumerate(keys):
            try:
                self._attempt(key, most)
            except Denied:
                for k, _ in keys[:i]:
                    self._forgive(k, every=False)
                raise
        ok = check_password(password, row["password"] if row and row["password"] not in ("", NO_PASSWORD) else self.dummy)  # same work for an unknown email
        if not (ok and row):
            raise Denied("Email or password is wrong", 401)
        if row["totp"]:
            if not _tidy(code):
                for k, _ in keys:
                    self._forgive(k, every=False)
                raise Denied("Enter the code from your authenticator app", 401, needCode=True)
            self._attempt("code " + row["user_id"])  # a code is short, so this limit is the same from everywhere. Only someone with the password gets here
            if not self._second_step(row, code):
                raise Denied("That code is wrong or already used. Enter the newest one", 401, needCode=True)
        self._forgive(keys[0][0])
        for k in ["all " + name] + (["ip " + ip] if own_ip else []):
            self._forgive(k, every=False)
        self._forgive("code " + name)
        with self.lock:
            # the password may have changed while this one was being checked
            if not self.db.execute("SELECT 1 FROM logins WHERE user_id=? AND password=?", (row["user_id"], row["password"])).fetchone():
                raise Denied("Email or password is wrong", 401)
            return self._start(row["user_id"])

    def _second_step(self, row, code):
        code, uid = _tidy(code), row["user_id"]
        step = totp_step(row["totp"], code)
        with self.lock:
            if step:
                return self.db.execute("UPDATE logins SET totp_step=? WHERE user_id=? AND totp=? AND totp_step<?", (step, uid, row["totp"], step)).rowcount == 1
            return self.db.execute("DELETE FROM recovery_codes WHERE user_id=? AND hash=?", (uid, digest(code))).rowcount == 1

    # --- sessions: the browser holds the token, the database only its hash
    def _start(self, user_id):
        token, t = secrets.token_urlsafe(32), int(time.time())
        with self.lock:
            self.db.execute("DELETE FROM sessions WHERE used_at<?", (t - IDLE,))
            self.db.execute("INSERT INTO sessions VALUES(?,?,?,?)", (digest(token), user_id, t, t))
        return token

    def session(self, token):
        t, h = int(time.time()), digest(token)
        with self.lock:
            row = self.db.execute("SELECT u.*, s.used_at FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.hash=? AND s.used_at>=? AND u.disabled=0",
                                  (h, t - IDLE)).fetchone()
            if not row:
                return None
            if row["used_at"] < t - 3600:
                self.db.execute("UPDATE sessions SET used_at=? WHERE hash=?", (t, h))
        user = dict(row)
        del user["used_at"]
        return user

    def sign_out(self, token):
        with self.lock:
            self.db.execute("DELETE FROM sessions WHERE hash=?", (digest(token),))

    # --- the signed-in person's own settings
    def status(self, user_id):
        row = self._one("SELECT totp IS NOT NULL AS on_, password NOT IN ('','!') AS pw FROM logins WHERE user_id=?", (user_id,))
        left = self._one("SELECT COUNT(*) FROM recovery_codes WHERE user_id=?", (user_id,))[0]
        return {"password": bool(row and row["pw"]), "mustHavePassword": self.open_to_all, "twoStep": bool(row and row["on_"]), "recoveryLeft": left, "auto": bool(self.auto)}

    def _confirm(self, user_id, password):
        row = self._one("SELECT * FROM logins WHERE user_id=?", (user_id,))
        if row and row["password"] == "" and not self.open_to_all:
            return row
        self._attempt(user_id)
        if not row or not check_password(str(password or "")[:MAX_PASSWORD + 1], row["password"]):
            raise Denied("Your current password is wrong", field="current")
        self._forgive(user_id)
        return row

    def change_password(self, user_id, current, password, keep):
        new_password(password)
        old = self._confirm(user_id, current)
        stored = hash_password(password)
        with self.lock:
            if not self.db.execute("UPDATE logins SET password=? WHERE user_id=? AND password=?", (stored, user_id, old["password"])).rowcount:
                raise Denied("Your password was just changed somewhere else", 409)
            self.db.execute("DELETE FROM sessions WHERE user_id=? AND hash<>?", (user_id, digest(keep)))

    def password_off(self, user_id, current, keep):
        if self.open_to_all:
            raise Denied("Accounts on this server need a password")
        old = self._confirm(user_id, current)
        with self.lock:
            if not self._one("SELECT 1 FROM logins WHERE user_id=? AND password=?", (user_id, old["password"])):
                raise Denied("Your password was just changed somewhere else", 409)
            self._clear(user_id, keep)

    def two_step_start(self, user_id, email, password):
        row = self._confirm(user_id, password)
        if row["password"] == "":
            raise Denied("Set a password first")
        if row["totp"]:
            raise Denied("Two-step sign-in is already on")
        secret = base64.b32encode(secrets.token_bytes(20)).decode()
        with self.lock:
            self.db.execute("UPDATE logins SET totp_pending=? WHERE user_id=? AND totp IS NULL AND password<>''", (secret, user_id))
        return {"secret": secret, "uri": f"otpauth://totp/JobRat:{quote(email)}?secret={secret}&issuer=JobRat"}

    def two_step_finish(self, user_id, code):
        self._attempt(user_id)
        row = self._one("SELECT * FROM logins WHERE user_id=? AND totp IS NULL AND totp_pending IS NOT NULL", (user_id,))
        if not row:
            raise Denied("Start two-step sign-in again", 409)
        step = totp_step(row["totp_pending"], _tidy(code))
        if not step:
            raise Denied("That code is wrong. Enter the newest one from your app", field="code")
        codes = [_new_code(2, 5) for _ in range(8)]
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                if not self.db.execute("UPDATE logins SET totp=totp_pending, totp_pending=NULL, totp_step=? WHERE user_id=? AND totp_pending=?",
                                       (step, user_id, row["totp_pending"])).rowcount:
                    raise Denied("Start two-step sign-in again", 409)
                self.db.execute("DELETE FROM recovery_codes WHERE user_id=?", (user_id,))
                self.db.executemany("INSERT INTO recovery_codes VALUES(?,?)", [(user_id, digest(_tidy(c))) for c in codes])
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
        self._forgive(user_id)
        return codes

    def two_step_off(self, user_id, password):
        self._confirm(user_id, password)
        with self.lock:
            self.db.execute("UPDATE logins SET totp=NULL, totp_pending=NULL WHERE user_id=?", (user_id,))
            self.db.execute("DELETE FROM recovery_codes WHERE user_id=?", (user_id,))
