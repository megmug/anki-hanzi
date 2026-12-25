# Generator

This Python program builds the deck: it reads `deck_inputs/`, assembles the files in `cards/`, and packages the add-on in `migrator/`.
The Nix build runs it as `python -m generator` in the repository root, with Hanzi Writer, its stroke data, and the icon font added to `cards/`.
It writes the APKG, the add-on, and a `build_report.json` that summarizes each build stage.

## Modules

- `deck/build.py`: typed lexicon-to-APKG build orchestration.
- `deck/character_meanings.py`: dictionary entries embedded in the templates for tapping characters inside definitions.
- `deck/common.py`: shared paths and genanki deck assembly helpers.
- `deck/config.py`: deck configuration data structures and parser.
- `deck/entries.py`: enriched lexicon state to card-entry selection.
- `deck/models.py`: note types assembled from the template resources.
- `deck/identity.py`: stable deck, note, model, and tag identity helpers.
- `deck/reports.py`: build report assembly.
- `enrichment/`: HSK/xiehanzi, frequency, YCT, BCT, and erhua enrichment stages.
  `hsk/rules.py` lists the rules that find the dictionary forms of an HSK entry and decide what the entry adds to them, and `bct/rules.py` those for BCT terms.
  The first matching rule decides, and entries that no rule matches abort the build.
- `enrichment/form_order.py`: final order of each word's readings.
  Readings are grouped by HSK, YCT, then BCT level, followed by readings without a course tag and finally proper names (capitalized Pinyin) without one.
  Each group is alphabetical.
  The first reading also sets the tone colors of Write cards.
- `json_io.py`: stable JSON formatting and file output helpers.
- `lexicon/`: internal lexicon state and CC-CEDICT source parser.
  The parser merges dictionary entries that share Simplified and Pinyin, starting with the entry that has the most meanings.
  Notes such as "old variant of" do not count as meanings.
  On a tie, the entry whose Traditional form equals the Simplified comes first, then dictionary order applies.
- `paths.py`: shared paths to committed project inputs.
- `rendering/meaning_html.py`: render hanzi-style Meaning HTML from structured word and form data.

All note types retain their `Audio` field, which the generator leaves empty.
There is no audio-generation stage, provider configuration, or audio-specific build dependency.
Card templates do not render or play the field.
