import sqlite3
from curl_cffi import requests
from pyquery import PyQuery as pq

# 1. Проверяем, что отдают страницы фирм и ZIP-кодов
test_urls = [
    "https://www.lawyer.com/firms/levin-nalbandyan-llp.html",
    "https://www.lawyer.com/zip/90001.htm",
    "https://www.lawyer.com/zip/90210.htm",
    "https://www.lawyer.com/lawyers-by-last-name.htm",
]

for u in test_urls:
    r = requests.get(u, impersonate="chrome", timeout=20)
    doc = pq(r.text)
    links = [
        a.attr("href") for a in doc("a").items()
        if a.attr("href") and a.attr("href").endswith(".html")
        and not a.attr("href").startswith(("/a/", "/firm/", "/firms/"))
    ]
    print(f"{u} -> STATUS: {r.status_code} | Профилей: {len(set(links))} | Примеры: {list(set(links))[:4]}")

# 2. Проверяем, сколько ссылок на фирмы уже есть в твоей SQLite-базе
conn = sqlite3.connect("california_lawyers.db")
cur = conn.cursor()
cols = [r[1] for r in cur.execute("PRAGMA table_info(lawyers)").fetchall()]
print("\nКолонки в таблице lawyers:", cols)
conn.close()