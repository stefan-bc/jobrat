import json, os, socket, subprocess, sys, tempfile, time, unittest, unittest.mock, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import demo

APP = os.path.join(os.path.dirname(__file__), "..", "app", "server.py")


class Allowed(unittest.TestCase):
    def test_rules(self):
        for m, p in (("GET", "jobs"), ("POST", "jobs"), ("PATCH", "jobs/x"), ("DELETE", "jobs/x"), ("PATCH", "cvs/cv-data"), ("PATCH", "me")):
            self.assertTrue(demo.allowed(m, p.split("/")), (m, p))
        for m, p in (("POST", "tokens"), ("POST", "integrations/reactive-resume"), ("GET", "integrations/reactive-resume/resumes"),
                     ("POST", "account/delete"), ("GET", "account"), ("POST", "apps/answer"),
                     ("POST", "cvs/x/snapshot"), ("GET", "cvs/x/pdf"), ("GET", "export/json"), ("POST", "mcp"), ("POST", "")):
            self.assertFalse(demo.allowed(m, p.split("/")), (m, p))


class Site(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        cls.dir = tempfile.TemporaryDirectory()
        cls.base = f"http://127.0.0.1:{port}"
        env = {k: v for k, v in os.environ.items() if k not in ("DEV_USER", "PASSWORD_LOGIN", "SIGN_UP")}
        # every web address goes to a closed port, so the job boards are not read during the test
        cls.p = subprocess.Popen([sys.executable, APP], env={**env, "DEMO": "on", "PORT": str(port), "DATA_DIR": cls.dir.name, "ACCOUNT_MB": "3", "https_proxy": "http://127.0.0.1:9"},
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urllib.request.urlopen(cls.base + "/api/meta", timeout=1).close()
                return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("the demo did not start")

    @classmethod
    def tearDownClass(cls):
        cls.p.terminate()
        cls.p.wait()
        cls.dir.cleanup()

    def req(self, method, path, body=None, cookie="", **headers):
        r = urllib.request.Request(self.base + path, json.dumps(body).encode() if body is not None else None, {"Content-Type": "application/json", "Cookie": cookie, **headers}, method=method)
        try:
            with urllib.request.urlopen(r, timeout=20) as a:
                raw = a.read()
                return a.status, json.loads(raw) if raw[:1] in b"[{" else raw, (a.headers.get("Set-Cookie") or "").split(";")[0]
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}"), ""

    def test_visitors(self):
        self.assertEqual(self.req("GET", "/api/jobs")[0], 401)
        self.assertEqual(self.req("POST", "/api/demo", {}, **{"Sec-Fetch-Site": "cross-site"})[0], 403)
        a, b = (self.req("POST", "/api/demo", {})[2] for _ in range(2))
        jobs = self.req("GET", "/api/jobs", cookie=a)[1]
        self.assertEqual(len(jobs), len(demo.JOBS))
        self.assertEqual({(j["title"], j["company"]): j["status"] for j in jobs}, {j[:2]: j[2] for j in demo.JOBS})
        stats = self.req("GET", "/api/stats", cookie=a)[1]
        self.assertEqual(round(100 * stats["interviewed"] / stats["applied"]), 5)
        # a visitor's new website does not remove the logo the others see
        logo = os.path.join(self.dir.name, "logos", "stripe.img")
        os.makedirs(os.path.dirname(logo), exist_ok=True)
        with open(logo, "wb") as f:
            f.write(b"image/png\nx")
        self.assertEqual(self.req("PATCH", "/api/companies/stripe", {"website": "https://example.com"}, a)[0], 200)
        self.assertEqual(self.req("GET", "/api/logo/Stripe", cookie=b)[0], 200)
        # one visitor's changes are not the other's
        self.assertEqual(self.req("POST", "/api/jobs", {"title": "Mine", "company": "Acme"}, a)[0], 201)
        self.assertEqual(self.req("DELETE", "/api/jobs/" + jobs[0]["id"], cookie=a)[0], 200)
        self.assertEqual(len(self.req("GET", "/api/jobs", cookie=b)[1]), len(demo.JOBS))
        for page in ("me", "stats", "interviews", "history", "questions", "snippets", "companies", "cvs", "integrations/reactive-resume", "tokens", "apps"):
            self.assertEqual(self.req("GET", "/api/" + page, cookie=b)[0], 200, page)
        soon = [i for i in self.req("GET", "/api/interviews", cookie=b)[1] if i["outcome"] == "pending"]
        self.assertEqual(len(soon), sum(days > 0 for j in demo.JOBS for days, *_ in j[-1]))
        # nothing to connect, and no way in with a key
        for path in ("tokens", "integrations/reactive-resume"):
            self.assertEqual(self.req("POST", "/api/" + path, {}, b)[0], 403, path)
        for path in ("/api/mcp", "/oauth/register", "/oauth/token", "/api/app-key", "/api/login", "/api/setup"):
            self.assertIn(self.req("POST", path, {}, b)[0], (403, 404), path)
        self.assertEqual(self.req("GET", "/.well-known/oauth-authorization-server")[0], 404)
        self.assertEqual(self.req("PATCH", "/api/me", {"dateFormat": "iso"}, b, **{"Sec-Fetch-Site": "cross-site"})[0], 403)
        # one copy can't fill the disk
        big = [self.req("POST", "/api/jobs", {"title": "x", "company": "Acme", "description": "y" * 900_000}, b)[0] for _ in range(5)]
        self.assertEqual(big[0], 201)
        self.assertGreaterEqual(big[-1], 400)
        self.assertEqual(self.req("GET", "/api/jobs", cookie=a)[0], 200)
        got = [self.req("POST", "/api/demo", {})[0] for _ in range(demo.PER_HOUR)]
        self.assertEqual((got[0], got[-1]), (200, 429))


class Copies(unittest.TestCase):
    def test_old_ones_go(self):
        d = demo.Demo.__new__(demo.Demo)
        gone = []
        with tempfile.TemporaryDirectory() as t:
            d.users, d.seed, d.seen, d.new, d.lock, d.day = t, os.path.join(t, "seed"), {}, {}, demo.threading.Lock(), demo.dt.date.today()
            d.s = type("S", (), {"_user_pool": type("P", (), {"forget": staticmethod(gone.append)})})
            open(d.seed, "w").close()
            tok = d.start("a")
            self.assertTrue(d.user(tok))
            self.assertIsNone(d.user("no"))
            with unittest.mock.patch.object(demo, "MOST", 1):
                with self.assertRaises(demo.Denied):
                    d.start("b")  # full, and the one copy is in use
                next(iter(d.seen.values()))[1] -= demo.SPARE + 1
                d.start("b")  # that copy was idle, so it makes room
            self.assertIsNone(d.user(tok))
            next(iter(d.seen.values()))[1] -= demo.IDLE + 1
            d.tidy()
            self.assertEqual((len(gone), d.seen), (2, {}))


if __name__ == "__main__":
    unittest.main()
