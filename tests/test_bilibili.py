import json
from pathlib import Path

from fastapi.testclient import TestClient

from comment_filter.app.api import create_app
from comment_filter.app.desk import Desk
from comment_filter.domain.classified import Classified
from comment_filter.domain.disposition import Stage
from comment_filter.domain.policy import Category, Policy, Thresholds
from comment_filter.domain.rules import RuleSettings
from comment_filter.llm.client import ModelUnavailable
from comment_filter.llm.screen import StoreCache, assess
from comment_filter.poll import moderate_bilibili, next_interval
from comment_filter.store.db import Store
from comment_filter.sites.adapter import interpret_held
from comment_filter.sites.bilibili import (
    BLACKS_URL,
    BLOCK_URL,
    DELETE_URL,
    BilibiliAdapter,
)

FIXTURES = Path(__file__).parent / "fixtures" / "bilibili"


class ScriptedTransport:
    def __init__(self, responses: list[dict]) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, str, dict, dict]] = []

    def request(self, method: str, url: str, params=None, form=None) -> dict:
        self.calls.append((method, url, params or {}, form or {}))
        return self.responses.pop(0)


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _desk(preview: bool) -> Desk:
    desk = Desk()
    desk.set_login("bilibili", True, "已登录")
    desk.set_preview("bilibili", preview)
    return desk


def _adapter(responses: list[dict]) -> tuple[BilibiliAdapter, ScriptedTransport]:
    transport = ScriptedTransport(responses)
    adapter = BilibiliAdapter(transport, csrf="token", self_mid="1", blacklist_cap=1000)
    return adapter, transport


def _run(responses: list[dict], *, preview: bool, classify=None) -> tuple[Desk, ScriptedTransport]:
    desk = _desk(preview)
    adapter, transport = _adapter(responses)
    moderate_bilibili(
        adapter,
        desk,
        Policy(ad_keywords=("加微信",)),
        Thresholds(),
        stop_remaining=20,
        classify=classify,
    )
    return desk, transport


def test_held_list_is_unsupported_and_makes_no_request():
    adapter, transport = _adapter([])
    assert interpret_held(adapter.fetch_held_comments(None)) is None
    assert transport.calls == []


def test_live_round_deletes_then_blocks_and_skips_self():
    desk, transport = _run(
        [
            _load("archives.json"),
            _load("replies.json"),
            _load("delete_ok.json"),
            _load("blacks_ok.json"),
            _load("block_ok.json"),
        ],
        preview=False,
    )
    urls = [call[1] for call in transport.calls]
    assert urls == [
        "https://member.bilibili.com/x/web/archives",
        "https://api.bilibili.com/x/v2/reply",
        DELETE_URL,
        BLACKS_URL,
        BLOCK_URL,
    ]
    assert transport.calls[2][3]["rpid"] == "501"
    assert transport.calls[2][3]["csrf"] == "token"
    assert transport.calls[4][3] == {"fid": "2", "act": "5", "re_src": "11", "csrf": "token"}
    assert desk.logs[0].stage == Stage.ACTED
    assert desk.logs[0].delete is True
    assert desk.logs[0].block is True
    assert desk.logs[0].preview is False


def test_low_blacklist_deletes_without_blocking():
    desk, transport = _run(
        [
            _load("archives.json"),
            _load("replies.json"),
            _load("delete_ok.json"),
            _load("blacks_low.json"),
        ],
        preview=False,
    )
    assert [call[1] for call in transport.calls].count(BLOCK_URL) == 0
    assert desk.block_note["bilibili"] == "黑名单剩余不足"
    assert desk.logs[0].delete is True
    assert desk.logs[0].block is False


def test_risk_stops_the_round_before_the_next_comment():
    desk, transport = _run(
        [_load("archives.json"), _load("replies_two.json"), _load("risk.json")],
        preview=False,
    )
    assert [call[1] for call in transport.calls].count(DELETE_URL) == 1
    assert BLOCK_URL not in [call[1] for call in transport.calls]
    assert desk.risk["bilibili"] is True
    assert desk.seen("bilibili", "10:503") is False


def test_preview_records_the_action_without_calling_the_site():
    desk, transport = _run([_load("archives.json"), _load("replies.json")], preview=True)
    assert DELETE_URL not in [call[1] for call in transport.calls]
    assert BLOCK_URL not in [call[1] for call in transport.calls]
    assert desk.logs[0].preview is True
    assert desk.logs[0].delete is True
    assert desk.logs[0].block is True
    assert desk.actions == []


def test_logged_out_poll_makes_no_request():
    desk = Desk()
    adapter, transport = _adapter([])
    moderate_bilibili(adapter, desk, Policy(), Thresholds(), stop_remaining=20)
    assert transport.calls == []


def test_argument_goes_to_the_warning_queue():
    def argue(text: str, parent_text: str, work_title: str, policy: Policy):
        return Classified(Category.ARGUMENT, 0.99, False)

    desk, transport = _run(
        [_load("archives.json"), _load("replies.json")],
        preview=False,
        classify=argue,
    )
    assert DELETE_URL not in [call[1] for call in transport.calls]
    warned = desk.open_items(Stage.ARGUMENT_WARN)
    assert [item.text for item in warned] == ["加微信看主页", "你好"]
    assert all(item.confidence == 0.99 for item in warned)


def test_risk_interval_stays_at_least_the_minimum():
    assert next_interval(180, 30, False) == 180
    assert next_interval(180, 30, True) == 360
    assert next_interval(10, 30, True) == 30


def test_poll_button_requires_login():
    desk = Desk()
    called: list[str] = []
    client = TestClient(create_app(desk, poller=lambda site, desk_state: called.append(site)))
    denied = client.post("/sites/bilibili/poll", follow_redirects=False)
    assert denied.status_code == 409
    assert called == []
    desk.set_login("bilibili", True, "已登录")
    allowed = client.post("/sites/bilibili/poll", follow_redirects=False)
    assert allowed.status_code == 303
    assert called == ["bilibili"]


class _Model:
    def __init__(self, result: Classified | None = None, *, fail: bool = False) -> None:
        self.result = result
        self.fail = fail
        self.calls = 0
        self.seen: list[tuple[str, str]] = []

    def complete(self, text: str, parent_text: str, work_title: str) -> Classified:
        self.calls += 1
        self.seen.append((text, parent_text))
        if self.fail:
            raise ModelUnavailable()
        assert self.result is not None
        return self.result


def _assess(model: _Model, rules: RuleSettings | None = None):
    cache = StoreCache(Store(":memory:"))
    chosen = rules or RuleSettings(())

    def classify(text: str, parent_text: str, work_title: str, policy: Policy) -> Classified:
        return assess(
            text,
            policy,
            chosen,
            model,
            cache,
            parent_text=parent_text,
            work_title=work_title,
        )

    return classify


def test_exact_vulgar_still_deletes_when_the_model_is_down():
    model = _Model(fail=True)
    desk = _desk(preview=False)
    adapter, transport = _adapter(
        [
            _load("archives.json"),
            {"code": 0, "data": {"replies": [{"rpid": 501, "mid": 2, "content": {"message": "真是傻X"}}]}},
            _load("delete_ok.json"),
            _load("blacks_ok.json"),
            _load("block_ok.json"),
        ]
    )
    moderate_bilibili(
        adapter,
        desk,
        Policy(vulgar_keywords=("傻X",)),
        Thresholds(),
        stop_remaining=20,
        classify=_assess(model),
    )
    assert model.calls == 0
    assert [call[1] for call in transport.calls].count(DELETE_URL) == 1
    assert [call[1] for call in transport.calls].count(BLOCK_URL) == 1
    assert desk.logs[0].stage == Stage.ACTED
    assert desk.logs[0].reason == "词表命中"


def test_model_timeout_waits_for_review_and_does_not_delete():
    model = _Model(fail=True)
    desk = _desk(preview=False)
    adapter, transport = _adapter(
        [
            _load("archives.json"),
            {
                "code": 0,
                "data": {"replies": [{"rpid": 501, "mid": 2, "content": {"message": "看 https://spam.example"}}]},
            },
        ]
    )
    moderate_bilibili(
        adapter,
        desk,
        Policy(),
        Thresholds(),
        stop_remaining=20,
        classify=_assess(model),
    )
    assert model.calls == 1
    assert DELETE_URL not in [call[1] for call in transport.calls]
    waiting = desk.open_items(Stage.NEEDS_REVIEW)
    assert [item.text for item in waiting] == ["看 https://spam.example"]
    assert waiting[0].reason == "模型不可用"


def test_nested_reply_asks_the_model_and_only_warns():
    model = _Model(Classified(Category.ARGUMENT, 0.99, False, reason="对骂"))
    desk = _desk(preview=False)
    adapter, transport = _adapter(
        [
            _load("archives.json"),
            {
                "code": 0,
                "data": {
                    "replies": [
                        {
                            "rpid": 501,
                            "mid": 2,
                            "content": {"message": "你在说什么"},
                            "replies": [{"rpid": 601, "mid": 3, "content": {"message": "你好"}}],
                        }
                    ]
                },
            },
        ]
    )
    moderate_bilibili(
        adapter,
        desk,
        Policy(),
        Thresholds(),
        stop_remaining=20,
        classify=_assess(model),
    )
    assert model.seen == [("你好", "你在说什么")]
    assert DELETE_URL not in [call[1] for call in transport.calls]
    warned = desk.open_items(Stage.ARGUMENT_WARN)
    assert [item.text for item in warned] == ["你好"]
    assert warned[0].reason == "争吵"
    assert desk.seen("bilibili", "10:501") is True
