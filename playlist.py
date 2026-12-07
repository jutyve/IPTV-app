"""Small standard-library M3U playlist parser."""
from dataclasses import dataclass
import re
from urllib.parse import urljoin


@dataclass
class Channel:
    name: str
    url: str
    group: str = "Uncategorized"
    logo: str = ""
    country: str = ""
    language: str = ""

    @property
    def key(self) -> str:
        return f"{self.name}|{self.url}"


def parse_m3u(text: str, base_url: str = "") -> list[Channel]:
    """Parse standard extended M3U entries, including quoted metadata."""
    channels: list[Channel] = []
    current: dict[str, str] | None = None
    for raw in text.lstrip("\ufeff").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTINF:"):
            header, _, title = line.partition(",")
            attrs = {k.lower(): v for k, v in re.findall(r'([\w-]+)\s*=\s*["\']([^"\']*)["\']', header)}
            current = {
                "name": title.strip() or attrs.get("tvg-name", "Unknown channel"),
                "group": attrs.get("group-title", "Uncategorized") or "Uncategorized",
                "logo": attrs.get("tvg-logo", ""),
                "country": attrs.get("tvg-country", ""),
                "language": attrs.get("tvg-language", ""),
            }
        elif line.upper().startswith("#EXTGRP:") and current:
            current["group"] = line.partition(":")[2].strip() or current["group"]
        elif not line.startswith("#") and current:
            stream_url = urljoin(base_url, line)
            if stream_url.startswith(("http://", "https://", "file://")):
                channels.append(Channel(url=stream_url, **current))
            current = None
    return channels
