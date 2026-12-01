import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wordpilot_engine import WordEngine


class WordEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = WordEngine()

    def test_english_prefix_completion(self):
        words = self.engine.suggestions("hel", "en", 5)
        self.assertIn("hello", words)
        self.assertLessEqual(len(words), 5)

    def test_greek_prefix_completion(self):
        words = self.engine.suggestions("κα", "el", 5)
        self.assertTrue(any(word.startswith("κα") for word in words))

    def test_personal_words_are_prioritized(self):
        words = self.engine.suggestions("wor", "en", 3, ["WordPilot", "World"])
        self.assertEqual(words[0], "WordPilot")

    def test_english_next_word_and_phrase_prediction(self):
        words = self.engine.next_predictions(["I"], "en", 8)
        self.assertIn("would like to", words)
        self.assertIn("think", words)

    def test_context_uses_recent_tokens(self):
        words = self.engine.next_predictions(["I", "am"], "en", 5)
        self.assertIn("looking for", words)
        self.assertNotIn("would like to", words)

    def test_greek_next_word_and_phrase_prediction(self):
        words = self.engine.next_predictions(["θέλω"], "el", 8)
        self.assertIn("να", words)
        self.assertIn("να φτιάξω", words)

    def test_greek_multiword_context(self):
        words = self.engine.next_predictions(["θέλω", "να"], "el", 8)
        self.assertIn("δοκιμάσω", words)

    def test_prediction_count_is_respected(self):
        words = self.engine.next_predictions(["I"], "en", 3)
        self.assertEqual(len(words), 3)


if __name__ == "__main__":
    unittest.main()

class ContinuousCompletionTests(unittest.TestCase):
    def test_from_first_letter_to_last(self):
        engine = WordEngine()
        for language, word in (("en", "hello"), ("el", "καλύτερα")):
            for n in range(1, len(word)):
                choices = engine.suggestions(word[:n], language, 300)
                self.assertIn(word, choices, (language, n))
            self.assertNotIn(word, engine.suggestions(word, language, 300))

    def test_no_duplicate_words(self):
        engine = WordEngine()
        for language, prefix in (("en", "a"), ("el", "κ")):
            words = engine.suggestions(prefix, language, 8)
            self.assertEqual(len(words), len(set(w.casefold() for w in words)))
