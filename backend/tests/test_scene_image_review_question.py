import unittest

from backend import app as video_app


class SceneImageReviewQuestionTests(unittest.TestCase):

    def test_visual_prompt_review_fails_closed_without_credentials(self):
        import os
        from unittest.mock import patch

        prompts = ["A student reading a book at a desk"]
        with patch.dict(os.environ, {}, clear=True):
            reviewed = video_app._review_scene_visual_prompts(
                ["একজন শিক্ষার্থী বই পড়ছে"], prompts,
                ["planner", "reviewer"], "planner"
            )
        self.assertIsNone(reviewed)

    def test_visual_prompt_review_fails_closed_without_independent_model(self):
        import os
        from unittest.mock import patch

        prompts = ["A student reading a book at a desk"]
        env = {"CLOUDFLARE_ACCOUNT_ID": "test", "CLOUDFLARE_AI_API_TOKEN": "test"}
        with patch.dict(os.environ, env, clear=True):
            reviewed = video_app._review_scene_visual_prompts(
                ["একজন শিক্ষার্থী বই পড়ছে"], prompts, ["planner"], "planner"
            )
        self.assertIsNone(reviewed)

    def test_visual_prompt_review_fails_closed_when_reviewer_quota_is_unavailable(self):
        import os
        import urllib.error
        from unittest.mock import patch

        prompts = ["A student reading a book at a desk"]
        env = {"CLOUDFLARE_ACCOUNT_ID": "test", "CLOUDFLARE_AI_API_TOKEN": "test"}
        quota_error = urllib.error.HTTPError(
            "https://example.invalid", 429, "quota exhausted", {}, None
        )
        with patch.dict(os.environ, env, clear=True):
            with patch("backend.app.urllib.request.urlopen", side_effect=quota_error):
                reviewed = video_app._review_scene_visual_prompts(
                    ["একজন শিক্ষার্থী বই পড়ছে"], prompts,
                    ["planner", "reviewer"], "planner"
                )
        self.assertIsNone(reviewed)


    def test_image_review_has_a_short_structured_retry_question(self):
        photo_questions = video_app._scene_image_review_questions(
            "A student reading a book at a desk",
            "একজন শিক্ষার্থী বই পড়ছে",
        )
        self.assertEqual(len(photo_questions), 2)
        self.assertNotEqual(photo_questions[0], photo_questions[1])
        self.assertIn("main subject AND action", photo_questions[1])
        self.assertIn('"match": true or false', photo_questions[1])
        self.assertIn("Do not infer anything outside the image", photo_questions[1])

    def test_topic_graphic_retry_ignores_captions_and_requires_visible_symbols(self):
        questions = video_app._scene_image_review_questions(
            "A person using a white cane to navigate a public walkway",
            "একজন ব্যক্তি সাদা ছড়ি ব্যবহার করে চলছেন",
            image_kind="topic_graphic",
        )
        self.assertEqual(len(questions), 2)
        self.assertIn("visible symbols, objects and actions", questions[1])
        self.assertIn("Ignore captions", questions[1])
        self.assertIn("If unclear, set match false", questions[1])

    def test_image_review_retries_after_unparseable_primary_response(self):
        import json
        import os
        import tempfile
        from pathlib import Path
        from unittest.mock import MagicMock, patch
        from PIL import Image

        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "scene.png"
            Image.new("RGB", (32, 48), (80, 120, 160)).save(image_path)
            payloads = [
                {"result": {"response": "I cannot provide structured output."}},
                {"result": {"response": json.dumps({
                    "match": True,
                    "confidence": 0.95,
                    "description": "A student reading a book at a desk",
                    "reason": "The visible student is reading a book at a desk",
                })}},
            ]
            responses = []
            for payload in payloads:
                response = MagicMock()
                response.__enter__.return_value = response
                response.read.return_value = json.dumps(payload).encode("utf-8")
                responses.append(response)

            env = {
                "CLOUDFLARE_ACCOUNT_ID": "test-account",
                "CLOUDFLARE_AI_API_TOKEN": "test-token",
            }
            with patch.dict(os.environ, env, clear=True):
                with patch.object(video_app, "_IMAGE_REVIEW_QUOTA_EXHAUSTED", False):
                    with patch.object(video_app, "_IMAGE_REVIEW_RATE_LIMIT_UNTIL", 0.0):
                        with patch(
                            "backend.app.urllib.request.urlopen",
                            side_effect=responses,
                        ) as mocked_urlopen:
                            # This test isolates retry behavior. Scene-evidence
                            # matching is covered by its dedicated unit tests.
                            with patch.object(
                                video_app,
                                "_scene_description_supports_visual_prompt",
                                return_value=(True, "test_visible_evidence"),
                            ):
                                result = video_app._review_generated_image_against_scene(
                                    image_path,
                                    "একজন শিক্ষার্থী বই পড়ছে",
                                    "A student reading a book at a desk",
                                )

            self.assertEqual(mocked_urlopen.call_count, 2)
            self.assertIsNotNone(result)
            self.assertTrue(result["match"])

    def test_action_anchor_matching_ignores_substrings_inside_other_words(self):
        accepted, reason = video_app._scene_description_supports_visual_prompt(
            "A student reading a book at a desk in an educational setting for "
            "understanding and natural light.",
            "A student reading a book at a desk",
        )
        self.assertTrue(accepted, reason)

    def test_full_prompt_evidence_survives_short_model_excerpt(self):
        planner = (
            "A Bangladeshi adult in a documentary setting "
            + "with natural light and realistic details " * 8
            + "walking along a rural village path"
        )
        evidence_text, model_excerpt = video_app._scene_visual_review_texts(
            "একটি সাধারণ অনুপ্রেরণামূলক বক্তব্য", planner
        )

        self.assertIn("walking along a rural village path", evidence_text)
        self.assertNotIn("walking along a rural village path", model_excerpt)
        accepted, reason = video_app._scene_description_supports_visual_prompt(
            evidence_text, "A man walking along a rural village path"
        )
        self.assertTrue(accepted, reason)

    def test_photo_review_requires_direct_subject_and_action_evidence(self):
        question = video_app._scene_image_review_question(
            "A student reading a book at a desk",
            "একজন শিক্ষার্থী বই পড়ছে",
        )

        self.assertIn("Require direct visual evidence", question)
        self.assertIn("specific subject, object, and action", question)
        self.assertIn("loosely related activity", question)
        self.assertIn("Do not infer missing objects or actions", question)
        self.assertIn("return match false", question)

    def test_rejects_caption_with_unrelated_action_even_when_model_says_match(self):
        planned = "A person carefully planting a small green sapling into soil in a garden"
        unrelated = "An older man is working on a small metal object in a workshop"
        ok, reason = video_app._scene_description_supports_visual_prompt(planned, unrelated)
        self.assertFalse(ok)
        self.assertEqual(reason, "visible_description_does_not_support_planned_action")

    def test_fails_closed_when_prompt_has_no_supported_action_anchor(self):
        planned = "A realistic educational scene in Bangladesh"
        unrelated = "A man is carefully working on a metal object with a small tool"
        ok, reason = video_app._scene_description_supports_visual_prompt(planned, unrelated)
        self.assertFalse(ok)
        self.assertEqual(reason, "planned_visual_prompt_has_no_supported_action_anchor")

    def test_rejects_same_action_with_wrong_scene_object(self):
        planned = "A determined young man walking along a rural village path at sunrise"
        visible = "A stick figure walking up a set of stairs against a green background"
        ok, reason = video_app._scene_description_supports_visual_prompt(planned, visible)
        self.assertFalse(ok)
        self.assertEqual(reason, "visible_description_missing_planned_subject_or_object")

    def test_rejects_planting_scene_when_caption_only_shows_stairs(self):
        planned = "Hands planting a small green sapling into rich soil in a garden"
        visible = "A stick figure walking up beige rectangular steps"
        ok, reason = video_app._scene_description_supports_visual_prompt(planned, visible)
        self.assertFalse(ok)
        self.assertEqual(reason, "visible_description_does_not_support_planned_action")

    def test_accepts_caption_with_same_planned_action(self):
        planned = "A person walking steadily along a long village path"
        visible = "A man walking down a paved path lined with trees"
        ok, reason = video_app._scene_description_supports_visual_prompt(planned, visible)
        self.assertTrue(ok)

    def test_rejects_reading_when_plan_requires_writing(self):
        planned = "A student writing notes in a notebook at a desk"
        visible = "A young woman is reading a red book in a library"
        ok, reason = video_app._scene_description_supports_visual_prompt(planned, visible)
        self.assertFalse(ok)
        self.assertEqual(reason, "visible_description_does_not_support_planned_action")

    def test_motivational_scene_rejects_unmentioned_agriculture(self):
        question = video_app._scene_image_review_question(
            "A person practicing a skill at a desk",
            "হাল ছেড়ে দেওয়া যাবে না, প্রতিদিন চেষ্টা করতে হবে",
        )

        self.assertIn("does not mention agriculture", question)
        self.assertIn("MUST return match false", question)

    def test_rejects_partial_action_evidence_when_one_planned_action_is_missing(self):
        planned = "A person walking along a village path while carrying a notebook"
        visible = "A man walking along a village path with no object in his hands"
        ok, reason = video_app._scene_description_supports_visual_prompt(planned, visible)
        self.assertFalse(ok)
        self.assertEqual(reason, "visible_description_does_not_support_planned_action")

    def test_accepts_scene_when_all_planned_actions_are_visible(self):
        planned = "A person walking along a village path while carrying a notebook"
        visible = "A man walking along a village path and carrying a notebook"
        ok, reason = video_app._scene_description_supports_visual_prompt(planned, visible)
        self.assertTrue(ok)
    def test_accepts_static_sky_scene_when_planned_objects_are_visible(self):
        planned = "A clear blue sky with soft white clouds and sunlight"
        visible = "Soft white clouds against a clear blue sky with sunlight"
        ok, reason = video_app._scene_description_supports_visual_prompt(planned, visible)
        self.assertTrue(ok)
        self.assertEqual(reason, "planned_static_subject_has_visible_object_support")

    def test_rejects_static_sky_scene_when_clouds_are_missing(self):
        planned = "A clear blue sky with soft white clouds"
        visible = "A purple mountain range beneath a yellow sun"
        ok, reason = video_app._scene_description_supports_visual_prompt(planned, visible)
        self.assertFalse(ok)
        self.assertEqual(reason, "visible_description_missing_planned_subject_or_object")

    def test_rejects_generic_prompt_even_when_caption_has_objects(self):
        planned = "A realistic educational scene in Bangladesh"
        visible = "A person walking along a rural road"
        ok, reason = video_app._scene_description_supports_visual_prompt(planned, visible)
        self.assertFalse(ok)
        self.assertEqual(reason, "planned_visual_prompt_has_no_supported_action_anchor")


if __name__ == "__main__":
    unittest.main()