"""Retrieval evaluation: does the right card come back for messy, real-world phrasing?

Run it with `ellma eval`. It is also a unit test and runs in CI, so a card edit that
quietly breaks retrieval fails the build instead of failing a person.

Every query here is a survival or emergency situation. Ellma has no "off-topic" mode:
a situation with no exact card must still land on the survival ladder.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from .brain import Brain

CASES_PATH = Path(__file__).parent / "data" / "eval_cases.json"


@dataclass
class EvalReport:
    total: int = 0
    top1: int = 0
    top3: int = 0
    critical_total: int = 0
    critical_top1: int = 0
    failures: List[str] = field(default_factory=list)

    @property
    def top1_rate(self) -> float:
        return self.top1 / max(self.total, 1)

    @property
    def top3_rate(self) -> float:
        return self.top3 / max(self.total, 1)

    @property
    def critical_top1_rate(self) -> float:
        return self.critical_top1 / max(self.critical_total, 1)

    def summary(self) -> str:
        lines = [
            "Situations tested    : {0}".format(self.total),
            "  top-1 accuracy     : {0:.0%}".format(self.top1_rate),
            "  top-3 accuracy     : {0:.0%}".format(self.top3_rate),
            "Life-threat queries  : {0}".format(self.critical_total),
            "  right card first   : {0:.0%}".format(self.critical_top1_rate),
        ]
        if self.failures:
            lines.append("Failures:")
            lines += ["  - " + f for f in self.failures]
        return "\n".join(lines)


def load_cases(path: Optional[Path] = None) -> list:
    return json.loads(Path(path or CASES_PATH).read_text(encoding="utf-8"))


def run_eval(brain: Optional[Brain] = None, cases: Optional[list] = None) -> EvalReport:
    brain = brain or Brain()
    cases = cases if cases is not None else load_cases()
    report = EvalReport()
    for case in cases:
        answer = brain.retrieve(case["query"])
        ids = [c.id for c in answer.cards]
        expected = case["expect"] if isinstance(case["expect"], list) else [case["expect"]]
        report.total += 1
        hit1 = bool(ids) and ids[0] in expected
        hit3 = any(i in expected for i in ids[:3])
        report.top1 += hit1
        report.top3 += hit3
        if case.get("critical"):
            report.critical_total += 1
            report.critical_top1 += hit1
        if not ids or not hit3 or (case.get("critical") and not hit1):
            report.failures.append("{0!r}: wanted {1}, got {2}".format(case["query"], expected, ids))
    return report
