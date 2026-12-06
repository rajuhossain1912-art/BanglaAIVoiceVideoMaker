import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend import app as video_app
from backend.voice_catalog import VOICE_CATALOG, synthesize_voice_preview_bytes


class VoicePreviewTests(unittest.TestCase):
    def test_catalog_contains_only_expected_gendered_neural_voices(self):
        self.assertEqual(len(VOICE_CATALOG), 6)
        self.assertEqual(VOICE_CATALOG["bn-BD-PradeepNeural"]["gender"], "male")
        self.assertEqual(VOICE_CATALOG["bn-BD-NabanitaNeural"]["gender"], "female")
        self.assertEqual(VOICE_CATALOG["en-US-GuyNeural"]["gender"], "male")
        self.assertEqual(VOICE_CATALOG["en-US-JennyNeural"]["gender"], "female")

    def test_preview_uses_exact_requested_voice_and_fixed_sample(self):
        calls = []

        class FakeCommunicate:
            def __init__(self, text, voice, **kwargs):
                calls.append((text, voice, kwargs))

            async def save(self, path):
                Path(path).write_bytes(b"fake-mp3-audio" * 20)

        with patch.dict("sys.modules", {"edge_tts": SimpleNamespace(Communicate=FakeCommunicate)}):
            audio = asyncio.run(synthesize_voice_preview_bytes("bn-BD-PradeepNeural"))

        self.assertGreater(len(audio), 100)
        self.assertEqual(calls[0][1], "bn-BD-PradeepNeural")
        self.assertIn("কণ্ঠ পরীক্ষার নমুনা", calls[0][0])
        self.assertEqual(calls[0][2], {"rate": "+0%", "pitch": "+0Hz"})

    def test_unknown_voice_is_rejected_before_provider_call(self):
        with self.assertRaisesRegex(ValueError, "Unsupported voice"):
            asyncio.run(synthesize_voice_preview_bytes("../../etc/passwd"))

    def test_endpoint_rejects_unknown_voice_and_returns_mp3(self):
        import asyncio
        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as caught:
            asyncio.run(video_app.voice_preview("not-a-voice"))
        self.assertEqual(caught.exception.status_code, 400)

        with patch.object(video_app, "synthesize_voice_preview_bytes", return_value=b"mp3" * 50):
            response = asyncio.run(video_app.voice_preview("bn-BD-PradeepNeural"))
        self.assertEqual(response.media_type, "audio/mpeg")
        self.assertEqual(response.body, b"mp3" * 50)
        self.assertEqual(response.headers["cache-control"], "no-store")


if __name__ == "__main__":
    unittest.main()
