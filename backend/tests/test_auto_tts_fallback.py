import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend import app as video_app
from backend.voice_intelligence import analyze_speech_style


class AutomaticVoiceFallbackTests(unittest.TestCase):
    def test_expected_tts_word_count_counts_bengali_words(self):
        self.assertEqual(
            video_app._expected_tts_word_count("জীবনে সফল হতে হলে কখনো হাল ছাড়া যাবে না।"),
            9,
        )

    def test_combined_audio_logs_segment_and_output_duration(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            first = folder / "first.wav"
            second = folder / "second.wav"
            first.write_bytes(b"first")
            second.write_bytes(b"second")
            output = folder / "voice.wav"

            def fake_run(command, timeout=240):
                Path(command[-1]).write_bytes(b"combined")
                return b""

            with (
                patch.object(video_app, "duration_of", side_effect=[3.0, 4.0, 7.0]),
                patch.object(video_app, "run", side_effect=fake_run),
                patch("builtins.print") as printed,
            ):
                result = video_app._combine_speech_parts([first, second], folder)

            self.assertEqual(result, output)
            self.assertTrue(output.exists())
            diagnostic = " ".join(str(call.args[0]) for call in printed.call_args_list)
            self.assertIn("VOICE_COMBINE", diagnostic)
            self.assertIn("parts=2", diagnostic)
            self.assertIn("segment_total=7.00s", diagnostic)
            self.assertIn("combined_duration=7.00s", diagnostic)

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

    def test_text_analysis_selects_language_voice_and_prosody(self):
        bengali = analyze_speech_style("সংবাদ প্রতিবেদন", "bn")
        self.assertEqual(bengali["language"], "bn")
        self.assertEqual(bengali["gender"], "male")
        self.assertEqual(bengali["style"], "serious")
        self.assertEqual(bengali["voice_candidates"][0], "bn-BD-PradeepNeural")

        english = analyze_speech_style("A gentle story about love.", "en")
        self.assertEqual(english["language"], "en")
        self.assertEqual(english["gender"], "female")
        self.assertEqual(english["voice_candidates"], ["en-US-JennyNeural"])

    def test_edge_neural_is_primary_and_receives_automatic_prosody(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            selected = []

            class FakeCommunicate:
                def __init__(self, text, voice, **kwargs):
                    selected.append((text, voice, kwargs))

                async def save(self, path):
                    Path(path).write_bytes(b"edge-generated-mp3" * 20)

            fake_edge = SimpleNamespace(Communicate=FakeCommunicate)
            fake_gtts = SimpleNamespace(
                gTTS=lambda **kwargs: (_ for _ in ()).throw(
                    AssertionError("Google should only run after Edge fails")
                )
            )

            def fake_run(command, timeout=240):
                if command[0] == "ffmpeg":
                    Path(command[-1]).write_bytes(b"normalized-edge-wav" * 20)
                else:
                    raise AssertionError("Unexpected media command")
                return b""

            with (
                patch.dict("sys.modules", {"edge_tts": fake_edge, "gtts": fake_gtts}),
                patch.object(video_app, "run", side_effect=fake_run),
            ):
                output = video_app.synthesize_mixed_speech("সংবাদ প্রতিবেদন", folder)

            self.assertTrue(output.exists())
            self.assertEqual(selected[0][0:2], ("সংবাদ প্রতিবেদন", "bn-BD-PradeepNeural"))
            self.assertEqual(selected[0][2], {"rate": "-3%", "pitch": "-1Hz", "boundary": "WordBoundary"})

    def test_edge_word_boundaries_are_persisted_on_combined_timeline(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)

            class FakeCommunicate:
                def __init__(self, text, voice, **kwargs):
                    self.text = text

                async def stream(self):
                    yield {"type": "audio", "data": b"edge-generated-mp3" * 20}
                    yield {
                        "type": "WordBoundary", "text": "বাংলা",
                        "offset": 0, "duration": 10_000_000,
                    }
                    yield {
                        "type": "WordBoundary", "text": "পরীক্ষা",
                        "offset": 10_000_000, "duration": 20_000_000,
                    }

            def fake_run(command, timeout=240):
                if command[0] == "ffmpeg":
                    Path(command[-1]).write_bytes(b"normalized-edge-wav" * 20)
                else:
                    raise AssertionError("Unexpected media command")
                return b""

            with (
                patch.dict("sys.modules", {"edge_tts": SimpleNamespace(Communicate=FakeCommunicate)}),
                patch.object(video_app, "run", side_effect=fake_run),
            ):
                output = video_app.synthesize_mixed_speech(
                    "বাংলা পরীক্ষা", folder, voice_mode="single_male"
                )

            self.assertTrue(output.exists())
            payload = json.loads((folder / "edge-word-boundaries.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "available")
            self.assertEqual([item["word"] for item in payload["word_timestamps"]], ["বাংলা", "পরীক্ষা"])
            self.assertEqual(payload["word_timestamps"][0]["start"], 0.0)
            self.assertEqual(payload["word_timestamps"][0]["end"], 1.0)
            self.assertEqual(payload["word_timestamps"][1]["start"], 1.0)
            self.assertEqual(payload["word_timestamps"][1]["end"], 3.0)
            self.assertEqual(payload["word_timestamps"][0]["segment_index"], 0)

    def test_edge_failure_uses_google_fallback(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)

            class BrokenCommunicate:
                def __init__(self, text, voice, **kwargs):
                    pass

                async def save(self, path):
                    raise RuntimeError("Edge endpoint unavailable")

            fake_edge = SimpleNamespace(Communicate=BrokenCommunicate)
            google_calls = []

            def fake_gtts(**kwargs):
                google_calls.append(kwargs)
                return SimpleNamespace(save=lambda path: Path(path).write_bytes(b"google-mp3" * 20))

            fake_google = SimpleNamespace(gTTS=fake_gtts)

            def fake_run(command, timeout=240):
                if command[0] == "ffmpeg":
                    Path(command[-1]).write_bytes(b"normalized-google-wav" * 20)
                else:
                    raise AssertionError("eSpeak must never run")
                return b""

            with (
                patch.dict("sys.modules", {"edge_tts": fake_edge, "gtts": fake_google}),
                patch.object(video_app, "run", side_effect=fake_run),
            ):
                output = video_app.synthesize_mixed_speech("বাংলা পরীক্ষা", folder)

            self.assertTrue(output.exists())
            self.assertTrue(google_calls)
            self.assertEqual(google_calls[0]["lang"], "bn")

    def test_both_free_providers_fail_with_clear_error_and_no_espeak(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)

            class BrokenCommunicate:
                def __init__(self, text, voice, **kwargs):
                    pass

                async def save(self, path):
                    raise RuntimeError("Edge endpoint unavailable")

            fake_edge = SimpleNamespace(Communicate=BrokenCommunicate)
            fake_google = SimpleNamespace(
                gTTS=lambda **kwargs: SimpleNamespace(
                    save=lambda path: (_ for _ in ()).throw(RuntimeError("Google unavailable"))
                )
            )

            with (
                patch.dict("sys.modules", {"edge_tts": fake_edge, "gtts": fake_google}),
                patch.object(video_app, "run", side_effect=AssertionError("No local speech engine is allowed")),
            ):
                with self.assertRaisesRegex(RuntimeError, "পরিষ্কার স্বয়ংক্রিয় কণ্ঠ তৈরি করা যায়নি"):
                    video_app.synthesize_mixed_speech("বাংলা পরীক্ষা", folder)


    def test_selected_gender_maps_to_matching_voice_in_both_languages(self):
        self.assertEqual(video_app._voice_for_language("male", "bn", "bn-IN-BashkarNeural", "bn-IN-TanishaaNeural"), "bn-IN-BashkarNeural")
        self.assertEqual(video_app._voice_for_language("male", "en", "bn-IN-BashkarNeural", "bn-IN-TanishaaNeural"), "en-US-GuyNeural")
        self.assertEqual(video_app._voice_for_language("female", "bn", "bn-BD-PradeepNeural", "bn-IN-TanishaaNeural"), "bn-IN-TanishaaNeural")
        self.assertEqual(video_app._voice_for_language("female", "en", "bn-BD-PradeepNeural", "bn-IN-TanishaaNeural"), "en-US-JennyNeural")

    def test_selected_single_voice_synthesizes_each_bengali_sentence_separately(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            selected = []

            class FakeCommunicate:
                def __init__(self, text, voice, **kwargs):
                    selected.append((text, voice))

                async def save(self, path):
                    Path(path).write_bytes(b"edge-generated-mp3" * 20)

            def fake_run(command, timeout=240):
                if command[0] == "ffmpeg":
                    Path(command[-1]).write_bytes(b"normalized-edge-wav" * 20)
                else:
                    raise AssertionError("Unexpected media command")
                return b""

            script = "প্রথম বাক্যটি সম্পূর্ণ। দ্বিতীয় বাক্যটিও সম্পূর্ণ। তৃতীয় বাক্য শেষ।"
            with (
                patch.dict("sys.modules", {"edge_tts": SimpleNamespace(Communicate=FakeCommunicate)}),
                patch.object(video_app, "run", side_effect=fake_run),
            ):
                output = video_app.synthesize_mixed_speech(
                    script, folder, voice_mode="single_male"
                )

            self.assertTrue(output.exists())
            self.assertEqual(
                [text for text, _voice in selected],
                ["প্রথম বাক্যটি সম্পূর্ণ।", "দ্বিতীয় বাক্যটিও সম্পূর্ণ।", "তৃতীয় বাক্য শেষ।"],
            )
            self.assertTrue(all(voice == "bn-BD-PradeepNeural" for _text, voice in selected))

    def test_selected_voice_mode_never_silently_switches_gender(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            selected = []
            class FakeCommunicate:
                def __init__(self, text, voice, **kwargs):
                    selected.append(voice)
                async def save(self, path):
                    Path(path).write_bytes(b"edge-generated-mp3" * 20)
            fake_edge = SimpleNamespace(Communicate=FakeCommunicate)
            fake_gtts = SimpleNamespace(gTTS=lambda **kwargs: (_ for _ in ()).throw(AssertionError("Selected voice mode must not silently fall back to Google")))
            def fake_run(command, timeout=240):
                if command[0] == "ffmpeg":
                    Path(command[-1]).write_bytes(b"normalized-edge-wav" * 20)
                else:
                    raise AssertionError("Unexpected media command")
                return b""
            with (
                patch.dict("sys.modules", {"edge_tts": fake_edge, "gtts": fake_gtts}),
                patch.object(video_app, "run", side_effect=fake_run),
            ):
                output = video_app.synthesize_mixed_speech("বাংলা এবং English", folder, voice_mode="single_female", male_voice="bn-BD-PradeepNeural", female_voice="bn-IN-TanishaaNeural")
            self.assertTrue(output.exists())
            self.assertEqual(selected, ["bn-IN-TanishaaNeural", "en-US-JennyNeural"])

    def test_selected_voice_mode_rejects_wrong_gender_voice(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(ValueError, "does not match"):
                video_app.synthesize_mixed_speech("পরীক্ষা", Path(temp_dir), voice_mode="single_female", male_voice="bn-BD-PradeepNeural", female_voice="bn-BD-PradeepNeural")

    def test_health_does_not_require_local_espeak_binary(self):
        available = {"ffmpeg": "/usr/bin/ffmpeg", "ffprobe": "/usr/bin/ffprobe"}
        with patch.object(video_app.shutil, "which", side_effect=lambda name: available.get(name)):
            result = video_app.health()
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["tools"], {"ffmpeg": True, "ffprobe": True})



    def test_dual_voice_response_assigns_slots_without_gender_guessing(self):
        raw = '[{"sentence":1,"speaker_slot":"voice_1","confidence":0.95},{"sentence":2,"speaker_slot":"voice_2","confidence":0.88},{"sentence":3,"speaker_slot":"voice_2","confidence":0.2}]'
        self.assertEqual(video_app._parse_dual_voice_response(raw, 3), ["voice_1", "voice_2", None])
        self.assertIsNone(video_app._parse_dual_voice_response(
            '[{"sentence":2,"speaker_slot":"voice_2","confidence":0.99}]', 1
        ))
        self.assertIsNone(video_app._parse_dual_voice_response("not json", 1))

    def test_dual_voice_sentence_split_preserves_dialogue_order(self):
        self.assertEqual(
            video_app._split_dual_voice_sentences("রহিম বলল, তুমি কেমন আছ? করিম বলল, ভালো আছি।"),
            ["রহিম বলল, তুমি কেমন আছ?", "করিম বলল, ভালো আছি।"],
        )

    def test_dual_voice_synthesis_uses_attributed_gender_and_safe_fallback(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            selected = []
            class FakeCommunicate:
                def __init__(self, text, voice, **kwargs):
                    selected.append((text, voice))
                async def save(self, path):
                    Path(path).write_bytes(b"edge-generated-mp3" * 20)
            def fake_run(command, timeout=240):
                if command[0] == "ffmpeg":
                    Path(command[-1]).write_bytes(b"normalized-edge-wav" * 20)
                else:
                    raise AssertionError("Unexpected media command")
                return b""
            with (
                patch.dict("sys.modules", {"edge_tts": SimpleNamespace(Communicate=FakeCommunicate)}),
                patch.object(video_app, "_request_dual_voice_assignments", return_value=["voice_2", None]),
                patch.object(video_app, "analyze_speech_style", return_value={"gender": "male"}),
                patch.object(video_app, "run", side_effect=fake_run),
            ):
                output = video_app.synthesize_mixed_speech(
                    "রহিম বলল, তুমি কেমন আছ? করিম বলল, ভালো আছি।",
                    Path(temp_dir), voice_mode="dual",
                    male_voice="bn-BD-PradeepNeural", female_voice="bn-BD-NabanitaNeural",
                )
            self.assertTrue(output.exists())
            self.assertEqual([voice for _, voice in selected], [
                "bn-BD-NabanitaNeural", "bn-BD-PradeepNeural"
            ])


    def test_dual_voice_newlines_preserve_turns_without_speaking_labels(self):
        script = "রহিম: তুমি কেমন আছ?\nকরিম: আমি ভালো আছি।"
        units = video_app._split_dual_voice_units(script)
        self.assertEqual(
            units,
            [
                ("তুমি কেমন আছ?", "রহিম: তুমি কেমন আছ?"),
                ("আমি ভালো আছি।", "করিম: আমি ভালো আছি।"),
            ],
        )
        self.assertEqual(
            video_app._split_dual_voice_sentences(script),
            ["তুমি কেমন আছ?", "আমি ভালো আছি।"],
        )

    def test_dual_voice_line_without_punctuation_is_still_a_separate_turn(self):
        script = "রহিম: তুমি কোথায়\nকরিম: আমি বাড়িতে"
        self.assertEqual(
            video_app._split_dual_voice_units(script),
            [
                ("তুমি কোথায়", "রহিম: তুমি কোথায়"),
                ("আমি বাড়িতে", "করিম: আমি বাড়িতে"),
            ],
        )

    def test_dual_voice_monologue_remains_unlabelled_and_ordered(self):
        self.assertEqual(
            video_app._split_dual_voice_units("আজ আমি বাইরে গেলাম।\nতারপর বাসায় ফিরলাম।"),
            [
                ("আজ আমি বাইরে গেলাম।", "আজ আমি বাইরে গেলাম।"),
                ("তারপর বাসায় ফিরলাম।", "তারপর বাসায় ফিরলাম।"),
            ],
        )


    def test_dual_voice_language_chunks_are_limited_to_tts_safe_size(self):
        sentence = ("বাংলা শব্দ " * 1600).strip()
        chunks = video_app._language_chunks_for_sentence(sentence)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(language == "bn" for language, _ in chunks))
        self.assertTrue(all(0 < len(text) <= 2500 for _, text in chunks))
        self.assertEqual(" ".join(text for _, text in chunks), sentence)

    def test_dual_voice_uses_selected_english_variants_for_each_speaker_slot(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            selected = []

            class FakeCommunicate:
                def __init__(self, text, voice, **kwargs):
                    selected.append((text, voice))

                async def save(self, path):
                    Path(path).write_bytes(b"edge-generated-mp3" * 20)

            def fake_run(command, timeout=240):
                if command[0] == "ffmpeg":
                    Path(command[-1]).write_bytes(b"normalized-edge-wav" * 20)
                else:
                    raise AssertionError("Unexpected media command")
                return b""

            with (
                patch.dict("sys.modules", {"edge_tts": SimpleNamespace(Communicate=FakeCommunicate)}),
                patch.object(video_app, "_request_dual_voice_assignments", return_value=["voice_2", "voice_1"]),
                patch.object(video_app, "run", side_effect=fake_run),
            ):
                output = video_app.synthesize_mixed_speech(
                    "Where are you going? I am going home.",
                    Path(temp_dir),
                    voice_mode="dual",
                    male_voice="bn-BD-PradeepNeural",
                    female_voice="bn-BD-NabanitaNeural",
                )

            self.assertTrue(output.exists())
            self.assertEqual(
                [voice for _text, voice in selected],
                ["en-US-JennyNeural", "en-US-GuyNeural"],
            )


    def test_dual_voice_slots_allow_two_voices_of_the_same_gender(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            selected = []
            class FakeCommunicate:
                def __init__(self, text, voice, **kwargs):
                    selected.append((text, voice))
                async def save(self, path):
                    Path(path).write_bytes(b"edge-generated-mp3" * 20)
            def fake_run(command, timeout=240):
                if command[0] == "ffmpeg":
                    Path(command[-1]).write_bytes(b"normalized-edge-wav" * 20)
                else:
                    raise AssertionError("Unexpected media command")
                return b""
            with (
                patch.dict("sys.modules", {"edge_tts": SimpleNamespace(Communicate=FakeCommunicate)}),
                patch.object(video_app, "_request_dual_voice_assignments", return_value=["voice_2", None]),
                patch.object(video_app, "run", side_effect=fake_run),
            ):
                output = video_app.synthesize_mixed_speech(
                    "প্রথম বক্তা বলল।\nদ্বিতীয় বক্তা উত্তর দিল।",
                    Path(temp_dir), voice_mode="dual",
                    voice_1_voice="bn-IN-BashkarNeural",
                    voice_2_voice="bn-BD-PradeepNeural",
                )
            self.assertTrue(output.exists())
            self.assertEqual([voice for _, voice in selected], [
                "bn-BD-PradeepNeural", "bn-IN-BashkarNeural"
            ])

    def test_dual_slot_voice_keeps_gender_variant_for_english(self):
        self.assertEqual(
            video_app._voice_for_slot_language("bn-IN-BashkarNeural", "en"),
            "en-US-GuyNeural",
        )
        self.assertEqual(
            video_app._voice_for_slot_language("bn-IN-TanishaaNeural", "en"),
            "en-US-JennyNeural",
        )


    def test_dual_voice_inline_speaker_labels_split_after_sentence_boundary(self):
        script = "রহিম: তুমি কেমন আছ? করিম: আমি ভালো আছি।"
        self.assertEqual(
            video_app._split_dual_voice_units(script),
            [
                ("তুমি কেমন আছ?", "রহিম: তুমি কেমন আছ?"),
                ("আমি ভালো আছি।", "করিম: আমি ভালো আছি।"),
            ],
        )

    def test_dual_voice_inline_labels_keep_multi_sentence_turn_together(self):
        script = "রহিম: আমি ভালো আছি। আজ বাইরে যাব। করিম: আমিও যাব।"
        self.assertEqual(
            video_app._split_dual_voice_units(script),
            [
                ("আমি ভালো আছি।", "রহিম: আমি ভালো আছি।"),
                ("আজ বাইরে যাব।", "রহিম: আজ বাইরে যাব।"),
                ("আমিও যাব।", "করিম: আমিও যাব।"),
            ],
        )

    def test_dual_voice_does_not_treat_mid_sentence_colon_as_speaker_change(self):
        script = "প্রথমে বললাম, সময়: সকাল ১০টা। এরপর আমরা যাব।"
        self.assertEqual(
            video_app._split_dual_voice_units(script),
            [
                ("প্রথমে বললাম, সময়: সকাল ১০টা।", "প্রথমে বললাম, সময়: সকাল ১০টা।"),
                ("এরপর আমরা যাব।", "এরপর আমরা যাব।"),
            ],
        )




if __name__ == "__main__":
    unittest.main()


class CloudflareModelFallbackTests(unittest.TestCase):
    def test_model_timeout_does_not_stop_free_model_fallback(self):
        import urllib.error

        self.assertFalse(video_app._cloudflare_should_stop_fallback(TimeoutError("model timed out")))
        self.assertFalse(
            video_app._cloudflare_should_stop_fallback(
                urllib.error.URLError(TimeoutError("timed out"))
            )
        )

    def test_account_authorization_and_quota_errors_stop_fallback(self):
        import urllib.error

        self.assertTrue(video_app._cloudflare_should_stop_fallback(
            urllib.error.HTTPError("https://example.invalid", 401, "unauthorized", {}, None)
        ))
        self.assertTrue(video_app._cloudflare_should_stop_fallback(
            urllib.error.HTTPError("https://example.invalid", 429, "rate limited", {}, None)
        ))
