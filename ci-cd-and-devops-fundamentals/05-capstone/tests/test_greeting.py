"""Tests for app/greeting.py (the same tests as in 04-deploy).

Run them from the 05-capstone folder, the same way the workflow's test job does:

    python -m unittest discover -s tests -v
"""

import tempfile
import unittest
from pathlib import Path

from app.greeting import MESSAGE_FILE, greeting


class GreetingTest(unittest.TestCase):
    def test_empty_file_fails(self):
        # An empty message must stop the pipeline, not ship a blank greeting.
        with tempfile.TemporaryDirectory() as folder:
            message_file = Path(folder) / "message.txt"
            message_file.write_text("\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                greeting(message_file)

    def test_shipped_message_is_one_line(self):
        # The real app/message.txt: one line of at most 80 characters. Your capstone change must keep it that way.
        text = greeting(MESSAGE_FILE)
        self.assertNotIn("\n", text)
        self.assertLessEqual(len(text), 80)

    def test_strips_spaces(self):
        with tempfile.TemporaryDirectory() as folder:
            message_file = Path(folder) / "message.txt"
            message_file.write_text("  Hello, tester  \n", encoding="utf-8")
            self.assertEqual(greeting(message_file), "Hello, tester")


if __name__ == "__main__":
    unittest.main()
