"""Deterministic triage: spot life-threatening situations *before* any model runs.

This layer is plain regexes on purpose. It is fast, auditable, unit-tested, and it
works when there is no LLM, no GPU and no battery to spare. Order matters: rules are
listed in the classic priority order (airway/breathing/circulation first), and the
cards they point to are pinned to the top of the answer in that same order.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Tuple

EMERGENCY_LINE = (
    "If you have ANY signal, call emergency services: 112 (India/EU) | 911 (US/CA) | "
    "999 (UK) | 000 (AU) | 111 (NZ)."
)


@dataclass(frozen=True)
class RedFlag:
    name: str
    pattern: "re.Pattern[str]"
    card_ids: Tuple[str, ...]
    severity: str  # "critical" = minutes matter, "urgent" = hours matter
    message: str


def _flag(name, pattern, card_ids, severity, message):
    return RedFlag(name, re.compile(pattern, re.I), tuple(card_ids), severity, message)


RED_FLAGS: List[RedFlag] = [
    _flag("not breathing", r"(not|isn'?t|stopped|stop|no|without)\s+(breathing|breath)|stopped breathing|no pulse|cardiac arrest|heart (has |just )?stopped|not responding|isn'?t responding|unresponsive and (not|isn)",
          ["cpr-adult"], "critical", "Possible cardiac arrest: start chest compressions NOW."),
    _flag("choking", r"chok(e|ed|ing)|can'?t breathe|cannot breathe|can'?t speak or breathe|stuck in (his|her|my|their|the) throat",
          ["choking-adult"], "critical", "Possible choking: back blows and abdominal thrusts."),
    _flag("severe bleeding", r"bleed(ing)?\s+(heavily|badly|a lot|profusely|out)|(won'?t|will not|doesn'?t|does not|can'?t|cannot)\s+(stop\s+)?bleed|(blood|bleeding)\s+(won'?t|will not|doesn'?t|does not)\s+stop|blood\s+(is\s+)?(everywhere|spurting|pouring|gushing)|spurting|gushing|severed|amputat|(deep|large|big)\s+(cut|gash|wound)",
          ["severe-bleeding"], "critical", "Severe bleeding: press hard on the wound and do not let go."),
    _flag("anaphylaxis", r"anaphyla|(face|tongue|lips?|throat)\s+(is\s+|are\s+)?(swell|swollen|puffy|closing|tight)|swell(ing|en)?\s+(of\s+)?(the\s+|his\s+|her\s+|my\s+)?(face|tongue|lips?|throat)|allergic reaction",
          ["anaphylaxis"], "critical", "Possible severe allergic reaction: epinephrine first, if you have it."),
    _flag("snakebite", r"(snake|cobra|krait|viper).*(bit|bite|bitten|strike|struck)|(bit|bite|bitten|struck).*(snake|cobra|krait|viper)",
          ["snakebite"], "critical", "Snakebite: keep still, immobilise the limb, get to a hospital with antivenom."),
    _flag("drowning", r"drown|pulled (out )?of (the )?water|fell (in|into) (the )?(river|lake|water|sea|pond)|swept away|being swept",
          ["drowning-water-rescue"], "critical", "Water emergency: reach or throw - do not swim out to them."),
    _flag("carbon monoxide", r"carbon monoxide|\bco poison|generator.*(inside|indoors|garage|tent|room)|(charcoal|stove|heater|grill|brazier|angeethi).*(inside|indoors|tent|closed|room)",
          ["carbon-monoxide"], "critical", "Possible carbon monoxide: get everyone into fresh air immediately."),
    _flag("heat stroke", r"heat\s?stroke|stopped sweating|hot (and )?dry skin|collapsed.*(heat|sun)",
          ["heat-illness"], "critical", "Possible heat stroke: cool the body aggressively NOW."),
    _flag("severe hypothermia", r"hypotherm|stopped shivering|shivering.*(confus|slur|drows)|(cold|freezing).*(confus|slurred|drows)",
          ["hypothermia"], "critical", "Possible hypothermia: stop heat loss, handle gently."),
    _flag("unresponsive", r"unconscious|passed out|blacked out|collapsed|won'?t wake|not waking|seizure|convuls|having a fit",
          ["unresponsive-breathing"], "critical", "Unresponsive person: check breathing, then recovery position."),
    _flag("electric shock", r"electric(al)? shock|electrocut|live wire|power line.*(down|fell)",
          ["burns"], "critical", "Electrical injury: do NOT touch them until the power is off."),
    _flag("building fire", r"smoke.*(filling|in the room|under the door)|(building|house|room|flat|tent).*(on fire|burning)|trapped.*(fire|smoke)",
          ["fire-escape-smoke"], "critical", "Fire: get out, stay out, stay low."),
    _flag("flood", r"flash flood|water (is )?(rising|coming)|(car|vehicle|truck).*(in|into|stuck).*(water|flood)|trapped.*(flood|rising water)",
          ["flood-water-hazards"], "critical", "Flood: move to higher ground now; never cross moving water."),
    _flag("earthquake", r"earthquake|ground (is )?shaking|\btremor",
          ["earthquake"], "critical", "Earthquake: Drop, Cover, Hold On."),
    _flag("animal bite", r"rabi|(dog|monkey|bat|cat|fox|jackal|stray).*(bit|bite|bitten|scratch)|bitten by (a |an )?(dog|monkey|bat|cat|fox|jackal|stray)",
          ["animal-bite-rabies"], "urgent", "Animal bite: wash for 15 minutes, then get rabies treatment the same day."),
    _flag("head injury", r"hit (his|her|my|their) head|head (injury|trauma)|fell on (his|her|my|their) head|concussion",
          ["head-injury"], "urgent", "Head injury: watch for drowsiness, vomiting, confusion."),
]


@dataclass(frozen=True)
class Assessment:
    level: str  # "critical" | "urgent" | "routine"
    flags: Tuple[RedFlag, ...]

    @property
    def pinned_card_ids(self) -> List[str]:
        ids: List[str] = []
        for flag in self.flags:
            for card_id in flag.card_ids:
                if card_id not in ids:
                    ids.append(card_id)
        return ids

    def banner(self) -> str:
        if not self.flags:
            return ""
        head = "LIFE THREAT DETECTED" if self.level == "critical" else "URGENT - NEEDS MEDICAL CARE SOON"
        lines = [head] + ["- " + f.message for f in self.flags] + [EMERGENCY_LINE]
        return "\n".join(lines)


def assess(query: str) -> Assessment:
    query = query.replace("\u2019", "'")
    flags = tuple(f for f in RED_FLAGS if f.pattern.search(query))
    if not flags:
        return Assessment("routine", ())
    level = "critical" if any(f.severity == "critical" for f in flags) else "urgent"
    return Assessment(level, flags)
