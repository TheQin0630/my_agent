import json
import os
from pathlib import Path
from dataclasses import dataclass
from time import perf_counter
from typing import Any, Dict, List, Optional
from urllib import error, request

from opentelemetry.propagate import inject
from observability import TelemetryCollector


class LLMClientError(RuntimeError):
    pass


@dataclass
class OpenAICompatibleConfig:
    api_key: str
    base_url: str
    model: str
    temperature: float = 0.2
    provider: str = "openai_compatible"


class OpenAICompatibleClient:
    def __init__(
        self,
        config: OpenAICompatibleConfig,
        telemetry: Optional[TelemetryCollector] = None,
    ) -> None:
        self.config = config
        self.telemetry = telemetry

    @classmethod
    def from_env(
        cls,
        telemetry: Optional[TelemetryCollector] = None,
    ) -> tuple[Optional["OpenAICompatibleClient"], str]:
        loaded_from = _load_env_file()

        provider = os.getenv("LLM_PROVIDER", "openai_compatible").strip().lower()
        if provider == "ollama":
            model = os.getenv("OLLAMA_MODEL") or os.getenv("LLM_MODEL")
            if not model:
                return None, loaded_from

            base_url = os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434"
            base_url = base_url.rstrip("/")
            if not base_url.endswith("/v1"):
                base_url = f"{base_url}/v1"

            return cls(
                OpenAICompatibleConfig(
                    api_key=os.getenv("OLLAMA_API_KEY", "ollama"),
                    base_url=base_url,
                    model=model,
                    temperature=_read_temperature(),
                    provider="ollama",
                ),
                telemetry=telemetry,
            ), loaded_from

        api_key = (
            os.getenv("OPENAI_API_KEY")
            or os.getenv("LLM_API_KEY")
            or os.getenv("DEEPSEEK_API_KEY")
        )
        if not api_key:
            return None, loaded_from

        base_url = (
            os.getenv("OPENAI_BASE_URL")
            or os.getenv("LLM_BASE_URL")
            or os.getenv("DEEPSEEK_BASE_URL")
            or "https://api.openai.com/v1"
        )
        model = (
            os.getenv("OPENAI_MODEL")
            or os.getenv("LLM_MODEL")
            or os.getenv("DEEPSEEK_MODEL")
            or "gpt-4o-mini"
        )
        return cls(
            OpenAICompatibleConfig(
                api_key=api_key,
                base_url=base_url.rstrip("/"),
                model=model,
                temperature=_read_temperature(),
            ),
            telemetry=telemetry,
        ), loaded_from

    def chat(self, messages: List[Dict[str, str]]) -> str:
        started = perf_counter()
        success = True
        payload: Dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
        }

        headers = {"Content-Type": "application/json"}
        if self.config.provider != "ollama":
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        if self.telemetry:
            inject(headers)

        req = request.Request(
            f"{self.config.base_url}/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )

        span = (
            self.telemetry.span(
                "dependency.llm",
                {
                    "dependency.provider": self.config.provider,
                    "gen_ai.request.model": self.config.model,
                },
            )
            if self.telemetry
            else _NullContext()
        )
        try:
            with span:
                try:
                    with request.urlopen(req, timeout=60) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                except error.HTTPError as exc:
                    detail = exc.read().decode("utf-8", errors="ignore")
                    raise LLMClientError(f"LLM 请求失败: HTTP {exc.code} {detail}") from exc
                except error.URLError as exc:
                    raise LLMClientError(f"LLM 请求失败: {exc.reason}") from exc

                try:
                    return data["choices"][0]["message"]["content"].strip()
                except (KeyError, IndexError, AttributeError, TypeError) as exc:
                    raise LLMClientError("LLM 响应格式异常。") from exc
        except Exception:
            success = False
            raise
        finally:
            if self.telemetry:
                self.telemetry.record_dependency(
                    "llm",
                    "chat_completion",
                    success,
                    int((perf_counter() - started) * 1000),
                )


class _NullContext:
    def __enter__(self):
        return None

    def __exit__(self, exc_type, exc_value, traceback):
        return False


def _read_temperature() -> float:
    temperature_raw = (
        os.getenv("LLM_TEMPERATURE")
        or os.getenv("OPENAI_TEMPERATURE")
        or os.getenv("DEEPSEEK_TEMPERATURE")
        or "0.2"
    )
    try:
        return float(temperature_raw)
    except ValueError:
        return 0.2


def _load_env_file(env_path: str = ".env") -> str:
    if getattr(_load_env_file, "_loaded", False):
        return getattr(_load_env_file, "_loaded_from", "none")

    script_dir = Path(__file__).resolve().parent
    candidate_paths = [script_dir / env_path, script_dir / ".env.example", Path.cwd() / env_path, Path.cwd() / ".env.example"]
    loaded_from = "none"

    for candidate_path in candidate_paths:
        if not os.path.exists(candidate_path):
            continue

        loaded_from = Path(candidate_path).name
        with open(candidate_path, "r", encoding="utf-8") as env_file:
            for raw_line in env_file:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue

                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")

                if key and key not in os.environ:
                    os.environ[key] = value

        if Path(candidate_path).name == Path(env_path).name:
            break

    _load_env_file._loaded = True
    _load_env_file._loaded_from = loaded_from
    return loaded_from
