import json, os, socket, sys, tempfile, threading, time, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_login
import accounts, login, mail, oauth, server

GOOD, EMAIL = test_login.GOOD, test_login.EMAIL


# The same server over HTTP, without running test_login's own tests again in each class below.
Site = type("Site", (test_login.Site,), {n: None for n in dir(test_login.Site) if n.startswith("test_")})


class Pages(unittest.TestCase):
    """Company pages are written by strangers, so reading one must stay quick whatever it holds."""

    def test_hostile_pages_are_quick(self):
        for part in ('<meta name="description"', "<meta ", "<link ", "<title ", '<meta name="', "<meta content='", "<title>", "<link rel=icon href=x ", '<link rel="', "<meta name=description content="):
            page = (part * (400_000 // len(part) + 1))[:400_000]
            for p in (page, page + ">"):
                t = time.process_time()
                server._page_head(p)
                self.assertLess(time.process_time() - t, 2, part)

    def test_ordinary_page(self):
        page = """<html><head><title>Acme &amp; Co | Home</title><meta content="We make things that last." name="description">
          <meta property='og:description' content='second'><link rel="icon" href="/a.svg" type="image/svg+xml"><link rel="apple-touch-icon" sizes="180x180" href="/t.png?a=1&amp;b=2">
          <link rel=icon href=/plain.png><link rel="stylesheet" href="/x.css"></head>"""
        title, about, links = server._page_head(page)
        self.assertEqual((title, about), ("Acme & Co | Home", "We make things that last."))
        self.assertEqual(links, [("/a.svg", 32, True), ("/t.png?a=1&b=2", 180, False), ("/plain.png", 32, False)])

    def test_icon_is_still_found(self):
        def get(u, limit=0):
            if u.endswith("/t.png"):
                return u, "image/png", b"\x89PNG" + b"0" * 200
            return u, "text/html", b'<title>Acme</title><meta name="description" content="We make things."><link rel="icon" href="/t.png" sizes="64x64">'
        with mock.patch.object(server, "_fetch", get):
            ct, data, info = server._icon_from("acme.test", "Acme", True)
            self.assertEqual((ct, info["description"]), ("image/png", "We make things."))
            self.assertIsNone(server._icon_from("acme.test", "Other", True))


class Queue(unittest.TestCase):
    def test_logos_are_asked_for_once_and_not_without_end(self):
        with mock.patch.multiple(server, _logo_wanted={}, _logo_q=server.queue.Queue()):
            for _ in range(3):
                server._want_logo("a", "Acme")
            self.assertEqual(server._logo_q.qsize(), 1)
            for i in range(5000):
                server._want_logo("a", f"Company {i}")
            self.assertEqual(server._logo_q.qsize(), 300)
            server._want_logo("b", "Acme")
            self.assertEqual(server._logo_q.qsize(), 301)


class SignIn(Site):
    def test_a_stranger_cannot_lock_the_owner_out(self):
        self.account()
        with mock.patch.object(server, "CLIENT_IP_HEADER", "X-Real-IP"):
            go = lambda ip, pw, email=EMAIL: self.req("POST", "login", {"email": email, "password": pw}, X_Real_IP=ip)[0]
            self.assertEqual([go("203.0.113.9", "wrong") for _ in range(11)], [401] * 10 + [429])
            self.assertEqual(go("203.0.113.9", GOOD), 429)
            self.assertEqual(go("198.51.100.7", GOOD), 200)
            self.assertEqual(go("203.0.113.9", GOOD), 429)  # the owner's visit doesn't reset the stranger's count
            for n in range(login.MANY):  # guessing from many places still ends
                last = go(f"198.51.101.{n}", "wrong")
            self.assertEqual(last, 429)

    def test_many_emails_from_one_address(self):
        self.account()
        with mock.patch.object(server, "CLIENT_IP_HEADER", "X-Real-IP"), mock.patch.object(login, "MANY", 20):
            go = lambda ip, n: self.req("POST", "login", {"email": f"u{n}@example.com", "password": "wrong"}, X_Real_IP=ip)[0]
            self.assertEqual([go("2001:db8::%x" % n, n) for n in range(21)], [401] * 20 + [429])  # one /64 counts as one address
            self.assertEqual(go("198.51.100.7", 1), 401)

    def test_an_unmarked_proxy_is_not_blocked_as_one_visitor(self):
        self.account()
        with mock.patch.object(login, "MANY", 5):
            for n in range(8):
                self.assertEqual(self.req("POST", "login", {"email": f"u{n}@example.com", "password": "wrong"})[0], 401)
            self.assertEqual(self.sign_in()[0], 200)

    def test_visitor(self):
        def visitor(ip, header="", **h):
            with mock.patch.object(server, "CLIENT_IP_HEADER", header):
                return server.H.visitor(mock.Mock(ip=lambda: ip, headers={k.replace("_", "-"): v for k, v in h.items()}))
        self.assertEqual(visitor("8.8.8.8"), ("8.8.8.8", True))
        self.assertEqual(visitor("8.8.8.8", X_Forwarded_For="1.1.1.1"), ("8.8.8.8", False))
        self.assertEqual(visitor("172.18.0.1"), ("172.18.0.1", False))
        self.assertEqual(visitor("nonsense", "X-Real-IP"), ("nonsense", False))

    def test_codes_have_one_limit_from_everywhere(self):
        tok = self.account()
        secret = self.req("POST", "account/two-step", {"current": GOOD}, tok)[1]["secret"]
        now = int(time.time()) // 30
        self.assertEqual(self.req("POST", "account/two-step/confirm", {"code": login.totp_at(secret, now)}, tok)[0], 200)
        with mock.patch.object(server, "CLIENT_IP_HEADER", "X-Real-IP"):
            got = [self.req("POST", "login", {"email": EMAIL, "password": GOOD, "code": "000000"}, X_Real_IP=f"198.51.100.{n}")[0] for n in range(12)]
        self.assertEqual(got, [401] * 10 + [429] * 2)

    def test_setup_stops_before_the_slow_hash(self):
        self.account()
        with mock.patch.object(login, "hash_password", side_effect=AssertionError):
            self.assertEqual(self.req("POST", "setup", {"email": "x@example.com", "password": GOOD})[0], 409)

    def test_hashing_gives_up_when_it_is_too_busy(self):
        slots = mock.Mock(acquire=lambda timeout: False)
        with mock.patch.object(login, "_slots", slots), self.assertRaises(login.Denied) as e:
            self.real_derive("scrypt", GOOD, b"0" * 16)
        self.assertEqual(e.exception.status, 503)

    real_derive = staticmethod(login._derive)

    def test_a_key_cannot_make_keys(self):
        tok = self.account()
        key = self.req("POST", "tokens", {"label": "a"}, tok)[1]["token"]
        self.assertEqual(self.req("GET", "jobs", Authorization="Bearer " + key)[0], 200)
        self.assertEqual(self.req("POST", "tokens", {"label": "b"}, Authorization="Bearer " + key)[0], 403)
        self.assertEqual(len(self.req("GET", "tokens", cookie=tok)[1]), 1)


class Headers(unittest.TestCase):
    def test_no_new_lines(self):
        self.assertEqual(accounts._back("/oauth/authorize?a=1\r\nSet-Cookie: x=y"), "")
        self.assertEqual(accounts._back("/oauth/authorize?a=1&b=%20"), "/oauth/authorize?a=1&b=%20")
        h = server.H.__new__(server.H)
        h.request_version, h._headers_buffer = "HTTP/1.1", []
        h.send_header("Location", "/x\r\nSet-Cookie: x=y\r\n\r\nbody")
        self.assertEqual(b"".join(h._headers_buffer).count(b"\r\n"), 1)


class Apps(Site):
    def test_a_full_list_makes_room(self):
        o, b = server._oauth, {"redirect_uris": ["https://x.example/"]}
        with mock.patch.object(oauth, "MAX_CLIENTS", 3):
            first = o.register(b)["client_id"]
            uid = server.get_or_create_user(EMAIL)["id"]
            o.db.execute("INSERT INTO oauth_grants VALUES('g',?,?,1,1)", (first, uid))
            ids = [o.register(b)["client_id"] for _ in range(4)]
            left = {r[0] for r in o.db.execute("SELECT id FROM oauth_clients")}
        self.assertEqual(left, {first, *ids[-2:]})  # the one in use stays

    def test_registrations_per_address(self):
        with mock.patch.object(server, "_joined", server.collections.deque()):
            for _ in range(60):
                server._registering("198.51.100.1")
            with self.assertRaises(oauth.OAuthError) as e:
                server._registering("198.51.100.1")
            self.assertEqual(e.exception.status, 429)
            server._registering("198.51.100.2")


class Resumes(Site):
    """Local stands in for a machine on the home network."""

    def setUp(self):
        super().setUp()
        self.seen = seen = []

        class Box(server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                body, ct, to = b'[{"id":"1","name":"CV"}]', "application/json", None
                if self.path.endswith("/pdf"):
                    body = json.dumps({"url": Resumes.pdf}).encode()
                if self.path == "/secret":
                    body, ct = b"private", "text/plain"
                if self.path == "/real.pdf":
                    body, ct = b"%PDF-1.7", "application/pdf"
                if self.path == "/away":
                    to = "http://localhost:%d/secret" % self.server.server_port
                self.send_response(302 if to else 200)
                if to:
                    self.send_header("Location", to)
                self.send_header("Content-Type", ct)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        box = server.ThreadingHTTPServer(("127.0.0.1", 0), Box)
        threading.Thread(target=box.serve_forever, daemon=True).start()
        self.addCleanup(box.server_close)
        self.addCleanup(box.shutdown)
        self.port = box.server_port
        self.base = f"http://127.0.0.1:{self.port}"
        p = mock.patch.object(server, "rr_config", lambda: (self.base, "k", "", ""))
        p.start()
        self.addCleanup(p.stop)
        self.account()

    def test_several_accounts(self):
        server.get_or_create_user("second@example.com")
        self.assertEqual(server.rr_list_resumes()[0]["name"], "CV")  # at home, as typed: still fine
        Resumes.pdf = f"http://localhost:{self.port}/secret"
        with self.assertRaises(ValueError):
            server.rr_get_pdf("1")
        with self.assertRaisesRegex(ValueError, "Enter that address"):
            server._rr_urlopen(self.base + "/away", {})
        self.assertNotIn("/secret", self.seen)
        Resumes.pdf = self.base + "/secret"
        with self.assertRaisesRegex(ValueError, "did not send a PDF"):
            server.rr_get_pdf("1")
        Resumes.pdf = self.base + "/real.pdf"
        self.assertEqual(server.rr_get_pdf("1"), b"%PDF-1.7")

    def test_one_account_keeps_working_across_the_home_network(self):
        Resumes.pdf = f"http://localhost:{self.port}/real.pdf"
        self.assertEqual(server.rr_get_pdf("1"), b"%PDF-1.7")
        self.assertEqual(server._rr_urlopen(self.base + "/away", {})[2], b"private")

    def test_nothing_steers_the_address(self):
        for bad in ("../../secret", "1/../../x", "1?x", "..", "a b"):
            with self.assertRaises(ValueError):
                server.rr_get_resume(bad)
        with self.assertRaises(ValueError):
            server._rr_req(self.base + "/secret?", "k", "/api/openapi/resumes")
        self.assertEqual(self.seen, [])


class Files(Site):
    def test_formulas_become_text_and_come_back(self):
        c = self.account()
        titles = ["=1+1", "@SUM(A1)", "+cmd|x", "-2+3", "- a plain dash", "Analyst"]
        for i, t in enumerate(titles):
            self.assertEqual(self.req("POST", "jobs", {"title": t, "company": f"C{i}"}, c)[0], 201)
        with server.user_ctx(server.find_user(EMAIL)["id"]):
            text = server.export_csv().decode()
        cells = {r[1] for r in server.csv.reader(server.io.StringIO(text))}
        self.assertLessEqual({"'=1+1", "'@SUM(A1)", "'+cmd|x", "'-2+3", "- a plain dash", "Analyst"}, cells)
        self.assertLessEqual(set(titles), {r[1] for r in server.import_rows(text)[1]})

    def test_restore_checks_applied(self):
        c = self.account()
        put = lambda v: self.req("POST", "import/backup", {"dry": False, "backup": {"exportedAt": "x", "jobs": [{"id": "j1", "status": "applied", "applied": v}]}}, c)[0]
        self.assertEqual([put("x"), put(2 ** 70), put(7)], [400, 400, 200])
        self.assertEqual(self.req("GET", "stats", cookie=c)[1]["applied"], 1)

    def test_large_files_one_at_a_time(self):
        c = self.account()
        body = {"csv": "Job title,Company,Notes\n" + "".join(f"Job {i},Acme,{'x' * 100_000}\n" for i in range(12))}
        self.assertEqual(self.req("POST", "import", body, c)[0], 200)
        self.assertEqual(self.req("POST", "import", body, c)[0], 200)  # given back afterwards
        with mock.patch.object(server, "_big", mock.Mock(acquire=lambda timeout: False)):
            self.assertEqual(self.req("GET", "jobs", cookie=c)[0], 200)
            c2 = server.H.in_turn
            with self.assertRaises(login.Denied):
                c2(mock.Mock(length=lambda n: server.BIG + 1))

    def test_a_new_data_folder_is_private(self):
        self.assertEqual(os.stat(server.DATA).st_mode & 0o777, 0o700)
        os.chmod(server.DATA, 0o755)
        server.open_auth()
        self.assertEqual(os.stat(server.DATA).st_mode & 0o777, 0o755)  # one that exists stays as its owner set it


class Connections(unittest.TestCase):
    def start(self, **k):
        s = server.Server(("127.0.0.1", 0), server.H)
        for n, v in k.items():
            setattr(s, n, v)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        return s

    def get(self, s):
        with socket.create_connection(s.server_address, timeout=5) as c:
            c.sendall(b"GET /favicon.ico HTTP/1.0\r\n\r\n")
            out = b""
            while part := c.recv(65536):
                out += part
            return out

    def test_idle_ones_make_room(self):
        s = self.start(MOST=5)
        idle = [socket.create_connection(s.server_address) for _ in range(40)]
        self.addCleanup(lambda: [c.close() for c in idle])
        for _ in range(5):
            self.assertTrue(self.get(s).startswith(b"HTTP/1.0 200"))
        self.assertLessEqual(len(s._open), 7)

    def test_signed_in_ones_stay(self):
        s = self.start(MOST=2)
        a, b = socket.socketpair()
        s._open[a] = False
        s.keep(a)
        idle = [socket.create_connection(s.server_address) for _ in range(5)]
        self.get(s)
        b.settimeout(0.2)
        with self.assertRaises(socket.timeout):  # still open
            b.recv(1)
        for c in (a, b, *idle):
            c.close()

    def test_silence_ends(self):
        with mock.patch.object(server.H, "timeout", 0.3):
            s = self.start()
            with socket.create_connection(s.server_address, timeout=5) as c:
                c.sendall(b"GET / HTTP/1.1\r\n")
                self.assertEqual(c.recv(10), b"")

    def test_page_rules(self):
        self.assertIn(b"default-src 'self'", self.get(self.start()))


class Root(unittest.TestCase):
    def test_a_file_that_cannot_change_hands(self):
        """JobRat gives up root anyway when the user can work with the folder as it is."""
        for works in (True, False):
            became = []
            with mock.patch.dict(os.environ, RUN_AS="1000:1000"), mock.patch.multiple(server.os, getuid=lambda: 0, lchown=mock.Mock(side_effect=OSError(30, "Read-only")), setgroups=lambda g: None,
                                                                                    setgid=lambda g: None, setuid=became.append), \
                    mock.patch.object(server, "DATA", tempfile.mkdtemp()), mock.patch.object(server, "_works_as", lambda *a: works), mock.patch("builtins.print"):
                server.drop_root()
            self.assertEqual(became, [1000] if works else [])

    @unittest.skipUnless(os.getuid() == 0, "needs root")
    def test_works_as(self):
        d = tempfile.mkdtemp()
        with mock.patch.object(server, "DATA", d):
            os.chmod(d, 0o755)
            self.assertFalse(server._works_as(1000, 1000))
            os.chown(d, 1000, 1000)
            self.assertTrue(server._works_as(1000, 1000))


class Mail(unittest.TestCase):
    def test_limit_holds_with_many_at_once(self):
        with mock.patch.multiple(mail, _sent=[], DAILY=5, _q=mock.Mock(full=lambda: False), _started=mock.Mock(acquire=lambda blocking: False)), mock.patch("builtins.print"):
            out = []
            ts = [threading.Thread(target=lambda: out.append(mail.send("a@example.com", "s", "t"))) for _ in range(40)]
            [t.start() for t in ts]
            [t.join() for t in ts]
        self.assertEqual(out.count(True), 5)


if __name__ == "__main__":
    unittest.main()
