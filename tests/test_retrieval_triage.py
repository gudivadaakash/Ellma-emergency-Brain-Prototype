import unittest

from ellma.cards import load_cards
from ellma.retrieval import Retriever, stem, tokenize
from ellma.triage import assess


class TokenizeTests(unittest.TestCase):
    def test_stemming_unifies_forms(self):
        self.assertEqual(stem("choking"), stem("choke"))
        self.assertEqual(stem("bites"), stem("bite"))
        self.assertEqual(stem("bleeding"), stem("bleed"))
        self.assertEqual(stem("breathing"), stem("breathe"))

    def test_stopwords_and_curly_apostrophes(self):
        self.assertEqual(tokenize("The and of"), [])
        self.assertEqual(tokenize("can\u2019t"), tokenize("can't"))


class RetrieverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = Retriever(load_cards())

    def test_basic_ranking(self):
        self.assertEqual(self.r.search("snake bite")[0].card.id, "snakebite")

    def test_typo_tolerance(self):
        self.assertEqual(self.r.search("he is chocking")[0].card.id, "choking-adult")

    def test_no_match_returns_empty(self):
        self.assertEqual(self.r.search("zzzz qqqq"), [])


class TriageTests(unittest.TestCase):
    def flags(self, text):
        return [f.name for f in assess(text).flags]

    def test_detects_life_threats(self):
        self.assertIn("not breathing", self.flags("he is not breathing"))
        self.assertIn("severe bleeding", self.flags("blood won't stop"))
        self.assertIn("severe bleeding", self.flags("blood won\u2019t stop"))  # phone keyboards use curly quotes
        self.assertIn("snakebite", self.flags("a cobra bit her"))
        self.assertIn("carbon monoxide", self.flags("charcoal stove inside the tent and we feel dizzy"))

    def test_no_false_alarm_on_calm_questions(self):
        self.assertEqual(self.flags("how do I avoid snakes when hiking"), [])
        self.assertEqual(self.flags("what should I pack for a trip"), [])
        self.assertEqual(assess("how to make tea").level, "routine")

    def test_priority_order_is_abc(self):
        a = assess("he is unconscious and bleeding heavily")
        self.assertEqual(a.pinned_card_ids, ["severe-bleeding", "unresponsive-breathing"])
        b = assess("he is not breathing and bleeding heavily")
        self.assertEqual(b.pinned_card_ids[0], "cpr-adult")

    def test_levels_and_banner(self):
        self.assertEqual(assess("a stray dog bit me").level, "urgent")
        crit = assess("she is choking")
        self.assertEqual(crit.level, "critical")
        self.assertIn("112", crit.banner())

    def test_every_flag_points_to_a_real_card(self):
        from ellma.triage import RED_FLAGS
        ids = {c.id for c in load_cards()}
        for flag in RED_FLAGS:
            for card_id in flag.card_ids:
                self.assertIn(card_id, ids, flag.name)


if __name__ == "__main__":
    unittest.main()
