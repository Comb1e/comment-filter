from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from comment_filter.domain.capabilities import Capability


class PageStatus(Enum):
    READY = "ready"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True)
class RemoteComment:
    remote_id: str
    author_id: str
    text: str
    work_title: str
    parent_text: str = ""


@dataclass(frozen=True)
class CommentPage:
    status: PageStatus = PageStatus.READY
    comments: tuple[RemoteComment, ...] = ()
    cursor: str | None = None


@dataclass(frozen=True)
class SyncReport:
    ok: bool
    detail: str = ""


@dataclass(frozen=True)
class ActionResult:
    ok: bool
    detail: str = ""


@dataclass(frozen=True)
class LoginStatus:
    logged_in: bool
    detail: str = ""


class SiteAdapter(Protocol):
    def login_status(self) -> LoginStatus: ...

    def sync_keywords(self, managed: list[str]) -> SyncReport: ...

    def sync_toggles(self, toggles: Mapping[Capability, bool]) -> SyncReport: ...

    def fetch_comments(self, cursor: str | None) -> CommentPage: ...

    def fetch_held_comments(self, cursor: str | None) -> CommentPage: ...

    def delete_comment(self, ref: str) -> ActionResult: ...

    def hide_comment(self, ref: str) -> ActionResult: ...

    def block_user(self, ref: str) -> ActionResult: ...


def interpret_held(page: CommentPage) -> tuple[RemoteComment, ...] | None:
    # None means the site has no hit list. An empty tuple means that list exists and is empty.
    if page.status is PageStatus.UNSUPPORTED:
        return None
    return page.comments
