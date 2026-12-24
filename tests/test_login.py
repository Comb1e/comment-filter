from pathlib import Path

from fastapi.testclient import TestClient

from comment_filter.app.api import create_app
from comment_filter.app.desk import Desk, new_item
from comment_filter.domain.disposition import Stage
from comment_filter.domain.policy import Category
from comment_filter.sites.fake import FakeAdapter
from comment_filter.sites.guard import enforce_danger
from comment_filter.sites.login import SiteLogin, load_login_settings, login_state
from comment_filter.store.db import Store


class ScriptedOpener:
    def __init__(self, url: str, body: str) -> None:
        self.url = url
        self.body = body
        self.calls: list[tuple[Path, str, str, str]] = []

    def open(self, profile_dir: Path, url: str, marker: str, locale: str) -> tuple[str, str]:
        self.calls.append((Path(profile_dir), url, marker, locale))
        return self.url, self.body


def _target() -> SiteLogin:
    return SiteLogin(
        start_url="https://creator.douyin.com/",
        host="creator.douyin.com",
        marker="内容管理",
        logged_out_url_part="",
        blocked_text=("扫码登录", "验证码登录"),
        locale="zh-CN",
    )


def test_login_redirect_is_logged_out():
    target = load_login_settings().sites["bilibili"]
    assert login_state("https://passport.bilibili.com/login", "登录", target) is False


def test_login_page_that_mentions_the_marker_stays_logged_out():
    body = "内容管理 扫码登录"
    assert login_state("https://creator.douyin.com/", body, _target()) is False


def test_creator_marker_on_creator_host_is_logged_in():
    assert login_state("https://creator.douyin.com/creator-micro/home", "内容管理", _target()) is True


def test_logged_out_enforce_does_not_call_adapter():
    adapter = FakeAdapter()
    enforce_danger(False, adapter, "comment-1")
    assert adapter.calls == []


def test_logged_in_enforce_deletes_then_blocks():
    adapter = FakeAdapter()
    enforce_danger(True, adapter, "comment-1")
    assert adapter.calls == [("delete_comment", "comment-1"), ("block_user", "comment-1")]


def test_login_post_saves_status_and_poll_skips_the_rest(tmp_path):
    desk = Desk(store=Store(tmp_path / "comment-filter.db"))
    opener = ScriptedOpener("https://member.bilibili.com/platform/home", "稿件管理")
    client = TestClient(create_app(desk, opener=opener))
    response = client.post("/sites/bilibili/login", follow_redirects=False)
    assert response.status_code == 303
    assert desk.logged_in["bilibili"] is True
    assert desk.sites_for_poll() == ("bilibili",)
    profile, url, marker, locale = opener.calls[0]
    assert profile.name == "bilibili"
    assert url == "https://member.bilibili.com/platform/home"
    assert marker == "稿件管理"
    assert locale == "zh-CN"
    page = client.get("/")
    assert "已登录" in page.text
    desk.close()


def test_home_disables_live_act_until_login():
    desk = Desk()
    desk.add_item(
        new_item(
            id="maybe",
            site="douyin",
            stage=Stage.NEEDS_REVIEW,
            text="看主页有惊喜",
            category=Category.AD,
            confidence=0.7,
            reason="置信度不足",
            work_title="视频乙",
        )
    )
    page = TestClient(create_app(desk)).get("/")
    assert "未登录" in page.text
    assert "disabled>删评并拉黑" in page.text


def test_live_act_while_logged_out_leaves_the_queue():
    desk = Desk()
    desk.add_item(
        new_item(
            id="maybe",
            site="douyin",
            stage=Stage.NEEDS_REVIEW,
            text="看主页有惊喜",
            category=Category.AD,
            confidence=0.7,
            reason="置信度不足",
            work_title="视频乙",
        )
    )
    desk.set_preview("douyin", False)
    response = TestClient(create_app(desk)).post("/items/maybe/act", follow_redirects=False)
    assert response.status_code == 409
    assert desk.actions == []
    assert [item.id for item in desk.open_items(Stage.NEEDS_REVIEW)] == ["maybe"]
