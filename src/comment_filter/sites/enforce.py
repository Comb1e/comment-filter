from comment_filter.domain.capabilities import Capability, Support
from comment_filter.domain.disposition import ClassifyInput, Decision, Stage, decide
from comment_filter.domain.policy import Category, Thresholds
from comment_filter.sites.adapter import SyncReport


def held_list_decision(preview: bool, *, sync_ok: bool = True, thresholds: Thresholds | None = None) -> Decision:
    return decide(
        ClassifyInput(
            category=Category.AD,
            confidence=1.0,
            exact_keyword=True,
            keyword_support=Support.NATIVE_SYNC,
            keyword_sync_ok=sync_ok,
            on_held_list=True,
            preview=preview,
        ),
        thresholds or Thresholds(),
    )


def finish_toggle_sync(desk, site: str, capability: Capability, report: SyncReport) -> None:
    if capability == Capability.KEYWORD_FILTER:
        raise ValueError("keyword sync uses finish_keyword_sync")
    desk.set_sync(site, capability, report.ok, report.detail)


def skip_missing_toggle(desk, site: str, capability: Capability) -> None:
    desk.mark_absent(site, capability)


def apply_decision(
    desk,
    site: str,
    *,
    item_id: str,
    text: str,
    adapter,
    decision: Decision,
    ref: str,
    author_id: str,
) -> None:
    if decision.stage == Stage.PREVIEWED:
        desk.record(
            item_id=item_id,
            site=site,
            text=text,
            stage=decision.stage,
            delete=decision.delete,
            block=decision.block,
            reason=decision.reason,
        )
        return
    if decision.stage != Stage.ACTED or not desk.logged_in[site]:
        return
    delete = False
    hide = False
    reason = decision.reason
    if decision.delete:
        deleted = adapter.delete_comment(ref)
        delete = bool(deleted.ok)
        if not delete:
            hidden = adapter.hide_comment(ref)
            hide = bool(hidden.ok)
            if hide:
                reason = "隐藏"
    block = False
    if decision.block:
        blocked = adapter.block_user(author_id)
        block = bool(blocked.ok)
    desk.record(
        item_id=item_id,
        site=site,
        text=text,
        stage=decision.stage,
        delete=delete,
        block=block,
        reason=reason,
        hide=hide,
    )
