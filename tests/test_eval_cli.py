import contextlib
import io
import unittest

from ellma.cards import load_cards
from ellma.cli import main, make_handbook
from ellma.evaluation import run_eval


class EvalGateTests(unittest.TestCase):
    """If a card edit hurts retrieval, the build should fail - not a person."""

    def test_retrieval_quality_gate(self):
        report = run_eval()
        self.assertGreaterEqual(report.top3_rate, 0.95, report.summary())
        self.assertGreaterEqual(report.critical_top1_rate, 0.95, report.summary())


def run_cli(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(list(argv))
    return code, buf.getvalue()


class CliTests(unittest.TestCase):
    def test_ask_no_llm(self):
        code, out = run_cli("ask", "--no-llm", "he is choking and cannot breathe")
        self.assertEqual(code, 0)
        self.assertIn("LIFE THREAT DETECTED", out)
        self.assertIn("Choking", out)
        self.assertIn("not a doctor", out)

    def test_flags_work_before_or_after_subcommand(self):
        code, out = run_cli("--no-llm", "ask", "snake bite")
        self.assertEqual(code, 0)
        self.assertIn("Snakebite", out)

    def test_cards_and_show(self):
        code, out = run_cli("cards")
        self.assertEqual(code, 0)
        self.assertIn("severe-bleeding", out)
        code, out = run_cli("show", "cpr-adult")
        self.assertIn("CPR", out)
        code, _ = run_cli("show", "does-not-exist")
        self.assertEqual(code, 1)

    def test_handbook_contains_every_card(self):
        text = make_handbook(load_cards())
        for card in load_cards():
            self.assertIn(card.title, text)

    def test_eval_command_passes(self):
        code, out = run_cli("eval")
        self.assertEqual(code, 0, out)
        self.assertIn("RESULT: PASS", out)


if __name__ == "__main__":
    unittest.main()
