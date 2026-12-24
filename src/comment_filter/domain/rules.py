from dataclasses import dataclass
from pathlib import Path
import re
import tomllib

_LINK = re.compile(r"https?://|www\.", re.IGNORECASE)
_PHONE = re.compile(r"1[3-9]\d{9}")


@dataclass(frozen=True)
class RuleSettings:
    homophones: tuple[str, ...] = ()


def load_rules(path: Path | None = None) -> RuleSettings:
    file = path or Path("config/default.toml")
    data = tomllib.loads(file.read_text(encoding="utf-8"))
    words = data.get("rules", {}).get("homophones", [])
    return RuleSettings(homophones=tuple(word.strip() for word in words if str(word).strip()))


def is_suspect(text: str, rules: RuleSettings) -> bool:
    if _LINK.search(text) or _PHONE.search(text):
        return True
    folded = text.casefold()
    return any(word.casefold() in folded for word in rules.homophones)
