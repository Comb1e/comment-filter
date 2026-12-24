from comment_filter.domain.capabilities import Capability
from comment_filter.router import ModuleKind, bindings_for
from comment_filter.sites.catalog import BILIBILI_CAPABILITIES, DOUYIN_CAPABILITIES, TIKTOK_CAPABILITIES


def _kinds(capabilities, sync_ok=None):
    return {item.module for item in bindings_for(capabilities, sync_ok)}


def test_bilibili_keyword_binds_local_delete():
    kinds = _kinds(BILIBILI_CAPABILITIES)
    assert ModuleKind.KEYWORD_LOCAL_ENFORCE in kinds
    assert ModuleKind.KEYWORD_SYNC not in kinds
    assert ModuleKind.DELETE in kinds
    assert ModuleKind.BLOCK in kinds


def test_douyin_keyword_binds_sync_not_local_enforce():
    kinds = _kinds(DOUYIN_CAPABILITIES)
    assert ModuleKind.KEYWORD_SYNC in kinds
    assert ModuleKind.KEYWORD_LOCAL_ENFORCE not in kinds
    assert ModuleKind.CLASSIFY in kinds
    assert ModuleKind.QUEUES in kinds
    assert ModuleKind.INGEST in kinds


def test_sync_failure_unbinds_local_enforce():
    kinds = _kinds(DOUYIN_CAPABILITIES, {Capability.KEYWORD_FILTER: False})
    assert ModuleKind.KEYWORD_LOCAL_ENFORCE not in kinds
    assert ModuleKind.KEYWORD_SYNC not in kinds
    assert ModuleKind.STALE_HOLD in kinds
    assert ModuleKind.CLASSIFY in kinds
    assert ModuleKind.QUEUES in kinds
    assert ModuleKind.DELETE in kinds


def test_one_stale_toggle_keeps_keyword_sync():
    kinds = _kinds(TIKTOK_CAPABILITIES, {Capability.CARE_MODE: False})
    bound = bindings_for(TIKTOK_CAPABILITIES, {Capability.CARE_MODE: False})
    assert ModuleKind.KEYWORD_SYNC in kinds
    assert ModuleKind.STALE_HOLD in kinds
    stale = [item.capability for item in bound if item.module == ModuleKind.STALE_HOLD]
    assert stale == [Capability.CARE_MODE]
