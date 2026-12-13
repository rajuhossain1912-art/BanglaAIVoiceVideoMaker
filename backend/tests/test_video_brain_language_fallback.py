import unittest

from backend import app as video_app


class VideoBrainLanguageFallbackTests(unittest.TestCase):
    def test_bengali_script_overrides_unknown_ai_language(self):
        result = video_app._parse_video_brain_response(
            '{"language":"unknown","topic":"Equality for all","content_type":"other"}',
            "আমার নাম রাজু। আমি বাংলাদেশে বসবাস করি।",
        )
        self.assertEqual(result["language"], "bn")

    def test_mixed_script_overrides_unknown_ai_language(self):
        result = video_app._parse_video_brain_response(
            '{"language":"unknown","topic":"Technology","content_type":"other"}',
            "বাংলা ও English একসঙ্গে",
        )
        self.assertEqual(result["language"], "mixed")

    def test_valid_ai_language_is_preserved(self):
        result = video_app._parse_video_brain_response(
            '{"language":"en","topic":"Equality for all","content_type":"other"}',
            "বাংলা ও English একসঙ্গে",
        )
        self.assertEqual(result["language"], "en")

    def test_unknown_remains_when_script_has_no_letters(self):
        result = video_app._parse_video_brain_response(
            '{"language":"unknown","topic":"Symbols","content_type":"other"}',
            "12345 !!!",
        )
        self.assertEqual(result["language"], "unknown")


if __name__ == "__main__":
    unittest.main()
