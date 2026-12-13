"""Field cards: small, vetted, human-readable survival procedures.

Cards are Markdown files with a tiny front-matter block, so anyone can add or
fix one with a pull request - no code changes required.

    ---
    id: severe-bleeding
    title: Severe bleeding
    category: medical
    urgency: 5
    keywords: bleeding, blood, cut, gash
    reviewed: false
    ---
    ## Do now
    1. ...
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

KNOWLEDGE_DIR = Path(__file__).parent / "knowledge"

CATEGORIES = ("mindset", "comms", "medical", "disaster", "water", "shelter", "navigation")
REQUIRED_FIELDS = ("id", "title", "category", "urgency", "keywords")

_FRONT_MATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*\r?\n(.*)\Z", re.S)


class CardError(ValueError):
    """Raised when a card file is malformed."""


@dataclass(frozen=True)
class Card:
    id: str
    title: str
    category: str
    urgency: int  # 1 (routine) .. 5 (can kill within minutes)
    keywords: Tuple[str, ...]
    body: str
    reviewed: bool = False

    def render(self) -> str:
        return "## {0}\n\n{1}".format(self.title, self.body.strip())


def parse_card(text: str, source: str = "<string>") -> Card:
    match = _FRONT_MATTER.match(text.strip() + "\n")
    if not match:
        raise CardError("{0}: missing '---' front matter".format(source))

    meta: Dict[str, str] = {}
    for line in match.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition(":")
        if not sep:
            raise CardError("{0}: bad front-matter line {1!r}".format(source, line))
        meta[key.strip()] = value.strip()

    missing = [f for f in REQUIRED_FIELDS if not meta.get(f)]
    if missing:
        raise CardError("{0}: missing fields {1}".format(source, ", ".join(missing)))

    try:
        urgency = int(meta["urgency"])
    except ValueError:
        raise CardError("{0}: urgency must be an integer 1-5".format(source))
    if not 1 <= urgency <= 5:
        raise CardError("{0}: urgency must be between 1 and 5".format(source))
    if meta["category"] not in CATEGORIES:
        raise CardError("{0}: unknown category {1!r}".format(source, meta["category"]))

    keywords = tuple(k.strip() for k in meta["keywords"].split(",") if k.strip())
    return Card(
        id=meta["id"],
        title=meta["title"],
        category=meta["category"],
        urgency=urgency,
        keywords=keywords,
        body=match.group(2).strip(),
        reviewed=meta.get("reviewed", "false").lower() == "true",
    )


def load_cards(directory: Optional[Path] = None) -> List[Card]:
    directory = Path(directory) if directory else KNOWLEDGE_DIR
    cards: List[Card] = []
    seen: Dict[str, str] = {}
    for path in sorted(directory.glob("*.md")):
        card = parse_card(path.read_text(encoding="utf-8"), source=path.name)
        if card.id in seen:
            raise CardError("duplicate card id {0!r} in {1} and {2}".format(card.id, seen[card.id], path.name))
        seen[card.id] = path.name
        cards.append(card)
    if not cards:
        raise CardError("no cards found in {0}".format(directory))
    return cards
