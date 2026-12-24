from dataclasses import dataclass
from enum import Enum
from pathlib import Path
import tomllib


class Category(Enum):
    AD = "ad"
    VULGAR = "vulgar"
    ARGUMENT = "argument"
    OTHER = "other"


@dataclass(frozen=True)
class Thresholds:
    auto_act: float = 0.9
    review: float = 0.6


@dataclass(frozen=True)
class Policy:
    ad_keywords: tuple[str, ...] = ()
    vulgar_keywords: tuple[str, ...] = ()
    whitelist_user_ids: tuple[str, ...] = ()


def load_thresholds(path: Path) -> Thresholds:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    section = data["thresholds"]
    return Thresholds(auto_act=float(section["auto_act"]), review=float(section["review"]))


def load_policy(path: Path) -> Policy:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    keywords = data.get("keywords", {})
    whitelist = data.get("whitelist", {})
    return Policy(
        ad_keywords=_words(keywords.get("ads", [])),
        vulgar_keywords=_words(keywords.get("vulgar", [])),
        whitelist_user_ids=_words(whitelist.get("user_ids", [])),
    )


def keyword_category(text: str, policy: Policy) -> Category | None:
    folded = text.casefold().strip()
    if _contains(folded, policy.vulgar_keywords):
        return Category.VULGAR
    if _contains(folded, policy.ad_keywords):
        return Category.AD
    return None


def _words(values: list[str]) -> tuple[str, ...]:
    return tuple(item.strip() for item in values if item.strip())


def _contains(folded: str, words: tuple[str, ...]) -> bool:
    return any(word.casefold() in folded for word in words)
