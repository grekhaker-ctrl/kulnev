"""
Модуль ручного поиска компаний по URL.
"""
import requests
from bs4 import BeautifulSoup
import re
from typing import List, Dict, Optional
from urllib.parse import urlparse
import logging

from models import Organization, Industry
from parser.crawler import extract_emails_from_text, extract_phones_from_text

logger = logging.getLogger("parser")


def search_company_by_url(url: str, session) -> Optional[Dict]:
    """
    Поиск компании по URL страницы.
    
    Args:
        url: URL страницы компании
        session: Сессия БД
        
    Returns:
        Dict с данными компании или None
    """
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; ServisPlus/1.0; +https://yoursite.ru)"
        }
        response = requests.get(url, headers=headers, timeout=10)
        
        if response.status_code != 200:
            logger.warning(f"Статус {response.status_code} для {url}")
            return None
        
        soup = BeautifulSoup(response.text, "lxml")
        
        # Извлекаем название
        name_tag = soup.find("h1") or soup.find("h2")
        name = name_tag.get_text(strip=True) if name_tag else None
        
        if not name or len(name) < 3:
            return None
        
        # Извлекаем данные
        text_content = soup.get_text()
        emails = extract_emails_from_text(text_content)
        phones = extract_phones_from_text(text_content)
        
        # Извлекаем сайт
        site_link = soup.find("a", href=re.compile(r"^https?://", re.I))
        website = site_link.get("href") if site_link else None
        
        # Определяем тип
        org_type = "commercial"
        text_lower = text_content.lower()
        if any(k in text_lower for k in ["гос", "муниц", "администр", "учрежд", "бюджет"]):
            org_type = "government"
        elif any(k in text_lower for k in ["муп", "гуп", "казенн"]):
            org_type = "municipal"
        
        return {
            "name": name,
            "type": org_type,
            "website": website,
            "email": emails[0] if emails else None,
            "phone": phones[0] if phones else None,
            "source_url": url,
        }
        
    except Exception as e:
        logger.error(f"Ошибка поиска по {url}: {e}")
        return None


def save_or_update_organization(data: Dict, city: str, region: str, session) -> tuple:
    """
    Сохранить или обновить организацию.
    
    Returns:
        tuple (organization, created)
    """
    email = data.get("email")
    if email:
        email = email.strip().lower()
    
    # Поиск по email или name+city
    existing = None
    if email:
        existing = session.query(Organization).filter(
            Organization.email == email
        ).first()
    
    if not existing:
        existing = session.query(Organization).filter(
            Organization.name == data["name"],
            Organization.city == city
        ).first()
    
    if existing:
        # Обновляем
        existing.name = data["name"]
        existing.type = data.get("type", existing.type)
        existing.website = data.get("website") or existing.website
        existing.email = email or existing.email
        existing.phone = data.get("phone") or existing.phone
        existing.source_url = data.get("source_url") or existing.source_url
        session.commit()
        return (existing, False)
    
    # Создаём новую
    org = Organization(
        name=data["name"],
        type=data.get("type", "commercial"),
        city=city,
        region=region,
        website=data.get("website"),
        email=email,
        phone=data.get("phone"),
        source_url=data.get("source_url"),
        do_not_contact=False,
        status="not_contacted",
    )
    session.add(org)
    session.commit()
    
    logger.info(f"Создана организация: {org.name} ({org.email})")
    return (org, True)
