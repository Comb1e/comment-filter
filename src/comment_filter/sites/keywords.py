from comment_filter.domain.capabilities import Capability, Support
from comment_filter.domain.keywords import KeywordDiff, RemoteKeyword, diff_keywords
from comment_filter.router import Binding, ModuleKind
from comment_filter.sites.adapter import CommentPage, SyncReport, interpret_held

HELD_NOTE = "屏蔽词已同步，站点不提供命中名单，无法据此拉黑"


def push_keywords(remote: list[RemoteKeyword], desired: list[str], write) -> tuple[KeywordDiff, SyncReport]:
    diff = diff_keywords(desired, remote)
    if not diff.to_add and not diff.to_remove:
        return diff, SyncReport(ok=True, detail="无变化")
    return diff, write(diff)


def held_block_note(support: Support, page: CommentPage) -> str:
    if support == Support.NATIVE_SYNC and interpret_held(page) is None:
        return HELD_NOTE
    return ""


def finish_keyword_sync(desk, site: str, support: Support, report: SyncReport, held_page: CommentPage) -> None:
    detail = held_block_note(support, held_page) if report.ok else ""
    desk.set_sync(site, Capability.KEYWORD_FILTER, report.ok, detail)


def may_local_delete(bindings: tuple[Binding, ...]) -> bool:
    for binding in bindings:
        if binding.capability == Capability.KEYWORD_FILTER:
            return binding.module == ModuleKind.KEYWORD_LOCAL_ENFORCE
    return False
