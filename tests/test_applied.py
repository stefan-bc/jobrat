"""What counts as applied, dates that must not be made up, and a daily copy that was cut short."""
import datetime as dt, os, sys, unittest
sys.path.insert(0, os.path.dirname(__file__))
import test_login
from test_login import server

TODAY = dt.datetime.now(dt.timezone.utc).date().isoformat()


class Applied(test_login.Site):
    def setUp(self):
        super().setUp()
        self.c = self.account()

    def api(self, method, path, body=None, want=(200, 201)):
        st, out = self.req(method, path, body, cookie=self.c)
        self.assertIn(st, want, out)
        return out

    def job(self, **k):
        return self.api("POST", "jobs", {"title": "Analyst", "company": "Acme", **k})

    def move(self, j, **k):
        return self.api("PATCH", "jobs/" + j["id"], k)

    def is_applied(self, j, date):
        self.assertEqual((bool(j["applied"]), (j["applied_at"] or "")[:10]), (date is not None, date or ""))

    def test_new_jobs(self):
        self.is_applied(self.job(status="applied"), TODAY)
        self.is_applied(self.job(title="B", status="applied", appliedDate="2026-05-01"), "2026-05-01")
        for s in ("new", "draft", "expired", "archived", "withdrawn"):
            self.is_applied(self.job(title="Job " + s, status=s), None)
        for s in ("interview", "offer", "rejected"):
            self.is_applied(self.job(title="Job " + s, status=s), "")

    def test_moves(self):
        j = self.job(status="applied", appliedDate="2026-05-01")
        self.is_applied(self.move(j, status="new"), None)
        self.is_applied(self.move(j, status="applied"), "2026-05-01")  # moved back by mistake: the date is not lost
        self.is_applied(self.move(j, status="rejected"), "2026-05-01")
        k = self.job(title="K", status="new")
        self.is_applied(self.move(k, status="interview"), "")
        m = self.job(title="M", status="new")
        m = self.move(m, applied_at="2026-06-02")
        self.assertEqual(m["status"], "applied")
        self.is_applied(m, "2026-06-02")
        self.assertEqual(self.api("GET", "stats")["applied"], 3)

    def test_import_leaves_dates_empty(self):
        csv = "Title,Company,Status,Date Applied\nA,X,Rejected,\nB,X,Applied,2026-02-30\nC,X,Applied,0026-02-03\nD,X,Archived,\nE,X,Interview,2026-03-04\n"
        self.assertEqual(self.api("POST", "import", {"csv": csv, "dry": False})["added"], 5)
        by = {j["title"]: j for j in self.api("GET", "jobs")}
        for t, d in (("A", ""), ("B", ""), ("C", ""), ("D", None), ("E", "2026-03-04")):
            self.is_applied(by[t], d)
        self.api("GET", "stats")
        self.api("GET", "history")

    def test_impossible_years(self):
        j = self.job(status="applied")
        for d in ("0026-05-01", "20266-05-01"):
            out = self.api("PATCH", "jobs/" + j["id"], {"applied_at": d}, want=(400,))
            self.assertIn("year", out["error"])
            self.api("POST", "jobs", {"title": "Z", "company": "Z", "appliedDate": d}, want=(400,))
        with server.user_ctx(server.find_user(test_login.EMAIL)["id"]):  # one saved before the check
            server.db.execute("UPDATE jobs SET applied_at='0026-05-01T12:00:00+00:00'")
            server.db.commit()
        self.assertLess(len(self.api("GET", "stats")["byMonth"]), 13)

    def test_companies_count_like_stats(self):
        j = self.job(status="applied")
        for s in ("interview", "rejected"):
            self.move(j, status=s)
        self.assertEqual([x["interviews"] for x in self.api("GET", "companies")], [1])
        self.assertEqual(self.api("GET", "stats")["interviewed"], 1)

    def test_old_marks_are_corrected(self):
        back, straight, typed = self.job(status="applied"), self.job(title="S", status="new"), self.job(title="T", status="new")
        with server.user_ctx(server.find_user(test_login.EMAIL)["id"]):
            server.db.execute("UPDATE jobs SET status='new' WHERE id=?", (back["id"],))
            server.db.execute("UPDATE jobs SET status='interview' WHERE id=?", (straight["id"],))
            server.db.execute("UPDATE jobs SET applied=1, applied_at='2026-04-04' WHERE id=?", (typed["id"],))
            server._fix_applied(server.db)
            server.db.commit()
        by = {j["id"]: j for j in self.api("GET", "jobs")}
        self.is_applied(by[back["id"]], None)
        self.is_applied(by[straight["id"]], "")
        self.assertEqual(by[typed["id"]]["applied_at"], "2026-04-04")  # nowhere else in the data, so it is kept

    def test_copy_cut_short_is_made_again(self):
        broot = os.path.join(server.DATA, "backups")
        for d in (dt.date.today().isoformat(), "2026-01-01"):
            os.makedirs(os.path.join(broot, d + ".part"))
        server._backup_once(broot)
        self.assertEqual(os.listdir(broot), [dt.date.today().isoformat()])
        self.assertIn("auth.db", os.listdir(os.path.join(broot, dt.date.today().isoformat())))


for n in dir(test_login.Site):  # its own tests run in test_login
    if n.startswith("test_"):
        setattr(Applied, n, None)
if __name__ == "__main__":
    unittest.main()
