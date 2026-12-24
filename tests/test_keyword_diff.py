from pathlib import Path

from comment_filter.domain.keywords import Origin, RemoteKeyword, diff_keywords
from comment_filter.domain.policy import load_policy, load_thresholds

ROOT = Path(__file__).parents[1]


def test_diff_keeps_manual_remote_words():
    remote = [
        RemoteKeyword("手工词", Origin.MANUAL),
        RemoteKeyword("旧广告", Origin.MANAGED),
        RemoteKeyword("保留广告", Origin.MANAGED),
    ]
    diff = diff_keywords(["保留广告", "新广告"], remote)
    assert diff.to_add == ("新广告",)
    assert diff.to_remove == ("旧广告",)
    assert "手工词" not in diff.to_remove


def test_manual_word_already_covers_a_desired_word():
    remote = [RemoteKeyword("加微信", Origin.MANUAL)]
    diff = diff_keywords(["加微信"], remote)
    assert diff.to_add == ()
    assert diff.to_remove == ()


def test_default_thresholds_match_the_plan():
    thresholds = load_thresholds(ROOT / "config" / "default.toml")
    assert thresholds.auto_act == 0.9
    assert thresholds.review == 0.6


def test_example_policy_loads_empty_lists():
    policy = load_policy(ROOT / "config" / "policy.example.toml")
    assert policy.ad_keywords == ()
    assert policy.vulgar_keywords == ()
    assert policy.whitelist_user_ids == ()
