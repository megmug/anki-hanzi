"""Find releases on GitHub, and download their files."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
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


def version_of(build_id: str | None, release_name: str | None = None) -> str:
    """Describe a build by the date of its release, such as December 25, 2026."""
    name = release_name or build_info().releases.get(build_id or "")
    if name is None:
        return f"build {build_id or 'unknown'}"
    date = datetime.strptime(name.split("-")[2], "%Y%m%d")
    return f"{date:%B} {date.day}, {date.year}"
