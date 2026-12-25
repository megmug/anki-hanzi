# Generator

This Python program builds the deck.
The Nix build runs it as `python -m generator` in the repository root, with Hanzi Writer, its stroke data, and the icon font added to `cards/`.

1. `lexicon/` reads CC-CEDICT into words, which have one form for each reading with its own definitions.
2. `enrichment/` adds the levels of the HSK, YCT, and BCT lists, the word frequency, and the definitions of erhua variants, and sorts the forms of each word.
3. `deck/entries.py` selects the words according to `deck_inputs/deck_config.json`, and `rendering/` turns their definitions into HTML.
4. `deck/models.py` assembles the note types from `cards/`, with the stroke data and dictionary entries that the cards need.
5. `deck/build.py` writes the APKG, the add-on in `migrator/`, and a `build_report.json` that summarizes each step.

## Rules

**Correcting dictionary entries:** `lexicon/corrections.py` replaces single entries that CC-CEDICT should correct itself.
The build aborts as soon as CC-CEDICT changes one of them, so that the correction can be removed.

**Merging dictionary entries:** Entries that share Simplified and Pinyin become one form, starting with the entry that has the most meanings.
Notes such as "old variant of" do not count as meanings.
On a tie, the entry whose Traditional form equals the Simplified comes first, then dictionary order applies.

**Matching the word lists:** `enrichment/hsk/rules.py` lists the rules that find the dictionary forms of an HSK entry and decide what the entry adds to them, and `enrichment/bct/rules.py` those for BCT terms.
The first matching rule decides, and entries that no rule matches abort the build.
The build report lists the entries of rules that rarely apply, which are worth checking after an update.

**Order of the forms:** Forms are grouped by HSK, YCT, then BCT level, followed by forms without a level and finally proper names (capitalized Pinyin) without one.
Each group is alphabetical.

**Order of the readings:** A form can have several readings if a word list differs from the dictionary, such as bù dàn and bú dàn for 不但.
The reading from CC-CEDICT comes first, and determines the tone colors of the characters.

**Words with the same front:** The front of a Write card shows only the Pinyin and the definitions, so two words can look the same.
The build report lists them as `write_words_with_same_front`, which should be empty for the default configuration.

**Note IDs:** They depend on the word, and for Meaning notes also on the readings.
Anki recognizes notes by them, so a change that affects them needs the [migrator](../migrator/README.md).

All notes have an empty `Audio` field, because the deck contains no audio.
