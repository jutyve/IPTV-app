"""Native IPTV desktop player built with PySide6."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, QUrl
from PySide6.QtGui import QAction, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QPushButton, QSlider, QSplitter, QVBoxLayout, QWidget,
)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget

from playlist import Channel, parse_m3u

DEFAULT_PLAYLIST = "https://iptv-org.github.io/iptv/index.m3u"
APP_DIR = Path.home() / ".iptv-player"
SETTINGS_FILE = APP_DIR / "settings.json"


class FetchSignals(QObject):
    done = Signal(str, str, object)


class PlaylistFetch(QRunnable):
    def __init__(self, source: str):
        super().__init__()
        self.source = source
        self.signals = FetchSignals()

    def run(self):
        try:
            request = urllib.request.Request(self.source, headers={"User-Agent": "IPTV-Player/1.0"})
            with urllib.request.urlopen(request, timeout=25) as response:
                body = response.read(40_000_000).decode("utf-8-sig", errors="replace")
            if "#EXTM3U" not in body[:1000]:
                raise ValueError("This source does not look like an M3U playlist.")
            channels = parse_m3u(body, self.source)
            if not channels:
                raise ValueError("No playable channel URLs were found in the playlist.")
            self.signals.done.emit(self.source, "", channels)
        except Exception as exc:  # surfaced in the window's status bar
            self.signals.done.emit(self.source, str(exc), [])


LIGHT_QSS = """
QMainWindow,QWidget { background:#f4f2eb; color:#252720; font-family:'Segoe UI',sans-serif; font-size:13px; }
QFrame#header,QFrame#panel { background:#fffdf7; border:1px solid #dedacf; border-radius:8px; }
QLabel#brand { font-family:Georgia,serif; font-size:22px; font-weight:bold; }
QLabel#muted { color:#77766d; } QLineEdit,QComboBox { background:#fffefa; border:1px solid #d6d2c7; border-radius:5px; padding:8px; color:#252720; }
QPushButton { background:#fffdf7; border:1px solid #d6d2c7; border-radius:5px; padding:8px 12px; }
QPushButton:hover { background:#e9e6da; } QPushButton#primary { background:#475e47; color:white; border-color:#475e47; font-weight:600; }
QListWidget { background:transparent; border:0; outline:0; } QListWidget::item { padding:10px 8px; border-bottom:1px solid #e7e3d8; border-radius:4px; } QListWidget::item:selected { background:#dfe5d5; color:#20251c; }
QVideoWidget { background:#090a0b; border-radius:6px; } QSlider::groove:horizontal { height:4px; background:#c8c5bb; border-radius:2px; } QSlider::handle:horizontal { width:13px; margin:-5px 0; background:#475e47; border-radius:7px; }
"""
DARK_QSS = """
QMainWindow,QWidget { background:#17191c; color:#eeeae1; } QFrame#header,QFrame#panel { background:#222428; border-color:#3b3d40; }
QLabel#muted { color:#b4b0a7; } QLineEdit,QComboBox { background:#191b1e; border-color:#484a4e; color:#f4f1e9; }
QPushButton { background:#292b30; border-color:#484a4e; color:#eeeae1; } QPushButton:hover { background:#393b3f; }
QPushButton#primary { background:#d6dfbd; color:#272b23; border-color:#d6dfbd; } QListWidget::item { border-bottom-color:#393b3e; }
QListWidget::item:selected { background:#394139; color:#f2f4ec; } QSlider::groove:horizontal { background:#484a4e; } QSlider::handle:horizontal { background:#d6dfbd; }
"""


class IPTVWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("IPTV Player")
        self.resize(1220, 760)
        self.setMinimumSize(780, 520)
        self.channels: list[Channel] = []
        self.favorites: set[str] = set()
        self.recent: list[str] = []
        self.current: Channel | None = None
        self.dark = False
        self.fetch_job: PlaylistFetch | None = None
        self._load_settings()
        self._build_ui()
        self.apply_theme()
        self.load_playlist(self.saved_source or DEFAULT_PLAYLIST)

    def _build_ui(self):
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(22, 16, 22, 16)
        layout.setSpacing(12)
        self.setCentralWidget(root)

        header = QFrame(objectName="header")
        h = QHBoxLayout(header)
        h.setContentsMargins(16, 10, 16, 10)
        brand = QLabel("IPTV Player", objectName="brand")
        subtitle = QLabel("Your channels, in one place", objectName="muted")
        h.addWidget(brand)
        h.addWidget(subtitle)
        h.addStretch(1)
        self.theme_button = QPushButton()
        self.theme_button.setToolTip("Switch between light and dark mode")
        self.theme_button.clicked.connect(self.toggle_theme)
        h.addWidget(self.theme_button)
        layout.addWidget(header)

        source_row = QHBoxLayout()
        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText("Paste an M3U playlist URL")
        self.source_edit.setText(self.saved_source or DEFAULT_PLAYLIST)
        self.source_edit.returnPressed.connect(self.load_from_field)
        self.load_button = QPushButton("Load playlist")
        self.load_button.setObjectName("primary")
        self.load_button.clicked.connect(self.load_from_field)
        file_button = QPushButton("Open file…")
        file_button.clicked.connect(self.open_file)
        source_row.addWidget(self.source_edit, 1)
        source_row.addWidget(self.load_button)
        source_row.addWidget(file_button)
        layout.addLayout(source_row)

        browse_row = QHBoxLayout()
        browse_row.addWidget(QLabel("Browse"))
        self.category = QComboBox()
        self.category.addItem("All channels", "all")
        self.category.currentIndexChanged.connect(self.refresh_channel_list)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search channels")
        self.search.textChanged.connect(self.refresh_channel_list)
        browse_row.addWidget(self.category, 0)
        browse_row.addWidget(self.search, 1)
        layout.addLayout(browse_row)

        split = QSplitter(Qt.Orientation.Horizontal)
        channel_panel = QFrame(objectName="panel")
        channel_layout = QVBoxLayout(channel_panel)
        channel_layout.setContentsMargins(12, 12, 12, 12)
        channel_heading = QHBoxLayout()
        self.count_label = QLabel("Channels")
        self.count_label.setStyleSheet("font-weight:600")
        self.favorite_filter = QPushButton("☆ Favorites")
        self.favorite_filter.setCheckable(True)
        self.favorite_filter.toggled.connect(self.refresh_channel_list)
        channel_heading.addWidget(self.count_label)
        channel_heading.addStretch(1)
        channel_heading.addWidget(self.favorite_filter)
        channel_layout.addLayout(channel_heading)
        self.channel_list = QListWidget()
        self.channel_list.itemDoubleClicked.connect(self.play_selected)
        self.channel_list.currentItemChanged.connect(self.update_favorite_button)
        channel_layout.addWidget(self.channel_list, 1)
        channel_actions = QHBoxLayout()
        self.play_button = QPushButton("▶  Play channel")
        self.play_button.setObjectName("primary")
        self.play_button.clicked.connect(self.play_selected)
        self.favorite_button = QPushButton("☆ Save")
        self.favorite_button.clicked.connect(self.toggle_favorite)
        channel_actions.addWidget(self.play_button, 1)
        channel_actions.addWidget(self.favorite_button)
        channel_layout.addLayout(channel_actions)

        player_panel = QFrame(objectName="panel")
        player_layout = QVBoxLayout(player_panel)
        player_layout.setContentsMargins(12, 12, 12, 12)
        self.now_label = QLabel("Choose a channel to start watching")
        self.now_label.setStyleSheet("font-size:16px;font-weight:600")
        self.video = QVideoWidget()
        self.video.setMinimumSize(320, 180)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.65)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.errorOccurred.connect(self.player_error)
        self.player.playbackStateChanged.connect(self.update_play_button)
        player_layout.addWidget(self.now_label)
        player_layout.addWidget(self.video, 1)
        controls = QHBoxLayout()
        self.pause_button = QPushButton("▶ Play")
        self.pause_button.clicked.connect(self.toggle_play)
        self.stop_button = QPushButton("Stop")
        self.stop_button.clicked.connect(self.player.stop)
        self.fullscreen_button = QPushButton("⛶ Full screen")
        self.fullscreen_button.setToolTip("Toggle video full screen (F11 / Esc)")
        self.fullscreen_button.clicked.connect(self.toggle_fullscreen)
        self.video.fullScreenChanged.connect(self.update_fullscreen_button)
        self.vlc_button = QPushButton("Open in VLC")
        self.vlc_button.setToolTip("Try this stream in VLC, which may support the broadcaster's required HTTP headers")
        self.vlc_button.setEnabled(False)
        self.vlc_button.clicked.connect(self.open_in_vlc)
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(65)
        self.volume.setMaximumWidth(140)
        self.volume.valueChanged.connect(lambda value: self.audio.setVolume(value / 100))
        controls.addWidget(self.pause_button)
        controls.addWidget(self.stop_button)
        controls.addWidget(self.fullscreen_button)
        controls.addWidget(self.vlc_button)
        controls.addStretch(1)
        controls.addWidget(QLabel("Volume"))
        controls.addWidget(self.volume)
        player_layout.addLayout(controls)
        split.addWidget(channel_panel)
        split.addWidget(player_panel)
        split.setStretchFactor(0, 4)
        split.setStretchFactor(1, 7)
        split.setSizes([420, 720])
        layout.addWidget(split, 1)

        self.statusBar().showMessage("Ready")
        QShortcut(QKeySequence("Ctrl+F"), self).activated.connect(self.search.setFocus)
        QShortcut(QKeySequence("Space"), self).activated.connect(self.toggle_play)
        QShortcut(QKeySequence("F11"), self).activated.connect(self.toggle_fullscreen)
        open_action = QAction("Open M3U…", self)
        open_action.setShortcut(QKeySequence.Open)
        open_action.triggered.connect(self.open_file)
        self.addAction(open_action)

    def _load_settings(self):
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            self.saved_source = data.get("source", "")
            self.favorites = set(data.get("favorites", []))
            self.recent = data.get("recent", [])
            self.dark = bool(data.get("dark", False))
        except (OSError, ValueError, TypeError):
            self.saved_source, self.favorites, self.recent, self.dark = "", set(), [], False

    def save_settings(self):
        try:
            APP_DIR.mkdir(parents=True, exist_ok=True)
            SETTINGS_FILE.write_text(json.dumps({"source": self.source_edit.text().strip(), "favorites": sorted(self.favorites), "recent": self.recent[:40], "dark": self.dark}, indent=2), encoding="utf-8")
        except OSError:
            self.statusBar().showMessage("Could not save settings", 4000)

    def apply_theme(self):
        self.setStyleSheet(DARK_QSS if self.dark else LIGHT_QSS)
        self.theme_button.setText("☀  Light" if self.dark else "☾  Dark")

    def toggle_theme(self):
        self.dark = not self.dark
        self.apply_theme()
        self.save_settings()

    def load_from_field(self):
        source = self.source_edit.text().strip()
        if source:
            self.load_playlist(source)

    def load_playlist(self, source: str):
        if source.startswith("https://") or source.startswith("http://"):
            self.load_button.setEnabled(False)
            self.statusBar().showMessage("Downloading playlist…")
            job = PlaylistFetch(source)
            job.signals.done.connect(self.playlist_loaded)
            self.fetch_job = job
            QThreadPool.globalInstance().start(job)
        else:
            self.statusBar().showMessage("Enter an http(s) playlist URL or open a local file")

    def open_file(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Open playlist", str(Path.home()), "M3U playlists (*.m3u *.m3u8);;All files (*)")
        if not filename:
            return
        try:
            text = Path(filename).read_text(encoding="utf-8-sig", errors="replace")
            channels = parse_m3u(text, Path(filename).as_uri())
            self.install_playlist(filename, channels)
        except OSError as exc:
            QMessageBox.warning(self, "Could not open playlist", str(exc))

    def playlist_loaded(self, source: str, error: str, channels: list):
        self.load_button.setEnabled(True)
        if error:
            self.statusBar().showMessage(error, 10000)
            QMessageBox.warning(self, "Playlist could not be loaded", f"{error}\n\nSome playlist hosts restrict access. You can also open a local M3U file.")
            return
        self.install_playlist(source, channels)

    def install_playlist(self, source: str, channels: list[Channel]):
        self.channels = channels
        self.source_edit.setText(source)
        self.saved_source = source
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItem("All channels", "all")
        self.category.addItem("Recently watched", "recent")
        groups = sorted({channel.group for channel in channels}, key=str.casefold)
        for group in groups:
            self.category.addItem(group, group)
        self.category.blockSignals(False)
        self.favorite_filter.setChecked(False)
        self.refresh_channel_list()
        self.save_settings()
        self.statusBar().showMessage(f"Loaded {len(channels):,} channels", 6000)

    def visible_channels(self):
        query = self.search.text().strip().casefold()
        group = self.category.currentData()
        if group == "recent":
            ordered = [next((c for c in self.channels if c.key == key), None) for key in self.recent]
            channels = [c for c in ordered if c]
        else:
            channels = self.channels if group in (None, "all") else [c for c in self.channels if c.group == group]
        if self.favorite_filter.isChecked():
            channels = [c for c in channels if c.key in self.favorites]
        if query:
            channels = [c for c in channels if query in f"{c.name} {c.group} {c.country} {c.language}".casefold()]
        return channels

    def refresh_channel_list(self, *_):
        channels = self.visible_channels()
        self.channel_list.blockSignals(True)
        self.channel_list.clear()
        for channel in channels:
            prefix = "★  " if channel.key in self.favorites else "    "
            item = QListWidgetItem(prefix + channel.name)
            item.setData(Qt.ItemDataRole.UserRole, channel)
            item.setToolTip(f"{channel.group}\n{channel.url}")
            item.setForeground(QColor("#bf6b3b" if channel.key in self.favorites else "#77766d"))
            self.channel_list.addItem(item)
        self.channel_list.blockSignals(False)
        self.count_label.setText(f"{len(channels):,} channels")
        if channels:
            self.channel_list.setCurrentRow(0)

    def selected_channel(self):
        item = self.channel_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def play_selected(self, *_):
        channel = self.selected_channel()
        if not channel:
            return
        self.current = channel
        self.vlc_button.setEnabled(True)
        self.now_label.setText(channel.name)
        self.player.setSource(QUrl(channel.url))
        self.player.play()
        self.recent = [channel.key] + [key for key in self.recent if key != channel.key]
        self.recent = self.recent[:40]
        self.save_settings()
        self.statusBar().showMessage(f"Playing {channel.name}")

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        elif self.current:
            self.player.play()
        else:
            self.play_selected()

    def toggle_fullscreen(self):
        self.video.setFullScreen(not self.video.isFullScreen())

    def update_fullscreen_button(self, fullscreen: bool):
        self.fullscreen_button.setText("⛶ Exit full screen" if fullscreen else "⛶ Full screen")

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.video.isFullScreen():
            self.video.setFullScreen(False)
            event.accept()
            return
        super().keyPressEvent(event)

    def update_play_button(self, state):
        self.pause_button.setText("Ⅱ  Pause" if state == QMediaPlayer.PlaybackState.PlayingState else "▶  Play")

    def update_favorite_button(self, current, _previous):
        channel = current.data(Qt.ItemDataRole.UserRole) if current else None
        saved = bool(channel and channel.key in self.favorites)
        self.favorite_button.setText("★ Saved" if saved else "☆ Save")
        self.favorite_button.setEnabled(channel is not None)

    def toggle_favorite(self):
        channel = self.selected_channel()
        if not channel:
            return
        if channel.key in self.favorites:
            self.favorites.remove(channel.key)
        else:
            self.favorites.add(channel.key)
        self.save_settings()
        self.refresh_channel_list()

    def _find_vlc(self):
        candidate = shutil.which("vlc") or shutil.which("vlc.exe")
        if candidate:
            return candidate
        if sys.platform == "win32":
            roots = [os.environ.get("ProgramFiles", "C:\\Program Files"), os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)")]
            for root in roots:
                path = Path(root) / "VideoLAN" / "VLC" / "vlc.exe"
                if path.is_file():
                    return str(path)
        elif sys.platform == "darwin":
            path = Path("/Applications/VLC.app/Contents/MacOS/VLC")
            if path.is_file():
                return str(path)
        return None

    def open_in_vlc(self):
        if not self.current:
            return
        vlc = self._find_vlc()
        if not vlc:
            QMessageBox.information(self, "VLC not found", "Install VLC Media Player, then try this again. Some broadcasters reject the built-in player but allow VLC.")
            return
        try:
            subprocess.Popen([vlc, self.current.url], close_fds=(sys.platform != "win32"))
            self.statusBar().showMessage(f"Opened {self.current.name} in VLC", 5000)
        except OSError as exc:
            QMessageBox.warning(self, "Could not launch VLC", str(exc))

    def player_error(self, _error, message):
        if message:
            if "403" in message or "Forbidden" in message:
                self.statusBar().showMessage("The broadcaster denied this request (HTTP 403). Try Open in VLC; the stream may also be region-restricted or offline.", 15000)
            else:
                self.statusBar().showMessage(f"Stream error: {message}", 10000)

    def closeEvent(self, event):
        self.player.stop()
        self.save_settings()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("IPTV Player")
    app.setOrganizationName("Open TV")
    window = IPTVWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
