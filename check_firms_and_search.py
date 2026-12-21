import json
import re
import sqlite3
from curl_cffi import requests

# 1. Проверяем ссылки на фирмы внутри твоей SQLite-базы
conn = sqlite3.connect("california_lawyers.db")
cur = conn.cursor()

rows = cur.execute(
    "SELECT firm_profile_json FROM lawyers WHERE firm_profile_json IS NOT NULL AND firm_profile_json != ''"
).fetchall()
conn.close()

firm_urls = set()
for (raw,) in rows:
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            for v in data.values():
                if isinstance(v, str) and ("/firm/" in v or "/firms/" in v):
                    firm_urls.add(v)
        elif isinstance(data, str) and ("/firm/" in data or "/firms/" in data):
            firm_urls.add(data)
    except Exception:
        pass

print(f"Уникальных страниц фирм в твоей базе SQLite: {len(firm_urls)}")
print("Примеры:", list(firm_urls)[:5])

# 2. Смотрим, куда отправляет запросы форма поиска на главной странице lawyer.com
r = requests.get("https://www.lawyer.com/", impersonate="chrome", timeout=20)
endpoints = set(re.findall(r'["\'](/[a-zA-Z0-9_/-]+\.php[^"\']*|/api/[^"\']*)["\']', r.text))
print("\nНайденные эндпоинты поиска на главной странице:")
for ep in sorted(endpoints):
    print(" ", ep)