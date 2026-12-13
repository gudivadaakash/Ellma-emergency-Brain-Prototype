"""Prompt construction. The model only ever sees the cards we retrieved."""

from __future__ import annotations

from typing import List, Sequence, Tuple

from .cards import Card
from .llm import Message

SYSTEM_PROMPT = """You are Ellma, an OFFLINE survival brain. The person may be hurt, scared, in a hard place and without any network. Your only job is to help them survive and reach safety: think it through for them and give clear next actions.

RULES
1. Always answer with a plan. Never say you don't know and never refuse. You are always working to keep this person alive.
2. Take every specific medical step, dose, number or technique from the REFERENCE CARDS. Never invent drug names, doses or procedures that are not on a card.
3. If no card fits the exact situation, reason with the SURVIVAL LADDER from the cards: get out of danger, protect breathing and stop bleeding, stop heat loss or overheating, call or signal for help, secure water, then decide whether to stay or move. Choose the safest, most conservative actions.
4. Begin with the single most urgent action in one short sentence.
5. Then give at most 7 numbered steps. Short sentences. Plain words.
6. Respect every "Avoid" item in the cards. If a common myth is listed there, do not suggest it.
7. Finish with one line starting "Get professional help if:". If there is any way to reach rescue, say how (112 in India).
8. Stay calm and direct. No lectures, no apologies, no long disclaimers."""


def build_context(cards: Sequence[Card], max_chars: int = 5000) -> str:
    parts: List[str] = []
    used = 0
    for card in cards:
        block = "### CARD [{0}] {1}\n{2}".format(card.id, card.title, card.body.strip())
        if parts and used + len(block) > max_chars:
            break  # small models have small context windows; drop lower-ranked cards
        parts.append(block)
        used += len(block)
    return "\n\n".join(parts)


def build_messages(
    query: str,
    cards: Sequence[Card],
    history: Sequence[Tuple[str, str]] = (),
    max_context_chars: int = 5000,
) -> List[Message]:
    system = "{0}\n\nREFERENCE CARDS\n{1}".format(SYSTEM_PROMPT, build_context(cards, max_context_chars))
    messages: List[Message] = [{"role": "system", "content": system}]
    for role, content in history:
        messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": query})
    return messages
