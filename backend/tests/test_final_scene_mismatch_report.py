import unittest

from backend import app as video_app


class FinalSceneMismatchReportTests(unittest.TestCase):
    def test_report_uses_final_topic_graphic_mismatch_status(self):
        label = video_app._scene_audit_status_label({
            "semantic_status": "not_reviewed",
            "final_visual_status": "topic_graphic_mismatched",
        })
        self.assertIn("চূড়ান্ত বিষয়ভিত্তিক গ্রাফিকের অমিল", label)

    def test_report_does_not_hide_final_graphic_review_unavailable(self):
        label = video_app._scene_audit_status_label({
            "semantic_status": "not_reviewed",
            "final_visual_status": "topic_graphic_unavailable",
        })
        self.assertIn("যাচাইয়ের উত্তর পাওয়া যায়নি", label)

    def test_report_prefers_final_recovered_image_match(self):
        label = video_app._scene_audit_status_label({
            "semantic_status": "mismatched",
            "final_visual_status": "retry_matched",
        })
        self.assertIn("চূড়ান্ত ছবিতে পুনরায় যাচাইয়ে মিলেছে", label)

    def test_recovered_first_attempt_mismatch_is_not_reported_as_final_mismatch(self):
        audit = [{
            "semantic_status": "mismatched",
            "final_visual_status": "retry_matched",
        }]
        self.assertEqual(video_app._unresolved_final_scene_mismatches(audit), 0)

    def test_unresolved_final_mismatch_is_reported(self):
        audit = [{
            "semantic_status": "mismatched",
            "final_visual_status": "retry_mismatched",
        }]
        self.assertEqual(video_app._unresolved_final_scene_mismatches(audit), 1)

    def test_final_topic_graphic_mismatch_is_reported(self):
        audit = [{"final_visual_status": "topic_graphic_mismatched"}]
        self.assertEqual(video_app._unresolved_final_scene_mismatches(audit), 1)


    def test_final_scene_counts_are_once_per_selected_scene_not_retry_attempts(self):
        audit = [
            {"semantic_status": "mismatched", "final_visual_status": "retry_matched"},
            {"semantic_status": "mismatched", "final_visual_status": "topic_graphic_mismatched"},
            {"semantic_status": "not_reviewed", "final_visual_status": "topic_graphic_unavailable"},
            {"semantic_status": "not_reviewed", "final_visual_status": "not_reviewed"},
        ]
        self.assertEqual(video_app._final_scene_review_counts(audit), {
            "total": 4, "matched": 1, "mismatched": 1,
            "unavailable": 1, "not_reviewed": 1,
        })

    def test_successful_final_image_is_not_reported_as_mismatch(self):
        audit = [{"semantic_status": "retry_matched", "final_visual_status": "matched"}]
        self.assertEqual(video_app._unresolved_final_scene_mismatches(audit), 0)


if __name__ == "__main__":
    unittest.main()


class UniversalVisualPromptTests(unittest.TestCase):
    def test_unknown_subject_does_not_default_to_education(self):
        prompt = video_app._english_visual_prompt("একটি অজানা বিষয় নিয়ে আলোচনা")
        self.assertIn("user-requested video", prompt)
        self.assertNotIn("educational video", prompt)
        self.assertNotIn("educational scene", prompt)

    def test_visual_prompt_supports_non_educational_genres(self):
        prompt = video_app._english_visual_prompt(
            "একটি প্রেমের গল্পে দুজন মানুষের দেখা হওয়া",
            "A cinematic romantic scene with two people meeting at a riverside"
        )
        self.assertIn("user-requested video", prompt)
        self.assertIn("romantic", prompt)
        self.assertNotIn("educational video", prompt)

    def test_planner_prompt_is_not_limited_to_educational_content(self):
        import inspect
        source = inspect.getsource(video_app._plan_scene_visual_prompts)
        self.assertIn("ANY subject, genre, or audience", source)
        self.assertNotIn("Bangladeshi educational video", source)
