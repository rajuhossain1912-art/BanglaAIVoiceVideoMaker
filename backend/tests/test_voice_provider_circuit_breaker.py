import tempfile
import time
import unittest
from pathlib import Path

from backend import app as video_app


class VoiceProviderCircuitBreakerTests(unittest.TestCase):
    def test_failed_space_is_not_retried_for_later_chunks_in_same_job(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            reference = folder / "reference.wav"
            reference.write_bytes(b"synthetic test audio" * 10)
            failed_spaces = set()
            calls = []

            def broken_provider(script, normalized, space, timeout_seconds=45.0):
                calls.append((script, space))
                raise RuntimeError("provider API contract changed")

            with self.assertRaisesRegex(RuntimeError, "All configured free voice-clone Spaces failed"):
                video_app._clone_with_provider_fallback(
                    "প্রথম অংশ", reference, ["example/broken-space"], broken_provider,
                    "bn", folder, "first", deadline=time.monotonic() + 20,
                    failed_spaces=failed_spaces,
                )

            self.assertEqual(failed_spaces, {"example/broken-space"})
            self.assertEqual(len(calls), 1)

            with self.assertRaisesRegex(RuntimeError, "skipped after an earlier failure"):
                video_app._clone_with_provider_fallback(
                    "দ্বিতীয় অংশ", reference, ["example/broken-space"], broken_provider,
                    "bn", folder, "second", deadline=time.monotonic() + 20,
                    failed_spaces=failed_spaces,
                )

            # The second chunk must not wait on the same known-broken endpoint.
            self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
