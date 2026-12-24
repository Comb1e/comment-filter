from collections.abc import Mapping

from comment_filter.domain.capabilities import Capability
from comment_filter.sites.adapter import (
    ActionResult,
    CommentPage,
    LoginStatus,
    PageStatus,
    SyncReport,
)


class FakeAdapter:
    def __init__(self, held: CommentPage | None = None, logged_in: bool = False) -> None:
        self.calls: list[tuple[str, object]] = []
        self.held = held if held is not None else CommentPage(status=PageStatus.UNSUPPORTED)
        self.logged_in = logged_in

    def login_status(self) -> LoginStatus:
        self.calls.append(("login_status", None))
        return LoginStatus(self.logged_in)

    def sync_keywords(self, managed: list[str]) -> SyncReport:
        self.calls.append(("sync_keywords", tuple(managed)))
        return SyncReport(ok=True)

    def sync_toggles(self, toggles: Mapping[Capability, bool]) -> SyncReport:
        self.calls.append(("sync_toggles", dict(toggles)))
        return SyncReport(ok=True)

    def fetch_comments(self, cursor: str | None) -> CommentPage:
        self.calls.append(("fetch_comments", cursor))
        return CommentPage()

    def fetch_held_comments(self, cursor: str | None) -> CommentPage:
        self.calls.append(("fetch_held_comments", cursor))
        return self.held

    def delete_comment(self, ref: str) -> ActionResult:
        self.calls.append(("delete_comment", ref))
        return ActionResult(ok=True)

    def hide_comment(self, ref: str) -> ActionResult:
        self.calls.append(("hide_comment", ref))
        return ActionResult(ok=True)

    def block_user(self, ref: str) -> ActionResult:
        self.calls.append(("block_user", ref))
        return ActionResult(ok=True)
