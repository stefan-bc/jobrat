import datetime as dt, http.client, json, os, shutil, sys, tempfile, threading, unittest
from http.server import ThreadingHTTPServer
from unittest import mock

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import login, server


class BackupRestore(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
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
            h["Cookie"] = "jobrat_session=" + cookie
        c.request(method, "/api/" + path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse()
        raw = r.read()
        self.last_headers = r.headers
        c.close()
        return r.status, json.loads(raw) if raw else None

    def cookie(self):
        for v in self.last_headers.get_all("Set-Cookie") or []:
            if v.startswith("jobrat_session="):
                return v.split("=", 1)[1].split(";", 1)[0]
        return None

    def get_raw(self, path, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=10)
        c.request("GET", "/api/" + path, headers=headers)
        r = c.getresponse()
        raw = r.read()
        c.close()
        return r.status, raw

    def test_backup_and_restore_with_cv_snapshots(self):
        accounts = [
            ("alice@example.com", "alice horse battery", "Backend Engineer", "Acme", b"%PDF-1.4\n%alice-cv\n"),
            ("bob@example.com", "bob horse battery", "Product Designer", "Globex", b"%PDF-1.4\n%bob-cv\n"),
        ]
        # Account 1 via setup
        st, _ = self.req("POST", "setup", {"email": accounts[0][0], "password": accounts[0][1]})
        self.assertEqual(st, 200)
        cookies = [self.cookie()]

        # Account 2 via no-password, then set password
        server._login.no_password(accounts[1][0])
        st, _ = self.req("POST", "login", {"email": accounts[1][0]})
        self.assertEqual(st, 200)
        cookies.append(self.cookie())
        st, _ = self.req("POST", "account/password", {"password": accounts[1][1]}, cookie=cookies[1])
        self.assertEqual(st, 200)

        keys = []
        uids = []
        for (email, _, title, company, pdf), cookie in zip(accounts, cookies):
            uid = server.find_user(email)["id"]
            uids.append(uid)
            st, _ = self.req("POST", "jobs", {"title": title, "company": company, "status": "applied", "tags": ["cv-general"]}, cookie=cookie)
            self.assertEqual(st, 201)
            st, tok = self.req("POST", "tokens", {"label": "cli"}, cookie=cookie)
            self.assertEqual(st, 201)
            keys.append(tok["token"])
            snap_dir = os.path.join(server.USERS_DIR, uid, "cv_snapshots", "cv-general")
            os.makedirs(snap_dir, exist_ok=True)
            with open(os.path.join(snap_dir, "2026-12-22.pdf"), "wb") as f:
                f.write(pdf)

        broot = os.path.join(server.DATA, "backups")
        os.makedirs(broot, exist_ok=True)
        server._backup_once(broot)

        day_dir = os.path.join(broot, dt.date.today().isoformat())
        self.assertTrue(os.path.isfile(os.path.join(day_dir, "auth.db")))
        for uid in uids:
            self.assertTrue(os.path.isfile(os.path.join(day_dir, f"{uid}.db")))
            self.assertTrue(os.path.isfile(os.path.join(day_dir, f"{uid}_files", "cv_snapshots", "cv-general", "2026-12-22.pdf")))

        # Restore into an empty data directory
        restored = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, restored, True)
        shutil.copy2(os.path.join(day_dir, "auth.db"), os.path.join(restored, "auth.db"))
        for name in os.listdir(day_dir):
            if name.endswith(".db") and name != "auth.db":
                uid = name[:-3]
                udir = os.path.join(restored, "users", uid)
                os.makedirs(udir, exist_ok=True)
                shutil.copy2(os.path.join(day_dir, name), os.path.join(udir, "jobs.db"))
                src_snaps = os.path.join(day_dir, f"{uid}_files", "cv_snapshots")
                if os.path.isdir(src_snaps):
                    shutil.copytree(src_snaps, os.path.join(udir, "cv_snapshots"))

        # Point server at the restored directory and verify passwords, keys, jobs, and PDFs
        with mock.patch.multiple(server, DATA=restored, AUTH_DB_PATH=restored + "/auth.db", USERS_DIR=restored + "/users",
                                 LEGACY_DB_PATH=restored + "/jobs.db", _user_pool=server.UserDBPool(), _login=None, _auth_db=None):
            server.open_auth()
            for (email, pw, title, company, pdf), key in zip(accounts, keys):
                st, _ = self.req("POST", "login", {"email": email, "password": pw})
                self.assertEqual(st, 200)
                st, jobs = self.req("GET", "jobs", Authorization="Bearer " + key)
                self.assertEqual(st, 200)
                self.assertEqual([(j["title"], j["company"]) for j in jobs], [(title, company)])
                st, raw = self.get_raw("cvs/cv-general/snapshots/2026-12-22.pdf", Authorization="Bearer " + key)
                self.assertEqual(st, 200)
                self.assertEqual(raw, pdf)


if __name__ == "__main__":
    unittest.main()
