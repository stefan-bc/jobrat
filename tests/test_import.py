import os, sys, unittest
sys.path.insert(0, os.path.dirname(__file__))
import test_login

COMMAS = """Title,Company,List,Location,URL,Salary,Date Applied,Date Created,Notes
Data Analyst,Stripe,Applied,Dublin,https://stripe.com/jobs/1,,03/25/2024,03/20/2024,Sent via referral
Ops Lead,Intercom Ltd,Interviewing,Dublin,,,04/02/2024,,
Analyst,Acme,Wishlist,,,,,,
"""
SEMICOLONS = """Company;Job Position;Status;Date Saved;Date Applied;Location;URL;Notes
Stripe;Data Analyst;Applied;20/03/2024;25/03/2024;Dublin;https://stripe.com/jobs/1;dupe of the line above
Workday;Product Owner;Offer Declined;1 Feb 2024;;Remote;;
"""
OWN = "id,title,company,status,applied,applied_at\nx,Support Engineer,Acme,rejected,1,2024-05-01T10:00:00+00:00\n"


class Import(test_login.Site):
    def run_import(self, text, cookie, dry):
        return self.req("POST", "import", {"csv": text, "dry": dry}, cookie=cookie, Content_Type="application/json")

    def test_import(self):
        c = self.account()
        st, pre = self.run_import(COMMAS, c, True)
        self.assertEqual(st, 200, pre)
        self.assertEqual([x["field"] for x in pre["columns"]], ["title", "company", "status", "location", "url", "salary", "applied_at", "created_at", "notes"])
        self.assertEqual((pre["new"], pre["duplicates"]), (3, 0))
        self.assertEqual({s["value"]: s["status"] for s in pre["statuses"]}, {"Applied": "applied", "Interviewing": "interview", "Wishlist": "new"})
        st, done = self.run_import(COMMAS, c, False)
        self.assertEqual(done["added"], 3)
        st, second = self.run_import(SEMICOLONS, c, False)
        self.assertEqual((second["added"], second["duplicates"]), (1, 1))
        self.assertEqual(second["statuses"][-1]["status"], "offer-declined")
        st, own = self.run_import(OWN, c, False)
        self.assertEqual(own["columns"][4]["field"], None)  # 0/1 "applied" left out, applied_at taken by its exact name
        self.assertEqual(own["added"], 1)
        st, jobs = self.req("GET", "jobs", cookie=c)
        by = {j["title"]: j for j in (jobs if isinstance(jobs, list) else jobs["jobs"])}
        self.assertEqual(by["Data Analyst"]["applied_at"][:10], "2024-03-25")
        self.assertEqual(by["Ops Lead"]["status"], "interview")
        self.assertEqual(by["Product Owner"]["status"], "offer-declined")
        self.assertEqual(by["Support Engineer"]["applied_at"][:10], "2024-05-01")

    def test_date_order(self):
        c = self.account()
        for title, month_first in (("Day first", False), ("Month first", True)):
            st, out = self.req("POST", "import", {"csv": f"Title,Company,Date Applied\n{title},B,03/04/2024\n", "dry": False, "monthFirst": month_first}, cookie=c)
            self.assertEqual(out["added"], 1, out)
        st, jobs = self.req("GET", "jobs", cookie=c)
        by = {j["title"]: j["applied_at"][:10] for j in (jobs if isinstance(jobs, list) else jobs["jobs"])}
        self.assertEqual(by, {"Day first": "2024-04-03", "Month first": "2024-03-04"})

    def test_bad_files(self):
        c = self.account()
        self.assertEqual(self.run_import("", c, True)[0], 400)
        self.assertEqual(self.run_import("PK\x03\x04junk", c, True)[0], 400)
        self.assertEqual(self.run_import("Title\n", c, True)[0], 400)


if __name__ == "__main__":
    unittest.main()
