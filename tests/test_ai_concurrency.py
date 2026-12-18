"""Independent Ask Rive turns can overlap. Each turn has one model answer."""

import threading
import unittest
from concurrent.futures import Future, ThreadPoolExecutor
from unittest.mock import patch

import run
from app import assistant


class AIConcurrency(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run.management_report(run.fresh())

    def setUp(self):
        self.slots = threading.BoundedSemaphore(3)
        self.early = []

    def ask(self, question, **options):
        data = {"question": question, "lang": "en", "rev": 0, "analyze": True, **options}
        return assistant.answer(
            self.report, data, slots=self.slots, workspace="fixture", on_ledger=self.early.append
        )

    def test_three_concurrent_turns_keep_their_own_intent_and_annotations(self):
        prompts = {
            "LBP-09?": ("What would you like to inspect for LBP-09? [LBP-09]", "LBP-09"),
            "Show me LBP-09’s chat history": (
                "Open the private conversation here [chat-LBP-09].", "chat-LBP-09",
            ),
            "How much does LBP-09 owe?": (
                "LBP-09 owes {{LBP-09.balance}} FCFA.", "LBP-09",
            ),
        }
        entered = {q: threading.Event() for q in prompts}
        release = {q: threading.Event() for q in prompts}

        def generate(payload, tokens, *, model, reasoning, **kwargs):
            q = payload["question"]
            entered[q].set()
            self.assertTrue(release[q].wait(6))
            return {"answer": prompts[q][0], "links": [], "model": model, "reasoning": reasoning}

        with (
            patch.object(assistant, "generate", side_effect=generate) as model,
            ThreadPoolExecutor(max_workers=3) as pool,
        ):
            requests = {q: pool.submit(self.ask,q) for q in prompts}
            try:
                for event in entered.values():
                    self.assertTrue(event.wait(5))
                self.assertEqual(self.early, [])
                self.assertEqual(model.call_count, 3)
                self.assertFalse(any(job.done() for job in requests.values()))
                with self.assertRaises(assistant.Failure) as full:
                    self.ask("Who owes us?")
                self.assertEqual(full.exception.code,"busy")
                for q in reversed(prompts):
                    release[q].set()
                    result = requests[q].result(timeout=4)
                    self.assertEqual(result["model"], assistant.MODEL)
                    self.assertIn(prompts[q][1], result["citations"])
                    self.assertEqual("85,000 FCFA" in result["answer"],"owe" in q)
                    for key in ("ledger","parallel","directEvidence"):
                        self.assertNotIn(key,result)
            finally:
                for event in release.values():
                    event.set()
            self.assertEqual(model.call_count, 3)
            self.assertEqual(self.early, [])

    def test_model_and_reasoning_cannot_be_changed_by_a_parallel_client(self):
        with patch.object(assistant,"generate",side_effect=AssertionError):
            for override in ({"model":"gpt-6.2-sol"},{"reasoning":"max"}):
                with self.assertRaises(assistant.Failure) as error:
                    self.ask("How much does LBP-09 owe?", **override)
                self.assertEqual(error.exception.code,"invalid")
        self.assertEqual(self.early,[])

    def test_failed_shared_request_delivers_only_error_and_can_be_retried(self):
        entered, joined, release = (threading.Event() for _ in range(3))

        class ObservedJob(Future):
            def result(self, timeout=None):
                joined.set()
                return super().result(timeout=5)

        def unavailable(*args,**kwargs):
            entered.set()
            self.assertTrue(release.wait(5))
            raise assistant.Failure("capacity",429)

        self.slots = threading.BoundedSemaphore(1)
        q = "How much does LBP-09 owe?"
        with (
            patch.object(assistant, "Future", ObservedJob),
            patch.object(assistant,"generate",side_effect=unavailable) as model,
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            try:
                original = pool.submit(self.ask, q)
                self.assertTrue(entered.wait(5))
                duplicate = pool.submit(self.ask, q)
                self.assertTrue(joined.wait(5))
            finally:
                release.set()
            for job in (original, duplicate):
                with self.assertRaises(assistant.Failure) as failure:
                    job.result(timeout=5)
                self.assertEqual(failure.exception.code,"capacity")
            model.assert_called_once()
            self.assertEqual(self.early,[])
            model.side_effect = None
            model.return_value = {
                "answer": "LBP-09 still owes {{LBP-09.balance}} FCFA.", "links": [],
                "model": assistant.MODEL, "reasoning": assistant.REASONING,
            }
            reply = self.ask(q)
            self.assertIn("85,000 FCFA",reply["answer"])
            self.assertNotIn("ledger",reply)
            self.assertEqual(model.call_count,2)
            self.assertEqual(self.early,[])
