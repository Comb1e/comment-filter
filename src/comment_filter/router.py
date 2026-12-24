from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from comment_filter.domain.capabilities import Capability, Support


class ModuleKind(Enum):
    KEYWORD_SYNC = "keyword_sync"
    KEYWORD_LOCAL_ENFORCE = "keyword_local_enforce"
    TOGGLE_SYNC = "toggle_sync"
    INGEST = "ingest"
    CLASSIFY = "classify"
    DELETE = "delete"
    HIDE = "hide"
    BLOCK = "block"
    QUEUES = "queues"
    AUDIT = "audit"
    STALE_HOLD = "stale_hold"


_SYNC_KIND = {
    Capability.KEYWORD_FILTER: ModuleKind.KEYWORD_SYNC,
    Capability.SPAM_TOGGLE: ModuleKind.TOGGLE_SYNC,
    Capability.CARE_MODE: ModuleKind.TOGGLE_SYNC,
    Capability.HOLD_ALL: ModuleKind.TOGGLE_SYNC,
}

_ACTION_KIND = {
    Capability.DELETE_COMMENT: ModuleKind.DELETE,
    Capability.HIDE_COMMENT: ModuleKind.HIDE,
    Capability.BLOCK_USER: ModuleKind.BLOCK,
}

_ALWAYS = (
    (Capability.INGEST, ModuleKind.INGEST),
    (Capability.CLASSIFY, ModuleKind.CLASSIFY),
    (Capability.QUEUES, ModuleKind.QUEUES),
    (Capability.AUDIT, ModuleKind.AUDIT),
)


@dataclass(frozen=True)
class Binding:
    module: ModuleKind
    capability: Capability


def bindings_for(
    capabilities: Mapping[Capability, Support],
    sync_ok: Mapping[Capability, bool] | None = None,
) -> tuple[Binding, ...]:
    reports = sync_ok or {}
    chosen: list[Binding] = []
    for capability, support in capabilities.items():
        if support == Support.NATIVE_SYNC:
            chosen.append(_sync_binding(capability, reports))
        elif support == Support.LOCAL and capability == Capability.KEYWORD_FILTER:
            chosen.append(Binding(ModuleKind.KEYWORD_LOCAL_ENFORCE, capability))
        elif support == Support.NATIVE_ACTION and capability in _ACTION_KIND:
            chosen.append(Binding(_ACTION_KIND[capability], capability))

    declared = dict(capabilities)
    for capability, module in _ALWAYS:
        if declared.get(capability, Support.LOCAL) != Support.ABSENT:
            chosen.append(Binding(module, capability))
    return tuple(chosen)


def _sync_binding(capability: Capability, reports: Mapping[Capability, bool]) -> Binding:
    if reports.get(capability, True):
        return Binding(_SYNC_KIND[capability], capability)
    return Binding(ModuleKind.STALE_HOLD, capability)
