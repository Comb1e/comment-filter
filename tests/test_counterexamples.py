from comment_filter.domain.capabilities import Support
from comment_filter.domain.disposition import ClassifyInput, Stage, decide
from comment_filter.domain.policy import Category, Thresholds

THRESHOLDS = Thresholds()


def test_argument_confidence_cannot_cross_into_a_block():
    decision = decide(
        ClassifyInput(
            category=Category.ARGUMENT,
            confidence=1,
            exact_keyword=False,
            keyword_support=Support.LOCAL,
            preview=False,
        ),
        THRESHOLDS,
    )
    assert decision.stage == Stage.ARGUMENT_WARN
    assert decision.block is False


def test_below_review_line_is_cleared_not_queued():
    decision = decide(
        ClassifyInput(
            category=Category.VULGAR,
            confidence=0.59,
            exact_keyword=False,
            keyword_support=Support.NATIVE_SYNC,
            preview=False,
        ),
        THRESHOLDS,
    )
    assert decision.stage == Stage.CLEARED
    assert decision.block is False
