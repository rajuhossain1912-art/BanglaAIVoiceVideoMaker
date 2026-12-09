import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from backend import app as video_app


class MoondreamWorkersAIRequestTests(unittest.TestCase):
    def test_daily_quota_detection_requires_explicit_daily_allocation_message(self):
        self.assertTrue(video_app._is_cloudflare_daily_ai_quota_exhausted(
            '{"error":"You have used up your daily free allocation of neurons"}'
        ))
        self.assertTrue(video_app._is_cloudflare_daily_ai_quota_exhausted(
            "Daily quota exceeded for this account"
        ))
        self.assertFalse(video_app._is_cloudflare_daily_ai_quota_exhausted(
            "Too many requests; please retry after 60 seconds"
        ))
        self.assertFalse(video_app._is_cloudflare_daily_ai_quota_exhausted(
            "HTTP 429 rate limit"
        ))

    def test_retry_after_is_bounded(self):
        self.assertEqual(video_app._image_review_retry_after_seconds({"Retry-After": "90"}), 90)
        self.assertEqual(video_app._image_review_retry_after_seconds({"Retry-After": "2"}), 30)
        self.assertEqual(video_app._image_review_retry_after_seconds({"Retry-After": "9999"}), 300)
        self.assertEqual(video_app._image_review_retry_after_seconds({}), 60)

    def test_query_uses_documented_workers_ai_parameters(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "scene.png"
            Image.new("RGB", (64, 64), "white").save(image_path)
            captured = {}

            class FakeResponse(io.BytesIO):
                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            def fake_urlopen(request, timeout=25):
                captured.update(json.loads(request.data.decode("utf-8")))
                return FakeResponse(json.dumps({
                    "success": True,
                    "result": {
                        "answer": json.dumps({
                            "match": True,
                            "confidence": 0.91,
                            "description": "A student reading a book at a desk",
                            "reason": "The visible study scene matches the narration",
                        })
                    },
                }).encode("utf-8"))

            with (
                patch.dict("os.environ", {
                    "CLOUDFLARE_ACCOUNT_ID": "test-account",
                    "CLOUDFLARE_AI_API_TOKEN": "test-token",
                    "CLOUDFLARE_VISION_REVIEW_MODEL": "@cf/moondream/moondream3.1-9B-A2B",
                }),
                patch.object(video_app.urllib.request, "urlopen", side_effect=fake_urlopen),
                # This test verifies the Workers AI request contract. Keep its
                # evidence fixture aligned with the mocked model caption;
                # narration-to-prompt concept selection has separate coverage.
                patch.object(
                    video_app,
                    "_english_visual_prompt",
                    return_value="A student reading a book at a desk",
                ),
            ):
                result = video_app._review_generated_image_against_scene(
                    image_path,
                    "একজন শিক্ষার্থী বই পড়ছে",
                    "A student reading a book at a desk",
                )

            self.assertTrue(result["match"])
            self.assertAlmostEqual(result["confidence"], 0.91)
            self.assertEqual(
                set(captured),
                {"task", "image", "question", "stream", "reasoning", "temperature", "top_p", "max_tokens"},
            )
            self.assertEqual(captured["task"], "query")
            self.assertTrue(captured["image"].startswith("data:image/jpeg;base64,"))
            self.assertIs(captured["stream"], False)
            self.assertIs(captured["reasoning"], False)


if __name__ == "__main__":
    unittest.main()
