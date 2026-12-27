"""Find the latest release on GitHub, and download its add-on."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from anki.httpclient import HttpClient

from .route import build_info

LATEST_RELEASE_URL = "https://api.github.com/repos/megmug/anki-hanzi/releases/latest"


@dataclass(frozen=True)
class Release:
    page: str
    notes: str
    addon_url: str
    addon_digest: str


def _download(url: str) -> bytes:
    with HttpClient() as client:
        return client.stream_content(client.get(url))


def find_update() -> Release | None:
    """Return the latest release, or nothing if this add-on is at least as new."""
    release = json.loads(_download(LATEST_RELEASE_URL))
    if release["tag_name"].rpartition("-")[2] in build_info().builds:
        return None
    # The file name may change in later releases, but not its ending.
    [addon] = [asset for asset in release["assets"] if asset["name"].endswith(".ankiaddon")]
    return Release(
        page=release["html_url"],
        # The release workflow adds the BuildID below a line.
        notes=release["body"].partition("\n---\n")[0].strip(),
        addon_url=addon["browser_download_url"],
        addon_digest=addon["digest"],
    )


def download_addon(release: Release) -> bytes:
    addon = _download(release.addon_url)
    if f"sha256:{hashlib.sha256(addon).hexdigest()}" != release.addon_digest:
        raise ValueError("The downloaded file is damaged.")
    return addon
