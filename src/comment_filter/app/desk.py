from dataclasses import dataclass, field
from uuid import uuid4

from comment_filter.domain.capabilities import Capability, Support
from comment_filter.domain.disposition import Stage, resolve_review
from comment_filter.domain.policy import Category, Policy
from comment_filter.router import Binding, ModuleKind, bindings_for
from comment_filter.store.db import Store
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
    hide: bool = False


class NotLoggedIn(Exception):
    pass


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
    logged_in: dict[str, bool] = field(default_factory=lambda: {site: False for site in SITES})
    risk: dict[str, bool] = field(default_factory=lambda: {site: False for site in SITES})
    block_note: dict[str, str] = field(default_factory=lambda: {site: "" for site in SITES})
    held_note: dict[str, str] = field(default_factory=lambda: {site: "" for site in SITES})
    llm_configured: bool = False
    llm_base_url: str = ""
    absent: dict[str, set[Capability]] = field(default_factory=lambda: {site: set() for site in SITES})
    store: Store | None = None

    def __post_init__(self) -> None:
        if self.store is None:
            self.store = Store(":memory:")
        self._load()

    def close(self) -> None:
        self._db().close()

    def bindings(self, site: str) -> tuple[Binding, ...]:
        capabilities = dict(SITES[site])
        for capability in self.absent[site]:
            capabilities[capability] = Support.ABSENT
        return bindings_for(capabilities, self.sync_ok[site])

    def add_item(self, item: QueueItem) -> QueueItem:
        self._db().save_comment(
            item.id,
            item.site,
            item.stage.value,
            item.text,
            item.category.value,
            item.confidence,
            item.reason,
            item.work_title,
        )
        self.items[item.id] = item
        return item

    def set_preview(self, site: str, enabled: bool) -> None:
        self.preview[site] = enabled
        self._db().save_preview(site, enabled)

    def set_login(self, site: str, logged_in: bool, detail: str = "") -> None:
        self.logged_in[site] = logged_in
        self._db().save_login(site, logged_in, detail)

    def sites_for_poll(self) -> tuple[str, ...]:
        return tuple(site for site in SITES if self.logged_in[site])

    def set_sync(self, site: str, capability: Capability, ok: bool, detail: str = "") -> None:
        if ok:
            self.sync_ok[site].pop(capability, None)
        else:
            self.sync_ok[site][capability] = False
        if capability == Capability.KEYWORD_FILTER:
            self.held_note[site] = detail
        self._db().save_sync(site, capability.value, ok, detail)

    def mark_absent(self, site: str, capability: Capability) -> None:
        self.absent[site].add(capability)
        self.sync_ok[site].pop(capability, None)
        self._db().save_gap(site, capability.value)

    def set_site_flag(self, site: str, *, risk: bool | None = None, block_note: str | None = None) -> None:
        if risk is not None:
            self.risk[site] = risk
        if block_note is not None:
            self.block_note[site] = block_note
        self._db().save_flags(site, self.risk[site], self.block_note[site])

    def seen(self, site: str, remote_id: str) -> bool:
        return self._db().has_seen(site, remote_id)

    def mark_seen(self, site: str, remote_id: str) -> None:
        self._db().mark_seen(site, remote_id)

    def record(
        self,
        *,
        item_id: str,
        site: str,
        text: str,
        stage: Stage,
        delete: bool,
        block: bool,
        reason: str,
        hide: bool = False,
    ) -> ActionLog:
        entry = ActionLog(
            item_id=item_id,
            site=site,
            text=text,
            stage=stage,
            delete=delete,
            block=block,
            preview=self.preview[site],
            reason=reason,
            hide=hide,
        )
        self.logs.append(entry)
        self._db().save_action(
            entry.item_id,
            entry.site,
            entry.text,
            entry.stage.value,
            entry.delete,
            entry.block,
            entry.preview,
            entry.reason,
            entry.hide,
        )
        self.mark_seen(site, item_id)
        if not entry.preview:
            if delete:
                self.actions.append(("delete", site, item_id))
            if hide:
                self.actions.append(("hide", site, item_id))
            if block:
                self.actions.append(("block", site, item_id))
        return entry

    def dismiss(self, item_id: str) -> ActionLog:
        item = self._waiting(item_id)
        decision = resolve_review(item.stage, "dismiss", self.preview[item.site])
        return self._finish(item, decision.delete, decision.block, decision.stage, decision.reason)

    def act(self, item_id: str) -> ActionLog:
        item = self._waiting(item_id)
        preview = self.preview[item.site]
        if not preview and not self.logged_in[item.site]:
            raise NotLoggedIn(item.site)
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
        database = self._db()
        database.remove_comment(item.id)
        database.mark_seen(item.site, item.id)
        database.save_action(
            entry.item_id,
            entry.site,
            entry.text,
            entry.stage.value,
            entry.delete,
            entry.block,
            entry.preview,
            entry.reason,
            entry.hide,
        )
        return entry

    def _db(self) -> Store:
        assert self.store is not None
        return self.store

    def _load(self) -> None:
        database = self._db()
        for site, enabled in database.load_preview().items():
            if site in self.preview:
                self.preview[site] = enabled
        self.items = {}
        for row in database.load_comments():
            item = QueueItem(
                id=row["id"],
                site=row["site"],
                stage=Stage(row["stage"]),
                text=row["text"],
                category=Category(row["category"]),
                confidence=float(row["confidence"]),
                reason=row["reason"],
                work_title=row["work_title"],
            )
            self.items[item.id] = item
        self.logs = [
            ActionLog(
                item_id=row["item_id"],
                site=row["site"],
                text=row["text"],
                stage=Stage(row["stage"]),
                delete=bool(row["delete_comment"]),
                block=bool(row["block_user"]),
                preview=bool(row["preview"]),
                reason=row["reason"],
                hide=bool(row["hide_comment"]),
            )
            for row in database.load_actions()
        ]
        self.actions = []
        for entry in self.logs:
            if entry.preview:
                continue
            if entry.delete:
                self.actions.append(("delete", entry.site, entry.item_id))
            if entry.hide:
                self.actions.append(("hide", entry.site, entry.item_id))
            if entry.block:
                self.actions.append(("block", entry.site, entry.item_id))
        for site, name, ok, detail in database.load_sync():
            if site not in self.sync_ok:
                continue
            if not ok:
                self.sync_ok[site][Capability(name)] = False
            if detail and name == Capability.KEYWORD_FILTER.value:
                self.held_note[site] = detail
        for site, name in database.load_gaps():
            if site in self.absent:
                self.absent[site].add(Capability(name))
        for site, logged_in in database.load_login().items():
            if site in self.logged_in:
                self.logged_in[site] = logged_in
        for site, (risk, note) in database.load_flags().items():
            if site in self.risk:
                self.risk[site] = risk
                self.block_note[site] = note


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
    if binding.module == ModuleKind.STALE_HOLD and binding.capability == Capability.CARE_MODE:
        return "Care Mode：同步暂停"
    if binding.module == ModuleKind.STALE_HOLD and binding.capability == Capability.SPAM_TOGGLE:
        return "垃圾评论过滤：同步暂停"
    if binding.module == ModuleKind.STALE_HOLD and binding.capability == Capability.HOLD_ALL:
        return "全部过滤：同步暂停"
    if binding.module == ModuleKind.DELETE:
        return "删评：站点动作"
    if binding.module == ModuleKind.BLOCK:
        return "拉黑：站点动作"
    if binding.module == ModuleKind.QUEUES:
        return "争吵：本地警告"
    if binding.module == ModuleKind.HIDE:
        return "隐藏：站点动作"
    return None
