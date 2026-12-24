from fastapi.testclient import TestClient

from comment_filter.app.api import create_app
from comment_filter.app.desk import Desk
from comment_filter.domain.capabilities import Capability, Support
from comment_filter.domain.disposition import ClassifyInput, Stage, decide
from comment_filter.domain.keywords import Origin, RemoteKeyword
from comment_filter.domain.policy import Category, Thresholds
from comment_filter.router import ModuleKind
from comment_filter.sites.adapter import CommentPage, PageStatus, SyncReport
from comment_filter.sites.catalog import DOUYIN_CAPABILITIES
from comment_filter.sites.keywords import HELD_NOTE, finish_keyword_sync, may_local_delete, push_keywords
from comment_filter.store.db import Store


class Book:
    def __init__(self, remote: list[RemoteKeyword], ok: bool) -> None:
        self.remote = remote
        self.ok = ok
        self.written = None

    def write(self, diff):
        self.written = diff
        if not self.ok:
            return SyncReport(ok=False, detail="同步失败")
        return SyncReport(ok=True, detail="已同步")


def test_sync_keeps_manual_words_and_replaces_managed_ones():
    book = Book(
        [RemoteKeyword("手工", Origin.MANUAL), RemoteKeyword("旧词", Origin.MANAGED)],
        ok=True,
    )
    diff, report = push_keywords(book.remote, ["手工", "新词"], book.write)
    assert report.ok is True
    assert diff.to_add == ("新词",)
    assert diff.to_remove == ("旧词",)
    assert "手工" not in diff.to_add
    assert "手工" not in diff.to_remove
    assert book.written == diff


def test_failed_sync_holds_and_does_not_delete_locally():
    desk = Desk()
    report = SyncReport(ok=False, detail="同步失败")
    finish_keyword_sync(
        desk,
        "douyin",
        Support.NATIVE_SYNC,
        report,
        CommentPage(status=PageStatus.UNSUPPORTED),
    )
    modules = [binding.module for binding in desk.bindings("douyin")]
    assert ModuleKind.STALE_HOLD in modules
    assert ModuleKind.KEYWORD_SYNC not in modules
    assert ModuleKind.KEYWORD_LOCAL_ENFORCE not in modules
    assert may_local_delete(desk.bindings("douyin")) is False
    decision = decide(
        ClassifyInput(
            category=Category.AD,
            confidence=1,
            exact_keyword=True,
            keyword_support=Support.NATIVE_SYNC,
            keyword_sync_ok=False,
            preview=False,
        ),
        Thresholds(),
    )
    assert decision.stage == Stage.NEEDS_REVIEW
    assert decision.delete is False
    assert decision.block is False


def test_synced_keyword_without_a_hit_list_cannot_block(tmp_path):
    path = tmp_path / "comment-filter.db"
    desk = Desk(store=Store(path))
    finish_keyword_sync(
        desk,
        "douyin",
        DOUYIN_CAPABILITIES[Capability.KEYWORD_FILTER],
        SyncReport(ok=True, detail="已同步"),
        CommentPage(status=PageStatus.UNSUPPORTED),
    )
    assert may_local_delete(desk.bindings("douyin")) is False
    assert may_local_delete(desk.bindings("bilibili")) is True
    page = TestClient(create_app(desk)).get("/")
    assert HELD_NOTE in page.text
    desk.close()
    again = Desk(store=Store(path))
    assert again.held_note["douyin"] == HELD_NOTE
    assert Capability.KEYWORD_FILTER not in again.sync_ok["douyin"]
    again.close()
