from fastapi.testclient import TestClient

from comment_filter.app.api import create_app
from comment_filter.app.desk import Desk
from comment_filter.domain.capabilities import Capability, Support
from comment_filter.domain.disposition import ClassifyInput, Stage, decide
from comment_filter.domain.policy import Category, Thresholds
from comment_filter.poll import live_poll
from comment_filter.router import ModuleKind
from comment_filter.sites.adapter import ActionResult, CommentPage, PageStatus, SyncReport
from comment_filter.sites.catalog import TIKTOK_CAPABILITIES
from comment_filter.sites.enforce import apply_decision, finish_toggle_sync, held_list_decision, skip_missing_toggle
from comment_filter.sites.keywords import finish_keyword_sync
from comment_filter.store.db import Store


class Scripted:
    def __init__(self, *, delete_ok: bool) -> None:
        self.delete_ok = delete_ok
        self.calls: list[tuple[str, str]] = []

    def delete_comment(self, ref: str) -> ActionResult:
        self.calls.append(("delete", ref))
        return ActionResult(ok=self.delete_ok)

    def hide_comment(self, ref: str) -> ActionResult:
        self.calls.append(("hide", ref))
        return ActionResult(ok=True)

    def block_user(self, ref: str) -> ActionResult:
        self.calls.append(("block", ref))
        return ActionResult(ok=True)


def _danger(preview: bool):
    return decide(
        ClassifyInput(
            category=Category.AD,
            confidence=0.95,
            exact_keyword=False,
            keyword_support=Support.NATIVE_SYNC,
            preview=preview,
        ),
        Thresholds(),
    )


def test_failed_delete_hides_then_blocks(tmp_path):
    path = tmp_path / "comment-filter.db"
    desk = Desk(store=Store(path))
    desk.set_login("tiktok", True, "已登录")
    desk.set_preview("tiktok", False)
    adapter = Scripted(delete_ok=False)
    apply_decision(
        desk,
        "tiktok",
        item_id="c1",
        text="看主页",
        adapter=adapter,
        decision=_danger(False),
        ref="c1",
        author_id="u9",
    )
    assert adapter.calls == [("delete", "c1"), ("hide", "c1"), ("block", "u9")]
    assert desk.logs[0].delete is False
    assert desk.logs[0].hide is True
    assert desk.logs[0].block is True
    assert desk.logs[0].reason == "隐藏"
    assert "已执行 · 隐藏" in TestClient(create_app(desk)).get("/").text
    desk.close()
    again = Desk(store=Store(path))
    assert again.logs[0].hide is True
    assert ("hide", "tiktok", "c1") in again.actions
    again.close()


def test_successful_delete_does_not_hide():
    desk = Desk()
    desk.set_login("tiktok", True, "已登录")
    desk.set_preview("tiktok", False)
    adapter = Scripted(delete_ok=True)
    apply_decision(
        desk,
        "tiktok",
        item_id="c1",
        text="看主页",
        adapter=adapter,
        decision=_danger(False),
        ref="c1",
        author_id="u9",
    )
    assert adapter.calls == [("delete", "c1"), ("block", "u9")]
    assert desk.logs[0].delete is True
    assert desk.logs[0].hide is False
    assert desk.logs[0].reason == "模型高置信"


def test_preview_and_logged_out_do_not_call_the_site():
    desk = Desk()
    desk.set_preview("tiktok", True)
    adapter = Scripted(delete_ok=False)
    apply_decision(
        desk,
        "tiktok",
        item_id="c1",
        text="看主页",
        adapter=adapter,
        decision=_danger(True),
        ref="c1",
        author_id="u9",
    )
    assert adapter.calls == []
    assert desk.logs[0].preview is True
    assert desk.logs[0].hide is False
    desk.set_preview("tiktok", False)
    apply_decision(
        desk,
        "tiktok",
        item_id="c2",
        text="再看",
        adapter=adapter,
        decision=_danger(False),
        ref="c2",
        author_id="u9",
    )
    assert adapter.calls == []
    assert [entry.item_id for entry in desk.logs] == ["c1"]


def test_filtered_comment_blocks_without_deleting():
    desk = Desk()
    desk.set_login("tiktok", True, "已登录")
    desk.set_preview("tiktok", False)
    adapter = Scripted(delete_ok=True)
    decision = held_list_decision(False)
    assert decision.stage == Stage.ACTED
    assert decision.delete is False
    assert decision.block is True
    apply_decision(
        desk,
        "tiktok",
        item_id="f1",
        text="被过滤",
        adapter=adapter,
        decision=decision,
        ref="f1",
        author_id="u8",
    )
    assert adapter.calls == [("block", "u8")]


def test_care_mode_failure_does_not_drop_keyword_sync(tmp_path):
    path = tmp_path / "comment-filter.db"
    desk = Desk(store=Store(path))
    finish_keyword_sync(
        desk,
        "tiktok",
        TIKTOK_CAPABILITIES[Capability.KEYWORD_FILTER],
        SyncReport(ok=True, detail="已同步"),
        CommentPage(comments=()),
    )
    finish_toggle_sync(desk, "tiktok", Capability.CARE_MODE, SyncReport(ok=False, detail="同步失败"))
    modules = {(binding.capability, binding.module) for binding in desk.bindings("tiktok")}
    assert (Capability.KEYWORD_FILTER, ModuleKind.KEYWORD_SYNC) in modules
    assert (Capability.CARE_MODE, ModuleKind.STALE_HOLD) in modules
    assert (Capability.KEYWORD_FILTER, ModuleKind.STALE_HOLD) not in modules
    assert desk.held_note["tiktok"] == ""
    page = TestClient(create_app(desk)).get("/")
    assert "屏蔽词：已同步" in page.text
    assert "Care Mode：同步暂停" in page.text
    desk.close()
    again = Desk(store=Store(path))
    again_modules = {(binding.capability, binding.module) for binding in again.bindings("tiktok")}
    assert (Capability.CARE_MODE, ModuleKind.STALE_HOLD) in again_modules
    assert (Capability.KEYWORD_FILTER, ModuleKind.KEYWORD_SYNC) in again_modules
    again.close()


def test_missing_filter_all_stays_unbound_without_an_error(tmp_path):
    path = tmp_path / "comment-filter.db"
    desk = Desk(store=Store(path))
    finish_keyword_sync(
        desk,
        "tiktok",
        TIKTOK_CAPABILITIES[Capability.KEYWORD_FILTER],
        SyncReport(ok=True, detail="已同步"),
        CommentPage(status=PageStatus.READY, comments=()),
    )
    skip_missing_toggle(desk, "tiktok", Capability.HOLD_ALL)
    capabilities = [binding.capability for binding in desk.bindings("tiktok")]
    assert Capability.HOLD_ALL not in capabilities
    assert Capability.KEYWORD_FILTER in capabilities
    desk.close()
    again = Desk(store=Store(path))
    assert Capability.HOLD_ALL not in [binding.capability for binding in again.bindings("tiktok")]
    again.close()


def test_check_does_not_send_while_the_endpoint_is_unverified():
    desk = Desk()
    desk.set_login("tiktok", True, "已登录")
    live_poll("tiktok", desk)
    assert desk.actions == []
    assert desk.logs == []
