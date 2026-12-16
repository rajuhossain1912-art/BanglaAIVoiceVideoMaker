import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from backend import app as video_app


class ImageProviderFailureCooldownTests(unittest.TestCase):
    def test_bad_request_gets_long_cooldown(self):
        error = HTTPError("https://example.test", 400, "Bad Request", {}, None)
        self.assertEqual(video_app._image_provider_cooldown_seconds(error), 6 * 60 * 60)

    def test_daily_quota_waits_until_next_utc_day(self):
        error = HTTPError("https://example.test", 429, "Too Many Requests", {}, None)
        with patch.object(video_app.time, "time", return_value=1000.0):
            seconds = video_app._image_provider_cooldown_seconds(
                error, "used up your daily free allocation"
            )
        self.assertGreaterEqual(seconds, 86400 - 1000)

    def test_retired_cloudflare_models_are_filtered_from_environment(self):
        with patch.dict("os.environ", {
            "CLOUDFLARE_IMAGE_MODELS": (
                "@cf/lykon/dreamshaper-8-lcm,"
                "@cf/black-forest-labs/flux-1-schnell,"
                "@cf/bytedance/stable-diffusion-xl-lightning"
            )
        }, clear=True):
            self.assertEqual(
                video_app._configured_cloudflare_image_models(),
                ["@cf/black-forest-labs/flux-1-schnell"],
            )

    def test_default_cloudflare_model_list_uses_one_candidate(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(
                video_app._configured_cloudflare_image_models(),
                ["@cf/black-forest-labs/flux-1-schnell"],
            )


if __name__ == "__main__":
    unittest.main()
