import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend import app as video_app


class AutomaticVoiceFallbackTests(unittest.TestCase):
    def test_edge_voice_order_prioritizes_bangladeshi_bengali(self):
        self.assertEqual(
            video_app._edge_tts_voice_candidates("bn"),
            [
                "bn-BD-PradeepNeural",
                "bn-IN-BashkarNeural",
                "bn-IN-TanishaaNeural",
                "bn-BD-NabanitaNeural",
            ],
        )
        self.assertEqual(
            video_app._edge_tts_voice_candidates("en"),
            ["en-US-GuyNeural", "en-US-JennyNeural"],
        )

    def test_google_failure_uses_edge_neural_voice(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            selected = []

            class FakeCommunicate:
                def __init__(self, text, voice):
                    selected.append((text, voice))

                async def save(self, path):
                    Path(path).write_bytes(b"edge-generated-mp3" * 20)

            fake_edge = SimpleNamespace(Communicate=FakeCommunicate)
            fake_gtts = SimpleNamespace(
                gTTS=lambda **kwargs: SimpleNamespace(
                    save=lambda path: (_ for _ in ()).throw(RuntimeError("Google unavailable"))
                )
            )

            def fake_run(command, timeout=240):
                if command[0] == "ffmpeg":
                    Path(command[-1]).write_bytes(b"normalized-edge-wav" * 20)
                else:
                    raise AssertionError("eSpeak must not run when Edge succeeds")
                return b""

            with (
                patch.dict("sys.modules", {"edge_tts": fake_edge, "gtts": fake_gtts}),
                patch.object(video_app, "run", side_effect=fake_run),
            ):
                output = video_app.synthesize_mixed_speech("বাংলা পরীক্ষা", folder)

            self.assertTrue(output.exists())
            self.assertEqual(selected, [("বাংলা পরীক্ষা", "bn-BD-PradeepNeural")])

    def test_edge_failure_does_not_fall_back_to_unclear_espeak_voice(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)

            class BrokenCommunicate:
                def __init__(self, text, voice):
                    pass

                async def save(self, path):
                    raise RuntimeError("Edge endpoint unavailable")

            fake_edge = SimpleNamespace(Communicate=BrokenCommunicate)
            fake_gtts = SimpleNamespace(
                gTTS=lambda **kwargs: SimpleNamespace(
                    save=lambda path: (_ for _ in ()).throw(RuntimeError("Google unavailable"))
                )
            )

            def fake_run(command, timeout=240):
                if command[0] == "espeak-ng":
                    raise AssertionError("eSpeak NG must never be used as a voice fallback")
                if command[0] == "ffmpeg":
                    raise AssertionError("No conversion should run after Edge request failure")
                return b""

            with (
                patch.dict("sys.modules", {"edge_tts": fake_edge, "gtts": fake_gtts}),
                patch.object(video_app, "run", side_effect=fake_run),
            ):
                with self.assertRaisesRegex(RuntimeError, "পরিষ্কার স্বয়ংক্রিয় কণ্ঠ তৈরি করা যায়নি"):
                    video_app.synthesize_mixed_speech("বাংলা পরীক্ষা", folder)

    def test_health_does_not_require_local_espeak_binary(self):
        available = {"ffmpeg": "/usr/bin/ffmpeg", "ffprobe": "/usr/bin/ffprobe"}
        with patch.object(video_app.shutil, "which", side_effect=lambda name: available.get(name)):
            result = video_app.health()
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["tools"], {"ffmpeg": True, "ffprobe": True})


if __name__ == "__main__":
    unittest.main()
