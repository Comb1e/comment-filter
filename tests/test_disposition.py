import pytest

from comment_filter.domain.capabilities import Support
from comment_filter.domain.disposition import ClassifyInput, Stage, decide, resolve_review
from comment_filter.domain.policy import Category, Thresholds, keyword_category, Policy

THRESHOLDS = Thresholds(auto_act=0.9, review=0.6)


def _item(**overrides) -> ClassifyInput:
    base = dict(
        category=Category.AD,
        confidence=0.5,
        exact_keyword=False,
        keyword_support=Support.LOCAL,
        preview=False,
    )
    base.update(overrides)
    return ClassifyInput(**base)


def test_argument_always_warns():
    decision = decide(_item(category=Category.ARGUMENT, confidence=0.99), THRESHOLDS)
    assert decision.stage == Stage.ARGUMENT_WARN
    assert decision.block is False
    assert decision.delete is False


def test_vulgar_keyword_inside_an_argument_is_danger():
    decision = decide(
        _item(category=Category.VULGAR, exact_keyword=True, confidence=0.2),
        THRESHOLDS,
    )
    assert decision.stage == Stage.ACTED
    assert decision.delete is True
    assert decision.block is True


def test_ad_confidence_0_7_needs_review():
    decision = decide(_item(confidence=0.7), THRESHOLDS)
    assert decision.stage == Stage.NEEDS_REVIEW
    assert decision.delete is False
    assert decision.block is False


@pytest.mark.parametrize(
    ("confidence", "stage"),
    [(0.9, Stage.ACTED), (0.6, Stage.NEEDS_REVIEW), (0.59, Stage.CLEARED)],
)
def test_confidence_boundaries(confidence, stage):
    decision = decide(_item(confidence=confidence, keyword_support=Support.NATIVE_SYNC), THRESHOLDS)
    assert decision.stage == stage


def test_preview_records_intended_actions_without_acting():
    decision = decide(_item(confidence=0.95, preview=True), THRESHOLDS)
    assert decision.stage == Stage.PREVIEWED
    assert decision.delete is True
    assert decision.block is True


def test_whitelist_skips_high_confidence_vulgar():
    decision = decide(
        _item(category=Category.VULGAR, confidence=1, whitelisted=True),
        THRESHOLDS,
    )
    assert decision.stage == Stage.IGNORED
    assert decision.block is False


def test_model_outage_waits_for_a_person():
    decision = decide(_item(model_unavailable=True, confidence=0.99), THRESHOLDS)
    assert decision.stage == Stage.NEEDS_REVIEW
    assert decision.reason == "模型不可用"
    assert decision.block is False


def test_local_keyword_still_acts_when_model_is_down():
    decision = decide(
        _item(exact_keyword=True, model_unavailable=True, category=Category.AD),
        THRESHOLDS,
    )
    assert decision.stage == Stage.ACTED


def test_synced_keyword_on_the_public_list_is_not_deleted_again():
    decision = decide(
        _item(
            exact_keyword=True,
            keyword_support=Support.NATIVE_SYNC,
            keyword_sync_ok=True,
            on_held_list=False,
            confidence=1,
        ),
        THRESHOLDS,
    )
    assert decision.stage == Stage.CLEARED
    assert decision.delete is False
    assert decision.block is False


def test_synced_keyword_on_the_held_list_blocks_without_deleting():
    decision = decide(
        _item(
            exact_keyword=True,
            keyword_support=Support.NATIVE_SYNC,
            on_held_list=True,
        ),
        THRESHOLDS,
    )
    assert decision.stage == Stage.ACTED
    assert decision.delete is False
    assert decision.block is True


def test_stale_sync_does_not_auto_enforce_the_keyword():
    decision = decide(
        _item(
            exact_keyword=True,
            keyword_support=Support.NATIVE_SYNC,
            keyword_sync_ok=False,
            confidence=1,
        ),
        THRESHOLDS,
    )
    assert decision.stage == Stage.NEEDS_REVIEW
    assert decision.delete is False
    assert decision.block is False


def test_person_must_choose_before_an_argument_is_removed():
    warned = decide(_item(category=Category.ARGUMENT, confidence=0.99), THRESHOLDS)
    dismissed = resolve_review(warned.stage, "dismiss", preview=False)
    acted = resolve_review(warned.stage, "act", preview=False)
    assert dismissed.stage == Stage.DISMISSED
    assert dismissed.block is False
    assert acted.stage == Stage.ACTED
    assert acted.delete is True
    assert acted.block is True


def test_keyword_category_prefers_vulgar_and_matches_inside_text():
    policy = Policy(ad_keywords=("加微信",), vulgar_keywords=("傻X",))
    assert keyword_category("来加微信", policy) == Category.AD
    assert keyword_category("你这个傻x", policy) == Category.VULGAR
    assert keyword_category("好好看", policy) is None
