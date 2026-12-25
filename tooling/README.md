# Tooling

This directory contains the Python build pipeline, project utilities, and shared helper code.

Run the full build with:

```sh
nix build --impure
```

## Build

The flake's deck derivation in `nix/project.nix` invokes one build entry point during the normal APKG build.
Run builds from the repository root: `--impure` supplies local Git history for the migrator's BuildIDs.
The devShell (`nix develop`, or direnv's `use flake`) uses the same dependencies without reading that history.

- `build/generate_hanzi_deck.py`: build the typed lexicon state, generate the APKG, and package the migrator add-on.
  It writes both and a `build_report.json` that summarizes each build stage to the given output directory.

## Utilities

These programs are run manually for maintenance, analysis, or upgrades.

- `utilities/diff_apkg.py`: compare two APKG files semantically and write a Markdown diff report.
- `utilities/anki_hanzi_migrator/`: stateless Anki add-on that replaces a Hanzi deck by a newer package and keeps the learning progress.
  The user interface plans the steps and calls each migration only through `migrations/interface.py`, so both can change independently.
  A migration returns a text and optionally a summary, which the user interface can present as it likes.
  Each migration has its own directory in `migrations/`, named after the builds of the decks that it handles:
  `to_X` stands for all decks from before commit X, `from_X_to_Y` for those since X and before Y, and `from_X` for all later ones, which makes it the default migration.
  X and Y are the commits of changes that need a migration of their own, not releases, because the next release is not known when such a change is made.
  `route.py` reads the ranges from the names, and uses the first release that contains the commit as the target of a step.
  To add a migration for a change Y, rename the directory `from_X` to `from_X_to_Y`, and copy it to a new `from_Y`.
  Migrations never use each other's code.
  What several of them need is in `migrations/shared/`, where the first lines of each module list its users.
  If a change to a shared module does not fit all of them, copy the module to the migrations that need the change.
  The build checks these rules in `lib/anki_hanzi/deck/migrator_checks.py`.
  Released commits are known from their Git tags, so fetch the tags before building.
  `collection_guard.py` compares everything outside the migrated deck before and after each step, including shared note types, orphaned reviews, and all presets.
- `utilities/update_cc_cedict_snapshot.py`: refresh the pinned CC-CEDICT snapshot when an intentional source-data update is needed.

## Formatting

Run `nix develop --command treefmt` to format all maintained code.
Treefmt uses Ruff for Python, nixfmt for Nix, and Prettier for the card templates.
Vendored deck inputs are excluded.

## Library

These modules are imported by build programs and are not direct entry points.

- `lib/anki_hanzi/deck/build.py`: typed lexicon-to-APKG build orchestration.
- `lib/anki_hanzi/deck/character_meanings.py`: dictionary entries embedded in the templates for tapping characters inside definitions.
- `lib/anki_hanzi/deck/common.py`: shared paths and genanki deck assembly helpers.
- `lib/anki_hanzi/deck/config.py`: deck configuration data structures and parser.
- `lib/anki_hanzi/deck/entries.py`: enriched lexicon state to card-entry selection.
- `lib/anki_hanzi/deck/models.py`: note types assembled from the template resources.
- `lib/anki_hanzi/deck/identity.py`: stable deck, note, model, and tag identity helpers.
- `lib/anki_hanzi/deck/reports.py`: build report assembly.
- `lib/anki_hanzi/deck/template_resources/`: the HTML, JavaScript, and CSS of the cards.
  `cards/` contains the front and back of each card type.
  Files include others with `<!-- include parts/sidebar.html -->` in HTML and `/* include scripts/sidebar.js */` in scripts.
  The build generates the included files in `data/`, which contain the card settings, stroke data, and dictionary entries.
- `lib/anki_hanzi/enrichment/`: HSK/xiehanzi, frequency, YCT, BCT, and erhua enrichment stages.
  `hsk/rules.py` lists the rules that find the dictionary forms of an HSK entry and decide what the entry adds to them, and `bct/rules.py` those for BCT terms.
  The first matching rule decides, and entries that no rule matches abort the build.
- `lib/anki_hanzi/enrichment/form_order.py`: final order of each word's readings.
  Readings are grouped by HSK, YCT, then BCT level, followed by readings without a course tag and finally proper names (capitalized Pinyin) without one.
  Each group is alphabetical.
  The first reading also sets the tone colors of Write cards.
- `lib/anki_hanzi/json_io.py`: stable JSON formatting and file output helpers.
- `lib/anki_hanzi/lexicon/`: internal lexicon state and CC-CEDICT source parser.
  The parser merges dictionary entries that share Simplified and Pinyin, starting with the entry that has the most meanings.
  Notes such as "old variant of" do not count as meanings.
  On a tie, the entry whose Traditional form equals the Simplified comes first, then dictionary order applies.
- `lib/anki_hanzi/paths.py`: shared paths to committed project inputs.
- `lib/anki_hanzi/rendering/meaning_html.py`: render hanzi-style Meaning HTML from structured word and form data.

All note types retain their `Audio` field, which the generator leaves empty.
There is no audio-generation stage, provider configuration, or audio-specific build dependency.
Card templates do not render or play the field.

## Card Layout

All three card types share the shell, prompts, touch controls, and responsive styling in `lib/anki_hanzi/deck/template_resources/`.
Definitions scroll independently beside the practice area on wider screens and below it on phones.
Card data and note identities are independent of this layout.

On wider screens, Write cards reserve 60% of the layout for practice, score, and controls; definitions occupy the remaining 40%.
On phones, definitions, score, and controls sit below the writing area in that order.
Writer Pinyin appears only in the definitions panel, with the separate prompt retained as a fallback when definitions are hidden by configuration.

The entire Write card surface is `tappable`, opting out of AnkiMobile's tap-to-answer gestures.
Use Anki's native **Show Answer** control (keep the bottom bar enabled on AnkiMobile).
The template does not emulate a tap zone or grade a card.
Other card types retain their normal tap behaviour.
Hint targets are larger, with a slower stroke animation.
Resizing the Writer updates existing instances without starting the quiz again.

`scripts/card_lifecycle.js` owns each card's global listeners and delayed callbacks, disposing them when Anki replaces the card or leaves the reviewer.
The Writer adapter in `scripts/write/managed_writer.js` also releases quizzes and animations when practice writers or thumbnails are replaced.
It adapts private hooks of the pinned Hanzi Writer 3.7.3, which has no public disposal API; recheck these hooks on library upgrades.

On AnkiMobile, card height subtracts the native reviewer toolbar insets from the full viewport.
It follows orientation and inset changes through CSS, independently of scroll position.
On small viewports the Writer's practice and definitions panes can scroll independently, leaving the score and controls visible.

Without native insets, card height uses the visual viewport and the reviewer's top offset.
On display, resize, and return from the background, five extra measurements over two seconds catch delayed webview layout changes.
Unchanged heights do not rewrite the layout.
Card disposal cancels pending measurements.
Scroll and pinch zoom do not trigger measurements unless the viewport reports a resize at normal scale.
