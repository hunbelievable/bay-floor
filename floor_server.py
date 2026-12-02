"""bay-floor: the floor projection.

A 1920x1080 canvas cast to a projector over the mat: the golfer's name and score, who is
up next, the shot just played, the ball-lie angles, wind, and training aids. It is drawn in
the browser (floor_cast.html) from bay-api's /v1/state, including the lie and wind the
capture project reads off GSPro's screen (`screen`); this process reads no screen, only serves
the page and what only the floor knows:

    /                 the page (also /floor_cast); /?debug outlines the tiles, /?grid
                      projects canvas coordinates, to re-measure after the projector moves
    /config           the layout and settings the page and the iPad's FLOOR tab need,
                      and which port the API is on
    /state            GET what the iPad picked (aids / layout / grid / path);
                      POST {key: value} changes it. Saved, so a restart keeps it.
    /logo.png         the optional logo (floor.logo.file)
    /health           that it is serving, and the iPad's state

Moved out of bay-capture (api.py, floor_capture.py, floor_cast.html) on 2026-11-18.
Its own screen capture (floor_capture.py, mss + Pillow) was retired on 2026-11-20: bay-capture's
HUD reader already records the lie slope and wind.

    python floor_server.py [--port N]
"""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import floor_config as cfg
import webguard

HERE = Path(__file__).resolve().parent
PAGE = HERE / "floor_cast.html"
STATE_FILE = cfg.path("state.file")
LOGO = cfg.path("floor.logo.file") if cfg.get("floor.logo.file") else None
AIDS = ("auto", "off", "on")

# ── What the iPad picked ─────────────────────────────────────────────────────
#   aids    "auto" (training aids only while no turn is in play), "off" or "on"
#   layout  "" for floor.layout as configured, or a floor.variants name
#   grid    the calibration grid over everything
#   path    with the aids, the two path lines angled off the target line


def valid(key, value) -> bool:
    if key == "aids":
        return value in AIDS
    if key == "layout":
        return value == "" or value in cfg.get("floor.variants", {})
    if key in ("grid", "path"):
        return isinstance(value, bool)
    return False


def load_state() -> dict:
    state = {"aids": "auto", "layout": "", "grid": False, "path": False}
    try:
        saved = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        state.update({k: v for k, v in saved.items() if valid(k, v)})
    except (OSError, ValueError):
        pass
    return state


STATE = load_state()
_state_lock = threading.Lock()


def set_state(changes: dict) -> dict:
    """Apply validated changes; saved best-effort (still applied if the disk write fails)."""
    with _state_lock:
        STATE.update(changes)
        try:
            STATE_FILE.parent.mkdir(exist_ok=True)
            STATE_FILE.write_text(json.dumps(STATE), encoding="utf-8")
        except OSError:
            pass
        return dict(STATE)


def client_config() -> dict:
    """What the page and the iPad's FLOOR tab need. Nothing secret: every device on the
    LAN can read it."""
    floor = cfg.get("floor")
    return {
        "api_port": cfg.get("api.port"),
        "floor": {
            "layout": floor["layout"],
            "hit_area": floor["hit_area"],
            "hit_bars": floor["hit_bars"],
            "aids": floor["aids"],
            "variants": floor.get("variants", {}),
            "layout_label": floor.get("layout_label", "Standard"),
            "logo": {k: v for k, v in floor["logo"].items() if k != "file"},
            "has_logo": bool(floor["logo"].get("file")),
        },
    }


def health() -> dict:
    return {"ok": True, "state": dict(STATE)}


# ── HTTP ─────────────────────────────────────────────────────────────────────

class Handler(webguard.Guard, BaseHTTPRequestHandler):
    PEER_PORTS = (cfg.get("ipad.port"),)     # the iPad's FLOOR tab reads and sets the state

    def log_message(self, fmt, *args):
        pass

    def _cors(self):
        # The iPad page (another port) reads and sets the state.
        self.cors_headers()

    def _json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self._cors()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_POST(self):
        if urlparse(self.path).path != "/state":
            self.send_response(404)
            self.end_headers()
            return
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            assert isinstance(body, dict)
        except (ValueError, AssertionError):
            return self._json({"error": "bad floor setting: (none)"}, 400)
        bad = [k for k, v in body.items() if not valid(k, v)]
        if bad or not body:
            return self._json({"error": "bad floor setting: %s" % ", ".join(bad or ["(none)"])}, 400)
        self._json({"ok": True, "floor": set_state(body)})

    def do_GET(self):
        path = urlparse(self.path).path

        if path in ("/", "/floor_cast", "/floor_cast.html"):
            html = PAGE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        if path == "/config":
            return self._json(client_config())
        if path == "/state":
            return self._json(dict(STATE))
        if path == "/health":
            return self._json(health())

        if path == "/logo.png":
            if not LOGO or not LOGO.is_file():
                self.send_response(404)
                self.end_headers()
                return
            data = LOGO.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        self.send_response(404)
        self.end_headers()


def serve(port=None):
    port = port or cfg.get("server.port")
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"bay-floor: http://localhost:{port}/  (page, /config, /state, /health)", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Serve the floor projection (see the module docstring).")
    ap.add_argument("--port", type=int, help="override [server] port (a spare port for testing)")
    a = ap.parse_args()
    serve(a.port)
