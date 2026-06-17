"""
IMAP синхронизация ответов на письма.
Проверяет входящие письма и связывает их с организациями.
"""
import imaplib
import email
from email.header import decode_header
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
import logging
import re
from typing import List, Dict, Optional, Tuple

from config import settings
from models import Organization, EmailLog

logger = logging.getLogger("imap_sync")


def decode_mime_words(s: str) -> str:
    """Декодирование MIME заголовков (кодировки subject, from)"""
    if not s:
        return ""
    
    decoded_parts = []
    for part, encoding in decode_header(s):
        if isinstance(part, bytes):
            try:
                decoded_parts.append(part.decode(encoding or 'utf-8', errors='replace'))
            except (LookupError, UnicodeDecodeError):
                decoded_parts.append(part.decode('latin-1', errors='replace'))
        else:
            decoded_parts.append(part)
    
    return ''.join(decoded_parts)


def get_email_body(msg: email.message.Message) -> Tuple[str, str]:
    """
    Извлечь тело письма (текст и HTML).
    
    Returns:
        tuple (text_body, html_body)
    """
    text_body = ""
    html_body = ""
    
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            content_disposition = str(part.get_content_disposition() or "")
            
            # Пропускаем вложения
            if "attachment" in content_disposition:
                continue
            
            if content_type == "text/plain" and not text_body:
                try:
                    payload = part.get_payload(decode=True)
                    if payload:
                        charset = part.get_content_charset() or 'utf-8'
                        text_body = payload.decode(charset, errors='replace')
                except Exception as e:
                    logger.warning(f"Ошибка декодирования text/plain: {e}")
            
            elif content_type == "text/html" and not html_body:
                try:
                    payload = part.get_payload(decode=True)
                    if payload:
                        charset = part.get_content_charset() or 'utf-8'
                        html_body = payload.decode(charset, errors='replace')
                except Exception as e:
                    logger.warning(f"Ошибка декодирования text/html: {e}")
    else:
        # Письмо не multipart
        try:
            payload = msg.get_payload(decode=True)
            if payload:
                charset = msg.get_content_charset() or 'utf-8'
                if msg.get_content_type() == "text/html":
                    html_body = payload.decode(charset, errors='replace')
                else:
                    text_body = payload.decode(charset, errors='replace')
        except Exception as e:
            logger.warning(f"Ошибка декодирования письма: {e}")
    
    return text_body, html_body


def extract_organization_email(from_header: str) -> Optional[str]:
    """
    Извлечь email из заголовка From.
    
    Примеры:
        "Ivanov <ivanov@company.ru>" -> ivanov@company.ru
        "ivanov@company.ru" -> ivanov@company.ru
    """
    # Ищем email в угловых скобках
    match = re.search(r'<([^>]+)>', from_header)
    if match:
        return match.group(1).strip().lower()
    
    # Если нет скобок, пробуем найти email в строке
    match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+', from_header)
    if match:
        return match.group(0).strip().lower()
    
    return None


def find_organization_by_email(session: Session, email: str) -> Optional[Organization]:
    """Найти организацию по email"""
    return session.query(Organization).filter(
        Organization.email == email
    ).first()


def find_organization_by_reply_to(session: Session, msg: email.message.Message) -> Optional[Organization]:
    """
    Найти организацию по In-Reply-To или References заголовкам.
    Ищем в логах отправок по Message-ID.
    """
    in_reply_to = msg.get('In-Reply-To', '')
    references = msg.get('References', '')
    
    if not in_reply_to and not references:
        return None
    
    # Получаем все Message-ID из отправленных писем
    # Это упрощённая логика - в реальности нужно хранить Message-ID в EmailLog
    return None


def classify_reply_subject(subject: str) -> str:
    """
    Классифицировать тип ответа по теме письма.
    
    Returns:
        str: тип ответа (positive, negative, unsubscribe, autoreply, unknown)
    """
    subject_lower = subject.lower()
    
    # Отписка
    if any(kw in subject_lower for kw in ['отпис', 'unsubscribe', 'отказать', 'прекратите']):
        return 'unsubscribe'
    
    # Автответы
    if any(kw in subject_lower for kw in ['auto reply', 'автоматический ответ', 'out of office', 
                                           'в отпуске', 'vacation', 'no longer available']):
        return 'autoreply'
    
    # Негативные ответы
    if any(kw in subject_lower for kw in ['не интересно', 'не актуально', 'откажите', 
                                           'не звоните', 'spam', 'спам', 'больше не пишите']):
        return 'negative'
    
    # Позитивные ответы
    if any(kw in subject_lower for kw in ['интересно', 'давайте', 'готовы', 'согласен', 
                                           'обсудить', 'встреча', 'звонок', 'спасибо', 
                                           'интересное предложение', 'рассмотрим']):
        return 'positive'
    
    return 'unknown'


def sync_imap(session: Session, max_emails: int = 100, days_back: int = 7) -> Dict:
    """
    Синхронизация IMAP ящика - проверка ответов на рассылку.
    
    Args:
        session: Сессия БД
        max_emails: Максимальное количество писем для обработки
        days_back: За сколько дней проверять письма
        
    Returns:
        dict со статистикой
    """
    # Проверка настроек IMAP
    if not settings.imap_user or not settings.imap_password:
        logger.warning("IMAP настройки не указаны. Синхронизация отключена.")
        return {
            "processed": 0,
            "replies_found": 0,
            "positive": 0,
            "negative": 0,
            "unsubscribed": 0,
            "error": "no_imap_config"
        }
    
    result = {
        "processed": 0,
        "replies_found": 0,
        "positive": 0,
        "negative": 0,
        "unsubscribed": 0,
        "autoreplies": 0,
        "unknown": 0,
        "errors": 0
    }
    
    try:
        # Подключение к IMAP
        logger.info(f"Подключение к IMAP: {settings.imap_host}:{settings.imap_port}")
        mail = imaplib.IMAP4_SSL(settings.imap_host, settings.imap_port)
        
        # Логин
        mail.login(settings.imap_user, settings.imap_password)
        logger.info("Успешная авторизация на IMAP")
        
        # Выбор папки
        mail.select(settings.imap_folder)
        
        # Поиск писем за период
        since_date = (datetime.utcnow() - timedelta(days=days_back)).strftime("%d-%b-%Y")
        status, messages = mail.search(None, f'(SINCE {since_date})')
        
        if status != 'OK':
            logger.error("Ошибка поиска писем")
            return {"error": "search_failed", **result}
        
        email_ids = messages[0].split()
        total_emails = len(email_ids)
        
        if total_emails == 0:
            logger.info("Нет новых писем за период")
            return result
        
        logger.info(f"Найдено писем за период: {total_emails}")
        
        # Обрабатываем письма (начиная с новых)
        for email_id in reversed(email_ids[:max_emails]):
            try:
                status, msg_data = mail.fetch(email_id, '(RFC822)')
                
                if status != 'OK':
                    result["errors"] += 1
                    continue
                
                # Парсим письмо
                raw_email = msg_data[0][1]
                msg = email.message_from_bytes(raw_email)
                
                # Получаем данные
                subject = decode_mime_words(msg.get('Subject', ''))
                from_header = decode_mime_words(msg.get('From', ''))
                date_str = msg.get('Date', '')
                
                # Извлекаем email отправителя
                sender_email = extract_organization_email(from_header)
                
                if not sender_email:
                    logger.debug(f"Не удалось извлечь email из: {from_header}")
                    result["errors"] += 1
                    continue
                
                # Ищем организацию в БД
                org = find_organization_by_email(session, sender_email)
                
                if not org:
                    # Организация не найдена - возможно, это не ответ на рассылку
                    logger.debug(f"Организация не найдена для: {sender_email}")
                    continue
                
                result["replies_found"] += 1
                
                # Получаем тело письма
                text_body, html_body = get_email_body(msg)

                # Классифицируем по теме, если не ясно — проверяем тело
                reply_type = classify_reply_subject(subject)
                if reply_type == 'unknown' and text_body:
                    reply_type = classify_reply_subject(text_body[:500])
                
                # Обновляем организацию в зависимости от типа ответа
                if reply_type == 'unsubscribe':
                    org.do_not_contact = True
                    org.unsubscribed_at = datetime.utcnow()
                    org.lead_status = 'rejected'
                    result["unsubscribed"] += 1
                    logger.info(f"🚫 Отписка: {org.name} ({sender_email})")

                elif reply_type == 'positive':
                    org.has_reply = True
                    org.replied_at = datetime.utcnow()
                    org.lead_status = 'in_progress'
                    result["positive"] += 1
                    logger.info(f"✅ Позитивный ответ: {org.name} ({sender_email})")

                elif reply_type == 'negative':
                    org.has_reply = True
                    org.replied_at = datetime.utcnow()
                    org.do_not_contact = True
                    org.lead_status = 'rejected'
                    result["negative"] += 1
                    logger.info(f"❌ Отказ: {org.name} ({sender_email})")

                elif reply_type == 'autoreply':
                    result["autoreplies"] += 1
                    logger.debug(f"🤖 Автответ: {org.name} ({sender_email})")

                else:
                    org.has_reply = True
                    org.replied_at = datetime.utcnow()
                    result["unknown"] += 1
                    logger.info(f"📧 Ответ (тип неизвестен): {org.name} ({sender_email})")
                    # Помечаем как "в работе" для ручной проверки
                    if not org.lead_status or org.lead_status == 'potential':
                        org.lead_status = 'in_progress'
                
                # Сохраняем изменения
                session.commit()
                result["processed"] += 1
                
            except Exception as e:
                logger.error(f"Ошибка обработки письма {email_id}: {e}")
                result["errors"] += 1
                session.rollback()
        
        # Закрываем соединение
        mail.close()
        mail.logout()
        
        logger.info(f"IMAP синхронизация завершена: обработано {result['processed']}, "
                   f"найдено ответов: {result['replies_found']}")
        
    except imaplib.IMAP4.error as e:
        logger.error(f"IMAP ошибка: {e}")
        result["error"] = f"imap_error: {str(e)}"
    except Exception as e:
        logger.error(f"Ошибка синхронизации: {e}")
        result["error"] = str(e)
    
    return result


def mark_as_replied(session: Session, org_id: int, reply_type: str = 'manual'):
    """
    Вручную пометить организацию как ответившую.
    
    Args:
        session: Сессия БД
        org_id: ID организации
        reply_type: Тип ответа (positive, negative, unsubscribe, in_progress)
    """
    org = session.query(Organization).get(org_id)
    
    if not org:
        raise ValueError(f"Организация {org_id} не найдена")
    
    if reply_type == 'positive':
        org.lead_status = 'in_progress'
    elif reply_type == 'negative':
        org.do_not_contact = True
        org.lead_status = 'rejected'
    elif reply_type == 'unsubscribe':
        org.do_not_contact = True
        org.unsubscribed_at = datetime.utcnow()
        org.lead_status = 'rejected'
    elif reply_type == 'in_progress':
        org.lead_status = 'in_progress'
    
    session.commit()
    logger.info(f"Организация {org.name} помечена как: {reply_type}")
