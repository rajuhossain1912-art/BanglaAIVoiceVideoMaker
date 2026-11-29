import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from backend import app as video_app


class MayaVoiceCloneAdapterTests(unittest.TestCase):
    def test_maya_adapter_prepares_reference_and_normalizes_audio_url(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            normalized = folder / "normalized.wav"
            normalized.write_bytes(b"normalized reference audio" * 10)

            fake_client = Mock()
            fake_client.src = "https://maya-research-maya2-native-studio.hf.space"
            handle_file = Mock(return_value={"path": "private-reference.wav"})
            fake_gradio = SimpleNamespace(handle_file=handle_file)
            generated = {
                "audio_url": "https://maya.example/generated.wav",
                "duration": 2.4,
            }

            with (
                patch.dict("sys.modules", {"gradio_client": fake_gradio}),
                patch.object(video_app, "run") as run_command,
                patch.object(video_app, "duration_of", return_value=5.0),
                patch.object(video_app, "transcribe_uploaded_audio", return_value="এটি আমার নমুনা কণ্ঠের লেখা।") as transcribe,
                patch.object(video_app, "_make_voice_gradio_client", return_value=fake_client) as make_client,
                patch.object(video_app, "_gradio_predict_with_timeout", return_value=generated) as predict,
            ):
                def create_reference(command, timeout=240):
                    Path(command[-1]).write_bytes(b"prepared wav audio" * 10)
                    return b""
                run_command.side_effect = create_reference

                result, provider = video_app._clone_with_maya_bengali(
                    "বাংলায় একটি পরীক্ষামূলক বাক্য।",
                    normalized,
                    "maya-research/maya2-native-studio",
                    timeout_seconds=75.0,
                )

            self.assertEqual(result, {"url": "https://maya.example/generated.wav"})
            self.assertEqual(provider, fake_client.src)
            make_client.assert_called_once_with(
                "maya-research/maya2-native-studio", 75.0
            )
            reference_path = Path(transcribe.call_args.args[0])
            self.assertTrue(reference_path.exists())
            self.assertEqual(transcribe.call_args.args[1], folder)
            handle_file.assert_called_once_with(str(reference_path))
            args, kwargs = predict.call_args
            self.assertEqual(args[0], fake_client)
            self.assertEqual(args[1], "বাংলায় একটি পরীক্ষামূলক বাক্য।")
            self.assertEqual(args[3], "এটি আমার নমুনা কণ্ঠের লেখা।")
            self.assertEqual(args[4:6], ("bn", "bn"))
            self.assertEqual(kwargs["api_name"], "/clone_speak")
            self.assertEqual(kwargs["timeout_seconds"], 75.0)

    def test_maya_adapter_skips_gpu_when_reference_is_shorter_than_three_seconds(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            normalized = folder / "normalized.wav"
            normalized.write_bytes(b"normalized reference audio" * 10)

            with (
                patch.dict("sys.modules", {"gradio_client": SimpleNamespace(handle_file=Mock())}),
                patch.object(video_app, "run", side_effect=lambda command, timeout=240: Path(command[-1]).write_bytes(b"wav" * 50)),
                patch.object(video_app, "duration_of", return_value=2.5),
                patch.object(video_app, "transcribe_uploaded_audio") as transcribe,
                patch.object(video_app, "_make_voice_gradio_client") as make_client,
            ):
                with self.assertRaisesRegex(RuntimeError, "requires at least 3 seconds"):
                    video_app._clone_with_maya_bengali(
                        "পরীক্ষা", normalized, "maya-research/maya2-native-studio"
                    )

            transcribe.assert_not_called()
            make_client.assert_not_called()

    def test_maya_adapter_stops_when_reference_transcript_is_empty(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            normalized = folder / "normalized.wav"
            normalized.write_bytes(b"normalized reference audio" * 10)

            with (
                patch.dict("sys.modules", {"gradio_client": SimpleNamespace(handle_file=Mock())}),
                patch.object(video_app, "run", side_effect=lambda command, timeout=240: Path(command[-1]).write_bytes(b"wav" * 50)),
                patch.object(video_app, "duration_of", return_value=5.0),
                patch.object(video_app, "transcribe_uploaded_audio", return_value="  "),
                patch.object(video_app, "_make_voice_gradio_client") as make_client,
            ):
                with self.assertRaisesRegex(RuntimeError, "reference transcript is empty"):
                    video_app._clone_with_maya_bengali(
                        "পরীক্ষা", normalized, "maya-research/maya2-native-studio"
                    )

            make_client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
