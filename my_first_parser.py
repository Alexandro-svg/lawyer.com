from curl_cffi import requests
from pyquery import PyQuery as pq

url = "https://www.lawyer.com/robert-roland-jones.html"

def parse_lawyer_profile(url):
    resp = requests.get(url, impersonate="chrome", timeout=20)
    if resp.status_code != 200:
        print(resp.status_code)
        return None
    doc = pq(resp.text)
    name = doc("h2").eq(0).text()
    phone = doc("span.contact-text").eq(0).text()
    location = doc(".address-content p").eq(0).text()
    expiriens = doc(".details-item .item-value").eq(1).text()
    area = doc(".practice-area h4 ").text()
    photo_url = doc(".photo img").attr("src")


    education = []

    for item in doc(".additional-admission .content-item").items():
        school = item(".school").text()
        degree = item(".degree").text()
        year = item(".year").text()
    education.append({
        "school": school,
        "degree": degree,
        "year": year,
    })     

    admissions = []

    for item in doc(".additional-education .content-item").items():
        place = item(".admission").text()
        year = item(".year").text()
    admissions.append({
        "place": place,
        "year": year,
    })


    return {
    "url": url,
    "name": name,
    "phone": phone,
    "location": location,
    "expiriens": expiriens,
    "area": area,
    "photo_url": photo_url,
    "education": education,
    "admissions": admissions,

    
}
    
data = parse_lawyer_profile(url)
print(data) 