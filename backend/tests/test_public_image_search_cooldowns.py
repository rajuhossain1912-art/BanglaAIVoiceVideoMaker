import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from backend import app as video_app


class PublicImageSearchCooldownTests(unittest.TestCase):
    def setUp(self):
        video_app.IMAGE_PROVIDER_COOLDOWN_UNTIL.clear()

    def tearDown(self):
        video_app.IMAGE_PROVIDER_COOLDOWN_UNTIL.clear()

    def test_rate_limited_provider_gets_bounded_cooldown(self):
        error = HTTPError("https://example.test", 429, "Too Many Requests", {}, None)
        with patch.object(video_app.time, "time", return_value=1000.0):
            seconds = video_app._set_image_search_provider_cooldown(
                "Openverse-Search", error, "retry later"
            )
            self.assertEqual(seconds, 900)
            self.assertEqual(
                video_app.IMAGE_PROVIDER_COOLDOWN_UNTIL["Openverse-Search"],
                1900.0,
            )

    def test_daily_quota_429_waits_until_next_utc_day(self):
        error = HTTPError("https://example.test", 429, "Too Many Requests", {}, None)
        with patch.object(video_app.time, "time", return_value=1000.0):
            seconds = video_app._set_image_search_provider_cooldown(
                "Wikimedia-Commons-Search",
                error,
                "used up your daily free allocation",
            )
            self.assertGreaterEqual(seconds, 86400 - 1000)
            self.assertEqual(
                video_app.IMAGE_PROVIDER_COOLDOWN_UNTIL["Wikimedia-Commons-Search"],
                1000.0 + seconds,
            )

    def test_openverse_is_not_called_during_provider_cooldown(self):
        video_app.IMAGE_PROVIDER_COOLDOWN_UNTIL["Openverse-Search"] = 2000.0
        with (
            patch.object(video_app.time, "time", return_value=1000.0),
            patch.object(video_app.urllib.request, "urlopen") as urlopen,
        ):
            image, credit = video_app.find_openverse_image(
                "A student reading a book", __import__("pathlib").Path("/tmp")
            )
        self.assertIsNone(image)
        self.assertEqual(credit, "")
        urlopen.assert_not_called()

    def test_wikimedia_is_not_called_during_provider_cooldown(self):
        video_app.IMAGE_PROVIDER_COOLDOWN_UNTIL["Wikimedia-Commons-Search"] = 2000.0
        with (
            patch.object(video_app.time, "time", return_value=1000.0),
            patch.object(video_app, "find_openverse_image", return_value=(None, "")),
            patch.object(video_app.urllib.request, "urlopen") as urlopen,
        ):
            image, credit = video_app.find_contextual_image(
                "A student reading a book", __import__("pathlib").Path("/tmp")
            )
        self.assertIsNone(image)
        self.assertEqual(credit, "")
        urlopen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
