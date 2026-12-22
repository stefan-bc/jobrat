import os, sys, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(__file__))
import test_login
server = test_login.server


class Restore(test_login.Site):
    def send(self, d, c, dry=False):
        return self.req("POST", "import/backup", {"backup": d, "dry": dry}, cookie=c)

    def fill(self, c):
        post = lambda path, b, m="POST": self.req(m, path, b, cookie=c)
        job = post("jobs", {"title": "Analyst", "company": "Acme", "status": "applied", "tags": ["cv-ops", "route-direct"], "notes": "hello", "url": "https://acme.test/1"})[1]
        qid = post("questions", {"question": "Why do you want this job?", "answer": "Because", "tags": ["why"]})[1]
        qid = qid.get("questionId") or qid.get("id")
        post("snippets", {"title": "Opening", "body": "Dear", "tags": ["start"]})
        post("companies/acme", {"website": "https://acme.test", "notes": "nice"}, "PATCH")
        post("cvs/cv-ops", {"label": "Ops CV", "notes": "short one"}, "PATCH")
        uid = server._auth_db.execute("SELECT id FROM users").fetchone()["id"]
        with server.user_ctx(uid):
            sid = server.tx(lambda: server.add_stage(job["id"], "Phone screen", "2026-05-01T10:00:00+00:00"))
            server.db.execute("INSERT OR IGNORE INTO job_questions VALUES(?,?)", (job["id"], qid))
            server.db.execute("INSERT OR IGNORE INTO stage_questions VALUES(?,?,1)", (sid, qid))
        return uid, job["id"]

    def dump(self, uid):
        with server.user_ctx(uid):
            return {t: sorted(map(repr, server.q(f"SELECT * FROM {t}"))) for t in
                    ("jobs", "job_tags", "stages", "questions", "question_tags", "stage_questions", "job_questions", "snippets", "snippet_tags", "companies")}

    def test_round_trip(self):
        c = self.account()
        uid, jid = self.fill(c)
        d = self.req("GET", "export/json", cookie=c)[1]
        before = self.dump(uid)
        self.assertEqual(len(before["stage_questions"]) + len(before["job_questions"]), 2)
        self.assertEqual(sum(self.send(d, c)[1]["new"].values()), 0)  # nothing is missing
        self.assertEqual(self.dump(uid), before)
        with server.user_ctx(uid):
            for t in ("jobs", "questions", "snippets", "companies", "cvs"):
                server.db.execute(f"DELETE FROM {t}")
        empty = self.dump(uid)
        st, pre = self.send(d, c, dry=True)
        self.assertEqual((st, pre["new"]), (200, {"jobs": 1, "companies": 1, "cvs": 1, "questions": 1, "snippets": 1}))
        self.assertEqual(self.dump(uid), empty)  # looking changes nothing
        self.assertEqual(self.send(d, c)[1]["new"], pre["new"])
        self.assertEqual(self.dump(uid), before)
        cv = next(x for x in self.req("GET", "cvs", cookie=c)[1] if x["key"] == "cv-ops")
        self.assertEqual((cv["label"], cv["notes"], cv["jobs"]), ("Ops CV", "short one", 1))

    def test_keeps_what_is_here(self):
        c = self.account()
        uid, jid = self.fill(c)
        d = self.req("GET", "export/json", cookie=c)[1]
        self.req("PATCH", "jobs/" + jid, {"notes": "newer"}, cookie=c)
        self.req("PATCH", "companies/acme", {"notes": "newer", "website": ""}, cookie=c)
        self.send(d, c)
        self.assertEqual(self.req("GET", "jobs/" + jid, cookie=c)[1]["notes"], "newer")
        co = self.req("GET", "companies/acme", cookie=c)[1]
        self.assertEqual((co["notes"], co["website"]), ("newer", "https://acme.test"))  # only the empty one is filled

    def test_bad_files(self):
        c = self.account()
        uid, jid = self.fill(c)
        d = self.req("GET", "export/json", cookie=c)[1]
        before = self.dump(uid)
        good = {**d["jobs"][0], "id": "new-1", "stages": []}
        for bad in (None, [], {}, {"jobs": []}, {**d, "jobs": [good, {**good, "id": "new-2", "status": "x"}]}, {**d, "jobs": [good, 5]},
                    {**d, "jobs": [{**good, "title": {"a": 1}}]}, {**d, "jobs": [{**good, "id": "../x"}]}, {**d, "jobs": [{**good, "stages": [1]}]}):
            st, r = self.send(bad, c)
            self.assertEqual(st, 400, (bad, r))
            self.assertEqual(self.dump(uid), before)


class Safety(test_login.Site):
    def test_only_web_addresses(self):
        for u in ("file:///etc/hosts", "ftp://x.test/a"):
            with self.assertRaises(ValueError):
                server._rr_urlopen(u, {})

    def test_keys_stay_with_their_address(self):
        for pdf, sent in (("https://cdn.test/a.pdf", False), ("https://rr.test/a.pdf", True)):
            seen = []

            def get(url, headers, timeout=15):
                seen.append(headers)
                return (url, "application/pdf", b"%PDF") if url == pdf else (url, "application/json", b'{"url":"%s"}' % pdf.encode())
            with mock.patch.object(server, "rr_config", lambda: ("https://rr.test", "k", "id", "secret")), mock.patch.object(server, "_rr_urlopen", get):
                server.rr_get_pdf("1")
            self.assertEqual("CF-Access-Client-Secret" in seen[1], sent)

    def test_negative_length(self):
        self.assertEqual(self.req("POST", "login", Content_Length="-1")[0], 400)

    def test_busy_database_stays_open(self):
        pool = server.UserDBPool(max_open=2)
        with mock.patch.object(server, "_user_pool", pool):
            with server.user_ctx("a"):
                for u in "bcde":
                    with server.user_ctx(u):
                        pass
                self.assertEqual(server.q("SELECT count(*) AS n FROM jobs")[0]["n"], 0)
            with server.user_ctx("f"):
                self.assertEqual(len(pool._pool), 2)
            self.assertFalse(pool._busy)


class NoCompany(test_login.Site):
    def test_unknown_is_not_a_company(self):
        c = self.account()
        for co in ("Unknown", "Acme"):
            self.req("POST", "jobs", {"title": "Analyst", "company": co}, cookie=c)
        self.assertEqual([x["name"] for x in self.req("GET", "companies", cookie=c)[1]], ["Acme"])
        with mock.patch.object(server, "_candidates", side_effect=AssertionError("looked it up")):
            self.assertIsNone(server.company_logo("Unknown"))
            self.assertIsNone(server.cached_logo("Unknown"))


if __name__ == "__main__":
    unittest.main()
