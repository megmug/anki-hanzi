"""Find releases on GitHub, and download their files."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from anki.httpclient import HttpClient

from .route import build_info

RELEASES_URL = "https://api.github.com/repos/megmug/anki-hanzi/releases/"


@dataclass(frozen=True)
class File:
    url: str
    size: int
    digest: str


@dataclass(frozen=True)
class Release:
    # Such as anki-hanzi-20261225-150402-425f185, with the time and BuildID.
    name: str
    notes: str
    addon: File
    deck: File

    @property
    def build_id(self) -> str:
        return self.name.rpartition("-")[2]

    @property
    def time(self) -> int:
        return int(
            datetime.strptime(self.name.rpartition("-")[0], "anki-hanzi-%Y%m%d-%H%M%S").replace(tzinfo=UTC).timestamp()
        )

    @property
    def is_newer_than_addon(self) -> bool:
        return self.build_id not in build_info().builds


class GitHubError(Exception):
    """GitHub cannot be reached, or does not have the file."""


def _get(url: str, on_progress: Callable[[int], None] | None = None) -> bytes:
    try:
        with HttpClient(lambda _, received: on_progress(received) if on_progress else None) as client:
            return client.stream_content(client.get(url))
    # This includes all errors of the library that Anki uses for downloads.
    except OSError as exc:
        raise GitHubError(str(exc)) from exc


def _file(release: dict[str, Any], suffix: str) -> File:
    # The names of the files may change in later releases, but not their endings.
    [asset] = [asset for asset in release["assets"] if asset["name"].endswith(suffix)]
    return File(asset["browser_download_url"], asset["size"], asset["digest"])


def read_release(name: str | None = None) -> Release:
    """Return the release with this name, or the latest one."""
    release = json.loads(_get(RELEASES_URL + (f"tags/{name}" if name else "latest")))
    return Release(
        name=release["tag_name"],
        # The release workflow adds the BuildID below a line.
        notes=release["body"].partition("\n---\n")[0].strip(),
        addon=_file(release, ".ankiaddon"),
        deck=_file(release, ".apkg"),
    )


def download(file: File, on_progress: Callable[[int], None] | None = None) -> bytes:
    """Return the file, and report the number of bytes of each part."""
    content = _get(file.url, on_progress)
    if f"sha256:{hashlib.sha256(content).hexdigest()}" != file.digest:
        raise ValueError("The downloaded file is damaged.")
    return content


def format_date(time: int) -> str:
    """Format a time as a date such as December 25, 2026, in UTC like the names of the releases."""
    date = datetime.fromtimestamp(time, UTC)
    return f"{date:%B} {date.day}, {date.year}"


def version_of(build_id: str | None, releases: Sequence[Release] = ()) -> str:
    """Describe a build such as December 25, 2026 (build 425f185)."""
    time = _times(releases).get(build_id or "")
    return f"{format_date(time)} (build {build_id})" if time else f"Build {build_id or 'unknown'}"


def _times(releases: Sequence[Release]) -> dict[str, int]:
    # The names of old releases contain the time of their publication, so prefer the commit times.
    return {release.build_id: release.time for release in releases} | build_info().builds
