from comment_filter.domain.capabilities import Capability, Support

_COMMON_LOCAL = {
    Capability.INGEST: Support.LOCAL,
    Capability.CLASSIFY: Support.LOCAL,
    Capability.QUEUES: Support.LOCAL,
    Capability.AUDIT: Support.LOCAL,
    Capability.DELETE_COMMENT: Support.NATIVE_ACTION,
    Capability.BLOCK_USER: Support.NATIVE_ACTION,
}

# Declared until a logged-in creator-center probe says otherwise.
BILIBILI_CAPABILITIES = {
    **_COMMON_LOCAL,
    Capability.KEYWORD_FILTER: Support.LOCAL,
    Capability.SPAM_TOGGLE: Support.ABSENT,
    Capability.CARE_MODE: Support.ABSENT,
    Capability.HOLD_ALL: Support.ABSENT,
    Capability.HIDE_COMMENT: Support.ABSENT,
}

DOUYIN_CAPABILITIES = {
    **_COMMON_LOCAL,
    Capability.KEYWORD_FILTER: Support.NATIVE_SYNC,
    Capability.SPAM_TOGGLE: Support.ABSENT,
    Capability.CARE_MODE: Support.ABSENT,
    Capability.HOLD_ALL: Support.ABSENT,
    Capability.HIDE_COMMENT: Support.ABSENT,
}

XHS_CAPABILITIES = {
    **_COMMON_LOCAL,
    Capability.KEYWORD_FILTER: Support.NATIVE_SYNC,
    Capability.SPAM_TOGGLE: Support.ABSENT,
    Capability.CARE_MODE: Support.ABSENT,
    Capability.HOLD_ALL: Support.ABSENT,
    Capability.HIDE_COMMENT: Support.ABSENT,
}

TIKTOK_CAPABILITIES = {
    **_COMMON_LOCAL,
    Capability.KEYWORD_FILTER: Support.NATIVE_SYNC,
    Capability.SPAM_TOGGLE: Support.NATIVE_SYNC,
    Capability.CARE_MODE: Support.NATIVE_SYNC,
    Capability.HOLD_ALL: Support.NATIVE_SYNC,
    Capability.HIDE_COMMENT: Support.NATIVE_ACTION,
}
