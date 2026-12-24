from dataclasses import dataclass

from comment_filter.domain.policy import Category


@dataclass(frozen=True)
class Classified:
    category: Category
    confidence: float
    exact_keyword: bool
    model_unavailable: bool = False
    reason: str = ""
