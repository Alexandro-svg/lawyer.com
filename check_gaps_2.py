from curl_cffi import requests
from pyquery import PyQuery as pq

for page in [1, 2, 3, 50, 100]:
    url = "https://www.lawyer.com/los-angeles-lawyer-ca.htm" if page == 1 else f"https://www.lawyer.com/los-angeles-lawyer-ca_{page}.htm"
    r = requests.get(url, impersonate="chrome", timeout=20)
    doc = pq(r.text)
    profiles = [
        a.attr("href") for a in doc("a").items()
        if a.attr("href") and a.attr("href").endswith(".html")
        and not a.attr("href").startswith(("/a/", "/firm/", "/firms/"))
    ]
    unique_profiles = sorted(set(profiles))
    print(f"Страница {page} ({url}) -> STATUS: {r.status_code} | Профилей: {len(unique_profiles)} | Пример: {unique_profiles[:2]}")