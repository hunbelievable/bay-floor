# bay-floor

The floor projection: a 1920x1080 canvas cast to a projector over the hitting mat. It
shows the golfer, the next player, the shot just played, wind and training aids, and is
drawn in the browser from [bay-api](../bay-api)'s `/v1/state`, including the ball-lie angles
and wind the capture project reads off GSPro's screen. It reads `/v1/state` when the API's event stream (`/v1/events`)
says a shot, the turn, a hole or a round happened, or the club, slope or wind changed (`club.changed`,
`screen.changed`), and again 2 s on; between events every 30 s, a safety read; every 1.5 s while the stream is
down. Each read sends the ETag back, so an unchanged answer is a 304. This process reads no screen: it serves the
page and the things only the floor knows.

It needs bay-capture (collectors and projector), bay-rules (the turn) and bay-api
running. The dot at the canvas's top right is green when the API answers, amber when the scoring
service has not worked out the current round, grey when there is no API.

Split out of bay-capture (`api.py`, `floor_capture.py`, `floor_cast.html`) on
2026-11-18. Its own screen capture (`floor_capture.py`, `mss`, `Pillow`) was retired on 2026-11-20.

**Setting up:** with an AI agent, following [SETUP.md](../bay-capture/SETUP.md) in bay-capture.

## Run

```
python floor_server.py                 # http://<this PC>:7483/
python floor_config.py                 # what settings are in effect
python -m unittest discover -s tests -t .
open_floor.bat                         # Chrome on the page, for casting the tab
```

| Path | What |
|---|---|
| `/` | the page (also `/floor_cast`). `/?debug` outlines every tile, `/?grid` projects canvas coordinates, for re-measuring after the projector moves |
| `/config` | the layout and settings the page and the iPad's FLOOR tab need, and which port the API is on |
| `/state` | GET what the iPad picked (`aids` auto/off/on, `layout`, `grid`, `path`); POST `{key: value}` changes it. Saved to `state.json` |
| `/logo.png` | the optional logo |
| `/health` | that it is serving, and the iPad's state |

## Configure

`config.example.toml` holds the documented defaults (tile positions, hit area, aids, logo,
wind tile); `config.toml` (git-ignored) holds this machine's. Standard library only. A relative
`[floor.logo] file` is from this folder.

## Network

Listens on your home network, with no password: anything on that network can see the floor page and change its settings. Do not
forward the port or use guest or public Wi-Fi. Web pages outside the suite are refused
(`webguard.py`); see "Your home network only" in
[bay-capture](../bay-capture/README.md).

## Used by

[bay-ops](../bay-ops) starts and watches it (`[services.external.floor]`), and the iPad's FLOOR
tab talks to `/config` and `/state` here. The page reads the round from bay-api, whose port is
`[api] port` here (keep it equal to its `[server] port`); bay-api serves this page because the
floor's port is in its `[access] app_ports`.

## Licence

Copyright (C) 2026 hunbelievable.

Code: [GNU AGPL-3.0-or-later](LICENSE). Writing and measurements (this README and `docs/`): [CC BY-SA 4.0](LICENSE-DOCS).
Use it, change it, share it. Anything built from it must be released under the same terms, with its source,
including a modified copy that is run as a hosted service.

GSPro, Uneekor and SGT are trademarks of their respective owners. This project is
independent and not affiliated with or endorsed by any of them.
