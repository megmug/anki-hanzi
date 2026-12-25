"""Structured definition items for CC-CEDICT-derived lexicon forms."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

ERHUA_VARIANT_RE = re.compile(
    r"^erhua (?:variant|form) of (?P<traditional>[^|\[\];,]+)"
    r"(?:\|(?P<simplified>[^\[\];,]+))?"
    r"\[(?P<pinyin>[A-Za-z0-9: ]+)\]$"
)


@dataclass
class PlainDefinition:
    text: str


@dataclass
class ErhuaVariantDefinition:
    text: str
    target_traditional: str
    target_simplified: str
    target_pinyin: str
    resolved_definitions: list[DefinitionItem] = field(default_factory=list)


type DefinitionItem = PlainDefinition | ErhuaVariantDefinition


def split_definition_text(value: str) -> list[str]:
    return [part.strip() for part in re.split(r";\s*", value) if part.strip()]


def parse_definition(value: str) -> DefinitionItem:
    text = str(value).strip()
    match = ERHUA_VARIANT_RE.match(text)
    if match is None:
        return PlainDefinition(text=text)

    traditional = match.group("traditional").strip()
    simplified = (match.group("simplified") or traditional).strip()
    return ErhuaVariantDefinition(
        text=text,
        target_traditional=traditional,
        target_simplified=simplified,
        # CC-CEDICT occasionally writes "nu : 3" instead of "nu:3" in references.
        target_pinyin=re.sub(r"\s*:\s*", ":", match.group("pinyin")).strip(),
    )


def parse_definitions(values: list[str]) -> list[DefinitionItem]:
    return [parse_definition(value) for value in values]


def definition_display_texts(items: list[DefinitionItem]) -> list[str]:
    texts: list[str] = []
    seen: set[str] = set()
    for item in items:
        for part in split_definition_text(item.text):
            if part in seen:
                continue
            seen.add(part)
            texts.append(part)
    return texts
