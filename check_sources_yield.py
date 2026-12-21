import json
import sqlite3
from curl_cffi import requests
from pyquery import PyQuery as pq

# 1. Проверяем /advanced-search.php (форму и параметры поиска)
r = requests.get("https://www.lawyer.com/advanced-search.php", impersonate="chrome", timeout=20)
print(f"/advanced-search.php -> STATUS: {r.status_code}")
doc = pq(r.text)
for form in doc("form").items():
    print("Form action:", form.attr("action"), "method:", form.attr("method"))
    inputs = [(inp.attr("name"), inp.attr("type")) for inp in form("input, select").items() if inp.attr("name")]
    print("Поля формы:", inputs)

# 2. Берём 20 случайных фирм из SQLite и смотрим, сколько новых адвокатов (которых ещё нет в БД) на них висит
conn = sqlite3.connect("california_lawyers.db")
cur = conn.cursor()
known_urls = {r[0] for r in cur.execute("SELECT profile_url FROM lawyers WHERE profile_url IS NOT NULL").fetchall()}
rows = cur.execute(
    "SELECT DISTINCT firm_profile_json FROM lawyers WHERE firm_profile_json IS NOT NULL AND firm_profile_json != '' LIMIT 200"
).fetchall()
conn.close()

firm_urls = []
for (raw,) in rows:
    try:
        d = json.loads(raw)
        if isinstance(d, dict):
            for v in d.values():
                if isinstance(v, str) and ("/firm/" in v or "/firms/" in v):
                    firm_urls.append(v)
    except Exception:
        pass
firm_urls = list(dict.fromkeys(firm_urls))[:20]

new_from_20 = set()
for fu in firm_urls:
    resp = requests.get(fu, impersonate="chrome", timeout=15)
    if resp.status_code != 200:
        continue
    fdoc = pq(resp.text)
    for a in fdoc("a").items():
        href = a.attr("href") or ""
        if href.endswith(".html") and not href.startswith(("/a/", "/firm/", "/firms/")):
            full = "https://www.lawyer.com" + href if href.startswith("/") else href
            if full not in known_urls:
                new_from_20.add(full)

print(f"\nНа 20 проверенных страницах фирм найдено НОВЫХ адвокатов: {len(new_from_20)}")
print("Примеры новых:", list(new_from_20)[:5])