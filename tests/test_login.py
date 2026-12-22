import base64, http.client, json, os, sys, tempfile, threading, time, unittest
from http.server import ThreadingHTTPServer
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import login, server

GOOD = "correct horse battery"
EMAIL = "alex@example.com"
RFC = base64.b32encode(b"12345678901234567890").decode()


class Totp(unittest.TestCase):
    def test_rfc_6238_vectors(self):
        for t, want in ((59, "94287082"), (1111111109, "07081804"), (1234567890, "89005924"), (20000000000, "65353130")):
            self.assertEqual(login.totp_at(RFC, t // 30, 8), want)

    def test_drift(self):
        now = 1_000_000_000
        for off, ok in ((-60, False), (-30, True), (0, True), (30, True), (60, False)):
            code = login.totp_at(RFC, (now + off) // 30)
            self.assertEqual(login.totp_step(RFC, code, now) is not None, ok, off)


class Passwords(unittest.TestCase):
    def test_both_schemes(self):
        h = login.hash_password(GOOD)
        self.assertTrue(login.check_password(GOOD, h))
        self.assertFalse(login.check_password(GOOD + "x", h))
        with mock.patch.object(login, "hashlib", SimpleNamespace(pbkdf2_hmac=login.hashlib.pbkdf2_hmac)):
            h = login.hash_password(GOOD)
        self.assertTrue(h.startswith("pbkdf2$"))
        self.assertTrue(login.check_password(GOOD, h))


class Site(unittest.TestCase):
    """Over real HTTP, with password hashing made cheap."""

    def setUp(self):
        d = tempfile.mkdtemp()
        cheap = lambda scheme, pw, salt: login.hashlib.sha256(salt + pw.encode()).digest()
        for p in (mock.patch.multiple(server, DATA=d, AUTH_DB_PATH=d + "/auth.db", USERS_DIR=d + "/users", LEGACY_DB_PATH=d + "/jobs.db",
                                      _user_pool=server.UserDBPool(), PASSWORD_LOGIN=True, DEV_USER="", _login=None, _auth_db=None),
                  mock.patch.object(login, "_derive", cheap)):
            p.start()
            self.addCleanup(p.stop)
        server.open_auth()
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def req(self, method, path, body=None, cookie=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=10)
        h = {k.replace("_", "-"): v for k, v in headers.items()}
        if cookie:
            h["Cookie"] = "other=a b{c; jobrat_session=" + cookie
        c.request(method, "/api/" + path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse()
        out = json.loads(r.read() or b"null")
        self.set_cookie = r.getheader("Set-Cookie") or ""
        c.close()
        return r.status, out

    def token(self):
        return self.set_cookie.split(";")[0].partition("=")[2]

    def account(self):
        st, _ = self.req("POST", "setup", {"email": EMAIL, "password": GOOD})
        self.assertEqual(st, 200)
        return self.token()

    def sign_in(self, password=GOOD, **more):
        return self.req("POST", "login", {"email": EMAIL, "password": password, **more})

    def test_first_account(self):
        self.assertTrue(self.req("GET", "meta")[1]["signIn"]["setup"])
        self.assertEqual(self.req("GET", "me")[0], 401)
        self.assertEqual(self.req("POST", "setup", {"email": EMAIL, "password": "short"})[1]["field"], "password")
        self.assertEqual(self.req("POST", "setup", {"email": EMAIL, "password": GOOD})[0], 200)
        self.assertIn("HttpOnly; SameSite=Lax", self.set_cookie)
        self.assertNotIn("Secure", self.set_cookie)
        st, me = self.req("GET", "me", cookie=self.token())
        self.assertEqual((st, me["email"], me["signedInBy"]), (200, EMAIL, "password"))
        self.assertFalse(self.req("GET", "meta")[1]["signIn"]["setup"])
        for email in (EMAIL, "eve@example.com"):
            self.assertEqual(self.req("POST", "setup", {"email": email, "password": GOOD})[0], 409)

    def test_existing_account_is_not_open(self):
        server.get_or_create_user(EMAIL)  # made by a proxy, so no password yet
        self.assertFalse(self.req("GET", "meta")[1]["signIn"]["setup"])
        self.assertEqual(self.req("POST", "setup", {"email": EMAIL, "password": GOOD})[0], 409)
        self.assertTrue(self.req("POST", "login", {"email": EMAIL})[1]["needPassword"])
        self.assertEqual(self.req("POST", "login", {})[0], 401)
        self.assertEqual([self.sign_in()[0], self.sign_in("")[0]], [401, 401])
        server._login.no_password(EMAIL)
        self.assertEqual(self.req("POST", "login", {"email": EMAIL})[0], 200)

    def test_password_off_and_on(self):
        a = self.account()
        self.assertEqual(self.req("POST", "login", {"email": EMAIL}), self.req("POST", "login", {"email": "no@example.com"}))
        self.sign_in()
        b = self.token()
        self.assertEqual(self.req("POST", "account/password/off", {"current": "nope"}, a)[1]["field"], "current")
        self.assertEqual(self.req("POST", "account/password/off", {"current": GOOD}, a)[0], 200)
        self.assertEqual([self.req("GET", "me", cookie=x)[0] for x in (a, b)], [200, 401])
        self.assertTrue(self.req("GET", "meta")[1]["signIn"]["auto"])
        self.assertEqual(self.req("POST", "login", {})[0], 200)  # the only account
        self.assertEqual(self.req("GET", "me")[0], 401)  # still needs its session
        self.assertEqual(self.req("POST", "account/two-step", {}, a)[0], 400)
        server._login.no_password("sam@example.com")
        self.assertFalse(self.req("GET", "meta")[1]["signIn"]["auto"])
        self.assertEqual(self.req("POST", "login", {})[0], 401)
        self.assertEqual(self.req("POST", "account/password", {"password": GOOD + "2"}, a)[0], 200)
        self.assertEqual([self.sign_in("")[0], self.sign_in(GOOD + "2")[0]], [401, 200])

    def test_date_and_time_format(self):
        tok = self.account()
        both = lambda: [self.req("GET", "me", cookie=tok)[1][k] for k in ("dateFormat", "timeFormat")]
        self.assertEqual(both(), ["auto", "auto"])
        with server.user_ctx("alex"):
            server.tx(lambda: server.kv_set("date_format", "us"))  # saved before the clock was a choice
        self.assertEqual(both(), ["us", "12"])
        self.req("PATCH", "me", {"dateFormat": "dots"}, tok)
        self.assertEqual(both(), ["dots", "12"])
        self.req("PATCH", "me", {"timeFormat": "24"}, tok)
        self.assertEqual(both(), ["dots", "24"])
        self.assertEqual(self.req("PATCH", "me", {"timeFormat": "13"}, tok)[0], 400)

    def test_first_account_without_password(self):
        self.assertEqual(self.req("POST", "setup", {"email": EMAIL, "password": ""})[0], 200)
        self.assertEqual(self.req("GET", "account", cookie=self.token())[1]["password"], False)

    def test_nothing_secret_is_stored(self):
        tok = self.account()
        dump = "\n".join(server._auth_db.iterdump())
        self.assertNotIn(tok, dump)
        self.assertNotIn(GOOD, dump)

    def test_sign_in_and_out(self):
        self.account()
        wrong, unknown = self.sign_in("wrong"), self.req("POST", "login", {"email": "no@example.com", "password": GOOD})
        self.assertEqual(wrong, unknown)
        self.assertEqual(wrong[0], 401)
        self.assertEqual(self.sign_in()[0], 200)
        tok = self.token()
        self.assertEqual(self.req("POST", "logout", cookie=tok)[0], 200)
        self.assertIn("Max-Age=0", self.set_cookie)
        self.assertEqual(self.req("GET", "me", cookie=tok)[0], 401)

    def test_username(self):
        self.account()
        name = EMAIL.split("@")[0]
        self.assertEqual(self.req("POST", "login", {"email": name.upper(), "password": GOOD})[0], 200)
        self.assertEqual(self.req("POST", "login", {"email": name, "password": "wrong"})[0], 401)
        server._login.no_password(EMAIL)
        self.assertEqual(self.req("POST", "login", {"email": name})[0], 401)  # a name alone never signs in

    def test_secure_cookie_over_https(self):
        self.account()
        self.assertEqual(self.req("POST", "login", {"email": EMAIL, "password": GOOD}, Origin="https://jobs.example.com", Sec_Fetch_Site="same-origin")[0], 200)
        self.assertIn("Secure", self.set_cookie)

    def test_guessing_stops(self):
        tok = self.account()
        self.assertEqual([self.sign_in("wrong")[0] for _ in range(login.TRIES)], [401] * login.TRIES)
        self.assertEqual(self.sign_in()[0], 429)
        self.assertEqual(self.req("GET", "me", cookie=tok)[0], 200)
        with mock.patch.object(login.time, "time", return_value=time.time() + login.WINDOW + 1):
            self.assertEqual(self.sign_in()[0], 200)

    def test_session_ends_when_idle(self):
        tok = self.account()
        with mock.patch.object(login.time, "time", return_value=time.time() + login.IDLE + 1):
            self.assertIsNone(server._login.session(tok))

    def test_other_sites_cannot_write(self):
        tok = self.account()
        for h in ({"Sec_Fetch_Site": "cross-site"}, {"Sec_Fetch_Site": "same-site"}, {"Origin": "https://evil.example"}, {"Origin": "null"}):
            self.assertEqual(self.req("PATCH", "me", {"dateFormat": "us"}, tok, **h)[0], 403, h)
            self.assertEqual(self.req("POST", "login", {"email": EMAIL, "password": GOOD}, **h)[0], 403, h)
        here = f"http://127.0.0.1:{self.srv.server_port}"
        self.assertEqual(self.req("PATCH", "me", {"dateFormat": "us"}, tok, Origin=here)[0], 200)

    def test_change_password(self):
        a = self.account()
        self.sign_in()
        b = self.token()
        self.assertEqual(self.req("POST", "account/password", {"current": "nope", "password": GOOD + "2"}, a)[1]["field"], "current")
        self.assertEqual(self.req("POST", "account/password", {"current": GOOD, "password": GOOD + "2"}, a)[0], 200)
        self.assertEqual([self.req("GET", "me", cookie=x)[0] for x in (a, b)], [200, 401])
        self.assertEqual([self.sign_in()[0], self.sign_in(GOOD + "2")[0]], [401, 200])

    def test_api_key_cannot_change_sign_in(self):
        tok = self.account()
        key = self.req("POST", "tokens", {"label": "x"}, tok)[1]["token"]
        self.assertEqual(self.req("GET", "me", Authorization="Bearer " + key)[0], 200)
        self.assertEqual(self.req("POST", "account/password", {"current": GOOD, "password": GOOD + "2"}, Authorization="Bearer " + key)[0], 403)

    def test_two_step(self):
        tok = self.account()
        secret = self.req("POST", "account/two-step", {"current": GOOD}, tok)[1]["secret"]
        self.assertEqual(self.sign_in()[0], 200)  # not on until confirmed
        now = int(time.time()) // 30
        self.assertEqual(self.req("POST", "account/two-step/confirm", {"code": "000"}, tok)[1]["field"], "code")
        st, got = self.req("POST", "account/two-step/confirm", {"code": login.totp_at(secret, now)}, tok)
        self.assertEqual((st, len(got["recoveryCodes"])), (200, 8))
        self.assertTrue(self.sign_in()[1]["needCode"])
        self.assertNotIn("needCode", self.sign_in("wrong")[1])
        self.assertEqual(self.sign_in(code=login.totp_at(secret, now))[0], 401)  # used to confirm
        later = login.totp_at(secret, now + 1)
        self.assertEqual([self.sign_in(code=later)[0] for _ in range(2)], [200, 401])
        rec = got["recoveryCodes"][0].lower()
        self.assertEqual([self.sign_in(code=rec)[0] for _ in range(2)], [200, 401])
        self.assertEqual(self.req("GET", "account", cookie=tok)[1], {"password": True, "mustHavePassword": False, "twoStep": True, "recoveryLeft": 7, "auto": False, "google": False})
        self.assertEqual(self.req("POST", "account/two-step/off", {"current": GOOD}, tok)[0], 200)
        self.assertEqual(self.sign_in()[0], 200)

    def test_let_back_in(self):
        tok = self.account()
        secret = self.req("POST", "account/two-step", {"current": GOOD}, tok)[1]["secret"]
        self.req("POST", "account/two-step/confirm", {"code": login.totp_at(secret, int(time.time()) // 30)}, tok)
        server._login.no_password(EMAIL)
        self.assertEqual(self.req("GET", "me", cookie=tok)[0], 401)
        self.assertEqual(self.req("POST", "login", {"email": EMAIL})[0], 200)
        self.assertEqual(self.req("GET", "account", cookie=self.token())[1]["recoveryLeft"], 0)
        self.assertEqual(len(server.all_user_ids()), 1)

    def test_off_means_off(self):
        tok = self.account()
        with mock.patch.multiple(server, _login=None):
            self.assertEqual(self.req("GET", "me", cookie=tok)[0], 401)
            self.assertEqual(self.sign_in()[0], 401)
            self.assertFalse(self.req("GET", "meta")[1]["signIn"]["password"])

    def test_cloudflare_signs_nobody_in(self):
        self.account()
        for h in ({"Cf_Access_Jwt_Assertion": "x.y.z"}, {"Cookie": "CF_Authorization=x.y.z"}, {"Cf_Access_Authenticated_User_Email": EMAIL}):
            self.assertEqual(self.req("GET", "me", **h)[0], 401, h)

    def test_proxy_header(self):
        import ipaddress
        on = dict(_login=None, PROXY_AUTH_HEADER="Remote-Email")
        with mock.patch.multiple(server, PROXY_AUTH_FROM=[ipaddress.ip_network("127.0.0.1/32")], **on):
            self.assertEqual(self.req("GET", "me", Remote_Email=EMAIL)[1]["signedInBy"], "proxy")
            self.assertEqual(self.req("GET", "me")[0], 401)
        with mock.patch.multiple(server, PROXY_AUTH_FROM=[ipaddress.ip_network("10.9.9.9/32")], **on):
            self.assertEqual(self.req("GET", "me", Remote_Email=EMAIL)[0], 401)
        self.assertEqual(self.req("GET", "me", Remote_Email=EMAIL)[0], 401)  # not switched on


if __name__ == "__main__":
    unittest.main()
