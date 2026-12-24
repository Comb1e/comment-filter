from dataclasses import dataclass
from pathlib import Path
import json
import tomllib

import httpx

from comment_filter.domain.classified import Classified
from comment_filter.domain.policy import Category

_SYSTEM = (
    "你只判断一条评论。只输出一个 JSON 对象，不要输出其它文字。"
    '键为 category、confidence、reason。'
    "category 只能是 ad、vulgar、argument、other。"
    "ad 是引流广告，vulgar 是不雅，argument 是激烈争吵，other 是其余。"
    "confidence 是 0 到 1 的小数。reason 是一句中文。"
)


class ModelUnavailable(Exception):
    pass


@dataclass(frozen=True)
class LlmSettings:
    base_url: str = ""
    api_key: str = ""
    model: str = ""

    @property
    def configured(self) -> bool:
        return bool(self.base_url.strip() and self.api_key.strip() and self.model.strip())


def load_llm_settings(path: Path | None = None) -> LlmSettings:
    file = path or Path("config/secrets.toml")
    if not file.is_file():
        return LlmSettings()
    data = tomllib.loads(file.read_text(encoding="utf-8"))
    section = data.get("llm", {})
    return LlmSettings(
        base_url=str(section.get("base_url", "")),
        api_key=str(section.get("api_key", "")),
        model=str(section.get("model", "")),
    )


def load_llm_timeout(path: Path | None = None) -> float:
    file = path or Path("config/default.toml")
    data = tomllib.loads(file.read_text(encoding="utf-8"))
    return float(data["llm"]["timeout_seconds"])


class ChatModel:
    def __init__(self, settings: LlmSettings, *, http=None, timeout: float | None = None) -> None:
        self.settings = settings
        self._http = http if http is not None else httpx
        self.timeout = load_llm_timeout() if timeout is None else timeout

    def complete(self, text: str, parent_text: str, work_title: str) -> Classified:
        if not self.settings.configured:
            raise ModelUnavailable()
        url = self.settings.base_url.strip().rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.api_key.strip()}",
            "Content-Type": "application/json",
        }
        body = {
            "model": self.settings.model.strip(),
            "temperature": 0,
            "messages": [
                {"role": "system", "content": _SYSTEM},
                {"role": "user", "content": _user_message(text, parent_text, work_title)},
            ],
        }
        try:
            response = self._http.post(url, headers=headers, json=body, timeout=self.timeout)
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            return _parse(content)
        except ModelUnavailable:
            raise
        except Exception:
            raise ModelUnavailable() from None


def _user_message(text: str, parent_text: str, work_title: str) -> str:
    return f"作品标题：{work_title}\n父评论：{parent_text}\n评论：{text}"


def _parse(content: object) -> Classified:
    if not isinstance(content, str):
        raise ValueError("content")
    parsed = json.loads(_strip_fence(content))
    if not isinstance(parsed, dict):
        raise ValueError("object")
    category = Category(str(parsed["category"]))
    confidence = float(parsed["confidence"])
    if not 0.0 <= confidence <= 1.0:
        raise ValueError("confidence")
    return Classified(category, confidence, False, reason=str(parsed.get("reason", "")))


def _strip_fence(content: str) -> str:
    text = content.strip()
    if not text.startswith("```"):
        return text
    lines = text.splitlines()[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()
