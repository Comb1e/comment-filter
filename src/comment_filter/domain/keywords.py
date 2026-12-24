from dataclasses import dataclass
from enum import Enum


class Origin(Enum):
    MANAGED = "managed"
    MANUAL = "manual"


@dataclass(frozen=True)
class RemoteKeyword:
    text: str
    origin: Origin


@dataclass(frozen=True)
class KeywordDiff:
    to_add: tuple[str, ...]
    to_remove: tuple[str, ...]


def diff_keywords(desired: list[str], remote: list[RemoteKeyword]) -> KeywordDiff:
    wanted = tuple(dict.fromkeys(item.strip() for item in desired if item.strip()))
    wanted_folded = {item.casefold() for item in wanted}
    present = {item.text.casefold() for item in remote}
    to_add = tuple(item for item in wanted if item.casefold() not in present)
    to_remove = tuple(
        item.text
        for item in remote
        if item.origin == Origin.MANAGED and item.text.casefold() not in wanted_folded
    )
    return KeywordDiff(to_add=to_add, to_remove=to_remove)
