# IPTV Player (Python desktop app)

A native desktop IPTV player written in Python and PySide6. It loads the public iptv-org M3U playlist by default, and supports search, categories, favorites, recent channels, local M3U files, a video player with full-screen playback (F11 to toggle, Esc to exit), and a saved light/dark preference.

## Run it

Requires Python 3.10+ and a desktop environment. On minimal Debian/Ubuntu installations, Qt may also need system graphics/audio libraries (for example `libgl1`, `libegl1`, and `libxkbcommon-x11-0`).

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

The first launch downloads the default playlist. Paste another M3U URL in the source field or use **Open file…** for a local playlist. Settings are stored in `~/.iptv-player/settings.json`.

## Playback notes

PySide6 uses the Qt Multimedia backend available on the operating system. HLS/M3U8 playback depends on the installed Qt/FFmpeg backend and on the broadcaster's stream being online and reachable. Some channels may be region-restricted or may not support desktop playback. If the built-in Qt player gets an HTTP 403, use **Open in VLC** under the player; some broadcasters accept VLC's request headers while rejecting Qt's. A 403 can also mean the stream is intentionally blocked, expired, or unavailable in your region.

This is a Python desktop app (not a website). To build a distributable executable, install PyInstaller and package `app.py` with the Qt Multimedia plugins included; commands and Qt plugin bundling vary by platform. This desktop build does not currently produce an iOS or Android app.
