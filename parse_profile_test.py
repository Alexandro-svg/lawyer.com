import json
import re
from urllib.parse import urljoin
from curl_cffi import requests
from pyquery import PyQuery as pq

BASE_URL = "https://www.lawyer.com"


def clean(text: str | None) -> str | None:
    if not text:
        return None
    cleaned = re.sub(r"\s+", " ", text).strip()
    return cleaned if cleaned else None


def parse_profile(html: str, url: str) -> dict:
    doc = pq(html)

    # Уникальный slug и числовой ID (если он есть в конце URL)
    slug_match = re.search(r"lawyer\.com/([^/?#]+)\.html", url)
    slug = slug_match.group(1) if slug_match else None
    id_match = re.search(r"-(\d+)$", slug or "")
    lawyer_id = id_match.group(1) if id_match else None

    # Определяем тип аккаунта по наличию класса free-mem
    is_free = bool(doc(".profile-main.free-mem"))
    membership_status = "Free" if is_free else "Premium Member"

    # 1. Фото (отсекаем стандартные заглушки, включая female.jpg и male.jpg)
    photo_src = (doc(".profile-main .photo img").attr("src") or "").strip()
    if photo_src and not re.search(
        r"(coming-soon|placeholder|no-photo|default|/female\.jpg|/male\.jpg)",
        photo_src,
        re.I,
    ):
        photo_url = urljoin(BASE_URL, photo_src)
    else:
        photo_url = None

    # Стаж и языки (учитываем разделители ':' и ',')
    experience_years = None
    languages = []
    for item in doc(".profile-main .details > div, .profile-main .details p").items():
        txt = clean(item.text())
        if not txt:
            continue
        if txt.lower().startswith("experience:"):
            val = clean(txt.split(":", 1)[1])
            experience_years = None if val == "0 years" else val
        elif txt.lower().startswith("language"):
            langs_raw = txt.split(":", 1)[1] if ":" in txt else txt
            languages = [clean(x) for x in re.split(r"[,:]", langs_raw) if clean(x)]

    # 2. Телефон (засчитываем только если в строке реально есть цифры номера)
    phone = None
    for a in doc(".profile-main .lawyer-contact a").items():
        href = (a.attr("href") or "").strip()
        txt = clean(a.text()) or ""
        candidate = re.sub(r"^Call\s+", "", txt, flags=re.I) or href.replace("tel:", "")
        if re.search(r"\d{3}.*\d{4}", candidate):
            phone = candidate
            break

    # Верифицированные плашки
    highlights = []
    if not is_free:
        highlights = [
            clean(el.text())
            for el in doc(".profile-secondary .highlight-text").items()
            if clean(el.text())
        ]

    # Адрес и карта
    address = None
    addr_el = doc(".profile-address .address-item").eq(0).find(".address-content p")
    if addr_el:
        addr_html = addr_el.html() or ""
        addr_lines = [clean(pq(line).text()) for line in re.split(r"<br\s*/?>", addr_html, flags=re.I)]
        address = ", ".join([line for line in addr_lines if line]) or None

    office_hours = []
    for row in doc(".office-hours-item").items():
        day = clean(row.find(".office-hours-day").text())
        hours = clean(row.find(".office-hours-time").text())
        if day or hours:
            office_hours.append({"days": day, "hours": hours})

    geo_raw = clean(doc("#geolocation").text())
    lat, lng = (geo_raw.split(",", 1) + [None])[:2] if geo_raw and "," in geo_raw else (None, None)

    # Опыт, лицензии и образование
    experience_list = [
        {
            "position": clean(item.find(".position").text()),
            "organization": clean(item.find(".organization").text()),
            "duration": clean(item.find(".duration").text()),
            "location": clean(item.find(".location").text()),
        }
        for item in doc(".additional-experience .content-item").items()
    ]

    admissions = [
        {
            "state": clean(item.find(".admission").text()),
            "year": clean(item.find(".year").text()),
        }
        for item in doc(".additional-education .content-item").items()
    ]

    education = [
        {
            "school": clean(item.find(".school").text()),
            "degree": clean(item.find(".degree").text()),
            "year": clean(item.find(".year").text()),
        }
        for item in doc(".additional-admission .content-item").items()
    ]

    # Ассоциации и награды
    recognitions = {}
    for block in doc(".lawyer-information .information-item").items():
        title = clean(block.find(".item-title").text()) or "Other"
        entries = [
            clean(li.find(".item-text").text())
            for li in block.find("ul li").items()
            if clean(li.find(".item-text").text())
        ]
        if entries:
            recognitions[title] = entries

    # Блок фирмы
    firm_details = {}
    for row in doc(".lawyer-firm .firm-info-item").items():
        label = clean(row.find(".firm-info-label").text())
        val = clean(row.find(".firm-info-value").text())
        if label:
            firm_details[label.rstrip(":")] = val

    # 3. Специализации фирмы (разбиваем и по запятой, и по точке с запятой)
    firm_practices = []
    for p in doc(".lawyer-firm .firm-practice p").items():
        raw = clean(p.text())
        if raw:
            firm_practices.extend([clean(x) for x in re.split(r"[,;]", raw) if clean(x)])

    firm_href = (doc("#firmBtn").attr("href") or "").strip()

    # Специализации самого юриста
    practice_raw = clean(doc(".profile-main .practice-area").text())
    practice_areas = [clean(p) for p in practice_raw.split(",") if clean(p)] if practice_raw else []

    return {
        "slug": slug,
        "lawyer_id": lawyer_id,
        "profile_url": url,
        "is_premium": not is_free,
        "membership_status": membership_status,
        "name": clean(doc(".profile-main .lawyer-name h2").text()),
        "firm_name": clean(doc(".profile-main .firm-name").text()),
        "practice_areas": practice_areas,
        "experience_years": experience_years,
        "languages": languages,
        "phone": phone,
        "photo_url": photo_url,
        "verified_highlights": highlights,
        "location": {
            "address": address,
            "other_locations": [
                clean(p.text())
                for p in doc(".other-locations .locations p").items()
                if clean(p.text())
            ],
            "office_hours": office_hours,
            "latitude": float(lat) if lat else None,
            "longitude": float(lng) if lng else None,
        },
        "about": clean(doc(".about-main .about-content").text()),
        "fee_info": clean(doc(".about-fee p").text()),
        "experience_history": experience_list,
        "admissions": admissions,
        "education": education,
        "recognitions": recognitions,
        "firm_profile": {
            "header": clean(doc(".lawyer-firm .firm-header h3").text()),
            "practice_areas": firm_practices,
            "details": firm_details,
            "firm_url": urljoin(BASE_URL, firm_href) if firm_href else None,
        } if doc(".lawyer-firm") else None,
    }


if __name__ == "__main__":
    test_urls = [
        "https://www.lawyer.com/nahigian-richard-912168.html",
        "https://www.lawyer.com/cecilia-wu.html",
    ]
    results = []
    for u in test_urls:
        r = requests.get(u, impersonate="chrome")
        r.raise_for_status()
        results.append(parse_profile(r.text, u))

    print(json.dumps(results, ensure_ascii=False, indent=2))