import json
import os
import re
import time
import random
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin
from curl_cffi import requests
from pyquery import PyQuery as pq

from scrape_validation import PageValidationError, ensure_not_blocked, listing_has_explicit_no_results
from url_state import load_url_state, save_url_state

LOCATIONS_FILE = "california_locations.json"
URLS_FILE = "california_lawyer_urls.json"

MIN_LAWYERS_THRESHOLD = 45
MAX_WORKERS = 3  # 3 безопасных параллельных потока

BASE_PRACTICE_SLUGS = [
    "accident-injury",
    "bankruptcy-debt",
    "business",
    "civil-human-rights",
    "consumer-rights",
    "criminal",
    "divorce-family-law",
    "employment",
    "environmental-law",
    "estate",
    "government",
    "health-care",
    "immigration",
    "industry-specialties",
    "intellectual-property",
    "international",
    "lawsuit-dispute",
    "mass-torts",
    "motor-vehicle",
    "real-estate",
    "tax",
    "other",
]

thread_local = threading.local()
state_lock = threading.Lock()


def get_thread_session(force_new: bool = False) -> requests.Session:
    if force_new or not getattr(thread_local, "session", None):
        thread_local.session = requests.Session(impersonate="chrome")
    return thread_local.session


def load_state() -> dict:
    state = load_url_state(URLS_FILE)
    state.setdefault("processed_practice_urls", [])
    state.setdefault("discovered_practices", list(BASE_PRACTICE_SLUGS))
    return state


def save_state(state: dict) -> None:
    save_url_state(URLS_FILE, state)


def fetch_with_retry(url: str, retries: int = 4) -> requests.Response:
    session = get_thread_session()
    for attempt in range(1, retries + 1):
        try:
            resp = session.get(url, timeout=30)
            if resp.status_code == 404:
                raise PageValidationError("страница категории вернула HTTP 404")
            if resp.status_code in (403, 429, 503):
                wait = attempt * 12 + random.uniform(2, 6)
                print(f"  [!] Статус {resp.status_code} на {url}. Пауза {wait:.1f}с...")
                if attempt == retries:
                    break
                time.sleep(wait)
                session = get_thread_session(force_new=True)
                continue
            resp.raise_for_status()
            ensure_not_blocked(resp.text)
            return resp
        except PageValidationError:
            raise
        except Exception as e:
            if attempt == retries:
                raise
            wait = attempt * 5 + random.uniform(1, 3)
            print(f"  [!] Сбой сети ({e}), повтор {attempt}/{retries} через {wait:.1f}с...")
            time.sleep(wait)
    raise RuntimeError(f"не удалось получить {url} после {retries} попыток")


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


def extract_practice_slugs_from_doc(doc: pq, loc_slug: str) -> set[str]:
    found = set()
    pattern = re.compile(rf"^/?{re.escape(loc_slug)}-([a-z0-9-]+)-lawyer-ca\.htm$")
    for a in doc('a[href*="-lawyer-ca.htm"]').items():
        href = (a.attr("href") or "").strip()
        href = re.sub(r"^https?://[^/]+", "", href)
        m = pattern.match(href)
        if m:
            p_slug = m.group(1)
            if "_" not in p_slug:
                found.add(p_slug)
    return found


def fetch_category_task(item: dict) -> dict:
    """Выполняется в рабочем потоке: качает все страницы категории и возвращает найденные записи."""
    start_url = item["url"]
    loc_slug = item["loc_slug"]
    current_url = start_url
    visited_pages = set()
    found_lawyers = []
    discovered_practices = set()

    while current_url and current_url not in visited_pages:
        visited_pages.add(current_url)

        resp = fetch_with_retry(current_url)
        doc = pq(resp.text)
        if not doc("#listing-box"):
            raise PageValidationError("не найден контейнер #listing-box; разметка страницы изменилась")
        page_start = len(found_lawyers)

        if len(visited_pages) == 1:
            discovered_practices = extract_practice_slugs_from_doc(doc, loc_slug)

        for a in doc("#listing-box .cardwrap .name-title a, #listing-box a.profile-btn").items():
            href = (a.attr("href") or "").strip()
            if not href or "/firms/" in href or "/firm/" in href:
                continue

            full_url = urljoin(current_url, href)
            slug_match = re.search(r"lawyer\.com/([^/?#]+)\.html$", full_url)
            if not slug_match:
                continue

            slug = slug_match.group(1)
            name = re.sub(r"\s+", " ", a.text()).strip()
            if name.lower() == "view profile":
                name = None

            found_lawyers.append((slug, full_url, name))

        if len(found_lawyers) == page_start and not listing_has_explicit_no_results(doc):
            raise PageValidationError("карточки юристов не найдены и нет явного признака пустой выдачи")

        current_url = get_next_page_url(doc, current_url, visited_pages)
        if current_url:
            time.sleep(random.uniform(0.5, 1.0))

    time.sleep(random.uniform(0.5, 1.1))
    return {
        "item": item,
        "lawyers": found_lawyers,
        "practices": discovered_practices,
    }


def build_target_locations(loc_data: dict, state: dict) -> list[dict]:
    counts_by_label = {}
    for info in state.get("lawyers", {}).values():
        for loc in info.get("locations", []):
            counts_by_label[loc] = counts_by_label.get(loc, 0) + 1

    targets = []
    for c in loc_data.get("counties", []):
        label = f"{c['name']} (County)"
        count = counts_by_label.get(label, 0)
        if count >= MIN_LAWYERS_THRESHOLD:
            targets.append({"label": label, "url": c["url"], "count": count})

    for c in loc_data.get("cities", []):
        label = f"{c['name']} (City)"
        count = counts_by_label.get(label, 0)
        if count >= MIN_LAWYERS_THRESHOLD:
            targets.append({"label": label, "url": c["url"], "count": count})

    targets.sort(key=lambda x: x["count"], reverse=True)
    return targets


def main():
    with open(LOCATIONS_FILE, "r", encoding="utf-8") as f:
        loc_data = json.load(f)

    state = load_state()
    processed_set = set(state["processed_practice_urls"])
    all_practices = set(state["discovered_practices"]) | set(BASE_PRACTICE_SLUGS)

    targets = build_target_locations(loc_data, state)
    target_items = []
    for t in targets:
        m = re.search(r"lawyer\.com/([^/]+)-lawyer-ca\.htm$", t["url"])
        if m:
            target_items.append({
                "label": t["label"],
                "loc_slug": m.group(1),
                "count": t["count"],
            })

    if len(all_practices) <= len(BASE_PRACTICE_SLUGS):
        print("Собираем полный справочник узких подспециализаций со страниц Лос-Анджелеса...")
        for p_slug in BASE_PRACTICE_SLUGS:
            seed_url = f"https://www.lawyer.com/los-angeles-{p_slug}-lawyer-ca.htm"
            resp = fetch_with_retry(seed_url)
            found = extract_practice_slugs_from_doc(pq(resp.text), "los-angeles")
            all_practices.update(found)
            time.sleep(random.uniform(0.3, 0.6))
        state["discovered_practices"] = sorted(all_practices)
        save_state(state)
        print(f"Справочник готов: найдено {len(all_practices)} специализаций!")

    ordered_practices = list(BASE_PRACTICE_SLUGS) + sorted(all_practices - set(BASE_PRACTICE_SLUGS))
    pending_tasks = []
    seen_urls = set()

    for p_slug in ordered_practices:
        for t in target_items:
            cat_url = f"https://www.lawyer.com/{t['loc_slug']}-{p_slug}-lawyer-ca.htm"
            if cat_url not in seen_urls and cat_url not in processed_set:
                seen_urls.add(cat_url)
                pending_tasks.append({
                    "label": t["label"],
                    "loc_slug": t["loc_slug"],
                    "practice": p_slug,
                    "url": cat_url,
                })

    total_tasks = len(pending_tasks)
    print(
        f"Потоков: {MAX_WORKERS} | Локаций: {len(target_items)} | Специализаций: {len(all_practices)} | "
        f"Осталось задач: {total_tasks} (уже пройдено: {len(processed_set)}) | "
        f"В базе юристов: {len(state['lawyers'])}"
    )

    unsaved_steps = 0
    completed = 0
    batch_size = MAX_WORKERS * 10  # Обрабатываем пачками по 20 задач для безопасного сохранения

    try:
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            for start_i in range(0, total_tasks, batch_size):
                batch = pending_tasks[start_i : start_i + batch_size]
                futures = {executor.submit(fetch_category_task, item): item for item in batch}

                for future in as_completed(futures):
                    item = futures[future]
                    completed += 1
                    try:
                        res = future.result()
                        added = 0
                        with state_lock:
                            for slug, full_url, name in res["lawyers"]:
                                if slug not in state["lawyers"]:
                                    state["lawyers"][slug] = {
                                        "slug": slug,
                                        "url": full_url,
                                        "name": name,
                                        "locations": [item["label"]],
                                    }
                                    added += 1
                                else:
                                    state["lawyers"][slug].setdefault("name", None)
                                    state["lawyers"][slug].setdefault("locations", [])
                                    if name and not state["lawyers"][slug]["name"]:
                                        state["lawyers"][slug]["name"] = name
                                    if item["label"] not in state["lawyers"][slug]["locations"]:
                                        state["lawyers"][slug]["locations"].append(item["label"])

                            if item["url"] not in processed_set:
                                processed_set.add(item["url"])
                                state["processed_practice_urls"].append(item["url"])

                            unsaved_steps += 1
                            total_unique = len(state["lawyers"])

                        print(
                            f"[{completed}/{total_tasks}] {item['label']} [{item['practice']}]: "
                            f"+{added} новых | Всего уникальных: {total_unique}"
                        )

                    except Exception as e:
                        print(f"[{completed}/{total_tasks}] Ошибка на {item['url']}: {e}")

                with state_lock:
                    if unsaved_steps > 0:
                        save_state(state)
                        unsaved_steps = 0

    except KeyboardInterrupt:
        print("\n[!] Остановлено пользователем. Сохраняю прогресс...")
    finally:
        with state_lock:
            save_state(state)
            print(
                f"Сохранено в {URLS_FILE}. "
                f"Итого уникальных юристов: {len(state['lawyers'])}"
            )


if __name__ == "__main__":
    main()
