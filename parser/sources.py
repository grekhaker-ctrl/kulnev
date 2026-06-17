"""
Конфигурация источников для парсинга.
"""
from dataclasses import dataclass
from typing import List, Dict


@dataclass
class SourceConfig:
    """Конфигурация источника"""
    name: str
    base_url: str
    regions: List[str]  # Какие регионы искать на этом источнике
    industry: str = None
    description: str = ""
    pagination_type: str = "page"  # page, offset, scroll
    max_pages: int = 10  # Максимум страниц для обхода
    search_url: str = None  # URL для поиска


# Список источников для парсинга (мульти-город)
SOURCES = [
    # 2GIS — Воронеж
    SourceConfig(
        name="2GIS Воронеж",
        base_url="https://voronezh.2gis.ru",
        search_url="https://voronezh.2gis.ru/search/{query}",
        regions=["Воронеж", "Воронежская область"],
        description="Каталог компаний 2ГИС",
        max_pages=5
    ),
    # 2GIS — Ижевск
    SourceConfig(
        name="2GIS Ижевск",
        base_url="https://izhevsk.2gis.ru",
        search_url="https://izhevsk.2gis.ru/search/{query}",
        regions=["Ижевск", "Удмуртия", "Удмуртская Республика"],
        description="Каталог компаний 2ГИС",
        max_pages=5
    ),

    # Яндекс.Карты (универсальный)
    SourceConfig(
        name="Яндекс.Карты",
        base_url="https://yandex.ru/maps/org",
        search_url="https://yandex.ru/maps/?text={query}+{city}",
        regions=["Воронеж", "Воронежская область", "Ижевск", "Удмуртия"],
        description="Организации на Яндекс.Картах",
        max_pages=3
    ),

    # Zoon — Воронеж
    SourceConfig(
        name="Zoon Воронеж",
        base_url="https://voronezh.zoon.ru",
        search_url="https://voronezh.zoon.ru/search/?q={query}",
        regions=["Воронеж"],
        description="Каталог услуг и организаций Zoon",
        max_pages=5
    ),
    # Zoon — Ижевск
    SourceConfig(
        name="Zoon Ижевск",
        base_url="https://izhevsk.zoon.ru",
        search_url="https://izhevsk.zoon.ru/search/?q={query}",
        regions=["Ижевск", "Удмуртия"],
        description="Каталог услуг и организаций Zoon",
        max_pages=5
    ),

    # Rusprofile — универсальный
    SourceConfig(
        name="Rusprofile",
        base_url="https://www.rusprofile.ru",
        search_url="https://www.rusprofile.ru/search?query={query}+{city}",
        regions=["Воронеж", "Воронежская область", "Ижевск", "Удмуртия"],
        description="Справочник компаний РФ",
        max_pages=5
    ),

    # DPL (Деловой портал)
    SourceConfig(
        name="DPL справочник",
        base_url="https://dpl.ru",
        search_url="https://dpl.ru/companies/?search={query}",
        regions=["Воронежская область", "Липецкая область"],
        description="Деловой портал",
        max_pages=3
    ),
]


# Отрасли для парсинга — целевая аудитория сервиса ремонта техники
INDUSTRIES = {
    "medical": {
        "keywords": ["медицин", "клиника", "стоматолог", "аптека", "больница", "лаборатори",
                     "поликлиник", "хирург", "педиатр", "ортодонт", "офтальм", "психолог",
                     "фельдшер", "санатори", "реабилитац", "диагностик"],
        "categories": ["Медицинские центры", "Клиники", "Стоматологии", "Аптеки"],
        "ru": "Медицина",
    },
    "education": {
        "keywords": ["школа", "гимназия", "лицей", "колледж", "университет", "институт",
                     "академия", "техникум", "учебный центр", "курсы", "детский сад",
                     "дошкольн", "мбоу", "мбдоу", "маоу", "гбоу", "гбдоу", "доу ",
                     "образовательн", "педагогич"],
        "categories": ["Образование", "Учебные центры", "Школы"],
        "ru": "Образование",
    },
    "government": {
        "keywords": ["администрация", "мфц", "департамент", "комитет", "управление",
                     "министерств", "префектур", "муниципальн", "государственн",
                     "бюджетн", "казённ", "автономн учрежден", "гбу", "маоу",
                     "фбу", "фку", "гку", "мку"],
        "categories": ["Государственные учреждения", "Администрации"],
        "ru": "Услуги",
    },
    "trade": {
        "keywords": ["магазин", "торговля", "супермаркет", "гипермаркет", "ритейл",
                     "торговый дом", "маркет", "универмаг", "торговый центр"],
        "categories": ["Торговые компании", "Розничные магазины"],
        "ru": "Торговля",
    },
    "services": {
        "keywords": ["агентство", "консалтинг", "аудит", "бухгалтери", "юридич",
                     "нотариус", "страхован", "оценка", "экспертиз", "кадровое",
                     "рекрутинг", "охранн", "клиннинг", "реклам"],
        "categories": ["Услуги", "Консалтинг", "Юридические фирмы", "Бухгалтерия"],
        "ru": "Услуги",
    },
    "construction": {
        "keywords": ["строительство", "застройщик", "проектн", "архитект", "девелопер",
                     "ремонт помещен", "монтаж", "строймат"],
        "categories": ["Строительные компании", "Проектные бюро"],
        "ru": "Строительство",
    },
    "production": {
        "keywords": ["производство", "завод", "фабрика", "предприятие", "изготовление",
                     "производственн", "промышленн", "металлург"],
        "categories": ["Производственные компании", "Заводы"],
        "ru": "Производство",
    },
    "transport": {
        "keywords": ["транспорт", "перевозки", "логистика", "доставка", "склад", "экспедиц",
                     "грузоперевозк", "такси", "автопарк", "авиа", "железнодорожн"],
        "categories": ["Транспортные компании", "Логистика"],
        "ru": "Транспорт",
    },
    "realty": {
        "keywords": ["недвижимость", "риэлтор", "агентство недвижимости", "жилой комплекс"],
        "categories": ["Агентства недвижимости", "Застройщики"],
        "ru": "Недвижимость",
    },
    "finance": {
        "keywords": ["банк", "финанс", "кредит", "микрозайм", "лизинг", "инвестиц",
                     "страховая компани", "негосударственн пенсионн"],
        "categories": ["Финансовые организации", "Банки"],
        "ru": "Финансы и право",
    },
    "it": {
        "keywords": ["it компани", "интегратор", "разработка по", "веб студия", "цифров",
                     "программн", "телеком", "интернет-провайдер", "1с", "системн администр"],
        "categories": ["IT компании", "Системные интеграторы"],
        "ru": "IT и телеком",
    },
}

# Маппинг ключей отрасли → русское название в БД
INDUSTRY_RU = {k: v["ru"] for k, v in INDUSTRIES.items()}


# Источники для ручного поиска (по URL) — с поддержкой подстановки {city}
MANUAL_SOURCES_BY_CITY = {
    "Воронеж": [
        {
            "name": "2GIS Воронеж",
            "url_template": "https://voronezh.2gis.ru/search/{query}",
            "description": "Каталог компаний 2ГИС",
        },
        {
            "name": "Яндекс.Карты Воронеж",
            "url_template": "https://yandex.ru/maps/?text={query}+Воронеж",
            "description": "Карты Яндекс с компаниями",
        },
        {
            "name": "Zoon Воронеж",
            "url_template": "https://voronezh.zoon.ru/search/?q={query}",
            "description": "Каталог услуг Zoon",
        },
        {
            "name": "Rusprofile",
            "url_template": "https://www.rusprofile.ru/search?query={query}+Воронеж",
            "description": "Справочник компаний РФ",
        },
    ],
    "Ижевск": [
        {
            "name": "2GIS Ижевск",
            "url_template": "https://izhevsk.2gis.ru/search/{query}",
            "description": "Каталог компаний 2ГИС",
        },
        {
            "name": "Яндекс.Карты Ижевск",
            "url_template": "https://yandex.ru/maps/?text={query}+Ижевск",
            "description": "Карты Яндекс с компаниями",
        },
        {
            "name": "Zoon Ижевск",
            "url_template": "https://izhevsk.zoon.ru/search/?q={query}",
            "description": "Каталог услуг Zoon",
        },
        {
            "name": "Rusprofile",
            "url_template": "https://www.rusprofile.ru/search?query={query}+Ижевск",
            "description": "Справочник компаний РФ",
        },
    ],
}

# Fallback для обратной совместимости
MANUAL_SOURCES = MANUAL_SOURCES_BY_CITY.get("Воронеж", [])


def get_manual_sources(city: str) -> list:
    """Источники для ручного поиска под конкретный город."""
    return MANUAL_SOURCES_BY_CITY.get(city, MANUAL_SOURCES_BY_CITY.get("Воронеж", []))


def get_sources_for_region(city: str, region: str) -> List[SourceConfig]:
    """Получить источники для конкретного региона"""
    return [s for s in SOURCES if city in s.regions or region in s.regions]


def get_industry_keywords(industry: str = None) -> List[str]:
    """Получить ключевые слова для отрасли"""
    if not industry or industry not in INDUSTRIES:
        # Возвращаем все ключевые слова
        all_keywords = []
        for ind_data in INDUSTRIES.values():
            all_keywords.extend(ind_data["keywords"])
        return all_keywords
    return INDUSTRIES[industry]["keywords"]


def classify_industry(text: str) -> str:
    """Классифицировать отрасль по тексту"""
    text_lower = text.lower()
    
    for industry, data in INDUSTRIES.items():
        for keyword in data["keywords"]:
            if keyword in text_lower:
                return industry
    
    return "other"
