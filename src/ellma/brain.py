"""The orchestrator: triage -> retrieve -> (optionally) ask a local LLM -> degrade gracefully.

Ellma never ends in "I don't know". If no exact card fits, it works the situation through the
survival ladder instead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

from .cards import Card, load_cards
from .llm import LLMClient, LLMError
from .prompts import build_messages
from .retrieval import Retriever, tokenize
from .triage import Assessment, assess

FALLBACK_CARD_IDS = ("any-emergency", "stop-think-observe-plan", "rule-of-3s")
MIN_SCORE = 1.0  # below this no exact card fits, so the survival ladder takes over; tuned by `ellma eval`
SHORT_QUERY_TOKENS = 3  # "what if it's his leg?" is a follow-up, not a new question


@dataclass
class Answer:
    query: str
    assessment: Assessment
    cards: List[Card]
    framework_mode: bool = False  # no exact card: working it through the survival ladder
    text: Optional[str] = None  # LLM guidance, when a local model answered
    llm_error: Optional[str] = None

    @property
    def mode(self) -> str:
        return "llm" if self.text else "cards"


class Brain:
    def __init__(
        self,
        cards: Optional[Sequence[Card]] = None,
        llm: Optional[LLMClient] = None,
        top_k: int = 3,
        min_score: float = MIN_SCORE,
        max_turns: int = 4,
    ):
        self.cards = list(cards) if cards is not None else load_cards()
        self.by_id = {c.id: c for c in self.cards}
        self.retriever = Retriever(self.cards)
        self.llm = llm
        self.top_k = top_k
        self.min_score = min_score
        self.max_turns = max_turns
        self.history: List[Tuple[str, str]] = []
        self._last_user_query = ""

    # -- retrieval ---------------------------------------------------------
    def retrieve(self, query: str) -> Answer:
        search_text = query
        if self._last_user_query and len(tokenize(query)) <= SHORT_QUERY_TOKENS:
            search_text = self._last_user_query + " " + query  # treat as a follow-up
        assessment = assess(search_text)  # a follow-up inherits the emergency it follows

        hits = self.retriever.search(search_text, k=self.top_k + 2)
        pinned = [self.by_id[i] for i in assessment.pinned_card_ids if i in self.by_id]
        ranked = pinned + [h.card for h in hits if h.card not in pinned]

        framework_mode = False
        limit = max(self.top_k, min(len(pinned), 4))
        if not pinned and (not hits or hits[0].score < self.min_score or hits[0].field_matches == 0):
            framework_mode = True
            ranked = [self.by_id[i] for i in FALLBACK_CARD_IDS if i in self.by_id]
            limit = len(ranked)

        return Answer(query, assessment, ranked[:limit], framework_mode)

    # -- full pipeline -----------------------------------------------------
    def ask(
        self,
        query: str,
        on_token: Optional[Callable[[str], None]] = None,
        on_retrieved: Optional[Callable[[Answer], None]] = None,
    ) -> Answer:
        answer = self.retrieve(query)
        if on_retrieved is not None:
            on_retrieved(answer)  # lets the UI show the red-flag banner BEFORE the slow model starts
        if self.llm is not None:
            messages = build_messages(query, answer.cards, self.history[-2 * self.max_turns:])
            try:
                if on_token is not None:
                    parts: List[str] = []
                    for piece in self.llm.stream(messages):
                        parts.append(piece)
                        on_token(piece)
                    answer.text = "".join(parts).strip() or None
                else:
                    answer.text = self.llm.complete(messages) or None
            except LLMError as exc:
                answer.llm_error = str(exc)  # degrade: the cards are still the answer
        self._remember(query, answer)
        return answer

    def _remember(self, query: str, answer: Answer) -> None:
        self._last_user_query = query
        reply = answer.text or "Showing cards: " + ", ".join(c.title for c in answer.cards)
        self.history += [("user", query), ("assistant", reply)]
        self.history = self.history[-2 * self.max_turns:]
