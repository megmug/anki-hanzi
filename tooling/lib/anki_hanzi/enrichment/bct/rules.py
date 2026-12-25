"""Rules that find the CC-CEDICT forms of a BCT term.

The lists contain only words and no Pinyin, except for a few hints that tell the readings of a word apart.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from anki_hanzi.lexicon import LexiconForm, LexiconState, LexiconWord
from anki_hanzi.pinyin import numbered_pinyin_token_pairs, pinyin_base_key, strict_numbered_preserve_case

HANZI = r"[\u3400-\u9fff]+"
NOTE_IN_PARENTHESES_RE = re.compile(rf"(?P<word>{HANZI})（(?P<note>[^）]+)）")
PART_OF_SPEECH_RE = re.compile(rf"(?P<word>{HANZI})<[^>]+>")
SYLLABLE_SUFFIX_RE = re.compile(rf"(?P<word>{HANZI})(?P<syllable>[A-Za-züÜv:]+)")
TONES = {
    "一声": "1",
    "二声": "2",
    "三声": "3",
    "四声": "4",
    "轻声": "5",
}
# Terms whose notation does not tell which reading of an ambiguous word is meant.
CONFIGURED_FORMS = {
    "上（面）": {"上": "shang4", "上面": "shang4 mian4"},
    "六/陆": {"六": "liu4", "陆": "liu4"},
    "十/拾": {"十": "shi2", "拾": "shi2"},
    "哪（哪儿）": {"哪": "na3", "哪儿": "na3 r5"},
    "这（这儿）": {"这": "zhe4", "这儿": "zhe4 r5"},
    "那（那儿）": {"那": "na4", "那儿": "na4 r5"},
}

FormCondition = Callable[[LexiconForm], bool]
# The forms that get the BCT level, by word. An empty match ignores the term.
BctMatch = list[tuple[LexiconWord, list[LexiconForm]]]
Rule = Callable[[LexiconState, str], BctMatch | None]


@dataclass(frozen=True)
class Target:
    simplified: str
    condition: FormCondition | None = None


def is_hanzi(value: str) -> bool:
    return re.fullmatch(HANZI, value) is not None


def has_reading(pinyin: str) -> FormCondition:
    expected = strict_numbered_preserve_case(pinyin)
    return lambda form: expected in map(strict_numbered_preserve_case, form.pinyin_readings)


def has_syllable(syllable: str) -> FormCondition:
    expected = pinyin_base_key(syllable)
    return lambda form: any(
        base == expected
        for reading in form.pinyin_readings
        for base, _ in numbered_pinyin_token_pairs(strict_numbered_preserve_case(reading))
    )


def has_single_tone(tone: str) -> FormCondition:
    return lambda form: any(
        [tone] == [syllable_tone for _, syllable_tone in numbered_pinyin_token_pairs(reading)]
        for reading in map(strict_numbered_preserve_case, form.pinyin_readings)
    )


def is_lowercase(form: LexiconForm) -> bool:
    # CC-CEDICT capitalizes the Pinyin of proper names.
    return form.pinyin_reading_string == form.pinyin_reading_string.casefold()


def parse_term(term: str) -> list[Target]:
    """Return the words that a term stands for, or nothing if its notation is unknown."""
    without_spaces = re.sub(r"\s+", "", term)
    if is_hanzi(without_spaces):
        return [Target(without_spaces)]

    variants = [variant for variant in without_spaces.split("/") if variant]
    if all(map(is_hanzi, variants)):
        return [Target(variant) for variant in dict.fromkeys(variants)]

    if match := NOTE_IN_PARENTHESES_RE.fullmatch(term):
        word, note = match["word"], match["note"].strip()
        if note in TONES:
            return [Target(word, has_single_tone(TONES[note]))]
        if is_hanzi(note):
            # Both "这（这儿）" and "上（面）" add a longer variant.
            return [Target(word), Target(note if note.startswith(word) else word + note)]
        return [Target(word, has_reading(note))]

    if match := PART_OF_SPEECH_RE.fullmatch(term):
        return [Target(match["word"])]
    if match := SYLLABLE_SUFFIX_RE.fullmatch(term):
        return [Target(match["word"], has_syllable(match["syllable"]))]
    return []


def match_one_form_each(state: LexiconState, targets: list[Target]) -> BctMatch | None:
    matches: BctMatch = []
    for target in targets:
        word = state.words.get(target.simplified)
        if word is None:
            return None
        forms = word.forms_in_order()
        if target.condition is not None:
            forms = [form for form in forms if target.condition(form)]
        elif len(forms) > 1:
            forms = [form for form in forms if is_lowercase(form)]
        if len(forms) != 1:
            return None
        matches.append((word, forms))
    return matches or None


def one_form_each(state: LexiconState, term: str) -> BctMatch | None:
    return match_one_form_each(state, parse_term(term))


def configured_forms(state: LexiconState, term: str) -> BctMatch | None:
    forms = CONFIGURED_FORMS.get(term, {})
    return match_one_form_each(state, [Target(word, has_reading(pinyin)) for word, pinyin in forms.items()])


def all_forms_of_word(state: LexiconState, term: str) -> BctMatch | None:
    """Accept all readings of an ambiguous word if the term has no hint."""
    targets = parse_term(term)
    if len(targets) != 1 or targets[0].condition is not None:
        return None
    word = state.words.get(targets[0].simplified)
    return [(word, word.forms_in_order())] if word else None


def ignored_missing_word(state: LexiconState, term: str) -> BctMatch | None:
    return [] if is_hanzi(term) and term not in state.words else None


def ignored_grammar_pattern(_state: LexiconState, term: str) -> BctMatch | None:
    return [] if "……" in term else None


# The first rule that matches a term decides.
RULES: tuple[Rule, ...] = (
    one_form_each,
    configured_forms,
    all_forms_of_word,
    ignored_missing_word,
    ignored_grammar_pattern,
)
