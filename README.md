# IPTV Player (Python desktop app)

A native desktop IPTV player written in Python and PySide6. It loads the public iptv-org M3U playlist by default, and supports search, categories, favorites, recent channels, local M3U files, a video player with a YouTube-style full-screen control bar (play/pause, stop, exit; F11 to toggle, Esc to exit), and a saved light/dark preference. Channel results are shown in batches so very large playlists do not lock up the interface.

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

When VLC is installed, playback uses its embedded libVLC engine with a shorter live-stream cache; this is generally smoother than Qt's generic FFmpeg backend. Install VLC Media Player (matching your Python architecture) for that engine. Without libVLC, the app falls back to Qt Multimedia. HLS/M3U8 playback still depends on the broadcaster being online and reachable. Some channels may be region-restricted. **Open in VLC** launches the selected stream in the desktop VLC app; HTTP 403 can mean the broadcaster rejected the request, the stream expired, or it is unavailable in your region.

This is a Python desktop app (not a website). To build a distributable executable, install PyInstaller and package `app.py` with the Qt Multimedia plugins included; commands and Qt plugin bundling vary by platform. This desktop build does not currently produce an iOS or Android app.
