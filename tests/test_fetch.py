import http.server, os, socket, sys, tempfile, threading, unittest
from unittest import mock

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import server


def info(*ips):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 80)) for ip in ips]


class KnownSites(unittest.TestCase):
    def test_list_gives_the_site(self):
        self.assertEqual(server.known_sites()["linear"], "linear.app")
        with mock.patch.object(server, "_manual_domains", lambda: {}), mock.patch.object(server, "q", lambda *a: []):
            self.assertEqual(server._candidates("Linear")[0], ("linear.app", False))


class Local(http.server.BaseHTTPRequestHandler):
    hits = []

    def do_GET(self):
        self.hits.append(self.path)
        self.send_response(302 if self.path.startswith("/to/") else 200)
        if self.path.startswith("/to/"):
            self.send_header("Location", self.path[4:])
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *a):
        pass


class Fetch(unittest.TestCase):
    def setUp(self):
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Local)
        self.port = self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        Local.hits.clear()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def test_addresses(self):
        for ip in ("127.0.0.1", "10.0.0.10", "192.168.1.1", "172.16.0.1", "169.254.169.254", "100.64.0.1", "0.0.0.0", "224.0.0.1", "::1", "fe80::1", "fe80::1%en0", "fd00::1",
                   "::ffff:127.0.0.1", "::ffff:10.0.0.1", "64:ff9b::a00:1", "2002:7f00:1::"):
            self.assertFalse(server._public(ip), ip)
        for ip in ("1.1.1.1", "2606:4700:4700::1111", "::ffff:1.1.1.1"):
            self.assertTrue(server._public(ip), ip)

    def test_private_hosts_and_other_schemes(self):
        for u in (f"http://127.0.0.1:{self.port}/", f"http://localhost:{self.port}/", f"http://2130706433:{self.port}/", f"http://[::ffff:127.0.0.1]:{self.port}/", "file:///etc/passwd", "ftp://example.com/"):
            with self.assertRaises(ValueError, msg=u):
                server._fetch(u)
        self.assertEqual(Local.hits, [])

    def test_one_private_answer_blocks(self):
        with mock.patch.object(server.socket, "getaddrinfo", return_value=info("1.1.1.1", "10.0.0.1")), self.assertRaises(ValueError):
            server._fetch("http://mixed.example/")

    def test_connects_to_the_checked_address(self):
        """A name that turns private after the check gets one lookup, and only the public answer is used."""
        answers, dialled = [info("1.1.1.1"), info("127.0.0.1")], []

        def dial(addr, *a):
            dialled.append(addr[0])
            raise OSError("stop here")
        with mock.patch.object(server.socket, "getaddrinfo", side_effect=lambda *a, **k: answers.pop(0)), mock.patch.object(server.socket, "create_connection", dial), self.assertRaises(OSError):
            server._fetch("http://rebind.example/")
        self.assertEqual((dialled, len(answers)), (["1.1.1.1"], 1))

    def test_redirect_to_private(self):
        real = server._public
        for target in (f"http://localhost:{self.port}/secret", "ftp://example.com/x"):
            first = iter([True])  # let only the first hop reach the local server
            with mock.patch.object(server, "_public", lambda ip: next(first, None) or real(ip)), mock.patch.object(server.socket, "getaddrinfo", return_value=info("127.0.0.1")[:1]), \
                    mock.patch.object(server.socket, "create_connection", lambda a, *k: self.dial()), self.assertRaises(ValueError):
                server._fetch("http://public.example/to/" + target)
        self.assertNotIn("/secret", Local.hits)
        self.assertEqual(len(Local.hits), 2)

    def dial(self):
        s = socket.socket()
        s.settimeout(5)
        s.connect(("127.0.0.1", self.port))
        return s


if __name__ == "__main__":
    unittest.main()
