"""Create the local California city/county input for ``collect_urls.py``."""

from urllib.parse import urljoin

from curl_cffi import requests
from pyquery import PyQuery as pq

from scrape_validation import PageValidationError, ensure_not_blocked
from url_state import save_json_atomically

BASE_URL = "https://www.lawyer.com/california-lawyer.htm"
OUTPUT_FILE = "california_locations.json"


def extract_links(doc: pq, selector: str) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    for anchor in doc(selector).items():
        href = (anchor.attr("href") or "").strip()
        name = " ".join(anchor.text().split())
        if not href or href.startswith("#") or href in seen or not name:
            continue
        seen.add(href)
        items.append({"name": name, "url": urljoin(BASE_URL, href)})
    return items


def build_locations(html: str) -> dict:
    ensure_not_blocked(html)
    doc = pq(html)
    if not doc("#tab-city") or not doc("#tab-county"):
        raise PageValidationError("не найдены вкладки городов и округов; разметка страницы изменилась")
    cities = extract_links(doc, "#tab-city .alphabetical-city-container ul.row a")
    counties = extract_links(doc, "#tab-county .alphabetical-city-container ul.row a")
    if not cities or not counties:
        raise PageValidationError("получен пустой список городов или округов; исходный файл не заменён")
    return {
        "state": "California",
        "cities_count": len(cities),
        "counties_count": len(counties),
        "cities": cities,
        "counties": counties,
    }


def main() -> None:
    response = requests.get(BASE_URL, impersonate="chrome", timeout=30)
    response.raise_for_status()
    result = build_locations(response.text)
    save_json_atomically(OUTPUT_FILE, result)
    print(f"Городов собрано: {len(result['cities'])}")
    print(f"Округов собрано: {len(result['counties'])}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[x] Список локаций не обновлён: {exc}")
        raise
