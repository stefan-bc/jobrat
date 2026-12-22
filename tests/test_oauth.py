import base64, hashlib, http.client, json, os, sys, unittest
from unittest import mock
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, os.path.dirname(__file__))
import test_login
import oauth, server

BACK = "https://claude.ai/api/mcp/auth_callback"
VERIFIER = "v" * 50
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()


class Connect(test_login.Site):
    def raw(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=10)
        c.request(method, path, body, headers or {})
        r = c.getresponse()
        self.headers_ = r.headers
        out = r.read()
        c.close()
        return r.status, json.loads(out or b"null") if "json" in (r.headers["Content-Type"] or "") else out

    def form(self, path, **f):
        return self.raw("POST", path, urlencode(f), {"Content-Type": "application/x-www-form-urlencoded"})

    def app(self, back=BACK):
        st, out = self.raw("POST", "/oauth/register", json.dumps({"client_name": "Claude", "redirect_uris": [back]}))
        self.assertEqual(st, 201)
        return out["client_id"]

    def asked(self, cid, **more):
        return {"client_id": cid, "redirect_uri": BACK, "response_type": "code", "code_challenge": CHALLENGE, "code_challenge_method": "S256", "state": "s1", **more}

    def code(self, cid, cookie, **more):
        st, out = self.req("POST", "apps/answer", self.asked(cid, allow=True, **more), cookie)
        self.assertEqual(st, 200, out)
        back = parse_qs(urlsplit(out["to"]).query)
        self.assertEqual(back["state"], ["s1"])
        return back["code"][0]

    def swap(self, cid, code, **more):
        return self.form("/oauth/token", **{"grant_type": "authorization_code", "client_id": cid, "code": code, "redirect_uri": BACK, "code_verifier": VERIFIER, **more})

    def tools(self, token):
        return self.raw("POST", "/api/mcp", json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}), {"Authorization": "Bearer " + token})

    def connected(self):
        cookie, cid = self.account(), self.app()
        st, t = self.swap(cid, self.code(cid, cookie))
        self.assertEqual(st, 200, t)
        return cookie, cid, t

    def test_discovery(self):
        st, _ = self.raw("POST", "/api/mcp", "{}")
        self.assertEqual(st, 401)
        at = self.headers_["WWW-Authenticate"].split('"')[1]
        st, res = self.raw("GET", urlsplit(at).path)
        self.assertEqual((st, res["resource"]), (200, f"http://127.0.0.1:{self.srv.server_port}/api/mcp"))
        st, srv = self.raw("GET", "/.well-known/oauth-authorization-server")
        self.assertEqual(srv["code_challenge_methods_supported"], ["S256"])
        self.assertEqual(srv["issuer"], res["authorization_servers"][0])

    def test_whole_way(self):
        cookie, cid, t = self.connected()
        st, out = self.tools(t["access_token"])
        self.assertEqual((st, len(out["result"]["tools"])), (200, len(server.TOOLS)))
        self.assertEqual(self.raw("GET", "/api/jobs", headers={"Authorization": "Bearer " + t["access_token"]})[0], 401)  # MCP only
        self.assertEqual(self.tools(t["refresh_token"])[0], 401)
        st, apps = self.req("GET", "apps", cookie=cookie)
        self.assertEqual([(a["name"], a["host"]) for a in apps], [("Claude", "claude.ai")])
        self.assertEqual(self.req("DELETE", "apps/" + apps[0]["id"], cookie=cookie)[0], 200)
        self.assertEqual(self.tools(t["access_token"])[0], 401)
        self.assertEqual(self.form("/oauth/token", grant_type="refresh_token", client_id=cid, refresh_token=t["refresh_token"])[1]["error"], "invalid_grant")

    def test_code_rules(self):
        cookie, cid = self.account(), self.app()
        for wrong in ({"code_verifier": "x" * 50}, {"client_id": self.app()}, {"redirect_uri": BACK + "x"}):
            code = self.code(cid, cookie)
            self.assertEqual(self.swap(cid, code, **wrong)[1]["error"], "invalid_grant")
            self.assertEqual(self.swap(cid, code)[1]["error"], "invalid_grant")  # a failed try uses it up
        code = self.code(cid, cookie)
        self.assertEqual(self.swap(cid, code)[0], 200)
        self.assertEqual(self.swap(cid, code)[0], 400)
        code = self.code(cid, cookie)
        with mock.patch.object(oauth.time, "time", return_value=oauth.time.time() + 301):
            self.assertEqual(self.swap(cid, code)[0], 400)

    def test_refresh(self):
        _, cid, t = self.connected()
        again = lambda tok: self.form("/oauth/token", grant_type="refresh_token", client_id=cid, refresh_token=tok)
        st, t2 = again(t["refresh_token"])
        self.assertEqual(st, 200)
        self.assertNotEqual(t["refresh_token"], t2["refresh_token"])
        self.assertEqual(again(t["refresh_token"])[0], 200)  # a lost reply may be asked for again straight away
        with mock.patch.object(oauth.time, "time", return_value=oauth.time.time() + 120):
            self.assertEqual(again(t["refresh_token"])[0], 400)  # later it means a copy: everything ends
            self.assertEqual(self.tools(t2["access_token"])[0], 401)
            self.assertEqual(again(t2["refresh_token"])[0], 400)

    def test_access_runs_out(self):
        _, _, t = self.connected()
        with mock.patch.object(oauth.time, "time", return_value=oauth.time.time() + 3601):
            self.assertEqual(self.tools(t["access_token"])[0], 401)

    def test_bad_requests(self):
        cookie, cid = self.account(), self.app()
        for more in ({"redirect_uri": "https://evil.example/cb"}, {"code_challenge_method": "plain"}, {"client_id": "nope"}, {"response_type": "token"},
                     {"resource": "https://other.example/mcp"}):
            for what in ("ask", "answer"):
                self.assertEqual(self.req("POST", "apps/" + what, self.asked(cid, allow=True, **more), cookie)[0], 400, more)
        for back in ("http://evil.example/cb", "javascript:alert(1)", "https://u:p@claude.ai/cb", "https://claude.ai/cb#x", "", 5):
            self.assertEqual(self.raw("POST", "/oauth/register", json.dumps({"redirect_uris": [back]}))[0], 400, back)

    def test_phone_app_gets_a_key(self):
        own = "com.stefan-bc.jobrat:/signed-in"
        for bad in ("com:/x", "com.app://host/x", "jobrat:/x", "com.app:x"):
            st, _ = self.raw("POST", "/oauth/register", json.dumps({"client_name": "x", "redirect_uris": [bad]}))
            self.assertEqual(st, 400, bad)
        cid, cookie = self.app(own), self.account()
        st, out = self.req("POST", "apps/answer", {**self.asked(cid, redirect_uri=own), "allow": True}, cookie)
        self.assertTrue(out["to"].startswith(own + "?code="), out)
        code = parse_qs(urlsplit(out["to"]).query)["code"][0]
        st, t = self.form("/oauth/token", grant_type="authorization_code", client_id=cid, code=code, redirect_uri=own, code_verifier=VERIFIER)
        self.assertEqual(st, 200, t)
        st, key = self.raw("POST", "/api/app-key", "", {"Authorization": "Bearer " + t["access_token"]})
        self.assertEqual(st, 200, key)
        self.assertEqual(self.raw("GET", "/api/jobs", None, {"Authorization": "Bearer " + key["token"]})[0], 200)
        self.assertEqual(self.raw("POST", "/api/app-key", "", {"Authorization": "Bearer " + t["access_token"]})[0], 401)  # once only
        self.assertEqual(self.form("/oauth/token", grant_type="refresh_token", client_id=cid, refresh_token=t["refresh_token"])[0], 400)

    def test_web_app_gets_no_key(self):
        cid, cookie = self.app(), self.account()
        st, t = self.form("/oauth/token", grant_type="authorization_code", client_id=cid, code=self.code(cid, cookie), redirect_uri=BACK, code_verifier=VERIFIER)
        self.assertEqual(self.raw("POST", "/api/app-key", "", {"Authorization": "Bearer " + t["access_token"]})[0], 401)

    def test_own_computer_any_port(self):
        cookie, cid = self.account(), self.app("http://localhost/callback")
        self.assertEqual(self.req("POST", "apps/ask", self.asked(cid, redirect_uri="http://localhost:3118/callback"), cookie), (200, {"name": "Claude", "host": "localhost"}))
        self.assertEqual(self.req("POST", "apps/ask", self.asked(cid, redirect_uri="http://localhost:3118/other"), cookie)[0], 400)

    def test_no(self):
        cookie, cid = self.account(), self.app()
        _, out = self.req("POST", "apps/answer", self.asked(cid, allow=False), cookie)
        self.assertIn("error=access_denied", out["to"])
        self.assertNotIn("code=", out["to"])

    def test_only_a_person_says_yes(self):
        cookie, cid = self.account(), self.app()
        self.assertEqual(self.req("POST", "apps/answer", self.asked(cid, allow=True))[0], 401)
        self.assertEqual(self.req("POST", "apps/answer", self.asked(cid, allow=True), cookie, Sec_Fetch_Site="cross-site")[0], 403)
        key = self.req("POST", "tokens", {"label": "k"}, cookie)[1]["token"]
        self.assertEqual(self.req("POST", "apps/answer", self.asked(cid, allow=True), Authorization="Bearer " + key)[0], 403)
        self.raw("GET", "/oauth/authorize")
        self.assertEqual(self.headers_["X-Frame-Options"], "DENY")


# the base class's own tests run in test_login
for _n in [n for n in dir(test_login.Site) if n.startswith("test_")]:
    setattr(Connect, _n, None)

if __name__ == "__main__":
    unittest.main()
