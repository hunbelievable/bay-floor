@echo off
rem Opens the floor projection (canvas stream version) for Chromecast tab casting.
rem
rem HOW IT WORKS:
rem   The page renders the floor content onto a fixed 1920x1080 canvas, then feeds
rem   that canvas into a <video> element via captureStream(). Self-contained: no OBS.
rem
rem WORKFLOW:
rem   1. Run this bat. Chrome opens in a window (any size: the stream is always 1920x1080).
rem   2. Cast this tab to the projector Chromecast (toolbar cast icon or menu > Cast...).
rem   3. Once casting starts, click the green "GO FULLSCREEN" button in the page.
rem      The projector fills edge-to-edge. The button disappears from the projector view.
rem   4. Alt+Tab to GSPro. Chrome stays in the background and keeps casting.
rem      Do NOT minimize Chrome: just leave it behind GSPro.
rem
rem Tile positions, the white hitting area and the logo are set in config.toml ([floor]).
rem Open http://localhost:PORT/?debug to see every tile outlined while you adjust.
rem Chrome's path and the port come from config.toml / config.example.toml.

cd /d "%~dp0"
set CHROME=C:\Program Files\Google\Chrome\Application\chrome.exe
set FLOOR_PORT=7483
for /f "delims=" %%c in ('python floor_config.py --get paths.chrome') do set CHROME=%%c
for /f %%p in ('python floor_config.py --get server.port') do set FLOOR_PORT=%%p

start "" "%CHROME%" --new-window "http://localhost:%FLOOR_PORT%/"
