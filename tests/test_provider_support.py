import os
import unittest
from pathlib import Path
from unittest import mock

from tests.provider_support import isolate_providers


class ProviderIsolationTest(unittest.TestCase):
    def test_setup_failure_restores_directory_and_credentials(self):
        class BrokenSetup(unittest.TestCase):
            def setUp(self):
                isolate_providers(self, Path("isolated"), NT_ASR_MODEL="local")
                self.assertNotIn("ANTHROPIC_API_KEY", os.environ)
                self.assertNotIn("NT_LLM_PROVIDER", os.environ)
                self.assertEqual(os.environ["NT_ASR_MODEL"], "local")
                raise RuntimeError("setup failed")

            def runTest(self):
                self.fail("setUp should have failed")

        original = Path.cwd()
        with mock.patch.dict(os.environ, ANTHROPIC_API_KEY="fixture", NT_LLM_PROVIDER="invalid"):
            before = os.environ.get("NT_ASR_MODEL")
            result = BrokenSetup().run()
            self.assertEqual(len(result.errors), 1)
            self.assertIn("RuntimeError: setup failed", result.errors[0][1])
            self.assertEqual(os.environ.get("NT_ASR_MODEL"), before)
            self.assertEqual(os.environ["ANTHROPIC_API_KEY"], "fixture")
            self.assertEqual(os.environ["NT_LLM_PROVIDER"], "invalid")
            self.assertEqual(Path.cwd(), original)
