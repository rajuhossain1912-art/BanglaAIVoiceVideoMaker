import json
import os
import unittest
from unittest.mock import patch

from backend import app as video_app


class DualVoiceAssignmentTests(unittest.TestCase):
    def test_missing_ai_configuration_safely_keeps_voice_one(self):
        with patch.dict(os.environ, {}, clear=True):
            result = video_app._request_dual_voice_assignments([
                "তুমি কেমন আছ?", "আমি ভালো আছি।"
            ])
        self.assertEqual(result, [None, None])

    def test_ai_assigns_unnamed_question_and_answer_to_two_slots(self):
        model_reply = json.dumps([
            {"sentence": 1, "speaker_slot": "voice_1", "confidence": 0.96},
            {"sentence": 2, "speaker_slot": "voice_2", "confidence": 0.93},
        ])
        payload = {"result": {"response": model_reply}}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, limit):
                return json.dumps(payload).encode("utf-8")

        with (
            patch.dict(os.environ, {
                "CLOUDFLARE_ACCOUNT_ID": "test-account",
                "CLOUDFLARE_AI_API_TOKEN": "test-token",
            }, clear=True),
            patch.object(video_app.urllib.request, "urlopen", return_value=FakeResponse()),
        ):
            result = video_app._request_dual_voice_assignments([
                "তুমি কোথায় যাচ্ছ?", "আমি বাড়ি যাচ্ছি।"
            ])

        self.assertEqual(result, ["voice_1", "voice_2"])

    def test_ai_prompt_does_not_request_gender_classification(self):
        captured = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, limit):
                return json.dumps({"result": {"response": json.dumps([
                    {"sentence": 1, "speaker_slot": "voice_1", "confidence": 0.9}
                ])}}).encode("utf-8")

        def fake_urlopen(request, timeout):
            captured["body"] = json.loads(request.data.decode("utf-8"))
            return FakeResponse()

        with (
            patch.dict(os.environ, {
                "CLOUDFLARE_ACCOUNT_ID": "test-account",
                "CLOUDFLARE_AI_API_TOKEN": "test-token",
            }, clear=True),
            patch.object(video_app.urllib.request, "urlopen", side_effect=fake_urlopen),
        ):
            result = video_app._request_dual_voice_assignments(["কেমন আছেন?"])

        prompt = captured["body"]["messages"][1]["content"]
        self.assertIn("Do NOT classify or guess anyone's gender", prompt)
        self.assertIn("Names are optional", prompt)
        self.assertEqual(result, ["voice_1"])


    def test_monologue_can_be_kept_entirely_on_voice_one(self):
        model_reply = json.dumps([
            {"sentence": 1, "speaker_slot": "voice_1", "confidence": 0.98},
            {"sentence": 2, "speaker_slot": "voice_1", "confidence": 0.97},
        ])
        payload = {"result": {"response": model_reply}}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, limit):
                return json.dumps(payload).encode("utf-8")

        with (
            patch.dict(os.environ, {
                "CLOUDFLARE_ACCOUNT_ID": "test-account",
                "CLOUDFLARE_AI_API_TOKEN": "test-token",
            }, clear=True),
            patch.object(video_app.urllib.request, "urlopen", return_value=FakeResponse()),
        ):
            result = video_app._request_dual_voice_assignments([
                "আজ আমরা একটি গল্প শুনব।", "গল্পটি খুব সুন্দর।"
            ])

        self.assertEqual(result, ["voice_1", "voice_1"])

    def test_low_confidence_assignment_uses_safe_voice_one_fallback(self):
        model_reply = json.dumps([
            {"sentence": 1, "speaker_slot": "voice_2", "confidence": 0.42},
        ])
        payload = {"result": {"response": model_reply}}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, limit):
                return json.dumps(payload).encode("utf-8")

        with (
            patch.dict(os.environ, {
                "CLOUDFLARE_ACCOUNT_ID": "test-account",
                "CLOUDFLARE_AI_API_TOKEN": "test-token",
            }, clear=True),
            patch.object(video_app.urllib.request, "urlopen", return_value=FakeResponse()),
        ):
            result = video_app._request_dual_voice_assignments(["আমি নিশ্চিত নই।"])

        self.assertEqual(result, [None])


if __name__ == "__main__":
    unittest.main()
