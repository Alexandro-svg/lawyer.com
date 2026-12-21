"""Small, site-agnostic guardrails against saving a block page as empty data."""

from pyquery import PyQuery as pq


class PageValidationError(RuntimeError):
    pass


def ensure_not_blocked(html: str) -> None:
    text = html.lower()
    markers = ("access denied", "captcha", "verify you are human", "temporarily unavailable")
    if any(marker in text for marker in markers):
        raise PageValidationError("получена страница блокировки, а не каталог")


def listing_has_explicit_no_results(doc: pq) -> bool:
    text = " ".join(doc(".no-results, .no-result, .empty-results, .empty-state").text().lower().split())
    return "no result" in text or "no lawyer" in text
