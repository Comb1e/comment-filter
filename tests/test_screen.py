import httpx
from fastapi.testclient import TestClient

from comment_filter.app.api import create_app
from comment_filter.app.desk import Desk
from comment_filter.domain.capabilities import Support
from comment_filter.domain.classified import Classified
from comment_filter.domain.disposition import ClassifyInput, Stage, decide
from comment_filter.domain.policy import Category, Policy, Thresholds
from comment_filter.domain.rules import RuleSettings, is_suspect, load_rules
from comment_filter.llm.client import ChatModel, LlmSettings, ModelUnavailable, load_llm_settings
from comment_filter.llm.screen import StoreCache, assess, normalize
from comment_filter.store.db import Store

RULES = RuleSettings(("薇信", "威信"))


class FakeModel:
    def __init__(self, result: Classified | None = None, *, fail: bool = False) -> None:
        self.result = result
        self.fail = fail
        self.calls = 0

    def complete(self, text: str, parent_text: str, work_title: str) -> Classified:
        self.calls += 1
        if self.fail:
            raise ModelUnavailable()
        assert self.result is not None
        return self.result


class MemoryCache:
    def __init__(self) -> None:
        self.rows: dict[str, Classified] = {}

    def get(self, norm_text: str) -> Classified | None:
        return self.rows.get(norm_text)

    def put(self, norm_text: str, item: Classified) -> None:
        self.rows[norm_text] = item


def _screen(text: str, model: FakeModel, *, parent: str = "", policy: Policy | None = None, cache=None):
    return assess(
        text,
        policy or Policy(),
        RULES,
        model,
        cache or MemoryCache(),
        parent_text=parent,
    )


def _decide(item: Classified, *, preview: bool = False):
    return decide(
        ClassifyInput(
            category=item.category,
            confidence=item.confidence,
            exact_keyword=item.exact_keyword,
            keyword_support=Support.LOCAL,
            model_unavailable=item.model_unavailable,
            preview=preview,
        ),
        Thresholds(),
    )


def test_plain_hello_does_not_call_the_model():
    model = FakeModel(fail=True)
    screened = _screen("你好", model)
    assert model.calls == 0
    assert screened.category == Category.OTHER
    assert _decide(screened).stage == Stage.CLEARED


def test_rules_only_send_the_comment_to_the_model():
    rules = load_rules()
    assert rules.homophones == ("薇信", "威信")
    assert is_suspect("加个薇信", rules)
    assert is_suspect("走威信", rules)
    assert is_suspect("看 https://a.example", rules)
    assert is_suspect("打开 www.example.com", rules)
    assert is_suspect("电话13800138000", rules)
    assert not is_suspect("加vx", rules)
    assert not is_suspect("编号12800138000", rules)
    assert not is_suspect("你好", rules)
    model = FakeModel(fail=True)
    screened = _screen("加个薇信", model)
    decision = _decide(screened)
    assert model.calls == 1
    assert decision.stage == Stage.NEEDS_REVIEW
    assert decision.delete is False
    assert decision.block is False
    assert decision.reason == "模型不可用"


def test_exact_keyword_skips_a_down_model():
    model = FakeModel(fail=True)
    screened = _screen(
        "真是傻X https://a.example",
        model,
        parent="上一楼",
        policy=Policy(vulgar_keywords=("傻X",)),
    )
    decision = _decide(screened)
    assert model.calls == 0
    assert screened.exact_keyword is True
    assert decision.stage == Stage.ACTED
    assert decision.delete is True
    assert decision.block is True


def test_four_model_outcomes():
    high = _decide(_screen("看 https://a.example", FakeModel(Classified(Category.AD, 0.95, False))))
    assert high.stage == Stage.ACTED
    assert high.delete is True
    assert high.block is True
    low = _decide(_screen("看 https://a.example", FakeModel(Classified(Category.AD, 0.7, False))))
    assert low.stage == Stage.NEEDS_REVIEW
    assert low.delete is False
    assert low.block is False
    argue = _decide(_screen("你好", FakeModel(Classified(Category.ARGUMENT, 0.99, False)), parent="你说什么"))
    assert argue.stage == Stage.ARGUMENT_WARN
    assert argue.block is False
    timed_out = _decide(_screen("看 https://a.example", FakeModel(fail=True)))
    assert timed_out.stage == Stage.NEEDS_REVIEW
    assert timed_out.reason == "模型不可用"
    assert timed_out.delete is False


def test_cache_reuses_the_normalized_text(tmp_path):
    model = FakeModel(Classified(Category.AD, 0.95, False, reason="带链接"))
    store = Store(tmp_path / "cache.db")
    cache = StoreCache(store)
    first = assess("See HTTP://A.EXAMPLE", Policy(), RULES, model, cache)
    store.close()
    again = Store(tmp_path / "cache.db")
    second = assess("see  http://a.example", Policy(), RULES, model, StoreCache(again))
    assert model.calls == 1
    assert first.category == Category.AD
    assert second.confidence == 0.95
    assert normalize("See HTTP://A.EXAMPLE") == normalize("see  http://a.example")
    again.close()


def test_model_cannot_mark_an_exact_keyword():
    model = FakeModel(Classified(Category.AD, 0.95, True))
    screened = _screen("看 https://a.example", model)
    assert screened.exact_keyword is False


def test_missing_or_blank_secrets_are_unconfigured(tmp_path):
    assert load_llm_settings(tmp_path / "missing.toml").configured is False
    path = tmp_path / "secrets.toml"
    path.write_text(
        '[llm]\nbase_url = "https://llm.example/v1"\napi_key = ""\nmodel = "demo"\n',
        encoding="utf-8",
    )
    assert load_llm_settings(path).configured is False


def test_page_shows_status_without_the_key():
    key = "sk-secret-do-not-echo"
    configured = LlmSettings("https://llm.example/v1", key, "demo")
    page = TestClient(create_app(Desk(), llm_settings=configured)).get("/")
    assert "模型：已配置" in page.text
    assert "https://llm.example/v1" in page.text
    assert key not in page.text
    blank = LlmSettings("https://llm.example/v1", key, "")
    hidden = TestClient(create_app(Desk(), llm_settings=blank)).get("/")
    assert "模型：未配置" in hidden.text
    assert key not in hidden.text


class _Stub:
    def __init__(self, payload=None, *, error: Exception | None = None) -> None:
        self.payload = payload
        self.error = error
        self.calls: list[tuple] = []

    def post(self, url, headers, json, timeout):
        self.calls.append((url, headers, json, timeout))
        if self.error is not None:
            raise self.error
        return _Response(self.payload)


class _Response:
    def __init__(self, payload) -> None:
        self.payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return self.payload


def test_client_posts_chat_completions_and_hides_the_key():
    key = "sk-super-secret"
    payload = {
        "choices": [
            {"message": {"content": '```json\n{"category":"ad","confidence":0.95,"reason":"带链接"}\n```'}}
        ]
    }
    stub = _Stub(payload)
    model = ChatModel(LlmSettings("https://llm.example/v1/", key, "demo"), http=stub, timeout=12)
    result = model.complete("看 https://a.example", "父", "标题")
    assert result.category == Category.AD
    assert result.confidence == 0.95
    assert result.exact_keyword is False
    url, headers, body, timeout = stub.calls[0]
    assert url == "https://llm.example/v1/chat/completions"
    assert headers["Authorization"] == f"Bearer {key}"
    assert timeout == 12
    assert key not in body["messages"][1]["content"]
    assert "看 https://a.example" in body["messages"][1]["content"]
    broken = ChatModel(
        LlmSettings("https://llm.example/v1", key, "demo"),
        http=_Stub(error=httpx.HTTPError("down")),
        timeout=1,
    )
    try:
        broken.complete("看 https://a.example", "", "标题")
    except ModelUnavailable as exc:
        assert key not in str(exc)
    else:
        raise AssertionError("expected ModelUnavailable")
    unconfigured = ChatModel(LlmSettings(), http=stub, timeout=1)
    try:
        unconfigured.complete("你好", "", "")
    except ModelUnavailable:
        pass
    else:
        raise AssertionError("expected ModelUnavailable")
    assert len(stub.calls) == 1
