import unittest
from unittest.mock import patch

from backend import app as video_app


class ProviderConfigurationDiagnosticsTests(unittest.TestCase):
    def test_missing_cloudflare_credentials_are_reported_without_secrets(self):
        with patch.dict("os.environ", {}, clear=True):
            result = video_app._provider_configuration_status()
        cloudflare = result["cloudflare_workers_ai"]
        self.assertFalse(cloudflare["account_id_configured"])
        self.assertFalse(cloudflare["api_token_configured"])
        self.assertFalse(cloudflare["credentials_configured"])
        self.assertFalse(result["secrets_exposed"])

    def test_configured_cloudflare_credentials_are_only_reported_as_booleans(self):
        with patch.dict("os.environ", {
            "CLOUDFLARE_ACCOUNT_ID": "account-id-test-value",
            "CLOUDFLARE_AI_API_TOKEN": "secret-token-test-value",
        }, clear=True):
            result = video_app._provider_configuration_status()
        self.assertTrue(result["cloudflare_workers_ai"]["credentials_configured"])
        serialized = str(result)
        self.assertNotIn("account-id-test-value", serialized)
        self.assertNotIn("secret-token-test-value", serialized)

    def test_legacy_cloudflare_token_variable_is_supported(self):
        with patch.dict("os.environ", {
            "CLOUDFLARE_ACCOUNT_ID": "account-id-test-value",
            "CLOUDFLARE_API_TOKEN": "legacy-secret-test-value",
        }, clear=True):
            result = video_app._provider_configuration_status()
        self.assertTrue(result["cloudflare_workers_ai"]["credentials_configured"])
        self.assertNotIn("legacy-secret-test-value", str(result))

    def test_espeak_remains_disabled_and_publication_gate_stays_fail_closed(self):
        with patch.dict("os.environ", {}, clear=True):
            result = video_app._provider_configuration_status()
        self.assertFalse(result["automatic_voice"]["espeak_ng_enabled"])
        self.assertTrue(result["publication_safety"]["fail_closed"])
        self.assertTrue(result["publication_safety"]["unverified_scene_images_block_sharing"])


if __name__ == "__main__":
    unittest.main()
