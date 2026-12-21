import json
import os
import re
import sqlite3
import sys
from pathlib import Path

import django

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from main.models import Lawyer

DB_FILE = "california_lawyers.db"


def parse_json_field(raw_val, default):
    if not raw_val:
        return default
    try:
        return json.loads(raw_val)
    except Exception:
        return default


def parse_experience_years(exp_str):
    if not exp_str:
        return None
    m = re.search(r"\d+", str(exp_str))
    return int(m.group(0)) if m else None


def parse_address(addr_str):
    if not addr_str:
        return "", "", ""
    m = re.search(r",\s*([^,]+?),\s*CA\s*(\d{5}(?:-\d{4})?)\s*$", addr_str)
    if m:
        return addr_str[: m.start()].strip(), m.group(1).strip(), m.group(2).strip()
    return addr_str.strip(), "", ""


def row_to_lawyer(row: sqlite3.Row) -> Lawyer:
    street, city, zip_code = parse_address(row["address"])
    firm_profile = parse_json_field(row["firm_profile_json"], {})
    # New parser output uses firm_url; old saved rows used url.
    firm_url = (
        firm_profile.get("firm_url") or firm_profile.get("url") or ""
        if isinstance(firm_profile, dict)
        else ""
    )

    raw_data = {
        "lawyer_id": row["lawyer_id"],
        "is_premium": bool(row["is_premium"]),
        "latitude": row["latitude"],
        "longitude": row["longitude"],
        "fee_info": row["fee_info"],
        "office_hours": parse_json_field(row["office_hours_json"], {}),
        "experience_history": parse_json_field(row["experience_history_json"], []),
        "verified_highlights": parse_json_field(row["verified_highlights_json"], []),
        "firm_profile": firm_profile,
        "raw_address": row["address"] or "",
    }

    # ДОПИШИ ЗДЕСЬ: верни экземпляр Lawyer(...) со всеми полями
    return Lawyer(
        slug=(row["slug"] or "")[:255],
        source_url=(row["profile_url"] or "")[:500],
        full_name=(row["name"] or "")[:255],
        firm_name=(row["firm_name"] or "")[:255],
        firm_url=(firm_url or "")[:500],
        status=(row["membership_status"] or "")[:100],
        street_address=street[:255],
        city=city[:120],
        state="CA",
        zip_code=zip_code[:20],
        locations=parse_json_field(row["found_in_locations_json"], []),
        phones=[row["phone"]] if row["phone"] else [],
        practice_areas=parse_json_field(row["practice_areas_json"], []),
        bar_admissions=parse_json_field(row["admissions_json"], []),
        education=parse_json_field(row["education_json"], []),
        languages=parse_json_field(row["languages_json"], []),
        awards=parse_json_field(row["recognitions_json"], []),
        bio=row["about"] or "",
        avatar_url=(row["photo_url"] or "")[:500],
        experience_years=parse_experience_years(row["experience_years"]),
        raw_data=raw_data,
    )


def main():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM lawyers").fetchall()
    conn.close()

    print(f"Прочитано из SQLite: {len(rows)} записей")

    # ДОПИШИ ЗДЕСЬ: собери список objects и вызови Lawyer.objects.bulk_create(...)
    objects = [row_to_lawyer(r) for r in rows]
    Lawyer.objects.bulk_create(objects, batch_size=1000, ignore_conflicts=True)
    print("Всего записей в PostgreSQL:", Lawyer.objects.count())


if __name__ == "__main__":
    main()
