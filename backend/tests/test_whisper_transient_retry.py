import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from backend import app as video_app


class WhisperTransientRetryTests(unittest.TestCase):
    def _prepare_audio(self, folder):
        audio = folder / "voice.wav"
        audio.write_bytes(b"source audio")

        def fake_run(command, timeout=240):
            output_pattern = Path(command[-1])
            output_pattern.parent.mkdir(parents=True, exist_ok=True)
            (output_pattern.parent / "speech-0000.mp3").write_bytes(b"audio chunk")
            return b""

        return audio, fake_run

    def test_whisper_retries_once_after_transient_network_error(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            audio, fake_run = self._prepare_audio(folder)
            calls = {"count": 0}

            class FakeResponse(io.BytesIO):
                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            def fake_urlopen(request, timeout=55):
                calls["count"] += 1
                if calls["count"] == 1:
                    raise urllib.error.URLError("temporary network interruption")
                return FakeResponse(json.dumps({
                    "result": {"text": "আমি আজ কথা বলছি"}
                }).encode("utf-8"))

            with (
                patch.dict("os.environ", {
                    "CLOUDFLARE_ACCOUNT_ID": "test-account",
                    "CLOUDFLARE_AI_API_TOKEN": "test-token",
                }),
                patch.object(video_app, "run", side_effect=fake_run),
                patch.object(video_app.urllib.request, "urlopen", side_effect=fake_urlopen),
                patch.object(video_app.time, "sleep"),
            ):
                result = video_app.transcribe_uploaded_audio(
                    audio, folder, return_details=True, language_hint="bn"
                )

            self.assertEqual(calls["count"], 2)
            self.assertEqual(result["text"], "আমি আজ কথা বলছি")

    def test_whisper_retries_once_after_transient_http_503(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            audio, fake_run = self._prepare_audio(folder)
            calls = {"count": 0}

            class FakeResponse(io.BytesIO):
                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            def fake_urlopen(request, timeout=55):
                calls["count"] += 1
                if calls["count"] == 1:
                    raise urllib.error.HTTPError(
                        request.full_url, 503, "service unavailable", None,
                        io.BytesIO(b'{"errors":[{"message":"temporary failure"}]}'),
                    )
                return FakeResponse(json.dumps({
                    "result": {"text": "সাময়িক ত্রুটির পর কাজ হয়েছে"}
                }).encode("utf-8"))

            with (
                patch.dict("os.environ", {
                    "CLOUDFLARE_ACCOUNT_ID": "test-account",
                    "CLOUDFLARE_AI_API_TOKEN": "test-token",
                }),
                patch.object(video_app, "run", side_effect=fake_run),
                patch.object(video_app.urllib.request, "urlopen", side_effect=fake_urlopen),
                patch.object(video_app.time, "sleep"),
            ):
                result = video_app.transcribe_uploaded_audio(
                    audio, folder, return_details=True, language_hint="bn"
                )

            self.assertEqual(calls["count"], 2)
            self.assertEqual(result["text"], "সাময়িক ত্রুটির পর কাজ হয়েছে")

    def test_whisper_does_not_retry_authentication_failures(self):
        for status in (401, 403):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as temp_dir:
                folder = Path(temp_dir)
                audio, fake_run = self._prepare_audio(folder)
                calls = {"count": 0}

                def fake_urlopen(request, timeout=55):
                    calls["count"] += 1
                    raise urllib.error.HTTPError(
                        request.full_url, status, "not authorized", None,
                        io.BytesIO(b'{"errors":[{"message":"authentication failed"}]}'),
                    )

                with (
                    patch.dict("os.environ", {
                        "CLOUDFLARE_ACCOUNT_ID": "test-account",
                        "CLOUDFLARE_AI_API_TOKEN": "test-token",
                    }),
                    patch.object(video_app, "run", side_effect=fake_run),
                    patch.object(video_app.urllib.request, "urlopen", side_effect=fake_urlopen),
                    patch.object(video_app.time, "sleep"),
                ):
                    with self.assertRaisesRegex(RuntimeError, "অনুমতি দেয়নি"):
                        video_app.transcribe_uploaded_audio(audio, folder)

                self.assertEqual(calls["count"], 1)

    def test_whisper_does_not_retry_rate_limit_or_daily_quota_responses(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            audio, fake_run = self._prepare_audio(folder)
            calls = {"count": 0}

            def fake_urlopen(request, timeout=55):
                calls["count"] += 1
                raise urllib.error.HTTPError(
                    request.full_url, 429, "rate limited", None,
                    io.BytesIO(b'{"errors":[{"message":"rate limited"}]}'),
                )

            with (
                patch.dict("os.environ", {
                    "CLOUDFLARE_ACCOUNT_ID": "test-account",
                    "CLOUDFLARE_AI_API_TOKEN": "test-token",
                }),
                patch.object(video_app, "run", side_effect=fake_run),
                patch.object(video_app.urllib.request, "urlopen", side_effect=fake_urlopen),
                patch.object(video_app.time, "sleep"),
            ):
                with self.assertRaisesRegex(RuntimeError, "বিনামূল্যের সীমা"):
                    video_app.transcribe_uploaded_audio(audio, folder)

            self.assertEqual(calls["count"], 1)


if __name__ == "__main__":
    unittest.main()
