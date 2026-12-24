from fastapi.testclient import TestClient

from comment_filter.app.api import create_app
from comment_filter.app.desk import Desk
from comment_filter.domain.capabilities import Capability
from comment_filter.domain.keywords import Origin, RemoteKeyword
from comment_filter.poll import live_poll
from comment_filter.sites.adapter import CommentPage, PageStatus, SyncReport
from comment_filter.sites.catalog import XHS_CAPABILITIES
from comment_filter.sites.keywords import HELD_NOTE, finish_keyword_sync, may_local_delete, push_keywords
from comment_filter.store.db import Store


def test_missing_hit_list_keeps_the_note_and_does_not_delete_locally(tmp_path):
    remote = [RemoteKeyword("手工", Origin.MANUAL), RemoteKeyword("旧词", Origin.MANAGED)]
    written = []

    def write(diff):
        written.append(diff)
        return SyncReport(ok=True, detail="已同步")

    diff, report = push_keywords(remote, ["手工", "新词"], write)
    assert diff.to_add == ("新词",)
    assert diff.to_remove == ("旧词",)
    assert written == [diff]
    path = tmp_path / "comment-filter.db"
    desk = Desk(store=Store(path))
    finish_keyword_sync(
        desk,
        "xiaohongshu",
        XHS_CAPABILITIES[Capability.KEYWORD_FILTER],
        report,
        CommentPage(status=PageStatus.UNSUPPORTED),
    )
    assert may_local_delete(desk.bindings("xiaohongshu")) is False
    assert HELD_NOTE in TestClient(create_app(desk)).get("/").text
    desk.close()
    again = Desk(store=Store(path))
    assert again.held_note["xiaohongshu"] == HELD_NOTE
    again.close()


def test_check_does_not_send_while_the_endpoint_is_unverified():
    desk = Desk()
    desk.set_login("xiaohongshu", True, "已登录")
    live_poll("xiaohongshu", desk)
    assert desk.actions == []
    assert desk.logs == []
