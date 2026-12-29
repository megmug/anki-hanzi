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
- Updates keep your learning progress, using the [updater add-on](#updating).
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

As updates to the dictionary or to other aspects of the deck become available, you can [update to newer versions](#updating) and benefit from the improvements without losing your learning progress.

To start, either choose a recent release and download the deck from GitHub Releases (https://github.com/megmug/anki-hanzi/releases), or build it yourself with the instructions below.

## Updating

Importing a newer package over your deck would leave outdated cards behind and add changed ones a second time.
Therefore, each release comes with an Anki add-on, the updater, which replaces your deck and keeps your learning progress and tags.

The add-on needs Anki on a computer, because phones and tablets do not support add-ons.

1. Sync all your devices.
2. Start *Tools → Anki Hanzi Updater → Update Deck...*.
   If you do not have this menu item yet, download the add-on from [GitHub Releases](https://github.com/megmug/anki-hanzi/releases), and install it with *Tools → Add-ons → Install from file...*.
   If there is a newer version of the add-on, it installs that one first.
   Restart Anki then, and start the update again.
3. Read what is new, and download the deck.
   The add-on then shows what happens to your learning progress and tags.
4. Confirm the update.
   Nothing changes before that, and Anki creates a backup first.
5. Sync again.
   Anki asks for a full sync, so upload the collection from the computer, and download it on your other devices.

The updater transfers the schedule and reviews of every learned card, and suspends all others.
It also keeps all tags outside of `hanzi::`, including Anki's `marked` and `leech`, but not your changes to the text of cards.
If two learned cards became one, it keeps the longer interval.
If a learned or tagged card is no longer in the deck, its progress and tags are lost, so the add-on lists these cards before you confirm.
At the end, the updater checks that everything was transferred, and that your other decks are unchanged.

## Build

You can also build the deck yourself, for example with [your own selection of words](deck_inputs/README.md).

System requirements:
- Linux, or macOS on Apple Silicon (on Windows, you will need to use WSL2)
- Nix 2.27 or newer, with `nix-command` and `flakes` enabled

After cloning the repo, initialize submodules first:
```sh
git submodule update --init --recursive
```

Then build the APKG from the repository root:
```sh
nix build --impure
```

The directory `result/` then contains the APKG, the updater add-on, and a `build_report.json`.
The names contain the BuildID, which is the hash of the current commit.
To update an existing deck to your own build, install this add-on, and select the APKG with *Update Deck... → Use a File...*.

`--impure` lets the build read the local Git history, because the updater contains the BuildIDs of all previous commits and the tags of their releases.
Use a full Git checkout with its tags, not a shallow clone or source archive, and add new source files to Git before building.

## Development

- `cards/`: HTML, JavaScript, CSS, and images of the cards.
- `generator/`: Python program that builds the deck.
- `updater/`: Anki add-on that updates existing decks.
- `deck_inputs/`: dictionary, word lists, and the configuration of the deck.
- `utilities/`: `diff_apkg.py` compares two APKG files, and `update_dependency.py` updates a dependency.
- `flake.nix` and `nix/`: the build and the development environment, with fixed versions of everything they download.
- `.github/workflows/`: builds every push, publishes releases, and updates the dependencies.
- `licenses/`: license texts that must accompany the deck.
- `docs/`: images for this README.

### Environment

Run `nix develop` for a shell with all tools.
With direnv installed and hooked into your shell, run `direnv allow` once in the repository root to load it automatically.

A Git hook formats and checks all code before each commit.
The development shell enables it the first time it is loaded.
To run the same checks without a commit, use:
```sh
nix develop --command sh -c "treefmt; ruff check; pyright"
```

### Updating Dependencies

Every week, GitHub rebuilds the branch `auto-updates` from `main`, with one commit for each dependency that has a new version.
These are CC-CEDICT, the word lists, Hanzi Writer, its stroke data, the icon font, the types of Anki, and nixpkgs.
Each commit has passed the build and all checks, and its message lists what changes in the deck and what to test.
A failed update is left out, and marks the run of the workflow as failed.

To use the updates, merge the branch:
```sh
git fetch
git merge origin/auto-updates
git submodule update
```

Without the last command, the old word lists stay in the working tree, and your next commit could restore them.

Do not commit to `auto-updates`, because the next run overwrites it.

You can also update and commit a single dependency yourself:
```sh
nix develop --command python -m utilities.update_dependency cc-cedict
```

If this fails, the update stays in the working tree, so that you can repair it.

The release branch of nixpkgs in `flake.nix` and the major versions of the GitHub Actions need to be updated by hand.

### Publishing a Release

GitHub builds every push, and publishes a release for each commit on `main` whose message starts with `RELEASE:`.
The rest of the first line becomes the heading of the release description, and the text below it the changelog, followed by the BuildID and commit.
The changelog should summarize all changes since the previous release commit.
A release commit can be empty:

```bash
git commit --allow-empty
```

```text
RELEASE: Readable measure words

- Show measure words and cross references with accented Pinyin.
- Update the HSK word list.
```

Write each list item on a single line, because GitHub keeps line breaks.
Releases are named after the date and hash of their commit instead of a version number.
A failed release is retried with the next push to `main`, or by starting the workflow manually.
A commit counts as published once its tag exists, so keep the tag when deleting a release.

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
