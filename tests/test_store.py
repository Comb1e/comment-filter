from comment_filter.app.desk import Desk, QueueItem, new_item
from comment_filter.domain.disposition import Stage
from comment_filter.domain.policy import Category
from comment_filter.sites.adapter import CommentPage, PageStatus, interpret_held
from comment_filter.sites.fake import FakeAdapter
from comment_filter.store.db import Store


def _item(item_id: str, stage: Stage, text: str) -> QueueItem:
    category = Category.ARGUMENT if stage == Stage.ARGUMENT_WARN else Category.AD
    return new_item(
        id=item_id,
        site="bilibili" if stage == Stage.ARGUMENT_WARN else "douyin",
        stage=stage,
        text=text,
        category=category,
        confidence=0.91 if stage == Stage.ARGUMENT_WARN else 0.7,
        reason="争吵" if stage == Stage.ARGUMENT_WARN else "置信度不足",
        work_title="视频",
    )


def test_open_queues_survive_reopen(tmp_path):
    path = tmp_path / "comment-filter.db"
    desk = Desk(store=Store(path))
    desk.add_item(_item("maybe", Stage.NEEDS_REVIEW, "看主页有惊喜"))
    desk.add_item(_item("argue", Stage.ARGUMENT_WARN, "你根本不懂"))
    desk.close()

    again = Desk(store=Store(path))
    review = again.open_items(Stage.NEEDS_REVIEW)
    warn = again.open_items(Stage.ARGUMENT_WARN)
    assert [item.id for item in review] == ["maybe"]
    assert [item.text for item in review] == ["看主页有惊喜"]
    assert [item.id for item in warn] == ["argue"]
    assert [item.text for item in warn] == ["你根本不懂"]
    again.close()


def test_live_act_audit_survives_with_preview_off(tmp_path):
    path = tmp_path / "comment-filter.db"
    desk = Desk(store=Store(path))
    desk.add_item(_item("maybe", Stage.NEEDS_REVIEW, "看主页有惊喜"))
    desk.set_login("douyin", True, "已登录")
    desk.set_preview("douyin", False)
    desk.act("maybe")
    desk.close()

    again = Desk(store=Store(path))
    assert again.preview["douyin"] is False
    assert again.open_items(Stage.NEEDS_REVIEW) == []
    assert len(again.logs) == 1
    assert again.logs[0].preview is False
    assert again.logs[0].delete is True
    assert again.logs[0].block is True
    assert again.logs[0].stage == Stage.ACTED
    again.close()


def test_unsupported_held_list_is_not_a_clear_list():
    adapter = FakeAdapter()
    page = adapter.fetch_held_comments(None)
    assert page.status == PageStatus.UNSUPPORTED
    assert interpret_held(page) is None
    assert interpret_held(CommentPage()) == ()
    assert adapter.calls == [("fetch_held_comments", None)]
