"""Build the customized hanzi APKG."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from anki_hanzi.deck.build import build_package
from anki_hanzi.json_io import json_text
from anki_hanzi.paths import DEFAULT_DECK_CONFIG


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_DECK_CONFIG, help="Deck config.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Directory for the APKG, the migrator add-on, and the build report.",
    )
    parser.add_argument(
        "--timestamp",
        type=int,
        default=int(time.time()),
        help="Unix time for everything dated in the package: notes, note types, and the packaged files. "
        "Defaults to the current time.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = build_package(args.config, args.output_dir, args.timestamp)
    print(json_text(report["summary"]), end="")


if __name__ == "__main__":
    main()
