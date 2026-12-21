from curl_cffi import requests
from pyquery import PyQuery as pq

urls_to_check = [
    "https://www.lawyer.com/robots.txt",
    "https://www.lawyer.com/sitemap.xml",
    "https://www.lawyer.com/california-lawyers.htm",
    "https://www.lawyer.com/los-angeles-lawyer-ca.htm",
]

for u in urls_to_check:
    r = requests.get(u, impersonate="chrome", timeout=20)
    print(f"=== {u} | STATUS: {r.status_code} | LEN: {len(r.text)} ===")
    if "robots.txt" in u or "sitemap" in u:
        print(r.text[:600])
    else:
        doc = pq(r.text)
        print("H1:", doc("h1").text()[:120])
        # Ищем ссылки на профили и счётчики результатов
        links = [a.attr("href") for a in doc("a").items() if a.attr("href") and a.attr("href").endswith(".html")]
        print(f"Найдено .html ссылок на странице: {len(links)}")
        if links:
            print("Примеры:", links[:3])