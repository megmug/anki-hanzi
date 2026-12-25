# anki-hanzi Deck

An Anki deck for learning to write, pronounce, and understand Chinese characters and words in Simplified Chinese.

![Writing 茶 (tea) stroke by stroke on a Write card, which then shows the score](docs/write-card.gif)

Every word comes with three cards:

- **Write**: write the word from memory, stroke by stroke.
  The card scores your writing and suggests Again, Hard, Good, or Easy.
- **Pinyin**: see the word and name its pronunciation.
- **Meaning**: see the word and name one of its meanings.

What you get:

- More than 14,000 words from HSK 3.0, YCT, BCT, and the 10,000 most frequent words, tagged by level.
- Definitions from CC-CEDICT with tone colors and measure words.
- Tap any character in a definition to look it up, or a written one to replay its stroke order.
- The cards work offline.
- Updates keep your learning progress, using the [migrator add-on](#migrating-from-a-previous-version).
- Your own selection of words and settings, if you [build the deck yourself](deck_inputs/README.md).

![Tapping 电 in 电话 (telephone) shows the dictionary entry of the character](docs/character-entry.png)

## How To Use

This deck is not intended to replace immersion or other established methods of acquiring Chinese, and it cannot provide meaningful reading comprehension, listening comprehension, or production ability by itself.
It is intended to be a low-maintenance, comprehensive, up-to-date, and free companion to your Chinese learning journey.
Its main purpose is to help you learn 汉字, the Chinese characters, as well as words built from them, by writing them yourself and associating them with pinyin and meaning.

In its default configuration, the deck is huge, and with custom configuration it can cover the entire dictionary.
After a fresh import, you should therefore suspend all cards and only activate those that you are actively trying to memorize.
As you learn new characters and words that you want to memorize, you can activate more and more cards, covering a larger and larger part of the material.
Do not use the deck to learn new characters and words from scratch - use it to reinforce what you have already learned elsewhere.

As updates to the dictionary or to other aspects of the deck become available, you can migrate to newer versions and benefit from the improvements without losing your learning progress.

To start, either choose a recent release and download the deck from GitHub Releases (https://github.com/megmug/anki-hanzi/releases), or build it yourself with the instructions below.

## Build

System requirements:
- Linux or macOS (on Windows, you will need to use WSL2)
- Nix 2.27 or newer, with `nix-command` and `flakes` enabled

After cloning the repo, initialize submodules first:
```sh
git submodule update --init --recursive
```

Then build the APKG from the repository root:
```sh
nix build --impure
```

The Nixpkgs revision is pinned in `flake.lock`.
The HSK submodule is included automatically by the flake.
`--impure` lets the build read the checkout's local Git metadata, because the migrator contains the BuildIDs of all previous commits and the tags of their releases.
It does not update dependencies or contact Git remotes.
Use a full Git checkout, not a shallow clone or source archive, and add new source files to Git before building.

`nix build` creates the default `result` symlink.
The build result contains the hash-named APKG, a matching hash-named migrator add-on, and one stage-oriented `build_report.json`.

### Development Environment

Run `nix develop` for a shell with the same Python dependencies and build tools, plus formatters.
With direnv installed and hooked into your shell, run `direnv allow` once in the repository root.
The committed `.envrc` uses `use flake` to load the devShell automatically.
The development shell does not need `--impure`; only the deck build reads local Git history.

A Git hook formats and checks all code before each commit.
The development shell enables it the first time it is loaded.
To run the same checks without a commit, use:
```sh
nix develop --command sh -c "treefmt; ruff check; pyright"
```

Treefmt uses Ruff for Python, nixfmt for Nix, and Prettier for the cards.

## Repository Layout

- `flake.nix` / `flake.lock`: pinned Nix dependency, build outputs, and devShell.
- `nix/project.nix`: shared build dependencies, deck derivation, and development environment.
- `deck_inputs/`: committed source inputs for the deck build, including the deck config, pinned CC-CEDICT snapshot, and HSK/xiehanzi word-list submodule.
- `cards/`: HTML, JavaScript, CSS, and images of the cards.
- `generator/`: Python program that builds the deck.
- `migrator/`: Anki add-on that updates existing decks.
- `utilities/`: `diff_apkg.py` compares two APKG files and writes a Markdown report, and `update_cc_cedict_snapshot.py` updates the dictionary.
- `docs/`: images for this README.
- `licenses/`: full texts of third-party licenses that must accompany the deck.
- `.github/workflows/`: CI build workflow that runs the Nix build, uploads artifacts, and generates releases.
- `result/`: where the build artifacts land.

## Updating Source Data

The build uses the committed CC-CEDICT snapshot.
To update that snapshot, run:

```sh
nix develop --command python utilities/update_cc_cedict_snapshot.py
```

Run this from the project root.
Then run `nix build --impure`, review the changed data and generated APKG, and commit the updated snapshot only if the change is intended.

## Publishing a Release

GitHub builds every push, and publishes a release for each commit on `main` whose message starts with `Release:`.
The rest of the first line becomes the heading of the release description, and the text below it the changelog, followed by the BuildID and commit.
The changelog should summarize all changes since the previous release commit.
A release commit can be empty:

```bash
git commit --allow-empty
```

```text
Release: Readable measure words

- Show measure words and cross references with accented Pinyin.
- Update the HSK word list.
```

Write each list item on a single line, because GitHub keeps line breaks.
Releases are named after the date and hash of their commit instead of a version number.
A failed release is retried with the next push to `main`, or by starting the workflow manually.
A commit counts as published once its tag exists, so keep the tag when deleting a release.

## Migrating from a Previous Version

Each build includes a stateless Anki add-on named `anki-hanzi-migrator-<hash>.ankiaddon`, where `<hash>` is the target build ID.
Install that add-on in Anki when you want to migrate an existing Hanzi deck to the matching APKG.

### How to migrate

1. **Build the new artifacts**: run `nix build --impure` in this repo and keep the `result/` symlink, or download the APKG and matching migrator add-on from GitHub Releases.
2. **Install the migrator add-on**: in Anki, install the generated `.ankiaddon` file.
3. **Backup your Anki collection**: export a full `.colpkg` from the profile that contains your current deck.
4. **Run the migrator**: use *Tools → Anki Hanzi Migrator → Migrate Deck...*, select the existing deck root, and choose the target APKG.
5. **Select the packages**: a migration from a much older version can take several steps, each with its own APKG.
   The add-on links the download page of every release it needs.
6. **Review each step**: the add-on first checks a step without changing anything, and applies it when you confirm.
   Before that, it lists learned cards that the new package no longer contains, because their progress is lost.
7. **Verify**: check deck name, note types, suspended cards, review counts, and deck preset before syncing.

The migrator add-on:
- snapshots scheduler state + review history from your old deck,
- deletes the old deck root,
- imports the new APKG,
- default-suspends every generated target card,
- matches only learned/touched old cards to new cards by stable NoteID/GUID where possible and by controlled loose keys when card identity changed,
- copies full scheduler state, suspended state, and revlog for those learned cards,
- leaves untouched generated cards in their default suspended state,
- verifies after every step that database records outside the migrated deck tree and all deck presets are unchanged.

## Acknowledgements

This fork builds on the original [Anki-xiehanzi](https://github.com/krmanik/Anki-xiehanzi) project by Mani (`krmanik`).

The writing component uses [HanziWriter](https://github.com/chanind/hanzi-writer).
HanziWriter's character and stroke-order data is derived from [Make Me a Hanzi](https://github.com/skishore/makemeahanzi).

The lexical base data uses a pinned [CC-CEDICT](https://www.mdbg.net/chinese/dictionary?page=cedict) snapshot from MDBG.

## License

The source code is licensed under the [MIT License](LICENSE).
The dictionary data, word lists, stroke data, font, and icons keep their own licenses, see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## AI-Generated Code Notice

Some code and documentation in this fork was produced or edited with AI assistance.
Human review is still required before trusting generated deck output.
