from enum import Enum


class Capability(Enum):
    KEYWORD_FILTER = "keyword_filter"
    SPAM_TOGGLE = "spam_toggle"
    CARE_MODE = "care_mode"
    HOLD_ALL = "hold_all"
    INGEST = "ingest"
    DELETE_COMMENT = "delete_comment"
    HIDE_COMMENT = "hide_comment"
    BLOCK_USER = "block_user"
    CLASSIFY = "classify"
    QUEUES = "queues"
    AUDIT = "audit"


class Support(Enum):
    NATIVE_SYNC = "native_sync"
    NATIVE_ACTION = "native_action"
    LOCAL = "local"
    ABSENT = "absent"
