import json
import os
import random
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from curl_cffi import requests

# Импортируем проверенную функцию парсинга анкеты из parse_profile_test.py
from parse_profile_test import parse_profile

URLS_FILE = "california_lawyer_urls.json"
DB_FILE = "california_lawyers.db"
JSONL_FILE = "california_lawyers.jsonl"

MAX_WORKERS = 5          # Оптимально для работы с 1 IP без прокси
REQUEST_DELAY = (0.3, 0.8)  # Случайная пауза в каждом потоке (сек)

db_lock = threading.Lock()
thread_local = threading.local()


def get_session() -> requests.Session:
    if not hasattr(thread_local, "session"):
        thread_local.session = requests.Session(impersonate="chrome")
    return thread_local.session


def reset_session() -> requests.Session:
    thread_local.session = requests.Session(impersonate="chrome")
    return thread_local.session


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS lawyers (
            slug TEXT PRIMARY KEY,
            lawyer_id TEXT,
            profile_url TEXT NOT NULL,
            is_premium INTEGER NOT NULL,
            membership_status TEXT,
            name TEXT,
            firm_name TEXT,
            experience_years TEXT,
            phone TEXT,
            photo_url TEXT,
            address TEXT,
            latitude REAL,
            longitude REAL,
            about TEXT,
            fee_info TEXT,
            found_in_locations_json TEXT,
            practice_areas_json TEXT,
            languages_json TEXT,
            verified_highlights_json TEXT,
            office_hours_json TEXT,
            experience_history_json TEXT,
            admissions_json TEXT,
            education_json TEXT,
            recognitions_json TEXT,
            firm_profile_json TEXT
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_lawyers_name ON lawyers(name)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_lawyers_phone ON lawyers(phone)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_lawyers_premium ON lawyers(is_premium)")
    conn.commit()


def get_completed_slugs(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT slug FROM lawyers").fetchall()
    return {r[0] for r in rows}


def save_record(conn: sqlite3.Connection, item: dict) -> None:
    loc = item.get("location") or {}
    with db_lock:
        conn.execute("""
            INSERT INTO lawyers (
                slug, lawyer_id, profile_url, is_premium, membership_status,
                name, firm_name, experience_years, phone, photo_url,
                address, latitude, longitude, about, fee_info,
                found_in_locations_json, practice_areas_json, languages_json,
                verified_highlights_json, office_hours_json, experience_history_json,
                admissions_json, education_json, recognitions_json, firm_profile_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(slug) DO UPDATE SET
                name = excluded.name,
                phone = excluded.phone,
                address = excluded.address,
                about = excluded.about,
                found_in_locations_json = excluded.found_in_locations_json,
                firm_profile_json = excluded.firm_profile_json
        """, (
            item.get("slug"),
            item.get("lawyer_id"),
            item.get("profile_url"),
            1 if item.get("is_premium") else 0,
            item.get("membership_status"),
            item.get("name"),
            item.get("firm_name"),
            item.get("experience_years"),
            item.get("phone"),
            item.get("photo_url"),
            loc.get("address"),
            loc.get("latitude"),
            loc.get("longitude"),
            item.get("about"),
            item.get("fee_info"),
            json.dumps(item.get("found_in_locations", []), ensure_ascii=False),
            json.dumps(item.get("practice_areas", []), ensure_ascii=False),
            json.dumps(item.get("languages", []), ensure_ascii=False),
            json.dumps(item.get("verified_highlights", []), ensure_ascii=False),
            json.dumps(loc.get("office_hours", []), ensure_ascii=False),
            json.dumps(item.get("experience_history", []), ensure_ascii=False),
            json.dumps(item.get("admissions", []), ensure_ascii=False),
            json.dumps(item.get("education", []), ensure_ascii=False),
            json.dumps(item.get("recognitions", {}), ensure_ascii=False),
            json.dumps(item.get("firm_profile"), ensure_ascii=False) if item.get("firm_profile") else None,
        ))
        conn.commit()

        with open(JSONL_FILE, "a", encoding="utf-8") as jf:
            jf.write(json.dumps(item, ensure_ascii=False) + "\n")


def fetch_and_parse(entry: dict, retries: int = 4) -> dict | None:
    url = entry["url"]
    session = get_session()

    for attempt in range(1, retries + 1):
        try:
            time.sleep(random.uniform(*REQUEST_DELAY))
            resp = session.get(url, timeout=30)

            if resp.status_code == 404:
                return None

            if resp.status_code in (403, 429, 503):
                wait = attempt * 12 + random.uniform(2, 6)
                print(f"  [!] Статус {resp.status_code} на {url}. Пауза {wait:.1f}с...")
                time.sleep(wait)
                session = reset_session()
                continue

            resp.raise_for_status()
            data = parse_profile(resp.text, url)
            data["slug"] = entry["slug"]
            data["found_in_locations"] = entry.get("locations", [])
            if not data.get("name") and entry.get("name"):
                data["name"] = entry["name"]
            return data

        except Exception as e:
            if attempt == retries:
                print(f"  [x] Не удалось скачать {url}: {e}")
                return None
            wait = attempt * 5 + random.uniform(1, 3)
            time.sleep(wait)
            session = reset_session()

    return None


def main():
    if not os.path.exists(URLS_FILE):
        print(f"Файл {URLS_FILE} не найден. Сначала дождись завершения collect_urls.py.")
        return

    with open(URLS_FILE, "r", encoding="utf-8") as f:
        state = json.load(f)

    all_lawyers = list(state.get("lawyers", {}).values())
    conn = sqlite3.connect(DB_FILE, check_same_thread=False)
    init_db(conn)

    completed = get_completed_slugs(conn)
    pending = [item for item in all_lawyers if item["slug"] not in completed]

    print(
        f"Всего в списке: {len(all_lawyers)} | "
        f"Уже в БД: {len(completed)} | "
        f"Осталось скачать: {len(pending)}"
    )

    if not pending:
        print("Все профили уже собраны!")
        conn.close()
        return

    processed = 0
    errors = 0
    start_time = time.time()

    try:
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = {executor.submit(fetch_and_parse, entry): entry for entry in pending}

            for future in as_completed(futures):
                entry = futures[future]
                result = future.result()
                processed += 1

                if result:
                    save_record(conn, result)
                else:
                    errors += 1

                if processed % 25 == 0 or processed == len(pending):
                    elapsed = time.time() - start_time
                    speed = processed / elapsed if elapsed > 0 else 0
                    print(
                        f"[{processed}/{len(pending)}] "
                        f"Сохранено: {processed - errors} | Ошибок/404: {errors} | "
                        f"Скорость: {speed:.2f} проф/сек"
                    )
    except KeyboardInterrupt:
        print("\n[!] Остановлено пользователем. Все скачанные анкеты уже сохранены в БД и JSONL.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()