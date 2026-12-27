import unittest

from scriptbridge import ScriptBridge, phonetic_collapse, tokenize, transliterate
from scriptbridge.cli import build_demo


class TestPhonetics(unittest.TestCase):
    def test_spelling_variants_collapse(self):
        self.assertEqual(phonetic_collapse("chhutti"), phonetic_collapse("chuti"))
        self.assertEqual(phonetic_collapse("phool"), phonetic_collapse("fool"))
        self.assertEqual(phonetic_collapse("vidya"), phonetic_collapse("widya"))

    def test_transliteration(self):
        self.assertIn("bhaarat", transliterate("भारत"))
        self.assertIn("gangaa", transliterate("गंगा"))

    def test_tokenize_hinglish_matches_devanagari(self):
        hindi = set(tokenize("भारत की राजधानी"))
        hinglish = set(tokenize("Bharat ki rajdhani"))
        self.assertTrue(hindi & hinglish)


class TestRetrieval(unittest.TestCase):
    def setUp(self):
        self.engine = build_demo()

    def test_hinglish_query(self):
        result = self.engine.answer("Bharat ki rajdhani kya hai?")
        self.assertFalse(result["abstained"])
        self.assertIn("दिल्ली", result["answer"])
        self.assertTrue(result["citation"]["verified"])

    def test_devanagari_query(self):
        result = self.engine.answer("गंगा नदी के बारे में बताओ")
        self.assertFalse(result["abstained"])
        self.assertIn("गंगा", result["answer"])

    def test_spelling_variant_query(self):
        result = self.engine.answer("Chandrayan landing kab hui thi?")
        self.assertFalse(result["abstained"])
        self.assertIn("चंद्रयान", result["answer"])

    def test_abstains_on_unknown(self):
        result = self.engine.answer("Bitcoin ka price kya hai aaj?")
        self.assertTrue(result["abstained"])

    def test_empty_engine_abstains(self):
        self.assertTrue(ScriptBridge().answer("kuch bhi")["abstained"])

    def test_add_document(self):
        engine = ScriptBridge()
        count = engine.add_document("x", "परीक्षण", "यह एक परीक्षण दस्तावेज़ है।")
        self.assertGreaterEqual(count, 1)
        self.assertEqual(len(engine.search("parikshan")), 1)


if __name__ == "__main__":
    unittest.main()
