"""
Парсинг каталогов организаций.
Источники: Яндекс API (основной) → OSM/Overpass (резерв) → Rusprofile.
Стратегия: находим компанию → берём телефон и сайт → ищем email на сайте.
"""
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, quote
import re
import logging
import time
import random
from typing import Set, List, Dict, Optional
from datetime import datetime
from sqlalchemy.orm import Session

from models import Organization, Industry
from config import settings
from parser.sources import (
    get_sources_for_region,
    get_industry_keywords,
    classify_industry,
    INDUSTRIES,
)

logger = logging.getLogger("parser")

BLOCKED_EMAIL_DOMAINS = {
    "gmail.com", "yandex.ru", "mail.ru", "rambler.ru", "outlook.com",
    "hotmail.com", "yahoo.com", "icloud.com", "me.com", "bk.ru",
    "inbox.ru", "list.ru", "internet.ru",
}

VALID_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
PHONE_RE = re.compile(r"[\+]?[\d\s\-\(\)]{10,}")

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
]

SKIP_DOMAINS = {
    "zoon.ru", "yell.ru", "2gis.ru", "flamp.ru",
    "vk.com", "facebook.com", "instagram.com", "ok.ru",
    "t.me", "telegram.me", "youtube.com", "wa.me", "whatsapp.com",
    "twitter.com", "google.com", "yandex.ru",
}

# ─────────────────────────────────────────────
#  Географические данные городов (мульти-город)
# ─────────────────────────────────────────────

CITY_GEO = {
    "Воронеж": {
        "lon": 39.2006, "lat": 51.6754,
        "bbox_city":   "38.9,51.49~39.52,51.9",
        "bbox_region": "38.0,50.8~42.5,52.5",
        "osm_city":    "51.49,38.9,51.9,39.52",
        "osm_region":  "50.8,38.0,52.5,42.5",
        "yell_slug":   "voronezh",
        "zoon_city":   ["voronezh"],
        "zoon_region": ["voronezh", "borisoglebsk", "rossosh", "liski"],
        "addr_keys":   ("воронеж", "борисоглебск", "россошь", "лиски", "воронежская"),
    },
    "Ижевск": {
        "lon": 53.2069, "lat": 56.8489,
        "bbox_city":   "52.89,56.73~53.35,56.97",
        "bbox_region": "51.5,55.5~55.5,58.5",
        "osm_city":    "56.73,52.89,56.97,53.35",
        "osm_region":  "55.5,51.5,58.5,55.5",
        "yell_slug":   "izhevsk",
        "zoon_city":   ["izhevsk"],
        "zoon_region": ["izhevsk", "sarapul", "votkinsk", "glazov"],
        "addr_keys":   ("ижевск", "сарапул", "воткинск", "глазов", "удмурти"),
    },
    "Липецк": {
        "lon": 39.5950, "lat": 52.6070,
        "bbox_city":   "39.4,52.51~39.72,52.71",
        "bbox_region": "38.5,51.9~41.5,53.2",
        "osm_city":    "52.51,39.4,52.71,39.72",
        "osm_region":  "51.9,38.5,53.2,41.5",
        "yell_slug":   "lipetsk",
        "zoon_city":   ["lipetsk"],
        "zoon_region": ["lipetsk"],
        "addr_keys":   ("липецк", "елец", "задонск", "липецкая"),
    },
    "Москва": {
        "lon": 37.6173, "lat": 55.7558,
        "bbox_city":   "37.2,55.57~37.97,55.92",
        "bbox_region": "36.0,54.8~40.0,56.6",
        "osm_city":    "55.57,37.2,55.92,37.97",
        "osm_region":  "54.8,36.0,56.6,40.0",
        "yell_slug":   "moskva",
        "zoon_city":   ["moskva"],
        "zoon_region": ["moskva"],
        "addr_keys":   ("москва", "московск"),
    },
    "Екатеринбург": {
        "lon": 60.6122, "lat": 56.8519,
        "bbox_city":   "60.45,56.74~60.76,56.96",
        "bbox_region": "58.0,56.0~63.0,58.0",
        "osm_city":    "56.74,60.45,56.96,60.76",
        "osm_region":  "56.0,58.0,58.0,63.0",
        "yell_slug":   "ekaterinburg",
        "zoon_city":   ["ekaterinburg"],
        "zoon_region": ["ekaterinburg"],
        "addr_keys":   ("екатеринбург", "свердловск"),
    },
    "Казань": {
        "lon": 49.1221, "lat": 55.7887,
        "bbox_city":   "48.87,55.69~49.38,55.88",
        "bbox_region": "47.5,54.5~53.0,57.0",
        "osm_city":    "55.69,48.87,55.88,49.38",
        "osm_region":  "54.5,47.5,57.0,53.0",
        "yell_slug":   "kazan",
        "zoon_city":   ["kazan"],
        "zoon_region": ["kazan"],
        "addr_keys":   ("казань", "татарстан"),
    },
}

# Все крупные города РФ — для фильтрации нерелевантных адресов
ALL_REGIONAL_CENTERS = frozenset([
    "москва", "санкт-петербург", "новосибирск", "екатеринбург", "казань",
    "нижний новгород", "челябинск", "самара", "омск", "ростов-на-дону",
    "уфа", "красноярск", "воронеж", "пермь", "волгоград", "краснодар",
    "саратов", "тюмень", "ижевск", "барнаул", "ульяновск", "иркутск",
    "хабаровск", "ярославль", "владивосток", "томск", "оренбург",
    "кемерово", "рязань", "пенза", "липецк", "тула", "киров",
    "белгород", "курск", "чебоксары", "астрахань", "тамбов", "орёл",
])


def _get_city_geo(city: str) -> dict:
    """Возвращает геоданные города. Если не найден — Воронеж как fallback."""
    if city in CITY_GEO:
        return CITY_GEO[city]
    # Попробуем найти по частичному совпадению (Воронежская область → Воронеж)
    city_lower = city.lower()
    for key, geo in CITY_GEO.items():
        if key.lower() in city_lower or city_lower in key.lower():
            return geo
    return CITY_GEO["Воронеж"]


def is_valid_email(email: str) -> bool:
    email = email.strip().lower()
    if not VALID_EMAIL_RE.match(email):
        return False
    domain = email.split("@")[-1]
    if domain in BLOCKED_EMAIL_DOMAINS:
        return False
    if domain in SKIP_DOMAINS:
        return False
    if any(bad in email for bad in ["example", "noreply", "no-reply", "test@", "demo@", "admin@admin"]):
        return False
    return True


def normalize_email(email: str) -> str:
    return email.strip().lower()


def normalize_phone(phone: str) -> str:
    digits = re.sub(r"[^\d+]", "", phone)
    if digits.startswith("8") and len(digits) == 11:
        digits = "+7" + digits[1:]
    if not digits.startswith("+"):
        digits = "+" + digits
    return digits


def extract_emails_from_text(text: str) -> List[str]:
    matches = VALID_EMAIL_RE.findall(text)
    return [m.lower() for m in set(matches) if is_valid_email(m)]


def extract_emails_from_html(soup: BeautifulSoup) -> List[str]:
    emails = []
    for a in soup.select("a[href^='mailto:']"):
        raw = a.get("href", "").replace("mailto:", "").split("?")[0].strip()
        if is_valid_email(raw):
            emails.append(raw.lower())
    text_emails = extract_emails_from_text(soup.get_text(" "))
    emails.extend(text_emails)
    return list(dict.fromkeys(emails))


def get_random_headers() -> Dict:
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.7,en;q=0.5",
        "Accept-Encoding": "gzip, deflate",
        "Connection": "keep-alive",
    }


def safe_request(url: str, timeout: int = 10, max_retries: int = 2,
                 session_obj: Optional[requests.Session] = None) -> Optional[requests.Response]:
    requester = session_obj if session_obj else requests
    for attempt in range(max_retries):
        try:
            resp = requester.get(url, headers=get_random_headers(), timeout=timeout, allow_redirects=True)
            if resp.status_code == 200:
                return resp
            elif resp.status_code == 429:
                time.sleep(random.uniform(5, 10))
            elif resp.status_code in (403, 406, 404):
                break
        except requests.exceptions.Timeout:
            time.sleep(2)
        except Exception:
            break
    return None


# ─────────────────────────────────────────────
#  Email с сайта компании
# ─────────────────────────────────────────────

CONTACT_PATHS = ["/contacts", "/"]   # только 2 самых продуктивных пути


def find_email_on_website(website_url: str, budget: float = 7.0) -> Optional[str]:
    """Посещает сайт компании, ищет email.
    budget — максимум секунд на весь обход (по умолчанию 7)."""
    if not website_url:
        return None
    if not website_url.startswith("http"):
        website_url = "https://" + website_url

    parsed = urlparse(website_url)
    base = f"{parsed.scheme}://{parsed.netloc}"

    checked = set()
    deadline = time.monotonic() + budget
    for path in CONTACT_PATHS:
        if time.monotonic() >= deadline:
            break
        url = base + path
        if url in checked:
            continue
        checked.add(url)
        try:
            resp = safe_request(url, timeout=3, max_retries=1)
            if not resp:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            emails = extract_emails_from_html(soup)
            if emails:
                logger.debug(f"Email {emails[0]} на {url}")
                return emails[0]
        except Exception:
            continue

    return None


# ─────────────────────────────────────────────
#  Типизация организации
# ─────────────────────────────────────────────

GOV_CATEGORY_SLUGS = {
    "kindergarten", "school", "college", "university",
    "hospital", "government", "mfc", "library", "museum",
    "gosorgany-vlasti-i-upravleniya", "shkoly", "detskie-sady", "bolnicy",
}

GOV_KEYWORDS = (
    "школа", "детский сад", "гимназия", "лицей", "колледж", "техникум",
    "университет", "институт", "академия", "больница", "поликлиника",
    "администрация", "мфц", "мои документы", "библиотека", "музей",
    "дом культуры", "гбоу", "мбоу", "мбдоу", "гбу", "мку",
    "департамент", "управление образования", "комитет",
)


def _detect_org_type(url: str, text_lower: str) -> str:
    for slug in GOV_CATEGORY_SLUGS:
        if f"/{slug}/" in url or f"/{slug}" in url:
            return "government"
    if any(kw in text_lower for kw in GOV_KEYWORDS):
        return "government"
    return "commercial"


# ─────────────────────────────────────────────
#  Yell.ru — основной источник компаний
# ─────────────────────────────────────────────

YELL_CATEGORIES = [
    ("shkoly",                          ["школа", "гимназия", "лицей", "мбоу", "мбоу"]),
    ("detskie-sady",                    ["детский сад", "мбдоу", "дошкольн", "ясли"]),
    ("meditsinskiye-tsentry-i-kliniki", ["медицин", "клиник", "стоматол", "лаборатор"]),
    ("bolnicy",                         ["больниц", "поликлиник", "гбу"]),
    ("gosorgany-vlasti-i-upravleniya",  ["администрац", "мфц", "госуслуг", "муниципальн", "государств"]),
    ("banki-i-finansovye-organizatsii", ["банк", "финанс", "страхован", "кредит"]),
    ("yuridicheskie-uslugi",            ["юрид", "адвокат", "нотариус", "право"]),
    ("avtoservisy",                     ["авто", "автосервис", "шиномонтаж"]),
    ("stroitelstvo",                    ["ремонт", "строительств", "застройщик"]),
    ("fitnes-klub",                     ["фитнес", "спортзал", "тренажер"]),
    ("reklama-i-marketing",             ["реклам", "маркетинг", "типограф", "полиграф"]),
    ("it-kompanii",                     ["it", "ит", "сайт", "программ", "веб"]),
    ("buhgalteriya-i-audit",            ["бухгалтер", "аудит", "налог", "бухучет"]),
    ("turizmturisticeskie-agentstva",   ["туризм", "туристическ"]),
    ("restorany-i-kafe",                ["ресторан", "кафе", "столовая"]),
    ("magaziny",                        ["магазин", "торговл", "ритейл"]),
    ("apteki",                          ["аптек", "фармац"]),
    ("detskie-tovary-i-razvitie",       ["детск", "ребенок", "детский центр"]),
    ("obsheobrazovatelnie-uchrezhdeniya", ["образован", "колледж", "техникум", "вуз"]),
]


def scrape_yell_ru(session: Session, keywords: List[str],
                   city: str, region: str, max_count: int) -> int:
    """
    Парсит yell.ru — российский каталог компаний.
    Работает через HTTP-запросы без блокировок.
    """
    found = 0
    visited: Set[str] = set()
    city_slug = _get_city_geo(city)["yell_slug"]

    kw_lower = [k.lower() for k in (keywords or [])]

    def _cat_score(tags):
        if not kw_lower:
            return 0
        return sum(1 for kw in kw_lower for tag in tags if tag in kw or kw in tag)

    sorted_cats = sorted(YELL_CATEGORIES, key=lambda x: _cat_score(x[1]), reverse=True)
    top_cats = sorted_cats[:8]

    logger.info(f"Yell.ru: топ категории = {[s for s, _ in top_cats[:4]]}")

    for slug, _ in top_cats:
        if found >= max_count:
            break

        for page_num in range(1, 4):
            if found >= max_count:
                break

            offset = (page_num - 1) * 20
            url = f"https://www.yell.ru/{city_slug}/cat/{slug}/?curPos={offset}"
            logger.info(f"Yell.ru /{slug}/ стр.{page_num}")

            resp = safe_request(url, timeout=12)
            if not resp:
                break

            soup = BeautifulSoup(resp.text, "html.parser")

            # Карточки компаний
            cards = (soup.select(".b-list-item") or
                     soup.select(".company-item") or
                     soup.select("[data-company-id]") or
                     soup.select("article"))

            if not cards:
                logger.info(f"Yell.ru {slug}: нет карточек на стр.{page_num}")
                break

            for card in cards:
                if found >= max_count:
                    break

                name_el = card.select_one("h2 a, h3 a, .b-list-item__name a, .company-name a, a.name")
                if not name_el:
                    continue
                name = name_el.get_text(strip=True)
                if not name or len(name) < 3:
                    continue

                href = name_el.get("href", "")
                if not href:
                    continue
                if not href.startswith("http"):
                    href = "https://www.yell.ru" + href
                if href in visited:
                    continue
                visited.add(href)

                # Телефон из карточки
                phone = None
                for ph_el in card.select("a[href^='tel:']"):
                    phone = normalize_phone(ph_el.get("href", "").replace("tel:", ""))
                    break

                # Сайт из карточки
                website = None
                for a in card.select("a[href^='http']"):
                    a_href = a.get("href", "")
                    domain = urlparse(a_href).netloc.lower().lstrip("www.")
                    if domain and domain not in SKIP_DOMAINS and len(domain) > 4:
                        website = a_href
                        break

                # Если нет данных — открываем страницу компании
                if not phone and not website:
                    detail = safe_request(href, timeout=8)
                    if detail:
                        d_soup = BeautifulSoup(detail.text, "html.parser")
                        for ph_el in d_soup.select("a[href^='tel:']"):
                            phone = normalize_phone(ph_el.get("href", "").replace("tel:", ""))
                            break
                        for a in d_soup.select("a[href^='http']"):
                            a_href = a.get("href", "")
                            domain = urlparse(a_href).netloc.lower().lstrip("www.")
                            if domain and domain not in SKIP_DOMAINS and len(domain) > 4:
                                website = a_href
                                break
                        emails_d = extract_emails_from_html(d_soup)
                        if emails_d:
                            org_data = {
                                "name": name, "city": city, "region": region,
                                "email": emails_d[0], "phone": phone, "website": website,
                                "source_url": href,
                                "type": _detect_org_type(href + " " + slug, name.lower()),
                                "industry_key": classify_industry(name.lower()),
                            }
                            if _save_organization(session, org_data):
                                found += 1
                                logger.info(f"[Yell {found}] {name} | {emails_d[0]} | {phone or '—'}")
                            continue

                email = None
                if website:
                    email = find_email_on_website(website)

                if not email and not phone:
                    time.sleep(0.2)
                    continue

                text_lower = name.lower()
                org_data = {
                    "name": name, "city": city, "region": region,
                    "email": email, "phone": phone, "website": website,
                    "source_url": href,
                    "type": _detect_org_type(href + " " + slug, text_lower),
                    "industry_key": classify_industry(text_lower),
                }
                if _save_organization(session, org_data):
                    found += 1
                    logger.info(f"[Yell {found}] {name} | {email or '—'} | {phone or '—'}")

                time.sleep(random.uniform(0.1, 0.3))

            time.sleep(random.uniform(0.3, 0.8))

    return found


# ─────────────────────────────────────────────
#  bus.gov.ru — гос. учреждения (официальный реестр)
# ─────────────────────────────────────────────

def scrape_bus_gov_ru(session: Session, city: str, region: str,
                      max_count: int, keywords: List[str] = None) -> int:
    """
    Парсит реестр бюджетных учреждений bus.gov.ru.
    Официальный источник: школы, детсады, больницы, МФЦ, администрации.
    """
    found = 0
    # ID регионов в bus.gov.ru: Воронежская обл. = 20, Удмуртия = 18, и т.д.
    BUS_GOV_REGION_IDS = {
        "Воронеж": 20, "Воронежская область": 20,
        "Ижевск": 18, "Удмуртия": 18, "Удмуртская Республика": 18,
        "Липецк": 42, "Липецкая область": 42,
        "Москва": 77, "Санкт-Петербург": 78,
        "Екатеринбург": 66, "Казань": 16,
    }
    region_id = BUS_GOV_REGION_IDS.get(city) or BUS_GOV_REGION_IDS.get(region, 20)

    kw_lower = [k.lower() for k in (keywords or [])]

    page_num = 0
    page_size = 20

    while found < max_count:
        url = (
            f"https://bus.gov.ru/public/agency/list.html"
            f"?filterRegionIds={region_id}"
            f"&page={page_num}&pageSize={page_size}"
        )

        resp = safe_request(url, timeout=15)
        if not resp:
            # Пробуем альтернативный API endpoint
            api_url = (
                f"https://bus.gov.ru/public/ml-service-proxy/bp/api/v3/agencies"
                f"?page={page_num}&size={page_size}&regionId={region_id}&status=ACTIVE"
            )
            resp = safe_request(api_url, timeout=15)
            if not resp:
                logger.info("bus.gov.ru недоступен через прокси, пропускаем")
                break

        # Пробуем распарсить как JSON (API endpoint)
        items = []
        try:
            data = resp.json()
            items = (data.get("content") or data.get("items") or
                     data.get("result", {}).get("items", []) or [])
            has_next = data.get("hasNextPage", len(items) == page_size)
        except Exception:
            # Парсим HTML
            soup = BeautifulSoup(resp.text, "html.parser")
            rows = soup.select("tr.agency-row, .agency-item, [data-agency-id]")
            for row in rows:
                name_el = row.select_one("a, .agency-name, td:first-child")
                if name_el:
                    items.append({"fullName": name_el.get_text(strip=True),
                                  "site": "", "email": "", "phone": ""})
            has_next = len(items) == page_size

        if not items:
            break

        for item in items:
            if found >= max_count:
                break

            name = (item.get("fullName") or item.get("shortName") or
                    item.get("name") or "").strip()
            if not name or len(name) < 5:
                continue

            # Фильтр по ключевым словам
            if kw_lower:
                name_lower = name.lower()
                if not any(kw in name_lower for kw in kw_lower):
                    continue

            website = (item.get("site") or item.get("website") or "").strip()
            email_raw = (item.get("email") or "").strip()
            phone_raw = (item.get("phone") or item.get("factAddress", "") or "").strip()

            email = email_raw if is_valid_email(email_raw) else None
            phone = normalize_phone(phone_raw) if phone_raw and len(re.sub(r"[^\d]", "", phone_raw)) >= 10 else None

            if website and not website.startswith("http"):
                website = "https://" + website

            if not email and website:
                email = find_email_on_website(website)

            if not email and not phone:
                continue

            # Определяем город из адреса
            address = item.get("postAddress") or item.get("factAddress") or ""
            org_city = city
            if address:
                addr_lower = address.lower()
                for key in _get_city_geo(city).get("addr_keys", []):
                    if key in addr_lower and key not in city.lower():
                        org_city = key.capitalize()
                        break

            org_data = {
                "name": name,
                "city": org_city,
                "region": region,
                "email": email,
                "phone": phone,
                "website": website or None,
                "source_url": "https://bus.gov.ru/",
                "type": "government",
                "industry_key": classify_industry(name.lower()),
            }
            if _save_organization(session, org_data):
                found += 1
                logger.info(f"[bus.gov {found}] {name} | {email or '—'}")

        page_num += 1
        if not has_next or page_num > 30:
            break

        time.sleep(random.uniform(0.5, 1))

    return found


# ─────────────────────────────────────────────
#  Zoon через Playwright (реальный браузер со стелс-режимом)
# ─────────────────────────────────────────────

STEALTH_SCRIPT = """
    Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
    Object.defineProperty(navigator, 'plugins', {get: () => [
        {name: 'Chrome PDF Plugin', filename: 'internal-pdf-viewer', description: 'Portable Document Format'},
        {name: 'Chrome PDF Viewer', filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai', description: ''},
        {name: 'Native Client', filename: 'internal-nacl-plugin', description: ''},
    ]});
    Object.defineProperty(navigator, 'languages', {get: () => ['ru-RU', 'ru', 'en-US', 'en']});
    window.chrome = {runtime: {}, loadTimes: function(){}, csi: function(){}, app: {}};
    Notification.permission = 'default';
"""

ALL_ZOON_CATEGORIES = [
    ("public_services", ["администрац", "мфц", "гибдд", "суд", "пенсионн", "госуслуг", "государств", "муниципальн", "комитет"]),
    ("kindergarten",    ["детский сад", "мбдоу", "дошкольн", "ясли", "детсад"]),
    ("education",       ["школа", "гимназия", "лицей", "мбоу", "образован", "колледж", "техникум", "университет", "вуз"]),
    ("medical",         ["медицин", "клиник", "стоматол", "лаборатор", "больниц", "поликлиник", "гбу"]),
    ("law",             ["юрид", "адвокат", "нотариус", "право"]),
    ("banks",           ["банк", "финанс", "страхован", "кредит", "мфо", "лизинг"]),
    ("business",        ["офис", "бизнес", "консалтинг", "аутсорс"]),
    ("beauty",          ["красот", "салон", "парикмах", "косметол", "маникюр"]),
    ("autoservice",     ["авто", "сервис", "шиномонтаж", "автосервис"]),
    ("trainings",       ["курс", "обучен", "тренинг", "учебный центр", "автошкол"]),
    ("repair",          ["ремонт", "строительств", "застройщик", "проектн"]),
    ("kids",            ["детск", "ребенок", "дети", "детский центр"]),
    ("fitness",         ["фитнес", "спортзал", "тренажер", "спортивн"]),
    ("restaurants",     ["ресторан", "кафе", "столовая", "общепит"]),
    ("internet",        ["интернет", "it", "ит", "телеком", "сайт", "веб"]),
    ("utility_service", ["услуг", "сервис", "обслуживан", "клининг", "охран"]),
    ("realty",          ["недвижимост", "риэлтор", "аренда"]),
    ("hotels",          ["гостиниц", "отель", "хостел"]),
    ("shops",           ["магазин", "торговл", "супермаркет", "ритейл"]),
    ("drugstore",       ["аптек", "фармац"]),
    ("vet",             ["ветерин", "животн"]),
    ("sauna",           ["сауна", "баня"]),
]


def scrape_zoon(session: Session, keywords: List[str],
                city: str, region: str, max_count: int) -> int:
    """
    Парсит zoon.ru через Playwright.
    Ждёт завершения JS-проверки 'не робот' (JS-редирект через 3-5 сек).
    Если Zoon заблокирован или Playwright недоступен — возвращает 0.
    """
    found = 0
    visited: Set[str] = set()

    kw_lower = [k.lower() for k in (keywords or [])]

    def _cat_score(tags):
        if not kw_lower:
            return 0
        return sum(1 for kw in kw_lower for tag in tags if tag in kw or kw in tag)

    sorted_cats = sorted(ALL_ZOON_CATEGORIES, key=lambda x: _cat_score(x[1]), reverse=True)

    is_region = "область" in city.lower() or "республика" in city.lower() or "край" in city.lower()
    geo = _get_city_geo(city)
    zoon_cities = geo["zoon_region"] if is_region else geo["zoon_city"]

    cat_urls = [
        f"https://zoon.ru/{zcity}/{slug}/"
        for zcity in zoon_cities
        for slug, _ in sorted_cats
    ]

    pw = browser = context = page = None
    try:
        from playwright.sync_api import sync_playwright
        pw = sync_playwright().start()
        browser = pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage",
                  "--disable-blink-features=AutomationControlled",
                  "--window-size=1920,1080"],
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
            locale="ru-RU",
            timezone_id="Europe/Moscow",
        )
        page = context.new_page()
        page.add_init_script(STEALTH_SCRIPT)

        # Прогрев сессии на главной странице
        try:
            page.goto("https://zoon.ru/", timeout=20000, wait_until="domcontentloaded")
            page.wait_for_timeout(4000)
        except Exception:
            pass

        logger.info("Playwright запущен для Zoon")
    except Exception as e:
        logger.warning(f"Playwright недоступен: {e}")
        return 0

    try:
        for cat_url in cat_urls:
            if found >= max_count:
                break

            try:
                page.goto(cat_url, timeout=25000, wait_until="domcontentloaded")
                # Ждём завершения JS-проверки Zoona (редирект через 3-5 сек)
                page.wait_for_timeout(5000)
            except Exception:
                continue

            # Проверяем что реальный контент загрузился
            try:
                page.wait_for_selector(".minicard-item", timeout=8000)
            except Exception:
                logger.info(f"Zoon {cat_url.split('/')[-2]}: проверка не прошла или нет компаний")
                continue

            all_links: List[str] = []
            for pn in range(1, 3):
                if pn > 1:
                    try:
                        page.goto(f"{cat_url}?page={pn}", timeout=20000, wait_until="domcontentloaded")
                        page.wait_for_timeout(3000)
                        page.wait_for_selector(".minicard-item", timeout=5000)
                    except Exception:
                        break

                html = page.content()
                soup = BeautifulSoup(html, "html.parser")
                page_links = []
                for item in soup.select(".minicard-item"):
                    link_el = item.select_one("a.title-link, a.js-item-url, a[href*='zoon.ru']")
                    if link_el:
                        href = link_el.get("href", "")
                        if href and "zoon.ru" in href and href not in visited:
                            page_links.append(href)
                if not page_links:
                    break
                all_links.extend(page_links)
                logger.info(f"Zoon {cat_url.split('/')[-2]} стр.{pn}: {len(page_links)} ссылок")
                time.sleep(0.5)

            for org_url in all_links:
                if found >= max_count:
                    break
                if org_url in visited:
                    continue
                visited.add(org_url)

                try:
                    page.goto(org_url, timeout=20000, wait_until="domcontentloaded")
                    page.wait_for_timeout(2000)
                except Exception:
                    continue

                html = page.content()
                soup = BeautifulSoup(html, "html.parser")
                text_lower = soup.get_text(" ").lower()
                data: Dict = {"city": city, "region": region, "source_url": org_url,
                              "type": _detect_org_type(org_url, text_lower)}

                h1 = soup.find("h1")
                if h1:
                    data["name"] = h1.get_text(strip=True)
                if not data.get("name"):
                    continue

                emails = extract_emails_from_html(soup)
                if emails:
                    data["email"] = emails[0]

                for a in soup.select("a[href^='tel:']"):
                    raw = a.get("href", "").replace("tel:", "").strip()
                    if raw:
                        data["phone"] = normalize_phone(raw)
                        break

                for a in soup.select("a[href^='http']"):
                    href = a.get("href", "").split("?token=")[0]
                    domain = urlparse(href).netloc.lower().lstrip("www.")
                    if domain and domain not in SKIP_DOMAINS and "." in domain and len(domain) > 4:
                        data["website"] = href
                        break

                data["industry_key"] = classify_industry(text_lower)

                if data.get("website") and not data.get("email"):
                    data["email"] = find_email_on_website(data["website"])

                if not data.get("email") and not data.get("phone"):
                    continue

                if _save_organization(session, data):
                    found += 1
                    logger.info(f"[Zoon {found}] {data['name']} | {data.get('email','—')} | {data.get('phone','—')}")

                time.sleep(random.uniform(0.5, 1))

    finally:
        for obj in [page, context, browser]:
            if obj:
                try:
                    obj.close()
                except Exception:
                    pass
        if pw:
            try:
                pw.stop()
            except Exception:
                pass

    return found


# ─────────────────────────────────────────────
#  Rusprofile — коммерческие компании по ИНН-базе
# ─────────────────────────────────────────────

def scrape_rusprofile(session: Session, keywords: List[str],
                      city: str, region: str, max_count: int) -> int:
    """Парсит rusprofile.ru — реестр ЮЛ с поиском по названию."""
    found = 0
    visited: Set[str] = set()

    for keyword in keywords:
        if found >= max_count:
            break

        url = f"https://www.rusprofile.ru/search?query={quote(keyword + ' ' + city)}&search_type=company"
        logger.info(f"Rusprofile: {keyword}")

        resp = safe_request(url, timeout=15)
        if not resp:
            time.sleep(3)
            continue

        soup = BeautifulSoup(resp.text, "html.parser")
        cards = soup.select("div.company-item, .company-card, li.company, a[href*='/company/']")

        for card in cards:
            if found >= max_count:
                break

            if card.name == "a":
                href = card.get("href", "")
            else:
                link = card.select_one("a[href*='/company/']")
                href = link.get("href", "") if link else ""

            if not href:
                continue
            if not href.startswith("http"):
                href = "https://www.rusprofile.ru" + href
            if href in visited:
                continue
            visited.add(href)

            org_data = _parse_rusprofile_company(href, city, region)
            if not org_data:
                time.sleep(random.uniform(1, 2))
                continue

            if org_data.get("website") and not org_data.get("email"):
                org_data["email"] = find_email_on_website(org_data["website"])

            if not org_data.get("email") and not org_data.get("phone"):
                continue

            if _save_organization(session, org_data):
                found += 1
                logger.info(f"[Rusprofile {found}] {org_data['name']} | {org_data.get('email', '—')}")

            time.sleep(random.uniform(1.5, 3))

        time.sleep(random.uniform(2, 4))

    return found


def _parse_rusprofile_company(url: str, city: str, region: str) -> Optional[Dict]:
    resp = safe_request(url, timeout=12)
    if not resp:
        return None

    soup = BeautifulSoup(resp.text, "html.parser")
    data = {"city": city, "region": region, "source_url": url, "type": "commercial"}

    h1 = soup.find("h1")
    if h1:
        data["name"] = h1.get_text(strip=True)
    if not data.get("name"):
        return None

    # Парсим реальный адрес и проверяем что это Воронеж
    addr_el = soup.select_one(
        ".company-address, .addr, [itemprop='address'], "
        ".requisites__item--address, .company__address, span.address"
    )
    if addr_el:
        real_address = addr_el.get_text(" ", strip=True)
        data["address"] = real_address
        addr_lower = real_address.lower()
        if not _is_relevant_address(addr_lower, city):
            logger.debug(f"Rusprofile: пропускаем '{data['name']}' — адрес не {city}: {real_address[:80]}")
            return None

    emails = extract_emails_from_html(soup)
    if emails:
        data["email"] = emails[0]

    phones = soup.select("a[href^='tel:']")
    if phones:
        data["phone"] = normalize_phone(phones[0].get("href", "").replace("tel:", ""))
    else:
        text = soup.get_text(" ")
        phone_matches = PHONE_RE.findall(text)
        if phone_matches:
            data["phone"] = normalize_phone(phone_matches[0])

    for a in soup.select("a[href^='http']"):
        href = a.get("href", "")
        if "rusprofile.ru" in href:
            continue
        if any(sn in href for sn in ["vk.com", "facebook", "instagram", "ok.ru", "t.me"]):
            continue
        domain = urlparse(href).netloc
        if domain and len(domain) > 4:
            data["website"] = href
            break

    text_lower = soup.get_text(" ").lower()
    data["industry_key"] = classify_industry(text_lower)
    return data


# ─────────────────────────────────────────────
#  Гос. учреждения с региональных порталов (запасной)
# ─────────────────────────────────────────────

def scrape_government_sites(session: Session, city: str, region: str, max_count: int) -> int:
    """Парсинг гос. учреждений с открытых порталов."""
    found = 0
    visited: Set[str] = set()

    # Региональные порталы по городу
    CITY_GOV_DIRS = {
        "Воронеж":  ["https://edu.vrn.ru/organizations/", "https://www.govvrn.ru/"],
        "Ижевск":   ["https://www.mfc-udm.ru/mfc/", "https://www.mosmfc.ru/"],
    }
    GOV_DIRECTORIES = CITY_GOV_DIRS.get(city, [])

    for dir_url in GOV_DIRECTORIES:
        if found >= max_count:
            break

        logger.info(f"Гос. реестр: {dir_url}")
        resp = safe_request(dir_url, timeout=15)
        if not resp:
            continue

        soup = BeautifulSoup(resp.text, "html.parser")
        org_links = []
        for a in soup.select("a[href]"):
            href = a.get("href", "")
            text = a.get_text(strip=True)
            if not href or not text:
                continue
            if not href.startswith("http"):
                href = urljoin(dir_url, href)
            if href in visited:
                continue
            if any(kw in text.lower() for kw in GOV_KEYWORDS):
                org_links.append((href, text))

        for org_url, org_name_hint in org_links[:20]:
            if found >= max_count:
                break
            if org_url in visited:
                continue
            visited.add(org_url)

            resp2 = safe_request(org_url, timeout=8)
            if not resp2:
                continue

            soup2 = BeautifulSoup(resp2.text, "html.parser")
            h1 = soup2.find("h1")
            name = h1.get_text(strip=True) if h1 else org_name_hint
            if not name or len(name) < 5:
                continue

            emails = extract_emails_from_html(soup2)
            email = emails[0] if emails else None

            phone = None
            for a in soup2.select("a[href^='tel:']"):
                phone = normalize_phone(a.get("href", "").replace("tel:", "").strip())
                break

            website = None
            for a in soup2.select("a[href^='http']"):
                href = a.get("href", "")
                domain = urlparse(href).netloc.lower().lstrip("www.")
                skip = {"vk.com", "facebook.com", "ok.ru", "t.me", "gosuslugi.ru", "google.com", "yandex.ru"}
                if domain and domain not in skip and urlparse(dir_url).netloc not in href:
                    website = href
                    break

            if not email and website:
                email = find_email_on_website(website)

            if not email and not phone:
                continue

            org_data = {
                "name": name, "city": city, "region": region,
                "email": email, "phone": phone,
                "website": website or org_url,
                "source_url": org_url, "type": "government",
                "industry_key": classify_industry(name.lower()),
            }
            if _save_organization(session, org_data):
                found += 1
                logger.info(f"[гос {found}] {name} | {email or '—'}")

            time.sleep(random.uniform(0.5, 1))

    return found


# ─────────────────────────────────────────────
#  Сохранение в БД
# ─────────────────────────────────────────────

def _is_relevant_address(text: str, target_city: str = "") -> bool:
    """Возвращает True если адрес относится к целевому городу, а не к другому крупному городу."""
    if not text:
        return True
    t = text.lower()
    tc = target_city.lower()

    # Если адрес явно содержит целевой город — хорошо
    if tc and tc in t:
        return True

    # Если содержит ДРУГОЙ крупный региональный центр — отклоняем
    for big_city in ALL_REGIONAL_CENTERS:
        if big_city == tc:
            continue
        if big_city in t:
            return False

    return True


def _save_organization(session: Session, data: Dict) -> bool:
    """Сохраняет организацию, избегая дублей. True если создана новая."""
    name = data.get("name", "").strip()
    if not name or len(name) < 3:
        return False

    # Глобальный географический фильтр — не сохраняем компании из чужих городов
    target_city = data.get("city", "")
    addr_check = " ".join(filter(None, [
        data.get("address", ""),
        target_city,
        data.get("region", ""),
    ])).lower()
    if addr_check and not _is_relevant_address(addr_check, target_city):
        logger.debug(f"Пропускаем '{name}' — чужой город: {addr_check[:80]}")
        return False

    email = normalize_email(data["email"]) if data.get("email") else None
    phone = normalize_phone(data["phone"]) if data.get("phone") else None

    if email:
        existing = session.query(Organization).filter_by(email=email).first()
        if existing:
            if phone and not existing.phone:
                existing.phone = phone
            if data.get("website") and not existing.website:
                existing.website = data["website"]
            return False

    existing = session.query(Organization).filter(
        Organization.name == name,
        Organization.city == data.get("city", "")
    ).first()
    if existing:
        if email and not existing.email:
            existing.email = email
        return False

    org = Organization(
        name=name,
        type=data.get("type", "commercial"),
        city=data.get("city", settings.target_city),
        region=data.get("region", settings.target_region),
        email=email,
        phone=phone,
        website=data.get("website"),
        source_url=data.get("source_url", ""),
        do_not_contact=False,
        status="not_contacted",
    )

    industry_key = data.get("industry_key")
    if industry_key and industry_key != "other":
        from parser.sources import INDUSTRY_RU
        ru_name = INDUSTRY_RU.get(industry_key, "")
        ind = None
        if ru_name:
            ind = session.query(Industry).filter(
                Industry.name.ilike(f"%{ru_name}%")
            ).first()
        if not ind:
            ind = session.query(Industry).filter(
                Industry.name.ilike(f"%{industry_key}%")
            ).first()
        if ind:
            org.industry_id = ind.id

    session.add(org)
    try:
        session.flush()
        return True
    except Exception as e:
        session.rollback()
        logger.debug(f"Ошибка сохранения {name}: {e}")
        return False


# ─────────────────────────────────────────────
#  2ГИС (API)
# ─────────────────────────────────────────────

def scrape_2gis(session: Session, keywords: List[str],
                city: str, region: str, max_count: int) -> int:
    """Поиск компаний через публичный API 2ГИС."""
    found = 0
    geo = _get_city_geo(city)
    LON, LAT = geo["lon"], geo["lat"]
    RADIUS = geo.get("radius_2gis", 30000)
    API_KEY = getattr(settings, "twogis_api_key", "") or ""
    if not API_KEY:
        logger.info("2ГИС: TWOGIS_API_KEY не задан в .env, источник пропущен")
        return 0

    for keyword in keywords:
        if found >= max_count:
            break

        url = (
            f"https://catalog.api.2gis.com/3.0/items"
            f"?q={quote(keyword)}&location={LON},{LAT}&radius={RADIUS}"
            f"&type=branch&page_size=20"
            f"&fields=items.contact_groups,items.address,items.rubrics,items.links"
            f"&key={API_KEY}"
        )

        logger.info(f"2ГИС: {keyword}")
        try:
            resp = requests.get(url, timeout=12, headers=get_random_headers())
            if resp.status_code != 200:
                logger.warning(f"2ГИС: {resp.status_code}")
                time.sleep(2)
                continue

            data = resp.json()
            items = data.get("result", {}).get("items", [])
            logger.info(f"2ГИС: {len(items)} записей для '{keyword}'")

            # Шаг 1: собираем данные без email
            batch_2gis: List[Dict] = []
            city_slug_2gis = _get_city_geo(city)["yell_slug"]
            for item in items:
                if found + len(batch_2gis) >= max_count:
                    break
                name = item.get("name", "").strip()
                if not name or len(name) < 3:
                    continue

                phone = website = email = None
                for group in item.get("contact_groups", []):
                    for contact in group.get("contacts", []):
                        ctype = contact.get("type", "")
                        value = contact.get("value", "")
                        if ctype == "phone" and not phone:
                            phone = normalize_phone(value)
                        elif ctype == "website" and not website:
                            if "2gis" not in value:
                                website = value if value.startswith("http") else "https://" + value
                        elif ctype == "email" and not email:
                            if is_valid_email(value):
                                email = value.lower()

                rubrics = item.get("rubrics", [])
                industry_text = " ".join(r.get("name", "") for r in rubrics).lower()
                batch_2gis.append({
                    "name": name, "city": city, "region": region,
                    "email": email, "phone": phone, "website": website,
                    "source_url": f"https://2gis.ru/{city_slug_2gis}",
                    "type": "commercial",
                    "industry_key": classify_industry(industry_text) if industry_text else "other",
                })

            # Шаг 2: параллельный поиск email (только для компаний без email)
            from concurrent.futures import ThreadPoolExecutor, as_completed
            need_email = [(i, b["website"]) for i, b in enumerate(batch_2gis)
                         if b.get("website") and not b.get("email")]
            if need_email:
                with ThreadPoolExecutor(max_workers=6) as pool:
                    futures = {pool.submit(find_email_on_website, w): i for i, w in need_email}
                    for fut in as_completed(futures):
                        idx = futures[fut]
                        try:
                            batch_2gis[idx]["email"] = fut.result()
                        except Exception:
                            pass

            # Шаг 3: сохраняем
            for item in batch_2gis:
                if found >= max_count:
                    break
                if not item.get("email") and not item.get("phone"):
                    continue
                if _save_organization(session, item):
                    found += 1
                    logger.info(f"[2ГИС {found}] {item['name']} | {item.get('email','—')} | {item.get('phone','—')}")

            time.sleep(random.uniform(0.5, 1))

        except Exception as e:
            logger.warning(f"2ГИС ошибка '{keyword}': {e}")
            time.sleep(2)

    return found


# ─────────────────────────────────────────────
#  Яндекс API поиска организаций (основной источник)
# ─────────────────────────────────────────────

YANDEX_SEARCH_URL = "https://search-maps.yandex.ru/v1/"

# Ключи из .env читаем здесь чтобы не передавать повсюду
def _get_yandex_key() -> str:
    from config import settings
    return settings.yandex_search_api_key or ""


def scrape_yandex(session: Session, keywords: List[str],
                  city: str, region: str, max_count: int) -> int:
    """
    Поиск организаций через Яндекс API поиска по организациям.
    Возвращает реальные компании с телефонами и сайтами.
    Ключ берётся из .env: YANDEX_SEARCH_API_KEY.
    """
    api_key = _get_yandex_key()
    if not api_key:
        logger.warning("YANDEX_SEARCH_API_KEY не задан в .env, Яндекс пропущен")
        return 0

    found = 0
    seen_names: Set[str] = set()

    is_region = "область" in city.lower() or "республика" in city.lower() or "край" in city.lower()
    geo = _get_city_geo(city)
    city_lon = geo["lon"]
    city_lat = geo["lat"]
    bbox = geo["bbox_region"] if is_region else geo["bbox_city"]
    city_addr_keys = geo["addr_keys"]

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://yandex.ru/",
    }

    for keyword in keywords:
        if found >= max_count:
            break

        skip = 0

        while found < max_count:
            params = {
                "text": keyword,
                "lang": "ru_RU",
                "type": "biz",
                "ll": f"{city_lon},{city_lat}",
                "bbox": bbox,
                "rspn": "1",
                "results": 20,
                "skip": skip,
                "apikey": api_key,
            }

            try:
                resp = requests.get(YANDEX_SEARCH_URL, params=params,
                                    headers=headers, timeout=12)
                if resp.status_code == 403:
                    logger.warning("Яндекс API: ключ невалиден (403) — обновите YANDEX_SEARCH_API_KEY в .env")
                    return found
                if resp.status_code != 200:
                    logger.warning(f"Яндекс API: {resp.status_code} для '{keyword}'")
                    break

                data = resp.json()
                features = data.get("features", [])
                if not features:
                    break

                logger.info(f"Яндекс '{keyword}' (skip={skip}): {len(features)} записей")

                # ── Шаг 1: собираем данные без email ──────────────────────────
                batch: List[Dict] = []
                for feat in features:
                    if found + len(batch) >= max_count:
                        break
                    props = feat.get("properties", {})
                    meta  = props.get("CompanyMetaData", {})
                    name  = props.get("name", "").strip()
                    if not name or len(name) < 3 or name in seen_names:
                        continue

                    address = meta.get("address", "")
                    # bbox+rspn=1 уже ограничивает географию,
                    # оставляем только фильтр против других крупных городов
                    if address and not _is_relevant_address(address, city):
                        logger.debug(f"Яндекс: пропускаем '{name}' — чужой город: {address}")
                        continue
                    seen_names.add(name)

                    phone = None
                    for ph in meta.get("Phones", []):
                        raw = ph.get("formatted", "") or ph.get("number", "")
                        if raw:
                            phone = normalize_phone(raw)
                            break

                    website = meta.get("url", "")
                    if website and not website.startswith("http"):
                        website = "https://" + website

                    cats = " ".join(c.get("name", "") for c in meta.get("Categories", [])).lower()

                    org_city = city
                    if address:
                        addr_lower = address.lower()
                        city_lower = city.lower()
                        if city_lower in addr_lower:
                            org_city = city
                        else:
                            for key in geo.get("addr_keys", []):
                                if key in addr_lower and key not in city_lower:
                                    org_city = key.capitalize()
                                    break

                    batch.append({
                        "name": name, "city": org_city, "region": region,
                        "phone": phone, "website": website or None,
                        "source_url": f"https://yandex.ru/maps/?text={quote(name)}",
                        "type": _detect_org_type(website or "", cats + " " + name.lower()),
                        "industry_key": classify_industry(cats + " " + name.lower()),
                    })

                # ── Шаг 2: email lookup параллельно (6 потоков) ───────────────
                from concurrent.futures import ThreadPoolExecutor, as_completed
                websites = [(i, item["website"]) for i, item in enumerate(batch) if item.get("website")]
                if websites:
                    with ThreadPoolExecutor(max_workers=6) as pool:
                        futures = {pool.submit(find_email_on_website, w): i for i, w in websites}
                        for fut in as_completed(futures):
                            idx = futures[fut]
                            try:
                                batch[idx]["email"] = fut.result()
                            except Exception:
                                pass

                # ── Шаг 3: сохраняем ─────────────────────────────────────────
                for item in batch:
                    if found >= max_count:
                        break
                    if not item.get("email") and not item.get("phone"):
                        continue
                    if _save_organization(session, item):
                        found += 1
                        logger.info(f"[Яндекс {found}] {item['name']} | {item.get('email','—')} | {item.get('phone','—')}")

                if len(features) < 20:
                    break
                skip += 20
                time.sleep(random.uniform(0.2, 0.5))

            except Exception as e:
                logger.warning(f"Яндекс ошибка '{keyword}': {e}")
                break

        time.sleep(random.uniform(0.3, 0.7))

    return found


# ─────────────────────────────────────────────
#  OSM / Overpass API (резервный источник)
# ─────────────────────────────────────────────

OSM_TAGS_MAP = {
    "школа": [("amenity", "school"), ("amenity", "college")],
    "детский сад": [("amenity", "kindergarten")],
    "больница": [("amenity", "hospital"), ("amenity", "clinic")],
    "аптека": [("amenity", "pharmacy")],
    "банк": [("amenity", "bank")],
    "кафе": [("amenity", "cafe"), ("amenity", "restaurant")],
    "автосервис": [("shop", "car_repair")],
    "магазин": [("shop", "supermarket"), ("shop", "department_store")],
    "офис": [("office", "company"), ("office", "it")],
    "медицина": [("amenity", "clinic"), ("amenity", "dentist"), ("healthcare", "clinic")],
    "юрист": [("office", "lawyer"), ("office", "notary")],
    "фитнес": [("leisure", "fitness_centre"), ("leisure", "sports_centre")],
}

def scrape_osm(session: Session, keywords: List[str],
               city: str, region: str, max_count: int) -> int:
    """
    Поиск через Overpass API (OpenStreetMap).
    Бесплатно, без ключа. Возвращает телефоны и сайты если указаны в OSM.
    Email встречается редко — добываем с сайта компании.
    """
    found = 0
    seen: Set[str] = set()

    is_region = "область" in city.lower() or "республика" in city.lower() or "край" in city.lower()
    geo = _get_city_geo(city)
    bbox = geo["osm_region"] if is_region else geo["osm_city"]

    for keyword in keywords:
        if found >= max_count:
            break

        kw_lower = keyword.lower()
        # Подбираем OSM-теги по ключевому слову
        tag_pairs = []
        for kw_pattern, tags in OSM_TAGS_MAP.items():
            if kw_pattern in kw_lower or kw_lower in kw_pattern:
                tag_pairs.extend(tags)

        if not tag_pairs:
            # Поиск по name
            tag_pairs = [("name", keyword)]

        for key, val in tag_pairs[:2]:
            if found >= max_count:
                break

            if key == "name":
                filter_str = f'["name"~"{val}",i]'
            else:
                filter_str = f'["{key}"="{val}"]'

            query = f"""
[out:json][timeout:25];
(
  node{filter_str}({bbox});
  way{filter_str}({bbox});
);
out tags center;
""".strip()

            try:
                resp = requests.post(
                    "https://overpass-api.de/api/interpreter",
                    data={"data": query},
                    headers={"User-Agent": "servis-plus/1.0 (contact@techno-restart.ru)"},
                    timeout=30,
                )
                if resp.status_code != 200:
                    logger.warning(f"OSM: {resp.status_code}")
                    time.sleep(5)
                    continue

                elements = resp.json().get("elements", [])
                logger.info(f"OSM '{keyword}' ({key}={val}): {len(elements)} объектов")

                for el in elements:
                    if found >= max_count:
                        break

                    tags = el.get("tags", {})
                    name = tags.get("name", "").strip()
                    if not name or len(name) < 3 or name in seen:
                        continue
                    seen.add(name)

                    phone_raw = tags.get("phone", "") or tags.get("contact:phone", "")
                    phone = normalize_phone(phone_raw) if phone_raw and len(re.sub(r"[^\d]", "", phone_raw)) >= 10 else None

                    website = tags.get("website", "") or tags.get("contact:website", "")
                    if website and not website.startswith("http"):
                        website = "https://" + website

                    email_raw = tags.get("email", "") or tags.get("contact:email", "")
                    email = email_raw if is_valid_email(email_raw) else None

                    if not email and website:
                        email = find_email_on_website(website)

                    if not email and not phone:
                        continue

                    text_lower = name.lower() + " " + " ".join(tags.values()).lower()
                    org_data = {
                        "name": name,
                        "city": city,
                        "region": region,
                        "email": email,
                        "phone": phone,
                        "website": website or None,
                        "source_url": f"https://www.openstreetmap.org/{el.get('type','node')}/{el.get('id','')}",
                        "type": _detect_org_type(website or "", text_lower),
                        "industry_key": classify_industry(text_lower),
                    }
                    if _save_organization(session, org_data):
                        found += 1
                        logger.info(f"[OSM {found}] {name} | {email or '—'} | {phone or '—'}")

                time.sleep(random.uniform(2, 4))

            except Exception as e:
                logger.warning(f"OSM ошибка '{keyword}': {e}")
                time.sleep(5)

    return found


# ─────────────────────────────────────────────
#  Главная функция парсинга
# ─────────────────────────────────────────────

def crawl_sources(session: Session, max_organizations: int = 100,
                  keywords: List[str] = None,
                  city: str = None, region: str = None) -> int:
    """
    Парсит компании из нескольких источников.
    Порядок: 2ГИС → Яндекс API → Yell.ru → OSM → Rusprofile
    """
    if not keywords:
        keywords = get_industry_keywords()[:8]

    city   = city   or settings.target_city
    region = region or settings.target_region

    logger.info(f"Парсинг: {city}, {region} | Ключи: {keywords[:5]}")
    total_found = 0

    # ── Источник 1: 2ГИС ─────────────────────────────────────────────────────
    # Лучший источник: точные координаты, актуальные телефоны, любой город РФ
    try:
        logger.info("=== Источник: 2ГИС API ===")
        n = scrape_2gis(session, keywords, city, region, max_organizations)
        session.commit()
        total_found += n
        logger.info(f"2ГИС: +{n}")
    except Exception as e:
        logger.warning(f"2ГИС ошибка: {e}")
        session.rollback()

    # ── Источник 2: Яндекс API ────────────────────────────────────────────────
    if total_found < max_organizations:
        try:
            logger.info("=== Источник: Яндекс API ===")
            remaining = max_organizations - total_found
            n = scrape_yandex(session, keywords, city, region, remaining)
            session.commit()
            total_found += n
            logger.info(f"Яндекс: +{n}")
        except Exception as e:
            logger.warning(f"Яндекс ошибка: {e}")
            session.rollback()

    # ── Источник 3: Yell.ru ───────────────────────────────────────────────────
    if total_found < max_organizations * 2 // 3:
        try:
            logger.info("=== Источник: Yell.ru ===")
            remaining = max_organizations - total_found
            n = scrape_yell_ru(session, keywords, city, region, remaining)
            session.commit()
            total_found += n
            logger.info(f"Yell.ru: +{n}")
        except Exception as e:
            logger.warning(f"Yell.ru ошибка: {e}")
            session.rollback()

    # ── Источник 4: OSM/Overpass ─────────────────────────────────────────────
    if total_found < max_organizations // 2:
        try:
            logger.info("=== Источник: OSM/Overpass ===")
            remaining = max_organizations - total_found
            n = scrape_osm(session, keywords, city, region, remaining)
            session.commit()
            total_found += n
            logger.info(f"OSM: +{n}")
        except Exception as e:
            logger.warning(f"OSM ошибка: {e}")
            session.rollback()

    # ── Источник 5: Rusprofile ────────────────────────────────────────────────
    if total_found < max_organizations // 3:
        try:
            logger.info("=== Источник: Rusprofile ===")
            remaining = max_organizations - total_found
            n = scrape_rusprofile(session, keywords[:4], city, region, remaining)
            session.commit()
            total_found += n
            logger.info(f"Rusprofile: +{n}")
        except Exception as e:
            logger.warning(f"Rusprofile ошибка: {e}")
            session.rollback()

    session.commit()
    logger.info(f"Парсинг завершён: итого +{total_found} компаний")
    print(f"OK: Парсинг завершён, добавлено {total_found} компаний")
    return total_found


# ─────────────────────────────────────────────
#  Совместимость (заглушки)
# ─────────────────────────────────────────────

VORONEZH_COMPANIES = []


def _load_voronezh_base(session, max_count: int, city: str, region: str) -> int:
    return 0


def generate_test_organizations(session, max_count: int,
                                city: str, region: str) -> int:
    return 0


def extract_phones_from_text(text: str) -> List[str]:
    matches = PHONE_RE.findall(text)
    return list(set(
        m for m in matches
        if len(re.sub(r"[^\d]", "", m)) >= 10
    ))


def _parse_zoon_company(url: str, city: str, region: str) -> Optional[Dict]:
    """HTTP-парсинг страницы Zoon (для ручного поиска)."""
    resp = safe_request(url, timeout=12)
    if not resp:
        return None

    soup = BeautifulSoup(resp.text, "html.parser")
    text_lower = soup.get_text(" ").lower()
    data = {"city": city, "region": region, "source_url": url,
            "type": _detect_org_type(url, text_lower)}

    h1 = soup.find("h1")
    if h1:
        data["name"] = h1.get_text(strip=True)
    if not data.get("name"):
        return None

    emails = extract_emails_from_html(soup)
    if emails:
        data["email"] = emails[0]

    for a in soup.select("a[href^='tel:']"):
        raw = a.get("href", "").replace("tel:", "").strip()
        if raw:
            data["phone"] = normalize_phone(raw)
            break

    for a in soup.select("a[href^='http']"):
        href = a.get("href", "").split("?token=")[0]
        domain = urlparse(href).netloc.lower().lstrip("www.")
        if domain and domain not in SKIP_DOMAINS and "." in domain and len(domain) > 4:
            data["website"] = href
            break

    data["industry_key"] = classify_industry(text_lower)
    return data
