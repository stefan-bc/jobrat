import os, sys, tempfile, unittest

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import server


class Links(unittest.TestCase):
    def same(self, a, b):
        self.assertEqual(server.canon_url(a), server.canon_url(b))

    def test_ad_and_form_are_one_job(self):
        self.same("https://jobs.deel.com/deel/job-details/984e/application", "https://jobs.deel.com/deel/job-details/984e")
        self.same("https://jobs.deel.com/deel/job-details/984e/overview", "https://jobs.deel.com/deel/job-details/984e")
        self.same("https://jobs.ashbyhq.com/ElevenLabs/b3dd/application?utm_source=x", "https://jobs.ashbyhq.com/elevenlabs/b3dd")
        self.same("https://boards.greenhouse.io/acme/jobs/1", "https://job-boards.greenhouse.io/acme/jobs/1")

    def test_other_jobs_stay_apart(self):
        self.assertNotEqual(server.canon_url("https://jobs.lever.co/acme/1/apply"), server.canon_url("https://jobs.lever.co/acme/2"))


if __name__ == "__main__":
    unittest.main()
