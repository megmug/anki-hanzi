"""Update a dependency to its latest version, test the result, and commit it."""

from __future__ import annotations

import argparse
import datetime
import functools
import io
import json
import os
import re
import shlex
import subprocess
import urllib.request
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from generator.paths import CEDICT_FILE, WORD_LIST_DATA_DIR
from utilities.diff_apkg import (
    ApkgSnapshot,
    NoteSnapshot,
    changed_model_fields,
    load_apkg,
    normalized_text,
    note_field_changes,
)

SOURCES_FILE = Path("nix/sources.json")
CEDICT_URL = "https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.zip"
MATERIAL_SYMBOLS_REPOSITORY = "google/material-design-icons"
MATERIAL_SYMBOLS_FONT = "variablefont/MaterialSymbolsOutlined%5BFILL%2CGRAD%2Copsz%2Cwght%5D.woff2"
MAX_LISTED_WORDS = 100


class UpdateError(Exception):
    """An update that needs a decision or work by hand."""


def run(*command: str | Path, stdin: str | None = None) -> str:
    result = subprocess.run(command, check=False, input=stdin, stdout=subprocess.PIPE, text=True)
    if result.returncode:
        raise UpdateError(f"This command failed, and the log shows the reason: `{shlex.join(map(str, command))}`")
    return result.stdout.strip()


def download(url: str) -> bytes:
    with urllib.request.urlopen(url) as response:
        return response.read()


def require_same_license(old: object, new: object) -> None:
    if old != new:
        raise UpdateError("The license changed. Check whether the deck may still use the new version.")


# Each of these functions updates files to the latest version and describes the step.
# It changes nothing if there is no newer version.


def update_cc_cedict() -> str:
    def header(dictionary: str) -> dict[str, str]:
        lines = (line for line in dictionary.splitlines() if line.startswith("#"))
        return {key: value for key, _, value in (line.partition("=") for line in lines)}

    snapshot = zipfile.ZipFile(io.BytesIO(download(CEDICT_URL))).read(CEDICT_FILE.name)
    old, new = header(CEDICT_FILE.read_text(encoding="utf-8")), header(snapshot.decode("utf-8"))
    # All other lines describe the license and the format.
    if {key for key, _ in old.items() ^ new.items()} - {"#! entries", "#! date", "#! time"}:
        raise UpdateError("The header of CC-CEDICT changed. Check its license and format.")
    CEDICT_FILE.write_bytes(snapshot)
    return f"{old['#! date'][:10]} → {new['#! date'][:10]}"


def update_word_lists() -> str:
    def commit() -> str:
        return run("git", "-C", WORD_LIST_DATA_DIR, "rev-parse", "HEAD")[:8]

    license_file = WORD_LIST_DATA_DIR / "License.md"
    old, old_license = commit(), license_file.read_bytes()
    run("git", "submodule", "--quiet", "update", "--remote", WORD_LIST_DATA_DIR)
    require_same_license(old_license, license_file.read_bytes())
    return f"https://github.com/krmanik/HSK-3.0-words-list/compare/{old}...{commit()}"


def pin(name: str, version: str, url: str, *, unpack: bool = True) -> str:
    """Let Nix download a new version of a source."""
    sources = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    old = sources[name]
    if version == old["version"]:
        return ""
    prefetch = ("nix", "store", "prefetch-file", "--json", "--name", name, *(("--unpack",) if unpack else ()))
    new = {"version": version, "url": url, "hash": json.loads(run(*prefetch, url))["hash"]}
    if new["hash"] == old["hash"]:
        return ""
    sources[name] = new
    SOURCES_FILE.write_text(json.dumps(sources, indent=2) + "\n", encoding="utf-8")
    return f"{old['version']} → {version}"


def pinned_version(name: str) -> str:
    return json.loads(SOURCES_FILE.read_text(encoding="utf-8"))[name]["version"]


def update_npm_package(name: str) -> str:
    def package(version: str) -> dict[str, Any]:
        return json.loads(download(f"https://registry.npmjs.org/{name}/{version}"))

    latest = package("latest")
    require_same_license(package(pinned_version(name))["license"], latest["license"])
    return pin(name, latest["version"], latest["dist"]["tarball"])


def update_material_symbols() -> str:
    def url(revision: str, path: str) -> str:
        return f"https://raw.githubusercontent.com/{MATERIAL_SYMBOLS_REPOSITORY}/{revision}/{path}"

    latest = run("git", "ls-remote", f"https://github.com/{MATERIAL_SYMBOLS_REPOSITORY}", "HEAD").split()[0]
    old = pinned_version("material-symbols")
    require_same_license(download(url(old, "LICENSE")), download(url(latest, "LICENSE")))
    return pin("material-symbols", latest, url(latest, MATERIAL_SYMBOLS_FONT), unpack=False)


def update_anki() -> str:
    def package(path: str) -> dict[str, Any]:
        return json.loads(download(f"https://pypi.org/pypi/{path}/json"))

    aqt = package("aqt")["info"]
    # Anki comes with the PyQt version of its "qt" extra, which is not always the latest one.
    pyqt = re.search(r'^pyqt6==([\d.]+); extra == "qt"$', "\n".join(aqt["requires_dist"]), re.MULTILINE)
    if pyqt is None:
        raise UpdateError("Anki does not name its PyQt version as before.")

    changes = []
    for name, version in (("anki", aqt["version"]), ("aqt", aqt["version"]), ("pyqt6", pyqt[1])):
        urls = [file["url"] for file in package(f"{name}/{version}")["urls"]]
        wheel = next(url for url in urls if re.search(r"-none-any\.whl$|manylinux\w+_x86_64\.whl$", url))
        if change := pin(name, version, wheel):
            changes.append(f"{name} {change}")
    return "\n".join(changes)


def update_nixpkgs() -> str:
    def locked() -> dict[str, Any]:
        return json.loads(Path("flake.lock").read_text(encoding="utf-8"))["nodes"]["nixpkgs"]["locked"]

    def date(lock: dict[str, Any]) -> datetime.date:
        return datetime.datetime.fromtimestamp(lock["lastModified"], datetime.UTC).date()

    old = locked()
    run("nix", "flake", "update", "nixpkgs")
    new = locked()
    # New versions of the formatters may format the code differently.
    run("nix", "develop", "--command", "treefmt")
    return f"{date(old)} → {date(new)}\nhttps://github.com/NixOS/nixpkgs/compare/{old['rev'][:12]}...{new['rev'][:12]}"


@dataclass(frozen=True)
class Dependency:
    title: str
    update: Callable[[], str]
    test: str


DEPENDENCIES = {
    "cc-cedict": Dependency("CC-CEDICT", update_cc_cedict, "Read the changed definitions."),
    "word-lists": Dependency("the word lists", update_word_lists, "Check the added and removed words."),
    "hanzi-writer": Dependency(
        "Hanzi Writer",
        functools.partial(update_npm_package, "hanzi-writer"),
        "Review some Write cards on every kind of device.",
    ),
    "hanzi-writer-data": Dependency(
        "the stroke data",
        functools.partial(update_npm_package, "hanzi-writer-data"),
        "Review some Write cards on every kind of device.",
    ),
    "material-symbols": Dependency("the icon font", update_material_symbols, "Look at the icons of every card type."),
    "anki": Dependency("the types of Anki", update_anki, "Update a deck with the add-on in this version of Anki."),
    "nixpkgs": Dependency("nixpkgs", update_nixpkgs, "Import the deck, if it changed."),
}


def build_deck(commit: str) -> ApkgSnapshot:
    source = f"git+file://{Path.cwd()}?rev={commit}&submodules=1"
    return load_apkg(Path(run("nix", "build", "--impure", "--no-link", "--print-out-paths", source)))


def describe_deck_changes(old: ApkgSnapshot, new: ApkgSnapshot) -> list[str]:
    def words(notes: Iterable[NoteSnapshot]) -> str:
        # Every word has a note for each card type.
        names = sorted(
            {f"{note.fields['Simplified']} ({normalized_text(note.fields['Pinyin'], True)})" for note in notes}
        )
        more = [f"and {len(names) - MAX_LISTED_WORDS} more"] if len(names) > MAX_LISTED_WORDS else []
        return ", ".join(names[:MAX_LISTED_WORDS] + more)

    def names(values: Iterable[str]) -> str:
        return ", ".join(sorted(values))

    changed: dict[str, list[NoteSnapshot]] = {}
    for key in old.notes.keys() & new.notes.keys():
        for field in note_field_changes(old.notes[key], new.notes[key], include_build_id=False):
            changed.setdefault(field.strip("<>"), []).append(new.notes[key])

    changes = {
        "Added words": words(new.notes[key] for key in new.notes.keys() - old.notes.keys()),
        "Removed words": words(old.notes[key] for key in old.notes.keys() - new.notes.keys()),
        **{f"Changed {field}": words(notes) for field, notes in sorted(changed.items())},
        "Added decks": names(new.decks.keys() - old.decks.keys()),
        "Removed decks": names(old.decks.keys() - new.decks.keys()),
        "Changed note types": names(
            name
            for name in old.models.keys() | new.models.keys()
            if name not in old.models
            or name not in new.models
            or changed_model_fields(old.models[name], new.models[name])
        ),
        "Changed files": names(
            name for name in old.media.keys() | new.media.keys() if old.media.get(name) != new.media.get(name)
        ),
    }
    return [f"- {title}: {value}" for title, value in changes.items() if value] or ["The deck does not change."]


def update(dependency: Dependency) -> str:
    """Update, test, and commit a dependency, and return the commit message."""
    versions = dependency.update()
    if not run("git", "status", "--porcelain"):
        return ""

    # Nix does not notice a new commit of a submodule in the working tree. Therefore, build a temporary commit.
    run("git", "add", "--all")
    old = run("git", "rev-parse", "HEAD")
    new = run("git", "commit-tree", run("git", "write-tree"), "-p", old, "-m", "Update under test")
    changes = describe_deck_changes(build_deck(old), build_deck(new))
    message = "\n\n".join(
        [f"Update {dependency.title}", versions, "\n".join(changes), f"Test before a release: {dependency.test}"]
    )
    # The hook runs all checks.
    run("git", "-c", "core.hooksPath=.githooks", "commit", "--quiet", "--file=-", stdin=message)
    return message


def report(text: str) -> None:
    print(text)
    # GitHub shows this file on the page of the workflow run.
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            file.write(text + "\n\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dependency", choices=DEPENDENCIES)
    parser.add_argument(
        "--discard-on-failure",
        action="store_true",
        help="Undo a failed update instead of leaving it in the working tree for repair.",
    )
    args = parser.parse_args()
    dependency = DEPENDENCIES[args.dependency]

    if run("git", "status", "--porcelain"):
        parser.error("there are uncommitted changes")
    try:
        message = update(dependency)
    except Exception as error:
        if args.discard_on_failure:
            run("git", "reset", "--quiet", "--hard")
            run("git", "submodule", "--quiet", "update")
        report(f"### Could not update {dependency.title}\n\n{error}")
        raise
    if message:
        report(f"### {message}")
    else:
        report(f"### No update for {dependency.title}")


if __name__ == "__main__":
    main()
