import json
import unittest
from unittest.mock import MagicMock, patch

from backend import app as video_app


class VideoBrainModelFallbackTests(unittest.TestCase):
    def _response(self):
        response = MagicMock()
        response.read.return_value = json.dumps({
            "result": {
                "response": json.dumps({
                    "language": "bn",
                    "topic": "সমান অধিকার ও মর্যাদা",
                    "content_type": "inspirational",
                    "tone": "উৎসাহব্যঞ্জক",
                    "audience": "সাধারণ দর্শক",
                    "visual_style": "বাস্তবধর্মী",
                    "research_needed": False,
                    "research_queries": [],
                }, ensure_ascii=False)
            }
        }).encode("utf-8")
        response.__enter__.return_value = response
        response.__exit__.return_value = False
        return response

    @patch.dict("os.environ", {
        "CLOUDFLARE_ACCOUNT_ID": "test-account",
        "CLOUDFLARE_AI_API_TOKEN": "test-token",
        "CLOUDFLARE_AI_MODEL": "@cf/test/first-model",
    })
    @patch("backend.app.urllib.request.urlopen")
    def test_timeout_tries_next_configured_model(self, urlopen):
        urlopen.side_effect = [TimeoutError("model timed out"), self._response()]
        result = video_app._analyze_video_brief("মানুষের সমান অধিকার ও মর্যাদা জরুরি।")
        self.assertEqual(urlopen.call_count, 2)
        self.assertEqual(result["planning_status"], "ai_planned")
        self.assertEqual(result["content_type"], "inspirational")

    @patch.dict("os.environ", {
        "CLOUDFLARE_ACCOUNT_ID": "test-account",
        "CLOUDFLARE_AI_API_TOKEN": "test-token",
        "CLOUDFLARE_AI_MODEL": "@cf/test/first-model",
    })
    @patch("backend.app.urllib.request.urlopen", side_effect=TimeoutError("model timed out"))
    def test_all_timeouts_keep_safe_local_plan(self, urlopen):
        result = video_app._analyze_video_brief("বাংলা ভিডিওর বিষয়বস্তু।")
        self.assertEqual(urlopen.call_count, 3)
        self.assertEqual(result["planning_status"], "local_fallback")
        self.assertEqual(result["language"], "bn")


if __name__ == "__main__":
    unittest.main()
