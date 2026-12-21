import json
import os
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin

from curl_cffi import requests
from pyquery import PyQuery as pq

from url_state import load_url_state, save_url_state

BASE_URL = "https://www.lawyer.com"
INDEX_URL = "https://www.lawyer.com/california-lawyer.htm"
OUTPUT_FILE = "california_lawyer_urls.json"
MAX_WORKERS = 3

thread_local = threading.local()
lock = threading.Lock()


def get_session():
    if not hasattr(thread_local, "session"):
        thread_local.session = requests.Session(impersonate="chrome")
    return thread_local.session


def fetch_html(url, retries=3):
    for attempt in range(retries):
        try:
            sess = get_session()
            resp = sess.get(url, timeout=20)
            if resp.status_code == 200:
                return resp.text
            if resp.status_code in (403, 429):
                time.sleep(2 + attempt * 2 + random.uniform(0.5, 1.5))
                thread_local.session = requests.Session(impersonate="chrome")
            else:
                return None
        except Exception:
            time.sleep(1.5 + random.uniform(0.3, 1.0))
    return None


def extract_profile_urls(html):
    doc = pq(html)
    urls = []
    for a in doc("a").items():
        href = (a.attr("href") or "").strip()
        if not href:
            continue
        full = urljoin(BASE_URL, href).split("#")[0].split("?")[0]
        if not full.startswith(BASE_URL + "/"):
            continue
        path = full[len(BASE_URL):]
        # Берём только карточки юристов (.html), отсекаем статьи /a/ и страницы фирм
        if (
            path.endswith(".html")
            and not path.startswith(("/a/", "/firm/", "/firms/"))
            and path.count("/") == 1
        ):
            urls.append(full)
    # Сохраняем порядок появления, убирая дубли внутри страницы
    return list(dict.fromkeys(urls))


def get_california_sections():
    html = fetch_html(INDEX_URL)
    if not html:
        raise RuntimeError("Не удалось загрузить california-lawyer.htm")
    doc = pq(html)
    sections = set()
    for a in doc("a").items():
        href = (a.attr("href") or "").strip()
        if not href:
            continue
        full = urljoin(BASE_URL, href).split("#")[0].split("?")[0]
        path = full.replace(BASE_URL, "")
        if path.endswith("-lawyer-ca.htm") or (
            path.startswith("/california-") and path.endswith("-lawyer.htm")
        ):
            sections.add(full)
    return sorted(sections)


def load_existing_data(filepath):
    state = load_url_state(filepath)
    existing_urls = {
        entry["url"]
        for entry in state["lawyers"].values()
        if isinstance(entry, dict) and isinstance(entry.get("url"), str)
    }
    return state, existing_urls


def save_atomic(filepath, data):
    save_url_state(filepath, data)


def scrape_section(section_url):
    found = []
    first_page_urls = None
    page = 1

    while page <= 150:
        if page == 1:
            url = section_url
        else:
            url = section_url[:-4] + f"_{page}.htm"

        html = fetch_html(url)
        if not html:
            break

        page_urls = extract_profile_urls(html)
        if not page_urls:
            break

        if page == 1:
            first_page_urls = page_urls
        else:
            # Сайт при превышении номера страницы возвращает 1-ю страницу — ловим это и выходим
            if page_urls == first_page_urls:
                break

        found.extend(page_urls)
        page += 1
        time.sleep(random.uniform(0.15, 0.35))

    return section_url, list(dict.fromkeys(found)), page - 1


def main():
    state, existing_urls = load_existing_data(OUTPUT_FILE)
    print(f"Загружено существующих уникальных ссылок: {len(existing_urls)}")

    sections = get_california_sections()
    print(f"Найдено общих разделов Калифорнии для обхода: {len(sections)}")

    added_total = 0

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(scrape_section, s): s for s in sections}

        for idx, future in enumerate(as_completed(futures), 1):
            section_url, urls, pages_checked = future.result()
            section_name = section_url.replace(BASE_URL + "/", "").replace(".htm", "")
            new_in_section = 0

            with lock:
                for u in urls:
                    if u not in existing_urls:
                        existing_urls.add(u)
                        slug = u.rstrip("/").split("/")[-1].replace(".html", "")
                        state["lawyers"][slug] = {
                            "url": u,
                            "slug": slug,
                            "locations": [section_name],
                            "practice_areas": [],
                        }
                        new_in_section += 1
                        added_total += 1

                if idx % 25 == 0:
                    save_atomic(OUTPUT_FILE, state)

            print(
                f"[{idx}/{len(sections)}] {section_name} (стр: {pages_checked}): "
                f"+{new_in_section} новых | Всего уникальных: {len(existing_urls)}"
            )

    save_atomic(OUTPUT_FILE, state)
    print(f"\nГотово! Добавлено новых: {added_total} | Итого уникальных юристов: {len(existing_urls)}")


if __name__ == "__main__":
    main()
