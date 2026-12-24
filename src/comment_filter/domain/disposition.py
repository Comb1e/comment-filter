from dataclasses import dataclass
from enum import Enum

from comment_filter.domain.capabilities import Support
from comment_filter.domain.policy import Category, Thresholds


class Stage(Enum):
    IGNORED = "ignored"
    AUTO_DANGER = "auto_danger"
    NEEDS_REVIEW = "needs_review"
    ARGUMENT_WARN = "argument_warn"
    CLEARED = "cleared"
    PREVIEWED = "previewed"
    ACTED = "acted"
    DISMISSED = "dismissed"


@dataclass(frozen=True)
class ClassifyInput:
    category: Category
    confidence: float
    exact_keyword: bool
    keyword_support: Support
    keyword_sync_ok: bool = True
    on_held_list: bool = False
    whitelisted: bool = False
    own_comment: bool = False
    already_handled: bool = False
    model_unavailable: bool = False
    preview: bool = True


@dataclass(frozen=True)
class Decision:
    stage: Stage
    delete: bool
    hide: bool
    block: bool
    reason: str


def decide(item: ClassifyInput, thresholds: Thresholds) -> Decision:
    if item.own_comment or item.whitelisted or item.already_handled:
        return Decision(Stage.IGNORED, False, False, False, "跳过")

    local_exact = _local_exact(item)
    if item.model_unavailable and not local_exact:
        return Decision(Stage.NEEDS_REVIEW, False, False, False, "模型不可用")

    if local_exact:
        return _danger(item.preview, delete=True, block=True, reason="词表命中")

    if _synced_exact(item):
        if not item.keyword_sync_ok:
            return Decision(Stage.NEEDS_REVIEW, False, False, False, "同步过期")
        if item.on_held_list:
            return _danger(item.preview, delete=False, block=True, reason="站点已隐藏")
        return Decision(Stage.CLEARED, False, False, False, "已交给站点屏蔽词")

    if item.category == Category.ARGUMENT:
        return Decision(Stage.ARGUMENT_WARN, False, False, False, "争吵")

    if item.category in (Category.AD, Category.VULGAR):
        if item.confidence >= thresholds.auto_act:
            return _danger(item.preview, delete=True, block=True, reason="模型高置信")
        if item.confidence >= thresholds.review:
            return Decision(Stage.NEEDS_REVIEW, False, False, False, "置信度不足")
        return Decision(Stage.CLEARED, False, False, False, "低于复核线")

    return Decision(Stage.CLEARED, False, False, False, "无风险")


def resolve_review(stage: Stage, choice: str, preview: bool) -> Decision:
    if stage not in (Stage.NEEDS_REVIEW, Stage.ARGUMENT_WARN):
        raise ValueError(f"stage {stage.value} is not waiting for a person")
    if choice == "dismiss":
        return Decision(Stage.DISMISSED, False, False, False, "人工放过")
    if choice == "act":
        return _danger(preview, delete=True, block=True, reason="人工确认")
    raise ValueError(f"unknown choice {choice}")


def _local_exact(item: ClassifyInput) -> bool:
    return (
        item.exact_keyword
        and item.keyword_support == Support.LOCAL
        and item.category in (Category.AD, Category.VULGAR)
    )


def _synced_exact(item: ClassifyInput) -> bool:
    return (
        item.exact_keyword
        and item.keyword_support == Support.NATIVE_SYNC
        and item.category in (Category.AD, Category.VULGAR)
    )


def _danger(preview: bool, delete: bool, block: bool, reason: str) -> Decision:
    stage = Stage.PREVIEWED if preview else Stage.ACTED
    return Decision(stage, delete, False, block, reason)
