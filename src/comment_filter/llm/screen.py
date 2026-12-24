from collections.abc import Callable

from comment_filter.domain.classified import Classified
from comment_filter.domain.policy import Category, Policy, keyword_category
from comment_filter.domain.rules import RuleSettings, is_suspect
from comment_filter.llm.client import ChatModel, LlmSettings, ModelUnavailable
from comment_filter.store.db import Store


class StoreCache:
    def __init__(self, store: Store) -> None:
        self.store = store

    def get(self, norm_text: str) -> Classified | None:
        row = self.store.get_llm_cache(norm_text)
        if row is None:
            return None
        category, confidence, reason = row
        return Classified(Category(category), confidence, False, reason=reason)

    def put(self, norm_text: str, item: Classified) -> None:
        self.store.put_llm_cache(norm_text, item.category.value, item.confidence, item.reason)


def normalize(text: str) -> str:
    return " ".join(text.casefold().split())


def assess(
    text: str,
    policy: Policy,
    rules: RuleSettings,
    model,
    cache,
    *,
    parent_text: str = "",
    work_title: str = "",
) -> Classified:
    found = keyword_category(text, policy)
    if found is not None:
        return Classified(found, 1.0, True)
    if not is_suspect(text, rules) and not parent_text.strip():
        return Classified(Category.OTHER, 0.0, False)
    cached = cache.get(normalize(text))
    if cached is not None:
        return cached
    try:
        result = model.complete(text, parent_text, work_title)
    except ModelUnavailable:
        return Classified(Category.OTHER, 0.0, False, model_unavailable=True)
    if not isinstance(result.category, Category) or not 0.0 <= result.confidence <= 1.0:
        return Classified(Category.OTHER, 0.0, False, model_unavailable=True)
    screened = Classified(result.category, result.confidence, False, reason=result.reason)
    cache.put(normalize(text), screened)
    return screened


def live_classifier(store: Store, settings: LlmSettings, rules: RuleSettings) -> Callable:
    model = ChatModel(settings)
    cache = StoreCache(store)

    def classify(text: str, parent_text: str, work_title: str, policy: Policy) -> Classified:
        return assess(
            text,
            policy,
            rules,
            model,
            cache,
            parent_text=parent_text,
            work_title=work_title,
        )

    return classify
