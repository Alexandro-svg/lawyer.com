import re
from curl_cffi import requests
from pyquery import PyQuery as pq

# 1. Смотрим форму поиска на главной странице lawyer.com
r_home = requests.get("https://www.lawyer.com/", impersonate="chrome", timeout=20)
doc_home = pq(r_home.text)
print("=== ФОРМЫ НА ГЛАВНОЙ ===")
for f in doc_home("form").items():
    print("Action:", f.attr("action"), "Method:", f.attr("method"), "ID:", f.attr("id"))
    for inp in f("input, select").items():
        print("  ", inp.attr("name"), inp.attr("type"), inp.attr("placeholder"))

# 2. Смотрим пагинацию и JS-эндпоинты на los-angeles-lawyer-ca.htm
r_la = requests.get("https://www.lawyer.com/los-angeles-lawyer-ca.htm", impersonate="chrome", timeout=20)
doc_la = pq(r_la.text)

print("\n=== ПАГИНАЦИЯ НА LOS-ANGELES-LAWYER-CA.HTM ===")
pag_links = [a.attr("href") for a in doc_la("a").items() if a.attr("href") and "los-angeles-lawyer-ca_" in a.attr("href")]
print("Ссылки пагинации:", sorted(set(pag_links)))

# Ищем в HTML любые mentions общего количества или параметров поиска
scripts_text = "\n".join(s.text() for s in doc_la("script").items() if s.text())
api_hits = set(re.findall(r'["\'](/[a-zA-Z0-9_./-]+\.(?:php|json|html)[^"\']*)["\']', scripts_text))
print("\n=== СКРЫТЫЕ URL В SCRIPT ТЕГАХ ===")
for h in sorted(api_hits):
    if any(k in h for k in ["search", "lawyer", "ajax", "api", "city", "state", "ca"]):
        print(" ", h)