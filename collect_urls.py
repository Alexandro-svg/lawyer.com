import json
import random
import re
import time
from urllib.parse import urljoin

from curl_cffi import requests
from pyquery import PyQuery as pq

from scrape_validation import PageValidationError, ensure_not_blocked, listing_has_explicit_no_results
from url_state import load_url_state, save_url_state

LOCATIONS_FILE = "california_locations.json"
OUTPUT_FILE = "california_lawyer_urls.json"
PROFILE_SELECTOR = "#listing-box .cardwrap .name-title a, #listing-box a.profile-btn"


def load_state() -> dict:
    """Load old and current URL-state formats without losing collected URLs."""
    return load_url_state(OUTPUT_FILE)


def save_state(state: dict) -> None:
    save_url_state(OUTPUT_FILE, state)


def fetch_with_retry(session: requests.Session, url: str, retries: int = 4) -> tuple[requests.Response, requests.Session]:
    last_reason = "неизвестная ошибка"
    for attempt in range(1, retries + 1):
        try:
            resp = session.get(url, timeout=30)
            if resp.status_code == 404:
                raise PageValidationError("страница локации вернула HTTP 404")
            if resp.status_code in (403, 429, 503):
                last_reason = f"HTTP {resp.status_code}"
                if attempt == retries:
                    break
                wait = attempt * 10 + random.uniform(2, 5)
                print(f"  [!] {last_reason} на {url}. Пауза {wait:.1f}с и смена сессии...")
                time.sleep(wait)
                session = requests.Session(impersonate="chrome")
                continue
            resp.raise_for_status()
            ensure_not_blocked(resp.text)
            return resp, session
        except PageValidationError:
            raise
        except Exception as exc:
            last_reason = str(exc)
            if attempt == retries:
                break
            wait = attempt * 5 + random.uniform(1, 3)
            print(f"  [!] Сбой сети ({exc}), повтор {attempt}/{retries} через {wait:.1f}с...")
            time.sleep(wait)
            session = requests.Session(impersonate="chrome")
    raise RuntimeError(f"не удалось получить {url} после {retries} попыток: {last_reason}")


def get_next_page_url(doc: pq, current_url: str, visited_pages: set[str]) -> str | None:
    next_href = (doc(".sponsor-heading .next-arrow a").attr("href") or "").strip()
    if next_href and next_href != "#":
        candidate = urljoin(current_url, next_href)
        if candidate not in visited_pages:
            return candidate
    next_li_a = doc("ul.pagination li.active").next("li").find("a")
    if next_li_a:
        href = (next_li_a.attr("href") or "").strip()
        if href and href != "#":
            candidate = urljoin(current_url, href)
            if candidate not in visited_pages:
                return candidate
    return None


def extract_profile_links(doc: pq, current_url: str) -> list[tuple[str, str, str | None]]:
    """Extract cards or raise instead of accepting a changed/block page as empty."""
    if not doc("#listing-box"):
        raise PageValidationError("не найден контейнер #listing-box; разметка страницы изменилась")
    links: list[tuple[str, str, str | None]] = []
    for anchor in doc(PROFILE_SELECTOR).items():
        href = (anchor.attr("href") or "").strip()
        if not href or "/firms/" in href or "/firm/" in href:
            continue
        full_url = urljoin(current_url, href)
        slug_match = re.search(r"lawyer\.com/([^/?#]+)\.html$", full_url)
        if not slug_match:
            continue
        name = re.sub(r"\s+", " ", anchor.text()).strip() or None
        if name and name.lower() == "view profile":
            name = None
        links.append((slug_match.group(1), full_url, name))
    if not links and not listing_has_explicit_no_results(doc):
        raise PageValidationError("карточки юристов не найдены и нет явного признака пустой выдачи")
    return links


def add_profile(state: dict, slug: str, full_url: str, name: str | None, loc_label: str) -> bool:
    lawyers = state["lawyers"]
    if slug not in lawyers:
        lawyers[slug] = {"slug": slug, "url": full_url, "name": name, "locations": [loc_label], "practice_areas": []}
        return True
    record = lawyers[slug]
    record.setdefault("slug", slug)
    record.setdefault("url", full_url)
    record.setdefault("locations", [])
    record.setdefault("practice_areas", [])
    if name and not record.get("name"):
        record["name"] = name
    if loc_label not in record["locations"]:
        record["locations"].append(loc_label)
    return False


def scrape_location(session: requests.Session, start_url: str, loc_label: str, state: dict) -> tuple[int, requests.Session]:
    current_url = start_url
    visited_pages: set[str] = set()
    new_count = 0
    while current_url and current_url not in visited_pages:
        visited_pages.add(current_url)
        resp, session = fetch_with_retry(session, current_url)
        doc = pq(resp.text)
        for slug, full_url, name in extract_profile_links(doc, current_url):
            new_count += add_profile(state, slug, full_url, name, loc_label)
        current_url = get_next_page_url(doc, current_url, visited_pages)
        if current_url:
            time.sleep(random.uniform(0.6, 1.4))
    return new_count, session


def main() -> None:
    with open(LOCATIONS_FILE, "r", encoding="utf-8") as source:
        loc_data = json.load(source)
    queue = [
        *({"label": f"{item['name']} (City)", "url": item["url"]} for item in loc_data.get("cities", [])),
        *({"label": f"{item['name']} (County)", "url": item["url"]} for item in loc_data.get("counties", [])),
    ]
    state = load_state()
    processed_set = set(state["processed_locations"])
    session = requests.Session(impersonate="chrome")
    unsaved_steps = 0
    try:
        for index, item in enumerate(queue, 1):
            label, url = item["label"], item["url"]
            if url in processed_set:
                continue
            try:
                added, session = scrape_location(session, url, label, state)
            except Exception as exc:
                print(f"[{index}/{len(queue)}] Не завершено: {label} ({url}): {exc}")
                print("  [!] Локация не помечена обработанной и будет повторена при следующем запуске.")
                save_state(state)
                continue
            state["processed_locations"].append(url)
            processed_set.add(url)
            unsaved_steps += 1
            if unsaved_steps >= 10:
                save_state(state)
                unsaved_steps = 0
            print(f"[{index}/{len(queue)}] {label}: +{added} новых | Всего уникальных юристов: {len(state['lawyers'])}")
            time.sleep(random.uniform(0.7, 1.5))
    except KeyboardInterrupt:
        print("\n[!] Остановлено пользователем. Сохраняю текущий прогресс...")
    finally:
        save_state(state)
        print(f"Прогресс сохранён в {OUTPUT_FILE}. Всего уникальных юристов: {len(state['lawyers'])}")


if __name__ == "__main__":
    main()
