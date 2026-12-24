from collections.abc import Callable
from pathlib import Path
import time
import tomllib

from comment_filter.app.desk import Desk, QueueItem
from comment_filter.domain.capabilities import Capability
from comment_filter.domain.classified import Classified
from comment_filter.domain.disposition import ClassifyInput, Stage, decide
from comment_filter.domain.policy import Category, Policy, Thresholds, keyword_category, load_thresholds
from comment_filter.domain.rules import load_rules
from comment_filter.llm.client import load_llm_settings
from comment_filter.llm.screen import live_classifier
from comment_filter.sites.bilibili import BilibiliAdapter, RiskControl
from comment_filter.sites.catalog import BILIBILI_CAPABILITIES

Classify = Callable[[str, str, str, Policy], Classified]


def load_runtime(config: Path | None = None) -> tuple[int, int, int, int]:
    path = config or Path("config/default.toml")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return (
        int(data["poll"]["interval_seconds"]),
        int(data["poll"]["min_interval_seconds"]),
        int(data["limits"]["blacklist_stop_remaining"]),
        int(data["limits"]["blacklist_cap"]),
    )


def next_interval(current: int, minimum: int, risk: bool) -> int:
    if not risk:
        return max(current, minimum)
    return max(current * 2, minimum)


def keyword_classify(text: str, parent_text: str, work_title: str, policy: Policy) -> Classified:
    found = keyword_category(text, policy)
    if found is None:
        return Classified(Category.OTHER, 0.0, False)
    return Classified(found, 1.0, True)


def moderate_bilibili(
    adapter: BilibiliAdapter,
    desk: Desk,
    policy: Policy,
    thresholds: Thresholds,
    *,
    stop_remaining: int,
    classify: Classify | None = None,
) -> None:
    if "bilibili" not in desk.sites_for_poll():
        return
    classify = classify or keyword_classify
    support = BILIBILI_CAPABILITIES[Capability.KEYWORD_FILTER]
    page = adapter.fetch_comments(None)
    for comment in page.comments:
        if desk.seen("bilibili", comment.remote_id) or comment.remote_id in desk.items:
            continue
        if comment.author_id == adapter.self_mid or comment.author_id in policy.whitelist_user_ids:
            desk.mark_seen("bilibili", comment.remote_id)
            continue
        screened = classify(comment.text, comment.parent_text, comment.work_title, policy)
        decision = decide(
            ClassifyInput(
                category=screened.category,
                confidence=screened.confidence,
                exact_keyword=screened.exact_keyword,
                keyword_support=support,
                model_unavailable=screened.model_unavailable,
                preview=desk.preview["bilibili"],
            ),
            thresholds,
        )
        if decision.stage in (Stage.ARGUMENT_WARN, Stage.NEEDS_REVIEW):
            desk.add_item(
                QueueItem(
                    id=comment.remote_id,
                    site="bilibili",
                    stage=decision.stage,
                    text=comment.text,
                    category=screened.category,
                    confidence=screened.confidence,
                    reason=decision.reason,
                    work_title=comment.work_title,
                )
            )
            continue
        if decision.stage in (Stage.CLEARED, Stage.IGNORED):
            desk.mark_seen("bilibili", comment.remote_id)
            continue
        if decision.stage == Stage.PREVIEWED:
            desk.record(
                item_id=comment.remote_id,
                site="bilibili",
                text=comment.text,
                stage=decision.stage,
                delete=decision.delete,
                block=decision.block,
                reason=decision.reason,
            )
            continue
        if decision.stage != Stage.ACTED:
            continue
        if not _delete_then_block(adapter, desk, comment, decision, stop_remaining):
            return


def _delete_then_block(adapter, desk: Desk, comment, decision, stop_remaining: int) -> bool:
    try:
        deleted = adapter.delete_comment(comment.remote_id)
    except RiskControl:
        desk.set_site_flag("bilibili", risk=True)
        return False
    if not deleted.ok:
        return True
    try:
        remaining = adapter.blacklist_remaining()
    except RiskControl:
        _acted(desk, comment, delete=True, block=False, reason="风控")
        desk.set_site_flag("bilibili", risk=True)
        return False
    if remaining <= stop_remaining:
        desk.set_site_flag("bilibili", block_note="黑名单剩余不足")
        _acted(desk, comment, delete=True, block=False, reason="黑名单剩余不足")
        return True
    try:
        blocked = adapter.block_user(comment.author_id)
    except RiskControl:
        _acted(desk, comment, delete=True, block=False, reason="风控")
        desk.set_site_flag("bilibili", risk=True)
        return False
    _acted(desk, comment, delete=True, block=blocked.ok, reason=decision.reason)
    return True


def _acted(desk: Desk, comment, *, delete: bool, block: bool, reason: str) -> None:
    desk.record(
        item_id=comment.remote_id,
        site="bilibili",
        text=comment.text,
        stage=Stage.ACTED,
        delete=delete,
        block=block,
        reason=reason,
    )


def live_poll(site: str, desk: Desk) -> None:
    if site != "bilibili" or not desk.logged_in.get(site):
        return
    from playwright.sync_api import sync_playwright

    from comment_filter.sites.login import load_login_settings

    settings = load_login_settings()
    _interval, _minimum, stop_remaining, cap = load_runtime()
    profile = settings.profile_root / site
    locale = settings.sites[site].locale
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(profile.resolve()),
            headless=True,
            locale=locale,
        )
        try:
            cookies = context.cookies()
            csrf = next((item["value"] for item in cookies if item["name"] == "bili_jct"), "")
            nav = context.request.get("https://api.bilibili.com/x/web-interface/nav")
            mid = ""
            if nav.ok:
                mid = str(nav.json().get("data", {}).get("mid") or "")
            if not csrf or not mid:
                desk.set_site_flag(site, risk=True)
                return
            adapter = BilibiliAdapter(_ContextTransport(context), csrf, mid, cap)
            moderate_bilibili(
                adapter,
                desk,
                desk.policy,
                load_thresholds(Path("config/default.toml")),
                stop_remaining=stop_remaining,
                classify=live_classifier(desk.store, load_llm_settings(), load_rules()),
            )
        finally:
            context.close()


class _ContextTransport:
    def __init__(self, context) -> None:
        self.context = context

    def request(self, method: str, url: str, params=None, form=None) -> dict:
        if method == "GET":
            response = self.context.request.get(url, params=params)
        else:
            response = self.context.request.post(url, form=form)
        return response.json()


def run_forever(app) -> None:
    interval, minimum, _stop, _cap = load_runtime()
    while True:
        desk = app.state.desk
        for site in desk.sites_for_poll():
            try:
                app.state.poller(site, desk)
            except Exception:
                desk.set_site_flag(site, risk=True)
        risk = any(desk.risk[site] for site in desk.sites_for_poll())
        time.sleep(next_interval(interval, minimum, risk))
