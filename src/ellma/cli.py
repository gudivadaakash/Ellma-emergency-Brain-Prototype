"""Command-line interface: chat REPL, one-shot questions, card browser, printable handbook, eval."""

from __future__ import annotations

import argparse
import os
import re
import sys
from typing import List, Optional

from . import __version__
from .brain import Answer, Brain
from .cards import CATEGORIES, Card, load_cards
from .evaluation import run_eval
from .llm import LLMClient, LLMConfig

DISCLAIMER = (
    "Ellma is a decision aid, not a doctor or a rescue service. Its cards are not yet clinically "
    "reviewed. Get professional help as soon as you can."
)

BANNER = r"""
 _____  _  _                    
| ____|| || | _ __ ___    __ _  
|  _|  | || || '_ ` _ \  / _` | 
| |___ | || || | | | | || (_| | 
|_____||_||_||_| |_| |_| \__,_|    offline survival brain  v{version}
""".format(version=__version__)


class Style:
    """Tiny ANSI helper. Degrades to plain text when piped or when NO_COLOR is set."""

    def __init__(self, enabled: Optional[bool] = None):
        if enabled is None:
            enabled = sys.stdout.isatty() and "NO_COLOR" not in os.environ
        self.enabled = enabled

    def _wrap(self, code: str, text: str) -> str:
        return "\033[{0}m{1}\033[0m".format(code, text) if self.enabled else text

    def bold(self, t): return self._wrap("1", t)
    def dim(self, t): return self._wrap("2", t)
    def red(self, t): return self._wrap("1;31", t)
    def yellow(self, t): return self._wrap("33", t)
    def green(self, t): return self._wrap("32", t)


def format_card(card: Card, style: Style) -> str:
    lines = [style.bold("== {0} ==".format(card.title)) + style.dim("  [{0} | urgency {1}/5]".format(card.category, card.urgency))]
    for line in card.body.splitlines():
        if line.startswith("## "):
            if lines[-1] != "":
                lines.append("")
            lines.append(style.bold(line[3:].upper()))
        else:
            lines.append(re.sub(r"\*\*(.+?)\*\*", lambda m: style.bold(m.group(1)), line))
    return "\n".join(lines)


def print_banner(answer: Answer, style: Style) -> None:
    text = answer.assessment.banner()
    if text:
        print(style.red("\n" + text))
    if answer.framework_mode:
        print(style.yellow("\nNo exact field card for this one. Working it through the survival ladder:"))


def print_cards(answer: Answer, style: Style) -> None:
    pinned = [i for i in answer.assessment.pinned_card_ids if i in {c.id for c in answer.cards}]
    full = 2 if answer.framework_mode else max(1, min(len(pinned), 2))
    for card in answer.cards[:full]:
        print("\n" + format_card(card, style))
    rest = answer.cards[full:]
    if rest:
        print(style.dim("\nAlso relevant: " + "; ".join("{0} ({1})".format(c.title, c.id) for c in rest)))
        print(style.dim("Open any card with:  /show <id>"))


def respond(brain: Brain, query: str, style: Style) -> Answer:
    def on_token(piece: str) -> None:
        print(piece, end="", flush=True)

    answer_holder: List[Answer] = []

    def on_retrieved(answer: Answer) -> None:
        print_banner(answer, style)
        if brain.llm is not None:
            print(style.dim("\n(asking the local model, cards are ready below if it is slow...)\n"))
        answer_holder.append(answer)

    answer = brain.ask(query, on_token=on_token if brain.llm is not None else None, on_retrieved=on_retrieved)
    if answer.text:
        print("\n\n" + style.dim("Sources: " + ", ".join("{0} ({1})".format(c.title, c.id) for c in answer.cards)))
    else:
        if answer.llm_error:
            print(style.yellow("\nLocal model unavailable ({0}). Showing field cards instead.".format(answer.llm_error)))
        print_cards(answer, style)
    return answer


def build_brain(args: argparse.Namespace, style: Style, quiet: bool = False) -> Brain:
    llm = None
    if not getattr(args, "no_llm", False):
        config = LLMConfig()
        if getattr(args, "model", None):
            config.model = args.model
        if getattr(args, "url", None):
            config.base_url = args.url
        client = LLMClient(config)
        if client.is_available():
            llm = client
            if not quiet:
                print(style.green("Local model ready: {0} @ {1}".format(config.model, config.base_url)))
        elif not quiet:
            print(style.yellow("No local model found at {0}. Running in cards-only mode (fully functional).".format(config.base_url)))
    return Brain(llm=llm, top_k=getattr(args, "top_k", 3) or 3)


def show_card(brain: Brain, card_id: str, style: Style) -> int:
    card = brain.by_id.get(card_id)
    if card is None:
        print("No card called {0!r}. Try /cards.".format(card_id))
        return 1
    print("\n" + format_card(card, style))
    return 0


def list_cards(brain: Brain, style: Style) -> None:
    for category in CATEGORIES:
        group = sorted((c for c in brain.cards if c.category == category), key=lambda c: (-c.urgency, c.title))
        if not group:
            continue
        print(style.bold("\n" + category.upper()))
        for c in group:
            print("  {0:<30} {1}  {2}".format(c.id, style.dim("u{0}".format(c.urgency)), c.title))


def make_handbook(cards: List[Card]) -> str:
    out = ["# Ellma Field Handbook", "", "> " + DISCLAIMER, "",
           "Print this and keep it in your bag. Phones die; paper doesn't.", ""]
    ordered = []
    for category in CATEGORIES:
        group = sorted((c for c in cards if c.category == category), key=lambda c: (-c.urgency, c.title))
        ordered.append((category, group))
    out.append("## Contents")
    for category, group in ordered:
        if group:
            out.append("- **{0}**: ".format(category.title()) + ", ".join(c.title for c in group))
    out.append("")
    for category, group in ordered:
        for card in group:
            out.append("---\n")
            out.append("## {0}  _(urgency {1}/5)_\n".format(card.title, card.urgency))
            out.append(re.sub(r"^## ", "### ", card.body, flags=re.M))
            out.append("")
    return "\n".join(out)


HELP = """Commands:  /help  /cards  /show <id>  /sos  /quit
Just type what is happening, e.g. "friend bitten by snake, no signal"."""


def repl(brain: Brain, style: Style) -> int:
    print(style.bold(BANNER))
    print(style.dim(DISCLAIMER))
    print(style.dim(HELP))
    while True:
        try:
            line = input(style.bold("\nellma> ")).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not line:
            continue
        if line in ("/quit", "/exit", "quit", "exit"):
            return 0
        if line == "/help":
            print(HELP)
        elif line == "/cards":
            list_cards(brain, style)
        elif line.startswith("/show"):
            show_card(brain, line[5:].strip(), style)
        elif line == "/sos":
            for card_id in ("stop-think-observe-plan", "emergency-numbers"):
                show_card(brain, card_id, style)
        else:
            respond(brain, line, style)


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--no-llm", action="store_true", default=argparse.SUPPRESS,
                        help="skip the local model; show field cards only")
    common.add_argument("--model", default=argparse.SUPPRESS, help="model name (default: $ELLMA_MODEL or llama3.2:3b)")
    common.add_argument("--url", default=argparse.SUPPRESS,
                        help="OpenAI-compatible base URL (default: $ELLMA_LLM_URL or http://localhost:11434/v1)")
    common.add_argument("--top-k", type=int, default=argparse.SUPPRESS, help="cards to retrieve (default 3)")

    parser = argparse.ArgumentParser(prog="ellma", description="Offline survival decision aid.", parents=[common])
    parser.add_argument("--version", action="version", version="ellma " + __version__)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("chat", parents=[common], help="interactive session (default)")
    ask = sub.add_parser("ask", parents=[common], help="ask one question and exit")
    ask.add_argument("question", nargs="+")
    sub.add_parser("cards", parents=[common], help="list all field cards")
    show = sub.add_parser("show", parents=[common], help="print one card")
    show.add_argument("id")
    sub.add_parser("handbook", parents=[common], help="print every card as one printable Markdown handbook")
    ev = sub.add_parser("eval", parents=[common], help="run the retrieval evaluation")
    ev.add_argument("--min-top3", type=float, default=0.95)
    ev.add_argument("--min-critical", type=float, default=0.95)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    try:
        return _run(argv)
    except BrokenPipeError:  # e.g. `ellma handbook | head`
        try:
            sys.stdout.close()
        except Exception:
            pass
        return 0


def _run(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # old Windows consoles choke on some characters
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    args = build_parser().parse_args(argv)
    style = Style()
    command = args.command or "chat"

    if command == "handbook":
        print(make_handbook(load_cards()))
        return 0
    if command == "eval":
        report = run_eval(Brain(llm=None))
        print(report.summary())
        ok = report.top3_rate >= args.min_top3 and report.critical_top1_rate >= args.min_critical
        print("\nRESULT: " + ("PASS" if ok else "FAIL"))
        return 0 if ok else 1

    if command in ("cards", "show"):
        brain = Brain(llm=None)
        if command == "cards":
            list_cards(brain, style)
            return 0
        return show_card(brain, args.id, style)

    brain = build_brain(args, style, quiet=(command == "ask" and not sys.stdout.isatty()))
    if command == "ask":
        respond(brain, " ".join(args.question), style)
        print(style.dim("\n" + DISCLAIMER))
        return 0
    return repl(brain, style)
