"""Deterministic unit tests for bot.py (no LLM calls)."""
import unittest

import bot


class TestCapstoneBot(unittest.TestCase):
    def test_normalise_query_collapses_whitespace(self) -> None:
        self.assertEqual(bot.normalise_query("  How  do  I reload? "), "How do I reload?")

    def test_load_system_prompt_non_empty(self) -> None:
        prompt = bot.load_system_prompt()
        self.assertGreater(len(prompt), 10)

    def test_retrieve_runbooks_matches_payment_worker(self) -> None:
        docs = bot.retrieve_runbooks("How do I reload payment-worker?", top_k=1)
        self.assertEqual(len(docs), 1)
        self.assertEqual(docs[0]["source"], "payment-worker.md")

    def test_retrieve_runbooks_matches_postgres_disk(self) -> None:
        docs = bot.retrieve_runbooks("postgres disk hits 95% full", top_k=1)
        self.assertEqual(len(docs), 1)
        self.assertEqual(docs[0]["source"], "postgres-disk.md")


if __name__ == "__main__":
    unittest.main()
