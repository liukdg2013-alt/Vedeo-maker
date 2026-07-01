"""tests/test_query_synonyms.py — query_synonyms 单元测试."""
import unittest

from tools.query_synonyms import (
    STOP_WORDS,
    _simplify,
    _extract_core,
)


class TestSimplify(unittest.TestCase):
    def test_removes_adjectives(self):
        self.assertEqual(_simplify("haunted palace door close"),
                         "palace door close")

    def test_removes_multiple(self):
        self.assertEqual(_simplify("luxury bedroom morning"), "bedroom")

    def test_removes_slow_motion(self):
        self.assertEqual(_simplify("slow motion turn around"),
                         "turn around")

    def test_preserves_unknown(self):
        self.assertEqual(_simplify("palace"), "palace")

    def test_empty_after_simplify(self):
        # 删完剩空 → 返原 query (不返空字符串)
        self.assertEqual(_simplify("luxury"), "luxury")


class TestExtractCore(unittest.TestCase):
    def test_first_two_words(self):
        self.assertEqual(_extract_core("slow motion turn around"),
                         "slow turn")

    def test_three_words(self):
        self.assertEqual(_extract_core("family bowing respect"),
                         "family bowing")

    def test_single_word(self):
        self.assertEqual(_extract_core("palace"), "palace")


class TestStopWords(unittest.TestCase):
    def test_common_adjectives(self):
        self.assertIn("haunted", STOP_WORDS)
        self.assertIn("luxury", STOP_WORDS)
        self.assertIn("slow motion", STOP_WORDS)
        self.assertIn("ancient", STOP_WORDS)
        self.assertIn("cinematic", STOP_WORDS)


if __name__ == "__main__":
    unittest.main()
