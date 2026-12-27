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

    def test_tfidf_channel_matches_hinglish_variants(self):
        # TF-IDF must use phonetic-normalized tokens: a spelling-variant query
        # gets a non-zero cosine, not just a BM25 hit.
        engine = ScriptBridge()
        engine.add_document("x", "छुट्टी", "मुझे कल छुट्टी चाहिए।")
        ranked = engine.search("chuti chahiye")
        self.assertGreater(ranked[0]["cosine"], 0)

    def test_owner_isolation(self):
        engine = build_demo()  # shared sample corpus
        engine.add_document("mine", "गुप्त नोट", "मेरा गुप्त कोड शब्द ज़ेबरा है।",
                            owner="a@example.com")
        mine = engine.answer("gupt code shabd kya hai?", owner="a@example.com")
        self.assertFalse(mine["abstained"])
        self.assertIn("ज़ेबरा", mine["answer"])
        theirs = engine.answer("gupt code shabd kya hai?", owner="b@example.com")
        self.assertNotIn("ज़ेबरा", theirs["answer"] or "")
        self.assertTrue(all(r["chunk"].owner != "a@example.com"
                            for r in theirs["ranked"]))
        # Sample corpus stays visible to every owner.
        sample = engine.answer("Bharat ki rajdhani kya hai?", owner="b@example.com")
        self.assertIn("दिल्ली", sample["answer"])
        self.assertEqual(engine.document_count("a@example.com"), 1)
        self.assertLess(engine.visible_chunk_count("b@example.com"),
                        engine.visible_chunk_count("a@example.com"))

    def test_add_document(self):
        engine = ScriptBridge()
        count = engine.add_document("x", "परीक्षण", "यह एक परीक्षण दस्तावेज़ है।")
        self.assertGreaterEqual(count, 1)
        self.assertEqual(len(engine.search("parikshan")), 1)


if __name__ == "__main__":
    unittest.main()
