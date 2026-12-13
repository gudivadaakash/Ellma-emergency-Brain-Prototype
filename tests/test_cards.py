import unittest

from ellma.cards import CATEGORIES, CardError, load_cards, parse_card

GOOD = """---
id: demo
title: Demo card
category: medical
urgency: 3
keywords: one, two
---
## Do now
1. Breathe.
"""


class ParseTests(unittest.TestCase):
    def test_parses_valid_card(self):
        card = parse_card(GOOD)
        self.assertEqual(card.id, "demo")
        self.assertEqual(card.keywords, ("one", "two"))
        self.assertFalse(card.reviewed)

    def test_rejects_missing_front_matter(self):
        with self.assertRaises(CardError):
            parse_card("just text")

    def test_rejects_bad_urgency_and_category(self):
        with self.assertRaises(CardError):
            parse_card(GOOD.replace("urgency: 3", "urgency: 9"))
        with self.assertRaises(CardError):
            parse_card(GOOD.replace("medical", "cooking"))

    def test_rejects_missing_field(self):
        with self.assertRaises(CardError):
            parse_card(GOOD.replace("title: Demo card\n", ""))


class KnowledgeBaseTests(unittest.TestCase):
    """Every shipped card must be well-formed, compact and actionable."""

    @classmethod
    def setUpClass(cls):
        cls.cards = load_cards()

    def test_ids_unique_and_nonempty_kb(self):
        ids = [c.id for c in self.cards]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 25)

    def test_every_card_has_do_now_and_escalate(self):
        for card in self.cards:
            self.assertIn("## Do now", card.body, card.id)
            self.assertIn("## Escalate", card.body, card.id)

    def test_cards_fit_small_model_context(self):
        for card in self.cards:
            self.assertLess(len(card.body), 2600, card.id + " is too long for a small model's context")

    def test_lifesaving_cards_have_avoid_list(self):
        for card in self.cards:
            if card.urgency == 5 and card.category == "medical":
                self.assertIn("## Avoid", card.body, card.id)

    def test_categories_valid(self):
        for card in self.cards:
            self.assertIn(card.category, CATEGORIES)


if __name__ == "__main__":
    unittest.main()
