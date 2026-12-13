import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from ellma.brain import Brain
from ellma.llm import LLMClient, LLMConfig, LLMError


class FakeLLM:
    """Stands in for a local model; records the prompt it was given."""

    def __init__(self, reply="1. Press on the wound.", fail=False):
        self.reply, self.fail, self.seen = reply, fail, None

    def complete(self, messages):
        self.seen = messages
        if self.fail:
            raise LLMError("model is asleep")
        return self.reply

    def stream(self, messages):
        self.seen = messages
        if self.fail:
            raise LLMError("model is asleep")
        for word in self.reply.split(" "):
            yield word + " "


class BrainTests(unittest.TestCase):
    def test_cards_only_mode(self):
        answer = Brain(llm=None).ask("my friend is bleeding heavily")
        self.assertEqual(answer.mode, "cards")
        self.assertEqual(answer.cards[0].id, "severe-bleeding")
        self.assertEqual(answer.assessment.level, "critical")

    def test_llm_prompt_is_grounded_in_retrieved_cards(self):
        llm = FakeLLM()
        answer = Brain(llm=llm).ask("blood won't stop from his arm")
        self.assertEqual(answer.mode, "llm")
        system = llm.seen[0]["content"]
        self.assertIn("REFERENCE CARDS", system)
        self.assertIn("Never say you don't know", system)
        self.assertIn("SURVIVAL LADDER", system)
        self.assertIn("CARD [severe-bleeding]", system)
        self.assertEqual(llm.seen[-1], {"role": "user", "content": "blood won't stop from his arm"})

    def test_streaming_calls_back_per_token(self):
        tokens = []
        answer = Brain(llm=FakeLLM("a b c")).ask("snake bite", on_token=tokens.append)
        self.assertEqual("".join(tokens).strip(), "a b c")
        self.assertEqual(answer.text, "a b c")

    def test_banner_callback_fires_before_the_model_runs(self):
        order = []
        llm = FakeLLM()
        original = llm.complete
        llm.complete = lambda m: (order.append("llm"), original(m))[1]
        Brain(llm=llm).ask("he is choking", on_retrieved=lambda a: order.append("banner"))
        self.assertEqual(order, ["banner", "llm"])

    def test_graceful_degradation_when_model_fails(self):
        answer = Brain(llm=FakeLLM(fail=True)).ask("snake bit my friend")
        self.assertEqual(answer.mode, "cards")
        self.assertIn("asleep", answer.llm_error)
        self.assertEqual(answer.cards[0].id, "snakebite")

    def test_never_a_dead_end(self):
        """Any input, even gibberish, must still produce a survival plan."""
        for text in ("trapped in a lift during a blackout", "asdf qwerty", "what do I do"):
            answer = Brain(llm=None).retrieve(text)
            self.assertTrue(answer.cards, text)
            self.assertIn("any-emergency", [c.id for c in answer.cards], text)

    def test_framework_mode_when_no_exact_card(self):
        answer = Brain(llm=None).retrieve("asdf qwerty")
        self.assertTrue(answer.framework_mode)
        self.assertEqual([c.id for c in answer.cards], ["any-emergency", "stop-think-observe-plan", "rule-of-3s"])

    def test_llm_gets_the_survival_ladder_when_no_exact_card(self):
        llm = FakeLLM()
        Brain(llm=llm).ask("asdf qwerty")
        self.assertIn("CARD [any-emergency]", llm.seen[0]["content"])

    def test_short_followup_reuses_previous_topic(self):
        brain = Brain(llm=None)
        brain.ask("a snake bit my friend")
        follow = brain.retrieve("it was on his leg")
        self.assertEqual(follow.cards[0].id, "snakebite")

    def test_followup_keeps_the_life_threat_context(self):
        brain = Brain(llm=None)
        brain.ask("he is unconscious and bleeding heavily")
        follow = brain.retrieve("what if it is his arm")
        self.assertEqual(follow.assessment.level, "critical")
        self.assertEqual(follow.cards[0].id, "severe-bleeding")

    def test_history_is_bounded(self):
        brain = Brain(llm=None, max_turns=2)
        for _ in range(6):
            brain.ask("I am lost")
        self.assertLessEqual(len(brain.history), 4)


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"data": []}')

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).last_request = body
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for piece in ("Press ", "hard."):
                chunk = {"choices": [{"delta": {"content": piece}}]}
                self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
            self.wfile.write(b"data: [DONE]\n\n")
        else:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"choices": [{"message": {"content": " Press hard. "}}]}).encode())


class LLMClientTests(unittest.TestCase):
    """Exercises the real HTTP client against a local OpenAI-compatible stub."""

    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), _Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.client = LLMClient(LLMConfig(base_url="http://127.0.0.1:{0}/v1".format(cls.server.server_port), model="stub", timeout=5))

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_is_available(self):
        self.assertTrue(self.client.is_available())

    def test_complete(self):
        self.assertEqual(self.client.complete([{"role": "user", "content": "hi"}]), "Press hard.")
        self.assertEqual(_Handler.last_request["model"], "stub")
        self.assertLessEqual(_Handler.last_request["temperature"], 0.3)

    def test_stream(self):
        self.assertEqual("".join(self.client.stream([{"role": "user", "content": "hi"}])), "Press hard.")

    def test_unreachable_server_raises_llm_error(self):
        dead = LLMClient(LLMConfig(base_url="http://127.0.0.1:9/v1", timeout=1))
        self.assertFalse(dead.is_available(timeout=0.5))
        with self.assertRaises(LLMError):
            dead.complete([{"role": "user", "content": "hi"}])


if __name__ == "__main__":
    unittest.main()
