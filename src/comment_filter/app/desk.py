from dataclasses import dataclass, field
from uuid import uuid4

from comment_filter.domain.capabilities import Capability
from comment_filter.domain.disposition import Stage, resolve_review
from comment_filter.domain.policy import Category, Policy
from comment_filter.router import Binding, ModuleKind, bindings_for
from comment_filter.sites.catalog import (
    BILIBILI_CAPABILITIES,
    DOUYIN_CAPABILITIES,
    TIKTOK_CAPABILITIES,
    XHS_CAPABILITIES,
)

SITES = {
    "bilibili": BILIBILI_CAPABILITIES,
    "douyin": DOUYIN_CAPABILITIES,
    "xiaohongshu": XHS_CAPABILITIES,
    "tiktok": TIKTOK_CAPABILITIES,
}

SITE_NAMES = {
    "bilibili": "B站",
    "douyin": "抖音",
    "xiaohongshu": "小红书",
    "tiktok": "TikTok",
}


@dataclass
class QueueItem:
    id: str
    site: str
    stage: Stage
    text: str
    category: Category
    confidence: float
    reason: str
    work_title: str


@dataclass(frozen=True)
class ActionLog:
    item_id: str
    site: str
    text: str
    stage: Stage
    delete: bool
    block: bool
    preview: bool
    reason: str


@dataclass
class Desk:
    preview: dict[str, bool] = field(default_factory=lambda: {site: True for site in SITES})
    sync_ok: dict[str, dict[Capability, bool]] = field(
        default_factory=lambda: {site: {} for site in SITES}
    )
    items: dict[str, QueueItem] = field(default_factory=dict)
    logs: list[ActionLog] = field(default_factory=list)
    actions: list[tuple[str, str, str]] = field(default_factory=list)
    policy: Policy = field(default_factory=Policy)

    def bindings(self, site: str) -> tuple[Binding, ...]:
        return bindings_for(SITES[site], self.sync_ok[site])

    def add_item(self, item: QueueItem) -> QueueItem:
        self.items[item.id] = item
        return item

    def set_preview(self, site: str, enabled: bool) -> None:
        self.preview[site] = enabled

    def dismiss(self, item_id: str) -> ActionLog:
        item = self._waiting(item_id)
        decision = resolve_review(item.stage, "dismiss", self.preview[item.site])
        return self._finish(item, decision.delete, decision.block, decision.stage, decision.reason)

    def act(self, item_id: str) -> ActionLog:
        item = self._waiting(item_id)
        preview = self.preview[item.site]
        decision = resolve_review(item.stage, "act", preview)
        if not preview:
            self.actions.append(("delete", item.site, item.id))
            self.actions.append(("block", item.site, item.id))
        return self._finish(item, decision.delete, decision.block, decision.stage, decision.reason)

    def open_items(self, stage: Stage) -> list[QueueItem]:
        return [item for item in self.items.values() if item.stage == stage]

    def _waiting(self, item_id: str) -> QueueItem:
        item = self.items[item_id]
        if item.stage not in (Stage.NEEDS_REVIEW, Stage.ARGUMENT_WARN):
            raise KeyError(item_id)
        return item

    def _finish(self, item: QueueItem, delete: bool, block: bool, stage: Stage, reason: str) -> ActionLog:
        entry = ActionLog(
            item_id=item.id,
            site=item.site,
            text=item.text,
            stage=stage,
            delete=delete,
            block=block,
            preview=self.preview[item.site],
            reason=reason,
        )
        del self.items[item.id]
        self.logs.append(entry)
        return entry


def new_item(**kwargs) -> QueueItem:
    payload = {"id": uuid4().hex[:8], **kwargs}
    return QueueItem(**payload)


def binding_label(binding: Binding) -> str | None:
    if binding.module == ModuleKind.KEYWORD_SYNC:
        return "屏蔽词：已同步"
    if binding.module == ModuleKind.KEYWORD_LOCAL_ENFORCE:
        return "屏蔽词：本地删评"
    if binding.module == ModuleKind.STALE_HOLD and binding.capability == Capability.KEYWORD_FILTER:
        return "屏蔽词：同步暂停"
    if binding.module == ModuleKind.DELETE:
        return "删评：站点动作"
    if binding.module == ModuleKind.BLOCK:
        return "拉黑：站点动作"
    if binding.module == ModuleKind.QUEUES:
        return "争吵：本地警告"
    if binding.module == ModuleKind.HIDE:
        return "隐藏：站点动作"
    return None
