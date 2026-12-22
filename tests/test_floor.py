"""Tests that need neither a screen nor bay-capture: the HTTP surface and the saved state,
with a throwaway state file.

    python -m unittest discover -s tests -t .
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
_tmp = Path(tempfile.mkdtemp())
_override = _tmp / "override.toml"
_override.write_text('[state]\nfile = "%s"\n[floor.variants.mat]\nlabel = "On the mat"\n'
                     % str(_tmp / "state.json").replace("\\", "/"), encoding="utf-8")
os.environ["GSPRO_FLOOR_CONFIG"] = str(_override)

import floor_server  # noqa: E402


def call(port, path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"} if body is not None else {})
    return urllib.request.urlopen(req, timeout=5)


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), floor_server.Handler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def test_the_page_is_served_at_the_root_and_at_the_old_name(self):
        for p in ("/", "/floor_cast"):
            self.assertIn(b"<canvas", call(self.port, p).read())

    def test_config_tells_the_page_where_the_api_is_and_what_layouts_exist(self):
        c = json.loads(call(self.port, "/config").read())
        self.assertEqual(c["api_port"], 7486)
        self.assertIn("course", c["floor"]["layout"])
        self.assertIn("mat", c["floor"]["variants"])
        self.assertNotIn("file", c["floor"]["logo"])         # a path on this PC is not for the LAN

    def test_state_round_trips_and_is_saved(self):
        r = json.loads(call(self.port, "/state", {"aids": "on", "path": True, "layout": "mat"}).read())
        self.assertTrue(r["ok"])
        self.assertEqual(json.loads(call(self.port, "/state").read())["aids"], "on")
        saved = json.loads((_tmp / "state.json").read_text())
        self.assertEqual((saved["aids"], saved["layout"], saved["path"]), ("on", "mat", True))
        self.assertEqual(floor_server.load_state()["layout"], "mat")      # a restart keeps it

    def test_bad_settings_are_refused_and_change_nothing(self):
        before = json.loads(call(self.port, "/state").read())
        for bad in ({"aids": "maybe"}, {"layout": "nope"}, {"grid": "yes"}, {"colour": 1}, {}):
            with self.assertRaises(urllib.error.HTTPError) as e:
                call(self.port, "/state", bad)
            self.assertEqual(e.exception.code, 400, bad)
        self.assertEqual(json.loads(call(self.port, "/state").read()), before)

    def test_the_ipad_can_post_from_another_port(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/state", method="OPTIONS",
                                     headers={"Origin": "http://127.0.0.1:7484"})
        r = urllib.request.urlopen(req, timeout=5)
        self.assertEqual(r.headers["Access-Control-Allow-Origin"], "http://127.0.0.1:7484")
        self.assertIn("POST", r.headers["Access-Control-Allow-Methods"])
        self.assertIn("Content-Type", r.headers["Access-Control-Allow-Headers"])

    def test_the_page_reads_the_public_api_and_nothing_from_the_dashboard(self):
        page = call(self.port, "/").read().decode("utf-8")
        self.assertIn("/v1/state", page)
        for old in ("/api/live", "7480", "up_next", "datacollect"):
            self.assertNotIn(old, page)

    def test_the_page_script_parses(self):
        """A stray brace stops the whole page and nothing else would notice."""
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        script = re.search(r"<script>(.*?)</script>", call(self.port, "/").read().decode("utf-8"), re.S)[1]
        f = _tmp / "page.js"
        f.write_text(script, encoding="utf-8")
        r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_capture_routes_are_gone(self):
        for path in ("/capture/hud.jpg", "/capture/wind.jpg"):
            with self.assertRaises(urllib.error.HTTPError) as e:
                call(self.port, path)
            self.assertEqual(e.exception.code, 404)

    def test_health_has_no_capture_fields(self):
        h = json.loads(call(self.port, "/health").read())
        self.assertTrue(h["ok"])
        for k in ("capture_thread", "monitor_found", "hud_age_s", "wind_age_s"):
            self.assertNotIn(k, h)

    def test_config_has_no_capture_region(self):
        self.assertNotIn("capture_region", json.loads(call(self.port, "/config").read())["floor"])


class EventRefresh(unittest.TestCase):
    """The page reads bay-api on its events, not every 1.5 s, and keeps following the stream."""

    def run_js(self, body):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        page = (Path(__file__).resolve().parent.parent / "floor_cast.html").read_text(encoding="utf-8")
        code = page[page.index("const LIVE_EVENTS"):page.index("// What the iPad picked is the floor server's own")]
        js = ("""
          const timers = []; let cleared = 0;
          globalThis.setTimeout = (f, ms) => { timers.push({ f, ms }); return timers.length; };
          globalThis.clearTimeout = () => { cleared++; };
          const made = [];
          globalThis.EventSource = class { constructor(url) { this.url = url; this.on = {}; this.readyState = 0; made.push(this); }
            addEventListener(t, f) { this.on[t] = f; } close() { this.closed = true; } };
          EventSource.CLOSED = 2;
          let live = null; const refreshLive = () => {};
        """ + code + body)
        r = subprocess.run([node, "-e", js], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_an_event_reads_now_and_again_while_the_screen_catches_up(self):
        out = self.run_js("""
          onApiEvent(); const first = timers.map(t => t.ms);
          onApiEvent();                                   // the next event of a burst replaces the pending reads
          console.log(JSON.stringify({ first, total: timers.length, cleared }));""")
        self.assertEqual(out["first"], [300, 2000])
        self.assertEqual((out["total"], out["cleared"]), (4, 2))

    def test_with_the_stream_up_only_a_safety_read_is_left(self):
        """The club, slope and wind have events now, so someone being up needs no faster read."""
        out = self.run_js("""
          const down = readEvery(); streamUp = true; const idle = readEvery();
          live = { turn: { hole: 1 } }; const up = readEvery();
          console.log(JSON.stringify({ down, idle, up }));""")
        self.assertEqual((out["down"], out["idle"], out["up"]), (1500, 30000, 30000))

    def test_the_stream_is_opened_again_when_refused(self):
        out = self.run_js("""
          const seen = [], links = [];
          followApiEvents(() => 'http://x:7486/v1/events', LIVE_EVENTS, e => seen.push(e.type), up => links.push(up));
          const es = made[0];
          es.onopen(); es.on['turn.changed']({ type: 'turn.changed' });
          es.readyState = 0; es.onerror();                // the browser reconnects by itself
          const before = made.length + timers.length;
          es.readyState = 2; es.onerror(); timers.shift().f();
          console.log(JSON.stringify({ url: es.url, seen, links, before, after: made.length, closed: !!es.closed,
                                       types: Object.keys(made[1].on) }));""")
        self.assertEqual((out["url"], out["seen"], out["links"]), ("http://x:7486/v1/events", ["turn.changed"], [True, False, False]))
        self.assertEqual((out["before"], out["after"], out["closed"]), (1, 2, True))
        for t in ("turn.changed", "shot.recorded", "shot.rested", "hole.completed", "round.started", "round.ended",
                  "club.changed", "screen.changed"):
            self.assertIn(t, out["types"])

    def test_no_fixed_poll_of_the_api_is_left(self):
        page = (Path(__file__).resolve().parent.parent / "floor_cast.html").read_text(encoding="utf-8")
        self.assertNotIn("setInterval(refreshLive", page)
        self.assertNotIn("refreshPicked();\n  try", page)     # the iPad's picks are read on their own clock


if __name__ == "__main__":
    unittest.main()
