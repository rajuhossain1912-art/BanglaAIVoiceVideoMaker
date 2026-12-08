import unittest

from backend import app as video_app


class SceneImageReviewQuestionTests(unittest.TestCase):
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

    def test_motivational_scene_rejects_unmentioned_agriculture(self):
        question = video_app._scene_image_review_question(
            "A person practicing a skill at a desk",
            "হাল ছেড়ে দেওয়া যাবে না, প্রতিদিন চেষ্টা করতে হবে",
        )

        self.assertIn("does not mention agriculture", question)
        self.assertIn("MUST return match false", question)


if __name__ == "__main__":
    unittest.main()
