"""Paths in the repository, relative to its root directory."""

from pathlib import Path

CARDS_DIR = Path("cards")
MIGRATOR_DIR = Path("migrator")

DECK_INPUTS_DIR = Path("deck_inputs")
DEFAULT_DECK_CONFIG = DECK_INPUTS_DIR / "deck_config.json"
CEDICT_FILE = DECK_INPUTS_DIR / "cc-cedict/cedict_ts.u8"

WORD_LIST_DATA_DIR = DECK_INPUTS_DIR / "hsk-3.0-words-list"
HSK_DATA_DIR = WORD_LIST_DATA_DIR / "New HSK (2025)/Anki xiehanzi"
YCT_DATA_DIR = WORD_LIST_DATA_DIR / "YCT"
BCT_DATA_DIR = WORD_LIST_DATA_DIR / "BCT"
FREQUENCY_LIST = WORD_LIST_DATA_DIR / "Scripts and data/blog_lit_news_tech_weibo_freq.release_sorted.txt"
