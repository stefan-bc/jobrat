import http.client, json, os, re, sys, unittest
from unittest import mock
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, os.path.dirname(__file__))
import test_login
from test_login import EMAIL, GOOD
import accounts, login, server

BASE = "https://jobs.example.com"


class Accounts(test_login.Site):
    def setUp(self):
        self.mail = []
        for p in (mock.patch.multiple(server, SIGN_UP=True, PUBLIC_URL=BASE, GOOGLE=("cid", "sec")), mock.patch.object(server.mail, "on", True),
                  mock.patch.object(server.mail, "send", lambda *a: self.mail.append(a) or True)):
            p.start()
            self.addCleanup(p.stop)
        super().setUp()

    def link(self, email=EMAIL):
        self.assertEqual(self.req("POST", "link", {"email": email})[0], 200)
        to, _, text = self.mail[-1]
        self.assertEqual(to, email)
        return re.search(re.escape(BASE) + r"/password#(\S+)", text)[1]

    def test_contact_form(self):
        ask = lambda **b: self.req("POST", "contact", {"email": "a@example.com", "message": "It does not start", **b}, Sec_Fetch_Site="cross-site", Content_Type="text/plain")
        self.assertEqual(ask()[0], 401)  # off unless CONTACT_TO is set
        with mock.patch.object(server, "CONTACT_TO", "help@example.com"), mock.patch.object(server, "_wrote", server.collections.deque()):
            self.assertEqual(ask(email="nope")[0], 400)
            self.assertEqual(ask(message=" ")[0], 400)
            self.assertEqual(ask(message="x" * 5000)[0], 400)
            self.assertEqual(ask(website="http://spam.test")[0], 200)
            self.assertEqual(self.mail, [])
            self.assertEqual(ask()[0], 200)
            self.assertEqual((self.mail[0][0], self.mail[0][3]), ("help@example.com", "a@example.com"))
            self.assertIn("It does not start", self.mail[0][2])
            self.assertEqual([ask()[0] for _ in range(3)], [200, 200, 429])

    def join(self, email=EMAIL):
        st, out = self.req("POST", "link/use", {"token": self.link(email), "password": GOOD})
        self.assertEqual((st, out["signedIn"]), (200, True))
        return self.token()

    def go(self, path, cookie=""):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=10)
        c.request("GET", path, headers={"Cookie": cookie, "Host": "jobs.example.com"})
        r = c.getresponse()
        r.read()
        c.close()
        return r.getheader("Location") or "", dict(x.split(";")[0].split("=", 1) for x in r.headers.get_all("Set-Cookie") or []), r.headers.get_all("Set-Cookie")

    def google(self, email="sam@gmail.com", sub="1", back="", state=None, **more):
        to, jar, _ = self.go("/auth/google?" + urlencode({"back": back}))
        q = {k: v[0] for k, v in parse_qs(urlsplit(to).query).items()}
        self.assertEqual(q["redirect_uri"], BASE + "/auth/google/callback")
        claims = {"iss": "https://accounts.google.com", "aud": "cid", "sub": sub, "exp": 9e9, "nonce": q["nonce"], "email": email, "email_verified": True, **more}
        with mock.patch.object(accounts.Accounts, "_claims", lambda *a: claims):
            return self.go("/auth/google/callback?" + urlencode({"state": state or q["state"], "code": "c"}), "jobrat_google=" + jar["jobrat_google"])

    def test_sign_up(self):
        tok = self.link()
        self.assertEqual(self.req("POST", "link/look", {"token": tok})[1], {"email": EMAIL, "new": True})
        self.assertIsNone(server.find_user(EMAIL))  # nothing exists until the link is used
        self.assertEqual(self.req("POST", "link/use", {"token": tok, "password": "short"})[0], 400)
        self.assertEqual(self.req("POST", "link/use", {"token": tok, "password": GOOD})[0], 200)
        cookie = self.token()
        self.assertEqual(self.req("GET", "me", cookie=cookie)[1]["email"], EMAIL)
        self.assertIn("Thank you", self.mail[-1][1])
        self.assertEqual(self.req("POST", "link/use", {"token": tok, "password": GOOD})[0], 410)
        self.assertEqual(self.sign_in()[0], 200)

    def test_no_way_round(self):
        self.assertEqual(self.req("POST", "setup", {"email": EMAIL, "password": GOOD})[0], 409)
        cookie = self.join()
        self.assertEqual(self.req("POST", "account/password/off", {"current": GOOD}, cookie)[0], 400)
        self.assertFalse(self.req("GET", "meta")[1]["signIn"]["auto"])
        self.assertEqual(self.req("POST", "login", {"email": EMAIL})[0], 401)

    def test_reset(self):
        old = self.join()
        tok = self.link()
        self.assertFalse(self.req("POST", "link/look", {"token": tok})[1]["new"])
        new = "another good password"
        self.assertEqual(self.req("POST", "link/use", {"token": tok, "password": new})[0], 200)
        self.assertEqual(self.req("GET", "me", cookie=old)[0], 401)
        self.assertEqual(self.sign_in()[0], 401)
        self.assertEqual(self.sign_in(new)[0], 200)

    def test_newest_link_only_and_expiry(self):
        a, b = self.link(), self.link()
        self.assertEqual(self.req("POST", "link/look", {"token": a})[0], 410)
        with mock.patch.object(accounts.time, "time", return_value=accounts.time.time() + 3601):
            self.assertEqual(self.req("POST", "link/look", {"token": b})[0], 410)

    def test_same_answer_and_limits(self):
        self.join()
        self.assertEqual(self.req("POST", "link", {"email": EMAIL}), self.req("POST", "link", {"email": "new@example.com"}))
        self.req("POST", "link", {"email": EMAIL})
        self.assertEqual(self.req("POST", "link", {"email": EMAIL})[0], 429)
        for bad in ("nope", "a@b", "a@b.com, c@d.com", "a <b@c.com>", "a@b.com\nBcc: x@y.com", None):
            self.assertEqual(self.req("POST", "link", {"email": bad})[0], 400, bad)

    def test_closed_server(self):
        cookie = self.join()
        with mock.patch.object(server._accounts, "sign_up", False):
            n = len(self.mail)
            self.assertEqual(self.req("POST", "link", {"email": "new@example.com"})[0], 200)
            self.assertEqual(len(self.mail), n)
            to, jar, _ = self.google("new@gmail.com")
            self.assertIn("problem=", to)
            self.assertNotIn("jobrat_session", jar)
        self.assertEqual(self.req("GET", "me", cookie=cookie)[0], 200)

    def test_account_limit(self):
        with mock.patch.object(server._accounts, "max", 2):
            cookie = self.join()
            late = self.link("late@example.com")
            self.assertFalse(self.req("GET", "meta")[1]["signIn"]["signUpFull"])
            self.assertIn("jobrat_session", self.google("sam@gmail.com")[1])  # the last place
            self.assertTrue(self.req("GET", "meta")[1]["signIn"]["signUpFull"])

            def closed():
                st, out = self.req("POST", "link", {"email": "new@example.com", "fresh": True})
                self.assertEqual((st, out["full"]), (403, True))
                self.assertEqual(self.req("POST", "link/look", {"token": late})[0], 403)
                self.assertEqual(self.req("POST", "link/use", {"token": late, "password": GOOD})[0], 403)
                to, jar, _ = self.google("other@gmail.com", sub="9")
                self.assertIn("closed", to)
                self.assertNotIn("jobrat_session", jar)
                self.assertEqual(server._auth_db.execute("SELECT COUNT(*) FROM users WHERE email IN ('late@example.com','other@gmail.com','new@example.com')").fetchone()[0], 0)
            closed()
            n = len(self.mail)
            self.assertEqual(self.req("POST", "link", {"email": "x@example.com"})[0], 200)  # says nothing about who has an account
            self.assertEqual(len(self.mail), n)
            self.assertEqual(self.sign_in()[0], 200)
            self.assertIn("jobrat_session", self.google("sam@gmail.com")[1])
            self.link()  # a new password still works
            self.assertEqual(self.req("POST", "account/delete", {"current": GOOD}, cookie)[0], 200)
            closed()  # someone leaving does not open it again
        with mock.patch.object(server._accounts, "max", 3):  # raising the limit does, and an unused link still works
            self.assertFalse(self.req("GET", "meta")[1]["signIn"]["signUpFull"])
            self.assertEqual(self.req("POST", "link/use", {"token": late, "password": GOOD})[0], 200)

    def test_google_new_and_back(self):
        to, jar, raw = self.google(back="/oauth/authorize?client_id=x")
        self.assertEqual(to, "/oauth/authorize?client_id=x")
        self.assertTrue(all("Secure" in c and "HttpOnly" in c for c in raw))
        self.assertEqual(self.req("GET", "me", cookie=jar["jobrat_session"])[1]["email"], "sam@gmail.com")
        n = len(self.mail)
        self.assertEqual(self.google(back="https://evil.example")[0], "/")
        self.assertEqual(len(self.mail), n)  # thanked once
        # no password was set: neither the email alone nor any password gets in
        self.assertEqual(self.req("POST", "login", {"email": "sam@gmail.com"})[0], 401)
        self.assertEqual(self.req("POST", "login", {"email": "sam@gmail.com", "password": "!"})[0], 401)

    def test_google_refused(self):
        self.join()
        for args in ({"email": EMAIL, "sub": "2"}, {"email": "x@gmail.com", "email_verified": False}, {"nonce": "other"}, {"aud": "other"}, {"exp": 1}, {"iss": "evil"}, {"state": "other"}):
            to, jar, _ = self.google(**args)
            self.assertIn("problem=", to, args)
            self.assertNotIn("jobrat_session", jar)
        self.assertEqual(self.google(email=EMAIL, hd="example.com")[0], "/")  # Google runs that domain's mail

    def test_google_two_step(self):
        cookie = self.join("sam@gmail.com")
        secret = self.req("POST", "account/two-step", {"current": GOOD}, cookie)[1]["secret"]
        step = int(login.time.time() // 30)
        self.assertEqual(self.req("POST", "account/two-step/confirm", {"code": login.totp_at(secret, step - 1)}, cookie)[0], 200)
        to, jar, _ = self.google()
        self.assertNotIn("jobrat_session", jar)
        tok = to.split("/code#")[1]
        self.assertEqual(self.req("POST", "google/code", {"token": tok, "code": "000000"})[0], 401)
        self.assertEqual(self.req("POST", "google/code", {"token": tok, "code": login.totp_at(secret, step)})[0], 200)
        self.assertEqual(self.req("GET", "me", cookie=self.token())[0], 200)
        # a new password by link must not skip the code either
        self.assertFalse(self.req("POST", "link/use", {"token": self.link("sam@gmail.com"), "password": GOOD})[1]["signedIn"])

    def test_delete(self):
        cookie, other = self.join(), self.join("other@example.com")
        self.req("POST", "jobs", {"title": "T", "company": "C"}, cookie)
        key = self.req("POST", "tokens", {"label": "k"}, cookie)[1]["token"]
        uid = server.find_user(EMAIL)["id"]
        folder = os.path.join(server.USERS_DIR, uid)
        self.assertTrue(os.path.isdir(folder))
        self.assertEqual(self.req("POST", "account/delete", {"current": "wrong wrong wrong"}, cookie)[0], 400)
        self.assertEqual(self.req("POST", "account/delete", {"current": GOOD}, Authorization="Bearer " + key)[0], 403)
        self.assertEqual(self.req("POST", "account/delete", {"current": GOOD}, cookie)[0], 200)
        self.assertFalse(os.path.exists(folder))
        for t in ("logins", "sessions", "tokens"):
            self.assertEqual(server._auth_db.execute(f"SELECT COUNT(*) FROM {t} WHERE user_id=?", (uid,)).fetchone()[0], 0, t)
        self.assertEqual(self.req("GET", "me", cookie=cookie)[0], 401)
        self.assertEqual(self.req("GET", "jobs", Authorization="Bearer " + key)[0], 401)
        with self.assertRaises(ValueError):  # a background job can't bring the folder back
            with server.user_ctx(uid):
                pass
        self.assertEqual(self.req("GET", "me", cookie=other)[0], 200)
        self.assertEqual(self.req("GET", "jobs", cookie=self.join())[1], [])

    def test_request_limit(self):
        with mock.patch.object(server, "_asked", {"x": (int(server.time.time() // 60) + 0, 600)}):
            with self.assertRaises(login.Denied):
                server._allow("x")


for _n in [n for n in dir(test_login.Site) if n.startswith("test_")]:
    setattr(Accounts, _n, None)

if __name__ == "__main__":
    unittest.main()
