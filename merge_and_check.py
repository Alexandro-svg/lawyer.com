"""Merge URLs found in SQLite into the resumable URL-state file."""

import sqlite3

from url_state import load_url_state, save_url_state

DB_FILE = "california_lawyers.db"
URLS_FILE = "california_lawyer_urls.json"


def slug_from_url(url: str) -> str:
    return url.rstrip("/").split("/")[-1].removesuffix(".html")


def merge_urls(state: dict, db_urls: set[str]) -> int:
    """Add missing database URLs without erasing location/practice progress."""
    added = 0
    known_urls = {
        entry.get("url")
        for entry in state["lawyers"].values()
        if isinstance(entry, dict) and isinstance(entry.get("url"), str)
    }
    for url in sorted(db_urls - known_urls):
        slug = slug_from_url(url)
        state["lawyers"].setdefault(
            slug,
            {"url": url, "slug": slug, "locations": [], "practice_areas": []},
        )
        added += 1
    return added


def main() -> None:
    with sqlite3.connect(DB_FILE) as connection:
        db_urls = {
            row[0].strip()
            for row in connection.execute("SELECT profile_url FROM lawyers WHERE profile_url IS NOT NULL")
            if row[0]
        }
    state = load_url_state(URLS_FILE)
    previous_count = len(state["lawyers"])
    added = merge_urls(state, db_urls)
    save_url_state(URLS_FILE, state)
    print(
        f"В БД: {len(db_urls)} | В файле до объединения: {previous_count} | "
        f"Добавлено: {added} | Итого: {len(state['lawyers'])}"
    )


if __name__ == "__main__":
    main()
