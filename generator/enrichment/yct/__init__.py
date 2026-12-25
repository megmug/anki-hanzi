"""YCT tag enrichment stage for the hanzi LexiconState."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from generator.enrichment.model import EnrichmentStageResult
from generator.lexicon import LexiconState
from generator.lexicon.state import LexiconForm
from generator.pinyin import strict_numbered_preserve_case

YCT_LEVELS = ("1", "2", "3", "4")
PINYIN_TOKEN_SEPARATOR_RE = re.compile(r"(^|[\s'’·-])(?P<token>r5|er)(?=$|[\s'’·-])")
MANUAL_YCT_FORM_MATCHES = {
    ("一下儿", "yí xià er"): "yi1 xia4 r5",
    ("玫瑰花", "méi gui huā"): "mei2 gui1 hua1",
    ("起来", "qǐ lái"): "qi3 lai5",
    ("还是", "hái shì"): "hai2 shi5",
}


@dataclass(frozen=True)
class YctEntry:
    level: str
    word: str
    pinyin: str

    def __str__(self) -> str:
        return f"{self.word} ({self.pinyin}, level {self.level})"


def load_yct_entries(yct_data_dir: Path) -> list[YctEntry]:
    entries: list[YctEntry] = []
    for level in YCT_LEVELS:
        for line in (yct_data_dir / f"yct_level_{level}.tsv").read_text(encoding="utf-8").splitlines():
            word, _, columns = line.partition("\t")
            if word.strip():
                entries.append(YctEntry(level, word.strip(), columns.split("\t")[0].strip()))
    return entries


def yct_erhua_key(value: str) -> str:
    def replace_token(match: re.Match[str]) -> str:
        return f"{match.group(1)}er5"

    return PINYIN_TOKEN_SEPARATOR_RE.sub(replace_token, value)


def yct_pinyin_key(value: str) -> str:
    return yct_erhua_key(strict_numbered_preserve_case(value))


def form_pinyin_keys(form: LexiconForm) -> set[str]:
    readings = form.pinyin_readings or [form.pinyin]
    return {key for reading in readings if (key := yct_pinyin_key(reading))}


def matching_yct_forms(entry: YctEntry, forms: list[LexiconForm]) -> list[LexiconForm]:
    configured_pinyin = MANUAL_YCT_FORM_MATCHES.get((entry.word, entry.pinyin))
    source_key = yct_pinyin_key(configured_pinyin or entry.pinyin)
    if not source_key:
        return []

    exact_matches = [form for form in forms if source_key in form_pinyin_keys(form)]
    if exact_matches or configured_pinyin:
        return exact_matches

    casefold_matches = [
        form for form in forms if source_key.casefold() in {key.casefold() for key in form_pinyin_keys(form)}
    ]
    return casefold_matches if len(casefold_matches) == 1 else []


def apply_yct_enrichment_to_state(state: LexiconState, yct_data_dir: Path) -> EnrichmentStageResult:
    entries = load_yct_entries(yct_data_dir)
    unmatched: list[str] = []
    for entry in entries:
        word = state.words.get(entry.word)
        forms = word.forms_in_order() if word else []
        matching_forms = matching_yct_forms(entry, forms)
        for form in matching_forms:
            form.add_tags([f"yct:{entry.level}"])
        if not matching_forms:
            unmatched.append(f"{entry}, CC-CEDICT has {[form.pinyin_reading_string for form in forms]}")

    return EnrichmentStageResult(
        name="yct_enrichment",
        summary={"yct_entries": len(entries), "yct_unmatched_entries": len(unmatched)},
        report={"entries": len(entries), "unmatched": unmatched},
    )
