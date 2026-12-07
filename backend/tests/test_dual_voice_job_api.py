import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from backend import app as video_app


class DualVoiceJobApiTests(unittest.TestCase):
    def test_dual_job_accepts_two_independently_selected_same_gender_voices(self):
        captured = {}

        class FakeThread:
            def __init__(self, target, args, daemon):
                captured["target"] = target
                captured["args"] = args
                captured["daemon"] = daemon

            def start(self):
                captured["started"] = True

        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(video_app, "WORK_DIR", Path(temp_dir)),
                patch.object(video_app, "_cleanup_expired_jobs"),
                patch.object(video_app.threading, "Thread", FakeThread),
                patch.dict(video_app.JOBS, {}, clear=True),
            ):
                result = asyncio.run(
                    video_app.create_job(
                        script="প্রথম বক্তা বলল। দ্বিতীয় বক্তা উত্তর দিল।",
                        mode="auto",
                        audio=None,
                        voice_mode="dual",
                        male_voice="bn-BD-PradeepNeural",
                        female_voice="bn-BD-NabanitaNeural",
                        voice_1_voice="bn-IN-BashkarNeural",
                        voice_2_voice="bn-BD-PradeepNeural",
                        caption_offset=0.0,
                        scene_interval=3,
                    )
                )

        self.assertEqual(result["status"], "queued")
        self.assertTrue(captured["started"])
        self.assertIs(captured["target"], video_app.render)
        self.assertEqual(captured["args"][6], "dual")
        self.assertEqual(captured["args"][9], "bn-IN-BashkarNeural")
        self.assertEqual(captured["args"][10], "bn-BD-PradeepNeural")
        self.assertTrue(captured["daemon"])

    def test_dual_job_rejects_unknown_slot_voice_before_queueing(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(video_app, "WORK_DIR", Path(temp_dir)),
                patch.object(video_app, "_cleanup_expired_jobs"),
                patch.dict(video_app.JOBS, {}, clear=True),
            ):
                with self.assertRaises(HTTPException) as caught:
                    asyncio.run(
                        video_app.create_job(
                            script="পরীক্ষামূলক লেখা",
                            mode="auto",
                            voice_mode="dual",
                            male_voice="bn-BD-PradeepNeural",
                            female_voice="bn-BD-NabanitaNeural",
                            voice_1_voice="bn-IN-BashkarNeural",
                            voice_2_voice="unknown-voice",
                            caption_offset=0.0,
                            scene_interval=3,
                        )
                    )

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(video_app.JOBS, {})


if __name__ == "__main__":
    unittest.main()
