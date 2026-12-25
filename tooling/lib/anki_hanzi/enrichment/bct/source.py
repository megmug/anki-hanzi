"""BCT source loading."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

BCT_LEVEL_FILES = {
    "a": "BCTA_cihui.txt",
    "b": "BCTB_cihui.txt",
}
BCT_LEVELS = tuple(BCT_LEVEL_FILES)


def load_bct_terms(bct_data_dir: Path) -> dict[str, list[str]]:
    """Return the tags of each term, including the notation that the lists use for some of them."""
    tags_by_term: dict[str, list[str]] = defaultdict(list)
    for level, filename in BCT_LEVEL_FILES.items():
        for line in (bct_data_dir / filename).read_text(encoding="utf-8").splitlines():
            _, _, columns = line.partition("\t")
            term = columns.split("\t")[0].strip()
            if term:
                tags_by_term[term].append(f"bct:{level}")
    return dict(tags_by_term)
