from fastapi.testclient import TestClient

from comment_filter.app.api import create_app
from comment_filter.app.desk import Desk, new_item
from comment_filter.domain.disposition import Stage
from comment_filter.domain.policy import Category


def _desk() -> Desk:
    desk = Desk()
    desk.add_item(
        new_item(
            id="argue",
            site="bilibili",
            stage=Stage.ARGUMENT_WARN,
            text="你根本不懂",
            category=Category.ARGUMENT,
            confidence=0.91,
            reason="争吵",
            work_title="视频甲",
        )
    )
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
    return desk


def test_home_shows_both_queues_and_bilibili_local_keyword():
    client = TestClient(create_app(_desk()))
    page = client.get("/")
    assert page.status_code == 200
    assert "待确认" in page.text
    assert "警告" in page.text
    assert "你根本不懂" in page.text
    assert "看主页有惊喜" in page.text
    assert "屏蔽词：本地删评" in page.text
    assert "屏蔽词：已同步" in page.text


def test_dismiss_argument_does_not_call_the_site():
    desk = _desk()
    client = TestClient(create_app(desk))
    response = client.post("/items/argue/dismiss", follow_redirects=False)
    assert response.status_code == 303
    assert desk.actions == []
    assert desk.open_items(Stage.ARGUMENT_WARN) == []
    assert desk.logs[0].stage == Stage.DISMISSED


def test_preview_act_does_not_call_the_site():
    desk = _desk()
    client = TestClient(create_app(desk))
    response = client.post("/items/maybe/act", follow_redirects=False)
    assert response.status_code == 303
    assert desk.actions == []
    assert desk.logs[0].preview is True
    assert desk.logs[0].delete is True
    assert desk.logs[0].block is True


def test_policy_form_keeps_one_word_per_line():
    desk = _desk()
    client = TestClient(create_app(desk))
    response = client.post("/policy", data={"ads": "加微信\n", "vulgar": "傻X"}, follow_redirects=False)
    assert response.status_code == 303
    assert desk.policy.ad_keywords == ("加微信",)
    assert desk.policy.vulgar_keywords == ("傻X",)


def test_clearing_preview_is_what_allows_a_live_act():
    desk = _desk()
    client = TestClient(create_app(desk))
    response = client.post("/sites/douyin/preview", data={}, follow_redirects=False)
    assert response.status_code == 303
    assert desk.preview["douyin"] is False


def test_live_act_deletes_and_blocks_once():
    desk = _desk()
    desk.set_login("douyin", True, "已登录")
    desk.set_preview("douyin", False)
    client = TestClient(create_app(desk))
    client.post("/items/maybe/act", follow_redirects=False)
    assert desk.actions == [("delete", "douyin", "maybe"), ("block", "douyin", "maybe")]
    assert desk.logs[0].preview is False
    assert desk.logs[0].stage == Stage.ACTED
