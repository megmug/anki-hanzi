"""Replace the committed CC-CEDICT snapshot with the latest release."""

from __future__ import annotations

import io
import urllib.request
import zipfile
from pathlib import Path

SOURCE_URL = "https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.zip"
SNAPSHOT_FILE = Path(__file__).resolve().parents[1] / "deck_inputs/cc-cedict/cedict_ts.u8"


def main() -> None:
    with urllib.request.urlopen(SOURCE_URL) as response:
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    snapshot = archive.read(SNAPSHOT_FILE.name)
    SNAPSHOT_FILE.write_bytes(snapshot)

    print(f"Updated {SNAPSHOT_FILE}")
    for line in snapshot.decode("utf-8").splitlines():
        if line.startswith(("#! date=", "#! entries=")):
            print(line.removeprefix("#! "))


if __name__ == "__main__":
    main()
