import unittest

from backend import app as video_app


class AudioPreflightTests(unittest.TestCase):
    def test_duration_of_preserves_subsecond_audio_length(self):
        from pathlib import Path
        from unittest.mock import patch

        with patch.object(video_app, "run", return_value=b"0.42\n"):
            self.assertAlmostEqual(video_app.duration_of(Path("short.wav")), 0.42)

    def test_duration_of_rejects_zero_or_nonfinite_duration(self):
        from pathlib import Path
        from unittest.mock import patch

        for raw_duration in (b"0\n", b"nan\n", b"inf\n"):
            with self.subTest(raw_duration=raw_duration):
                with patch.object(video_app, "run", return_value=raw_duration):
                    with self.assertRaisesRegex(RuntimeError, "অডিওর দৈর্ঘ্য নির্ণয় করা যায়নি"):
                        video_app.duration_of(Path("invalid.wav"))

    def test_segment_word_timestamps_use_actual_subsecond_offsets(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "speech-01.wav").write_bytes(b"audio-one")
            (root / "speech-02.wav").write_bytes(b"audio-two")
            (root / "speech-manifest.json").write_text(
                json.dumps([
                    {"language": "bn", "text": "প্রথম বাক্য"},
                    {"language": "bn", "text": "দ্বিতীয় বাক্য"},
                ]),
                encoding="utf-8",
            )
            transcription = {
                "text": "বাক্য",
                "word_timestamps": [{"word": "বাক্য", "start": 0.1, "end": 0.3}],
                "transcription_info": [{"word_count": 1}],
            }
            with patch.object(video_app, "duration_of", side_effect=[0.42, 0.8]), patch.object(
                video_app, "transcribe_uploaded_audio", return_value=transcription
            ):
                result = video_app._transcribe_narration_segments(root, language_hint="bn")

        self.assertAlmostEqual(result["word_timestamps"][1]["start"], 0.52)
        self.assertAlmostEqual(result["word_timestamps"][1]["end"], 0.72)
        self.assertAlmostEqual(result["transcription_info"]["duration"], 1.22)

    def test_bengali_joiners_and_directional_marks_do_not_change_word_identity(self):
        expected = "বাংলাদেশে বসবাস করি"
        observed = "বাংলা\u200cদেশে বসবাস\u200d করি\u200f"

        self.assertEqual(
            video_app._normalize_transcript_tokens(expected),
            video_app._normalize_transcript_tokens(observed),
        )
        comparison = video_app._compare_script_transcript(expected, observed)
        self.assertEqual(comparison["status"], "matched")

    def test_zero_width_space_remains_a_word_separator(self):
        self.assertEqual(
            video_app._normalize_transcript_tokens("বাংলা\u200bদেশে"),
            ["বাংলা", "দেশে"],
        )

    def test_tts_manifest_confirms_all_spoken_words_were_submitted(self):
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as temporary:
            manifest = Path(temporary) / "speech-manifest.json"
            manifest.write_text(json.dumps([
                {"language": "bn", "text": "আমার নাম রাজু।"},
                {"language": "bn", "text": "আমি বাংলাদেশে বসবাস করি।"},
            ], ensure_ascii=False), encoding="utf-8")
            result = video_app._validate_tts_manifest_coverage(
                "আমার নাম রাজু। আমি বাংলাদেশে বসবাস করি।", manifest
            )

        self.assertEqual(result["status"], "passed")
        self.assertTrue(result["passed"])
        self.assertEqual(result["missing_tokens"], 0)
        self.assertEqual(result["extra_tokens"], 0)

    def test_tts_manifest_detects_omitted_or_reordered_words(self):
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as temporary:
            manifest = Path(temporary) / "speech-manifest.json"
            manifest.write_text(json.dumps([
                {"language": "bn", "text": "আমার রাজু নাম।"},
            ], ensure_ascii=False), encoding="utf-8")
            result = video_app._validate_tts_manifest_coverage(
                "আমার নাম রাজু।", manifest
            )

        self.assertEqual(result["status"], "mismatch")
        self.assertFalse(result["passed"])
        self.assertGreater(result["missing_tokens"], 0)
        self.assertGreater(result["extra_tokens"], 0)

    def test_tts_manifest_excludes_dual_voice_speaker_labels(self):
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as temporary:
            manifest = Path(temporary) / "speech-manifest.json"
            manifest.write_text(json.dumps([
                {"language": "bn", "text": "আসসালামু আলাইকুম।"},
                {"language": "bn", "text": "ওয়ালাইকুম আসসালাম।"},
            ], ensure_ascii=False), encoding="utf-8")
            result = video_app._validate_tts_manifest_coverage(
                "রাজু: আসসালামু আলাইকুম।\nহাসিনা: ওয়ালাইকুম আসসালাম।", manifest
            )

        self.assertTrue(result["passed"])

    def test_tts_manifest_missing_file_is_not_treated_as_passed(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as temporary:
            result = video_app._validate_tts_manifest_coverage(
                "আমার নাম রাজু।", Path(temporary) / "missing.json"
            )

        self.assertEqual(result["status"], "unavailable")
        self.assertFalse(result["passed"])

    def test_exactly_matched_narration_can_continue_to_render(self):
        self.assertIsNone(video_app._audio_preflight_failure_reason({
            "status": "matched",
            "similarity": 1.0,
            "missing_tokens": 0,
            "extra_tokens": 0,
        }))

    def test_mismatched_narration_stops_before_expensive_render(self):
        reason = video_app._audio_preflight_failure_reason({
            "status": "mismatch",
            "similarity": 0.24,
            "missing_tokens": 69,
            "extra_tokens": 30,
        })
        self.assertIsInstance(reason, str)
        self.assertIn("24 শতাংশ", reason)
        self.assertIn("69টি", reason)
        self.assertIn("30টি", reason)

    def test_audio_failure_report_shows_bengali_retry_outcomes_and_token_counts(self):
        reason = video_app._audio_preflight_failure_reason({
            "status": "mismatch",
            "similarity": 0.33,
            "missing_tokens": 8,
            "extra_tokens": 4,
            "segment_diagnostics": [
                {
                    "index": 1,
                    "characters": 42,
                    "similarity": 0.2,
                    "missing_tokens": ["শব্দ", "বাক্য"],
                    "extra_tokens": ["ভুল"],
                    "retry_status": "selected",
                    "retry_similarity": 0.9,
                    "expected_preview": "এটাই TTS-এ পাঠানো মূল বাক্য",
                    "transcript_preview": "সংশোধিত প্রতিলিপি",
                },
                {
                    "index": 2,
                    "characters": 25,
                    "similarity": 0.3,
                    "missing_tokens": ["আরেকটি"],
                    "extra_tokens": [],
                    "retry_status": "not_better",
                    "retry_similarity": 0.3,
                },
            ],
        })

        self.assertIn("অনুপস্থিত 2টি ও অতিরিক্ত 1টি", reason)
        self.assertIn("TTS-এ পাঠানো মূল বাক্য: এটাই TTS-এ পাঠানো মূল বাক্য", reason)
        self.assertIn("Whisper শুনেছে: সংশোধিত প্রতিলিপি", reason)
        self.assertIn("উন্নত পুনঃপরীক্ষার ফল নেওয়া হয়েছে", reason)
        self.assertIn("পুনঃপরীক্ষার মিল 90.0 শতাংশ", reason)
        self.assertIn("পুনঃপরীক্ষায় ভালো ফল না পাওয়ায় প্রথম ফল রাখা হয়েছে", reason)
        self.assertIn("বাংলা কণ্ঠের পুনঃপরীক্ষার সারাংশ", reason)

    def test_audio_failure_report_distinguishes_tts_submission_from_actual_speech(self):
        reason = video_app._audio_preflight_failure_reason({
            "status": "mismatch",
            "similarity": 0.48,
            "missing_tokens": 21,
            "extra_tokens": 23,
            "tts_manifest_qc": {
                "status": "passed",
                "passed": True,
                "expected_tokens": 43,
                "submitted_tokens": 43,
                "missing_tokens": 0,
                "extra_tokens": 0,
            },
        })
        self.assertIn("সব শব্দ একই ক্রমে TTS সেবায় পাঠানোর তালিকায়", reason)
        self.assertIn("উচ্চারিত হওয়ার প্রমাণ নয়", reason)
        self.assertIn("48 শতাংশ", reason)

    def test_incomplete_but_nonzero_token_diagnostics_still_stop(self):
        reason = video_app._audio_preflight_failure_reason({
            "status": "matched",
            "similarity": 0.95,
            "missing_tokens": 1,
            "extra_tokens": 0,
        })
        self.assertIsInstance(reason, str)

    def test_bengali_asr_spelling_noise_allows_diagnostic_render_only(self):
        script = (
            "জীবনে সফল হতে হলে কখনো হাল ছেড়ে দেওয়া যাবে না। "
            "পথ যত কঠিনই হোক, নিজের ওপর বিশ্বাস রাখতে হবে। "
            "মনে রাখবেন, আজকের ছোট্ট প্রচেষ্টাই একদিন বড় সাফল্যের দরজা খুলে দিতে পারে। "
            "তাই অন্যের সঙ্গে নয়, প্রতিদিন নিজের সঙ্গে প্রতিযোগিতা করুন। "
            "ধৈর্য ধরে এগিয়ে চলুন, আপনার সাফল্য একদিন আসবেই।"
        )
        transcript = (
            "জিবনে সফল হতে হলে কখন হাল ছেরে দে঵া জাবেনা। পত যত কটিনি হক "
            "নিজে রোপর বিশাস রাক্তে হবে। মনে রাকবেন আজকের ছট্ট প্রচ সাফলের "
            "দর্জা খুলে দিতে পারে তাই অন্নে সংগে নায় প্রতি দিন নিজে সংগে "
            "প্রতি যগিতা করুন ধুই জোরে ধরে এগিে চলুন আপনা স আফো লো এক দি নারাশে।"
        )
        verification = video_app._compare_script_transcript(script, transcript)
        self.assertEqual(verification["status"], "review_required")
        self.assertGreaterEqual(verification["character_similarity"], 0.75)
        self.assertIsNone(video_app._audio_preflight_failure_reason(verification))

    def test_fuzzy_bengali_asr_alignment_is_diagnostic_only(self):
        verification = video_app._compare_script_transcript(
            "জীবনে সফল হতে হবে",
            "জিবনে শফল হতে হবে",
        )
        self.assertIn("fuzzy_matched_tokens", verification)
        self.assertGreaterEqual(verification["fuzzy_matched_tokens"], verification["matched_tokens"])
        # Character similarity can request human review, never automatic approval.
        self.assertEqual(verification["status"], "review_required")
        decision = video_app._publication_gate_decision(
            image_count=1,
            semantic_review={"reviewed": 1, "unavailable": 0},
            audio_verification=verification,
            caption_alignment={
                "status": "asr_word_timestamps",
                "matched_word_timestamps": 4,
                "script_word_count": 4,
                "timing_integrity_passed": True,
            },
            subtitle_ocr={"status": "passed"},
            scene_audit=[{"final_visual_status": "matched"}],
            technical_ok=True,
        )
        self.assertFalse(decision["share_allowed"])

    def test_bengali_split_asr_word_fragments_recover_exact_script_word_span(self):
        timed_map, report = video_app._align_asr_word_timestamps_to_script(
            ["আমি", "বাংলাদেশে", "বসবাস", "করি"],
            [
                {"word": "আমি", "start": 0.0, "end": 0.2},
                {"word": "বাংলা", "start": 0.3, "end": 0.5},
                {"word": "দেশে", "start": 0.51, "end": 0.8},
                {"word": "বসবাস", "start": 0.9, "end": 1.2},
                {"word": "করি", "start": 1.3, "end": 1.5},
            ],
        )

        self.assertEqual(len(timed_map), 4)
        self.assertEqual(timed_map[1]["word"], "বাংলাদেশে")
        self.assertEqual(timed_map[1]["start"], 0.3)
        self.assertEqual(timed_map[1]["end"], 0.8)
        self.assertEqual(report["status"], "exact_with_split_boundaries")
        self.assertEqual(report["split_asr_groups"], 1)
        integrity = video_app._validate_word_timestamp_sequence(timed_map, 4, 1.6)
        self.assertTrue(integrity["passed"])

    def test_asr_item_merged_across_script_words_does_not_invent_word_times(self):
        timed_map, report = video_app._align_asr_word_timestamps_to_script(
            ["আমার", "নাম", "রাজু"],
            [
                {"word": "আমারনাম", "start": 0.0, "end": 0.7},
                {"word": "রাজু", "start": 0.8, "end": 1.0},
            ],
        )

        self.assertEqual(timed_map, {})
        self.assertEqual(report["status"], "partial_exact_boundary_alignment")
        self.assertEqual(report["matched_script_tokens"], 0)

    def test_one_asr_timestamp_covering_multiple_words_is_rejected(self):
        timed_map, report = video_app._align_asr_word_timestamps_to_script(
            ["আমার", "নাম"],
            [{"word": "আমার নাম", "start": 0.0, "end": 0.7}],
        )

        self.assertEqual(timed_map, {})
        self.assertEqual(report["status"], "ambiguous_asr_item")

    def test_asr_split_boundary_alignment_does_not_ignore_extra_words(self):
        timed_map, report = video_app._align_asr_word_timestamps_to_script(
            ["আমি", "বাংলাদেশে"],
            [
                {"word": "আমি", "start": 0.0, "end": 0.2},
                {"word": "বাংলা", "start": 0.3, "end": 0.5},
                {"word": "দেশে", "start": 0.51, "end": 0.8},
                {"word": "অতিরিক্ত", "start": 0.9, "end": 1.1},
            ],
        )

        self.assertEqual(len(timed_map), 2)
        self.assertEqual(report["status"], "extra_asr_tokens")

    def test_bengali_split_word_boundary_alignment_is_diagnostic_only(self):
        verification = video_app._compare_script_transcript(
            "আমি বাংলাদেশে বসবাস করি",
            "আমি বাংলা দেশে বসবাস করি",
        )
        self.assertEqual(verification["status"], "review_required")
        self.assertGreaterEqual(verification["boundary_exact_groups"], 1)
        self.assertGreaterEqual(verification["boundary_matched_expected_tokens"], 4)
        # Boundary-aware diagnostics do not replace exact word verification.
        self.assertNotEqual(verification["status"], "matched")

    def test_bengali_boundary_alignment_skips_inserted_asr_tokens(self):
        verification = video_app._compare_script_transcript(
            "আমি বাংলাদেশে বসবাস করি",
            "অতিরিক্ত আমি বাংলা দেশে বসবাস করি অতিরিক্ত",
        )
        self.assertGreaterEqual(verification["boundary_matched_expected_tokens"], 4)
        self.assertGreaterEqual(verification["boundary_exact_groups"], 2)
        self.assertNotEqual(verification["status"], "matched")

    def test_bengali_boundary_alignment_does_not_hide_omitted_words(self):
        verification = video_app._compare_script_transcript(
            "আমি বাংলাদেশে বসবাস করি",
            "আমি বাংলা দেশে করি",
        )
        self.assertGreater(verification["missing_tokens"], 0)
        self.assertLess(
            verification["boundary_matched_expected_tokens"],
            verification["expected_tokens"],
        )
        decision = video_app._publication_gate_decision(
            image_count=1,
            semantic_review={"reviewed": 1, "unavailable": 0},
            audio_verification=verification,
            caption_alignment={
                "status": "asr_word_timestamps",
                "matched_word_timestamps": 4,
                "script_word_count": 4,
                "timing_integrity_passed": True,
            },
            subtitle_ocr={"status": "passed"},
            scene_audit=[{"final_visual_status": "matched"}],
            technical_ok=True,
        )
        self.assertFalse(decision["share_allowed"])

    def test_character_similarity_never_authorizes_publication(self):
        decision = video_app._publication_gate_decision(
            image_count=1,
            semantic_review={"reviewed": 1, "unavailable": 0},
            audio_verification={
                "status": "review_required",
                "similarity": 0.30,
                "character_similarity": 0.80,
                "missing_tokens": 33,
                "extra_tokens": 36,
            },
            caption_alignment={
                "status": "asr_word_timestamps",
                "matched_word_timestamps": 5,
                "script_word_count": 5,
                "timing_integrity_passed": True,
            },
            subtitle_ocr={"status": "passed"},
            scene_audit=[{"final_visual_status": "matched"}],
            technical_ok=True,
        )
        self.assertFalse(decision["share_allowed"])
        self.assertEqual(decision["publication_status"], "blocked")

    def test_segment_transcription_offsets_word_timestamps_and_reports_each_part(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "speech-0000.wav").write_bytes(b"audio-one")
            (root / "speech-0001.wav").write_bytes(b"audio-two")
            (root / "speech-manifest.json").write_text(
                __import__("json").dumps([
                    {"language": "bn", "text": "প্রথম বাক্য", "voice": "bn-BD-PradeepNeural", "expected_words": 2},
                    {"language": "bn", "text": "দ্বিতীয় বাক্য", "voice": "bn-BD-PradeepNeural", "expected_words": 2},
                ], ensure_ascii=False),
                encoding="utf-8",
            )
            responses = [
                {
                    "text": "প্রথম বাক্য",
                    "word_timestamps": [{"word": "প্রথম", "start": 0.1, "end": 0.4}],
                    "transcription_info": [{"word_count": 2}],
                },
                {
                    "text": "দ্বিতীয় বাক্য",
                    "word_timestamps": [{"word": "দ্বিতীয়", "start": 0.2, "end": 0.6}],
                    "transcription_info": [{"word_count": 2}],
                },
            ]
            with patch.object(video_app, "duration_of", side_effect=[2.0, 3.0]):
                with patch.object(video_app, "transcribe_uploaded_audio", side_effect=responses) as transcribe:
                    result = video_app._transcribe_narration_segments(root, language_hint="bn")

        self.assertEqual(result["text"], "প্রথম বাক্য দ্বিতীয় বাক্য")
        self.assertEqual(result["word_timestamps"][1]["start"], 2.2)
        self.assertEqual(result["word_timestamps"][1]["end"], 2.6)
        self.assertEqual(result["transcription_info"]["duration"], 5.0)
        self.assertEqual([item["characters"] for item in result["segment_diagnostics"]], [11, 14])
        self.assertEqual([item["words"] for item in result["segment_diagnostics"]], [2, 2])
        self.assertEqual(result["segment_diagnostics"][0]["expected_characters"], len("প্রথম বাক্য"))
        self.assertNotIn("transcript_preview", result["segment_diagnostics"][0])
        self.assertNotIn("expected_preview", result["segment_diagnostics"][0])
        self.assertEqual(result["segment_diagnostics"][0]["similarity"], 1.0)
        self.assertEqual(result["segment_diagnostics"][0]["missing_tokens"], 0)
        self.assertEqual(result["segment_diagnostics"][0]["extra_tokens"], 0)
        self.assertEqual(result["segment_diagnostics"][0]["voice"], "bn-BD-PradeepNeural")
        self.assertEqual(transcribe.call_count, 2)

    def test_audio_report_labels_exact_bengali_boundary_groups_as_diagnostic_only(self):
        report = video_app._audio_token_diagnostics_report({
            "matched_tokens": 2,
            "missing_tokens": 2,
            "extra_tokens": 3,
            "boundary_exact_groups": 3,
            "boundary_match_groups": 4,
        })
        self.assertIn("3টি গোষ্ঠীর অক্ষর-ক্রম হুবহু মিলেছে", report)
        self.assertIn("সঠিক উচ্চারণ বা প্রকাশের অনুমতি নয়", report)

    def test_audio_report_includes_sentence_level_transcripts(self):
        report = video_app._audio_token_diagnostics_report({
            "matched_tokens": 4,
            "missing_tokens": 6,
            "extra_tokens": 2,
            "transcript_preview": "সম্পূর্ণ অডিওর প্রতিলিপি",
            "segment_qc": {
                "status": "completed",
                "parts": [
                    {
                        "index": 1,
                        "words": 5,
                        "characters": 28,
                        "expected_words": 6,
                        "expected_preview": "মূল প্রথম বাক্য",
                        "similarity": 0.83,
                        "missing_tokens": 1,
                        "extra_tokens": 0,
                        "transcript_preview": "প্রথম বাক্য ঠিকমতো শোনা গেছে",
                    },
                    {
                        "index": 2,
                        "words": 1,
                        "characters": 6,
                        "transcript_preview": "দ্বিতীয়",
                    },
                ],
            },
        })
        self.assertIn("বাক্যভিত্তিক অডিও পরীক্ষা", report)
        self.assertIn("Whisper 5টি শব্দ শনাক্ত করেছে", report)
        self.assertIn("প্রথম বাক্য ঠিকমতো শোনা গেছে", report)
        self.assertIn("মূল 6টি শব্দের বিপরীতে", report)
        self.assertIn("ক্রম-সাদৃশ্য 83.0 শতাংশ", report)
        self.assertIn("পাঠানো লেখা: মূল প্রথম বাক্য", report)
        self.assertIn("অংশ 2: Whisper 1টি শব্দ শনাক্ত করেছে", report)

    def test_segment_transcription_uses_each_manifest_language_hint(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "speech-0000.wav").write_bytes(b"audio-bn")
            (root / "speech-0001.wav").write_bytes(b"audio-en")
            (root / "speech-manifest.json").write_text(
                json.dumps([
                    {"language": "bn", "text": "বাংলা বাক্য", "expected_words": 2},
                    {"language": "en", "text": "English sentence", "expected_words": 2},
                ], ensure_ascii=False),
                encoding="utf-8",
            )
            responses = [
                {"text": "বাংলা বাক্য", "word_timestamps": [], "transcription_info": []},
                {"text": "English sentence", "word_timestamps": [], "transcription_info": []},
            ]
            with patch.object(video_app, "duration_of", side_effect=[1.0, 1.0]):
                with patch.object(
                    video_app, "transcribe_uploaded_audio", side_effect=responses
                ) as transcribe:
                    result = video_app._transcribe_narration_segments(
                        root, language_hint="bn"
                    )

        self.assertEqual(result["text"], "বাংলা বাক্য English sentence")
        self.assertEqual(
            [call.kwargs["language_hint"] for call in transcribe.call_args_list],
            ["bn", "en"],
        )

    def test_segment_transcription_checks_ten_sentence_chunks(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = []
            responses = []
            for index in range(10):
                text = f"বাংলা বাক্য {index + 1}"
                (root / f"speech-{index:04d}.wav").write_bytes(b"audio")
                manifest.append({
                    "language": "bn",
                    "text": text,
                    "expected_words": 3,
                })
                responses.append({
                    "text": text,
                    "word_timestamps": [],
                    "transcription_info": [],
                })
            (root / "speech-manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
            )
            with patch.object(video_app, "duration_of", return_value=1.0):
                with patch.object(
                    video_app, "transcribe_uploaded_audio", side_effect=responses
                ) as transcribe:
                    result = video_app._transcribe_narration_segments(root)

        self.assertIsNotNone(result)
        self.assertEqual(len(result["segment_diagnostics"]), 10)
        self.assertEqual(transcribe.call_count, 10)
        self.assertEqual(result["segment_diagnostics"][0]["similarity"], 1.0)
        self.assertEqual(result["segment_diagnostics"][-1]["expected_characters"], len("বাংলা বাক্য 10"))
        self.assertNotIn("expected_preview", result["segment_diagnostics"][-1])
        self.assertNotIn("transcript_preview", result["segment_diagnostics"][-1])

    def test_bengali_retries_prioritize_lowest_similarity_across_all_segments(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = []
            responses = []
            for index in range(8):
                text = f"প্রত্যাশিত বাক্য {index + 1}"
                (root / f"speech-{index:04d}.wav").write_bytes(b"audio")
                manifest.append({"language": "bn", "text": text, "expected_words": 3})
                responses.append({
                    "text": f"baseline-{index + 1}",
                    "word_timestamps": [],
                    "transcription_info": [],
                })
            (root / "speech-manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
            )

            similarities = {
                f"baseline-{index}": (index / 100) for index in range(1, 9)
            }
            similarities.update({
                f"retry-{index}": (index / 100) + 0.005 for index in range(1, 9)
            })
            retry_responses = [
                {"text": f"retry-{index}", "word_timestamps": [], "transcription_info": []}
                for index in range(1, 7)
            ]

            def compare(expected, observed):
                score = similarities[observed]
                return {
                    "similarity": score,
                    "character_similarity": score,
                    "missing_tokens": [],
                    "extra_tokens": [],
                }

            with patch.object(video_app, "duration_of", return_value=1.0):
                with patch.object(
                    video_app, "transcribe_uploaded_audio",
                    side_effect=responses + retry_responses,
                ) as transcribe:
                    with patch.object(video_app, "_compare_script_transcript", side_effect=compare):
                        result = video_app._transcribe_narration_segments(
                            root, language_hint="bn", max_retry_segments=6
                        )

        retry_calls = transcribe.call_args_list[8:]
        self.assertEqual(
            [call.args[0].name for call in retry_calls],
            [f"speech-{index:04d}.wav" for index in range(6)],
        )
        self.assertEqual(
            [item["retry_status"] for item in result["segment_diagnostics"]],
            ["selected"] * 6 + ["budget_exhausted"] * 2,
        )
        self.assertEqual(result["segment_diagnostics"][0]["retry_similarity"], 0.015)

    def test_segment_transcription_skips_more_than_twenty_four_parts(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for index in range(25):
                (root / f"speech-{index:04d}.wav").write_bytes(b"audio")
            with patch.object(video_app, "transcribe_uploaded_audio") as transcribe:
                self.assertIsNone(video_app._transcribe_narration_segments(root))
            transcribe.assert_not_called()

    def test_unavailable_transcription_allows_diagnostic_render(self):
        reason = video_app._audio_preflight_failure_reason({
            "status": "unavailable",
            "similarity": None,
            "missing_tokens": None,
            "extra_tokens": None,
        })
        self.assertIsNone(reason)

    def test_unavailable_transcription_still_blocks_publication(self):
        decision = video_app._publication_gate_decision(
            image_count=1,
            semantic_review={"reviewed": 1, "unavailable": 0},
            audio_verification={
                "status": "unavailable",
                "missing_tokens": None,
                "extra_tokens": None,
            },
            caption_alignment={
                "status": "asr_word_timestamps",
                "matched_word_timestamps": 5,
                "script_word_count": 5,
                "timing_integrity_passed": True,
            },
            subtitle_ocr={"status": "passed"},
            scene_audit=[{"final_visual_status": "matched"}],
            technical_ok=True,
        )
        self.assertFalse(decision["share_allowed"])
        self.assertEqual(decision["publication_status"], "blocked")


    def test_auto_voice_synthesizes_each_sentence_as_its_own_chunk(self):
        from pathlib import Path
        from unittest.mock import patch

        script = "আমার নাম রাজু। আমি বাংলাদেশে বসবাস করি।"
        expected = [
            ("bn", "আমার নাম রাজু।"),
            ("bn", "আমি বাংলাদেশে বসবাস করি।"),
        ]
        with patch.object(video_app, "_synthesize_edge_tts_chunks", return_value=[Path("part.wav")]) as synthesize:
            with patch.object(video_app, "_combine_speech_parts", return_value=Path("combined.wav")):
                result = video_app.synthesize_mixed_speech(
                    script, Path("/tmp/test-auto-voice"), voice_mode="auto"
                )

        self.assertEqual(result, Path("combined.wav"))
        self.assertEqual(synthesize.call_args.args[0], expected)
        self.assertEqual(synthesize.call_args.kwargs["timeout_seconds"], 150.0)


    def test_google_tts_fallback_writes_per_chunk_language_manifest(self):
        import json
        import sys
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch

        class FakeGTTS:
            def __init__(self, text, lang, slow=False, timeout=None):
                self.text = text
                self.lang = lang

            def save(self, path):
                Path(path).write_bytes(b"m" * 200)

        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            def fake_ffmpeg(command, timeout=45):
                Path(command[-1]).write_bytes(b"w" * 200)
                return b""

            with patch.object(
                video_app, "_synthesize_edge_tts_chunks",
                side_effect=RuntimeError("Edge unavailable"),
            ):
                with patch.dict(sys.modules, {"gtts": SimpleNamespace(gTTS=FakeGTTS)}):
                    with patch.object(video_app, "run", side_effect=fake_ffmpeg):
                        with patch.object(
                            video_app, "_combine_speech_parts",
                            return_value=folder / "combined.wav",
                        ):
                            result = video_app.synthesize_mixed_speech(
                                "বাংলা কথা। English words.",
                                folder,
                                voice_mode="auto",
                            )

            manifest = json.loads(
                (folder / "speech-manifest.json").read_text(encoding="utf-8")
            )

        self.assertEqual(result, folder / "combined.wav")
        self.assertTrue(any(item["language"] == "bn" for item in manifest))
        self.assertTrue(any(item["language"] == "en" for item in manifest))
        self.assertTrue(all(item["expected_words"] > 0 for item in manifest))
        self.assertIn("বাংলা", " ".join(item["text"] for item in manifest))
        self.assertIn("English", " ".join(item["text"] for item in manifest))



if __name__ == "__main__":
    unittest.main()
