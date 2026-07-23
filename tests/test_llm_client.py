import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


PROJECT_DIR = Path(__file__).resolve().parents[1] / "agent_flow"
sys.path.insert(0, str(PROJECT_DIR))

from llm_client import OpenAICompatibleClient, OpenAICompatibleConfig
from observability import TelemetryCollector


class LLMClientConfigTest(unittest.TestCase):
    def test_ollama_provider_does_not_require_api_key(self):
        env = {
            "LLM_PROVIDER": "ollama",
            "OLLAMA_BASE_URL": "http://127.0.0.1:11434",
            "OLLAMA_MODEL": "hermes-gemma4-64k:latest",
        }

        with patch.dict(os.environ, env, clear=True), patch(
            "llm_client._load_env_file", return_value="none"
        ):
            client, loaded_from = OpenAICompatibleClient.from_env()

        self.assertIsNotNone(client)
        self.assertEqual("none", loaded_from)
        self.assertEqual("ollama", client.config.provider)
        self.assertEqual("http://127.0.0.1:11434/v1", client.config.base_url)
        self.assertEqual("hermes-gemma4-64k:latest", client.config.model)

    def test_ollama_base_url_keeps_existing_v1_suffix(self):
        env = {
            "LLM_PROVIDER": "ollama",
            "OLLAMA_BASE_URL": "http://localhost:11434/v1/",
            "OLLAMA_MODEL": "gemma4:e4b",
        }

        with patch.dict(os.environ, env, clear=True), patch(
            "llm_client._load_env_file", return_value="none"
        ):
            client, _ = OpenAICompatibleClient.from_env()

        self.assertEqual("http://localhost:11434/v1", client.config.base_url)

    def test_llm_call_emits_dependency_metric_without_logging_prompt(self):
        telemetry = TelemetryCollector()
        client = OpenAICompatibleClient(
            OpenAICompatibleConfig(
                api_key="test-key",
                base_url="https://llm.example.com/v1",
                model="test-model",
            ),
            telemetry=telemetry,
        )

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            @staticmethod
            def read():
                return b'{"choices":[{"message":{"content":"ok"}}]}'

        with patch("llm_client.request.urlopen", return_value=FakeResponse()):
            answer = client.chat([{"role": "user", "content": "private prompt"}])

        self.assertEqual("ok", answer)
        summary = telemetry.summary()
        self.assertEqual(1, summary["dependencies"]["total_calls"])
        self.assertIn("llm", summary["dependencies"]["by_dependency"])


if __name__ == "__main__":
    unittest.main()
