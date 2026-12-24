#!/usr/bin/env python3
"""The log receiver under a flood and under nonsense, on this PC only (127.0.0.1, a temporary folder, small limits).

  python scripts/logs/test_ladoga_logs.py
"""
import json
import os
import pathlib
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ladoga_logs as L  # noqa: E402


def batch(t=1766500000000, n=1, pad=1):
    return {"v": 1, "iid": "probe0001", "sid": "sess0001", "app": "1", "who": "x", "ua": "u", "sent": 1766500000000,
            "events": [{"t": t, "e": "tap", "a": "a" * pad} for _ in range(n)]}


class Receiver(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.saved = {k: getattr(L, k) for k in ("MAX_TOTAL", "MAX_APP", "MAX_CLIENT_DAY", "MIN_FREE", "RATE_PER_MIN")}
        L.RATE_PER_MIN, L.MIN_FREE = 10000, 0
        L._hits.clear()
        L.Handler.root, L.Handler.key, L.Handler.room, L.Handler.timeout = self.dir, "k", L.Room(self.dir), 2
        self.srv = L.Server(("127.0.0.1", 0), L.Handler)
        self.srv.handle_error = lambda *a: None
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_port}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        for k, v in self.saved.items():
            setattr(L, k, v)
        self.tmp.cleanup()

    def post(self, path, obj, client="1.1.1.1"):
        data = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        try:
            return urllib.request.urlopen(urllib.request.Request(self.base + path, data=data, headers={"X-Forwarded-For": client}), timeout=10).status
        except urllib.error.HTTPError as e:
            return e.code

    def get(self, path):
        return urllib.request.urlopen(self.base + path, timeout=10).read().decode("utf-8")

    def size(self):
        return sum(os.path.getsize(os.path.join(b, f)) for b, _d, fs in os.walk(self.dir) for f in fs)

    def test_apps(self):
        for app in ("fuel", "voicenotes", "au", "ladoga"):
            self.assertEqual(self.post(f"/applog/{app}/log", batch()), 204, app)
        self.assertEqual(self.post("/ladoga/api/log", batch()), 204)
        self.assertEqual(self.post("/applog/zzz/log", batch()), 404)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "zzz")))

    def test_the_notepads_largest_batch(self):  # 300 lines of 400 letters (zhurnal_raboty.py: PACHKA, MAX_DLINA)
        b = batch(n=300)
        for ev in b["events"]:
            ev["a"] = "ы" * 400
        self.assertEqual(self.post("/applog/voicenotes/log", json.dumps(b, ensure_ascii=False).encode()), 204)

    def test_ceiling_of_one_sender(self):
        L.MAX_CLIENT_DAY = 200_000
        codes = [self.post("/applog/fuel/report", batch(n=100, pad=400)) for _ in range(12)]
        self.assertIn(507, codes)
        self.assertLess(self.size(), 400_000)
        self.assertEqual(self.post("/applog/fuel/log", batch(), client="2.2.2.2"), 204)

    def test_flood_from_many_into_one_app(self):
        L.MAX_APP = 300_000
        codes = [self.post("/applog/fuel/report", batch(n=100, pad=400), client=f"3.3.3.{i}") for i in range(12)]
        self.assertIn(507, codes)
        self.assertLess(self.size(), 500_000)
        self.assertEqual(self.post("/applog/voicenotes/log", batch()), 204)

    def test_ceiling_counts_what_is_on_the_disk(self):
        self.post("/applog/fuel/log", batch(n=100, pad=400))
        self.assertGreater(L.Room(self.dir).apps["fuel"], 40_000)

    def test_short_disk(self):
        L.MIN_FREE = 1 << 60
        self.assertEqual(self.post("/applog/voicenotes/log", batch()), 507)
        self.assertEqual(self.size(), 0)

    def test_nonsense(self):
        self.assertEqual(self.post("/applog/fuel/log", batch(t=1e30)), 204)
        self.assertEqual(self.post("/applog/fuel/log", b"[" * 200_000), 400)
        self.assertEqual(self.post("/applog/fuel/log", json.dumps(batch(t=float("inf"))).encode()), 400)
        self.assertIn("Кто чем пользуется", self.get("/applog/stats?key=k"))
        self.assertIn("Кто чем пользуется", self.get("/ladoga/api/stats?key=k"))

    def test_a_bad_line_already_on_the_disk(self):
        os.makedirs(os.path.join(self.dir, "fuel"))
        b = dict(batch(t=1e30), rt="2026-12-24T00:00:00+00:00")
        with open(os.path.join(self.dir, "fuel", f"{L.utcnow():%Y-%m-%d}.jsonl"), "w", encoding="utf-8") as fh:
            fh.write(json.dumps(b) + "\n")
        self.assertIn("Кто чем пользуется", self.get("/applog/stats?key=k"))

    def test_unfinished_requests(self):
        socks = []
        for _ in range(L.MAX_THREADS + 20):
            s = socket.create_connection(("127.0.0.1", self.srv.server_port))
            s.sendall(b"POST /applog/fuel/log HTTP/1.1\r\nHost: x\r\nContent-Length: 1000\r\n\r\n")
            socks.append(s)
        time.sleep(3.5)  # the timeout here is 2 s
        self.assertEqual(self.get("/applog/health"), "ok")
        for s in socks:
            s.close()


if __name__ == "__main__":
    unittest.main(verbosity=1)
