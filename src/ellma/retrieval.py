"""Dependency-free BM25 retrieval over field cards.

Why BM25 and not embeddings? It runs anywhere (Raspberry Pi, Termux, a ten-year-old
laptop), needs no model download, starts instantly, and on a small curated corpus
with hand-written keywords it is hard to beat. Embeddings are on the roadmap as an
optional second signal.
"""

from __future__ import annotations

import difflib
import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Sequence

from .cards import Card

_STOPWORDS = frozenset(
    """a about am an and any are as at be been being but by can could did do does for from
    had has have he her him his how i if in is it its me my of on or our she so some than that
    the their them then there these they this to up us was we were what when where which who
    will with would you your should now please help need want get got fix recommend good best won today tomorrow yesterday very really just know""".split()
)

TITLE_WEIGHT = 3
KEYWORD_WEIGHT = 4


def stem(word: str) -> str:
    """A deliberately crude stemmer: good enough to match bite/bites/bitten-ish forms."""
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 5 and word.endswith("ing"):
        word = word[:-3]
    elif len(word) > 4 and word.endswith("ed") and not word.endswith("eed"):
        word = word[:-2]
    elif len(word) > 4 and (word.endswith(("ches", "shes", "sses", "xes", "zes"))):
        word = word[:-2]
    elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    if len(word) > 3 and word.endswith("e"):
        word = word[:-1]
    return word


def tokenize(text: str) -> List[str]:
    words = re.findall(r"[a-z0-9]+", text.lower().replace("'", "").replace("\u2019", ""))
    return [stem(w) for w in words if w not in _STOPWORDS]


@dataclass(frozen=True)
class Hit:
    card: Card
    score: float
    field_matches: int = 0  # query words found in the card's title/keywords (a stronger signal than body text)


class Retriever:
    def __init__(self, cards: Sequence[Card], k1: float = 1.5, b: float = 0.75):
        self.cards = list(cards)
        self.k1, self.b = k1, b
        self._tf: Dict[str, Counter] = {}
        self._len: Dict[str, int] = {}
        self._fields: Dict[str, frozenset] = {}
        df: Counter = Counter()

        for card in self.cards:
            tokens = (
                tokenize(card.title) * TITLE_WEIGHT
                + tokenize(" ".join(card.keywords)) * KEYWORD_WEIGHT
                + tokenize(card.body)
            )
            self._fields[card.id] = frozenset(tokenize(card.title + " " + " ".join(card.keywords)))
            tf = Counter(tokens)
            self._tf[card.id] = tf
            self._len[card.id] = len(tokens)
            df.update(tf.keys())

        n = len(self.cards)
        self._avg_len = sum(self._len.values()) / max(n, 1)
        self._idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        self._vocab = sorted(self._idf)

    def _correct(self, token: str) -> str:
        """Stressed thumbs make typos ('chocking', 'bleding'). Snap unknown words to the nearest known one."""
        if token in self._idf or len(token) < 4:
            return token
        close = difflib.get_close_matches(token, self._vocab, n=1, cutoff=0.8)
        return close[0] if close else token

    def search(self, query: str, k: int = 3) -> List[Hit]:
        q_tokens = [self._correct(t) for t in tokenize(query)]
        hits: List[Hit] = []
        for card in self.cards:
            tf, dl = self._tf[card.id], self._len[card.id]
            score = 0.0
            for token in q_tokens:
                f = tf.get(token, 0)
                if not f:
                    continue
                norm = f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self._avg_len))
                score += self._idf[token] * norm
            if score > 0:
                # Tiny nudge so that, on near-ties, the more dangerous topic wins.
                matches = sum(1 for t in set(q_tokens) if t in self._fields[card.id])
                hits.append(Hit(card, score * (1 + 0.03 * card.urgency), matches))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:k]
