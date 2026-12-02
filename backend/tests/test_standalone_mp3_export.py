import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from backend import app as video_app


class StandaloneMp3ExportTests(unittest.TestCase):
    def test_empty_text_is_rejected(self):
        with self.assertRaises(HTTPException) as caught:
            video_app.create_tts_mp3("")
        self.assertEqual(caught.exception.status_code, 400)

    def test_text_is_converted_to_mp3_response(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            export_dir = Path(temp_dir)
            source = export_dir / "voice.wav"
            source.write_bytes(b"normalized-wave" * 20)

            def fake_run(command, timeout=240):
                self.assertIn("libmp3lame", command)
                Path(command[-1]).write_bytes(b"mp3-audio-data" * 20)
                return b""

            with (
                patch.object(video_app.tempfile, "mkdtemp", return_value=str(export_dir)),
                patch.object(video_app, "synthesize_mixed_speech", return_value=source),
                patch.object(video_app, "run", side_effect=fake_run),
            ):
                response = video_app.create_tts_mp3("বাংলা এবং English text")

            self.assertEqual(response.media_type, "audio/mpeg")
            self.assertEqual(response.filename, "BanglaAI-voice.mp3")
            self.assertTrue(Path(response.path).exists())


if __name__ == "__main__":
    unittest.main()
