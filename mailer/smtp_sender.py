"""
SMTP отправка писем.
"""
import smtplib
import imaplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.header import Header
from email.utils import formataddr, make_msgid, formatdate
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
import logging
import secrets
import time
import re
from typing import Optional

from config import settings
from models import Organization, EmailLog, EmailTemplate
from mailer.templates import render_template

logger = logging.getLogger("mailer")


def get_today_sent_count(session: Session) -> int:
    """Количество успешно отправленных писем сегодня"""
    today = datetime.utcnow().date()
    return session.query(EmailLog).filter(
        EmailLog.sent_at >= today,
        EmailLog.result == "success"
    ).count()


def is_working_time() -> bool:
    """Рабочее ли сейчас время"""
    now = datetime.now()
    return settings.working_hours_start <= now.hour < settings.working_hours_end


def get_organizations_for_initial(session: Session, limit: int) -> list:
    return session.query(Organization).filter(
        Organization.do_not_contact == False,
        Organization.email.isnot(None),
        Organization.status == "not_contacted"
    ).limit(limit).all()


def get_organizations_for_followup_7(session: Session, limit: int) -> list:
    cutoff = datetime.utcnow() - timedelta(days=7)
    return session.query(Organization).filter(
        Organization.do_not_contact == False,
        Organization.email.isnot(None),
        Organization.status == "first_sent",
        Organization.updated_at <= cutoff
    ).limit(limit).all()


def get_organizations_for_followup_30(session: Session, limit: int) -> list:
    cutoff = datetime.utcnow() - timedelta(days=30)
    return session.query(Organization).filter(
        Organization.do_not_contact == False,
        Organization.email.isnot(None),
        Organization.status == "followup_7_sent",
        Organization.updated_at <= cutoff
    ).limit(limit).all()


def _save_to_sent(msg_bytes: bytes):
    """Сохранить копию письма в папку Отправленные через IMAP"""
    try:
        imap = imaplib.IMAP4_SSL(settings.imap_host, settings.imap_port)
        imap.login(settings.imap_user, settings.imap_password)
        # Ищем папку по флагу \Sent (работает у всех провайдеров)
        target_folder = None
        _, folders = imap.list()
        for f in folders:
            decoded = f.decode("utf-8", errors="ignore")
            if "\\Sent" in decoded:
                # Извлекаем имя папки — после последнего разделителя "/"
                parts = decoded.split('"/" ')
                if len(parts) > 1:
                    target_folder = parts[-1].strip().strip('"')
                    break
        if not target_folder:
            target_folder = "Sent"
        imap.append(target_folder, "\\Seen", imaplib.Time2Internaldate(time.time()), msg_bytes)
        imap.logout()
        logger.info(f"Письмо сохранено в папку: {target_folder}")
    except Exception as e:
        logger.warning(f"Не удалось сохранить в Отправленные: {e}")


def _html_to_plain(html: str) -> str:
    """Конвертация HTML в простой текст для text/plain части"""
    text = re.sub(r'<br\s*/?>', '\n', html, flags=re.I)
    text = re.sub(r'<p[^>]*>', '\n', text, flags=re.I)
    text = re.sub(r'</p>', '\n', text, flags=re.I)
    text = re.sub(r'<li[^>]*>', '\n• ', text, flags=re.I)
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def _build_smtp_connection():
    """Создать SMTP-подключение"""
    if settings.smtp_use_ssl:
        server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=30)
    else:
        server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30)
        server.ehlo()
        if settings.smtp_use_tls:
            server.starttls()
            server.ehlo()
    server.login(settings.smtp_user, settings.smtp_password)
    return server


def send_email(org: Organization, template_name: str, session: Session,
               custom_subject: str = None, custom_html: str = None) -> bool:
    """
    Отправить одно письмо организации.

    Args:
        org: Организация
        template_name: Имя шаблона (initial, followup_7, followup_30, kp)
        session: Сессия БД
        custom_subject: Переопределить тему
        custom_html: Переопределить HTML-тело

    Returns:
        bool: успех
    """
    if settings.disable_sending:
        logger.warning("DISABLE_SENDING=true, письмо не отправлено")
        return False

    if settings.dry_run:
        logger.info(f"[DRY RUN] Письмо для {org.email} ({template_name})")
        _update_org_status(org, template_name, session)
        return True

    # Очищаем email от пробелов и управляющих символов
    clean_email = re.sub(r'[\s%][0-9a-fA-F]{2}|[\r\n\t%]', '', org.email).strip()
    if clean_email != org.email:
        logger.info(f"Email очищен: {org.email!r} → {clean_email!r}")
        org.email = clean_email
        session.commit()

    if not org.email or "@" not in org.email:
        logger.warning(f"Некорректный email: {org.email!r}")
        return False

    # Генерируем токен отписки
    if not org.unsubscribe_token:
        org.unsubscribe_token = secrets.token_urlsafe(32)
        session.commit()

    # Получаем тему и тело
    if custom_subject and custom_html:
        subject = custom_subject
        body_html = custom_html
    else:
        template = session.query(EmailTemplate).filter_by(name=template_name).first()
        if not template:
            logger.error(f"Шаблон '{template_name}' не найден")
            return False
        subject, body_html = render_template(template, org)

    # Строим сообщение
    domain = settings.from_email.split("@")[-1] if "@" in settings.from_email else "yandex.ru"
    msg = MIMEMultipart("alternative")
    msg["Message-ID"] = make_msgid(domain=domain)
    msg["Date"] = formatdate(localtime=True)
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = formataddr((str(Header(settings.my_company, "utf-8")), settings.from_email))
    msg["To"] = org.email
    msg["Reply-To"] = settings.from_email

    # text/plain — важно для доставки, снижает попадание в спам
    plain_text = _html_to_plain(body_html)
    msg.attach(MIMEText(plain_text, "plain", "utf-8"))
    msg.attach(MIMEText(body_html, "html", "utf-8"))

    for attempt in range(3):
        try:
            msg_bytes = msg.as_bytes()
            server = _build_smtp_connection()
            server.sendmail(settings.from_email, [org.email], msg_bytes)
            server.quit()

            _save_to_sent(msg_bytes)
            _log_email_sent(org, template_name, "success", None, session)
            _update_org_status(org, template_name, session)
            logger.info(f"✓ Отправлено: {org.email} ({template_name})")
            return True

        except smtplib.SMTPRecipientsRefused:
            logger.warning(f"Email не принят сервером: {org.email}")
            _log_email_sent(org, template_name, "failed", "Адрес отклонён сервером", session)
            return False

        except smtplib.SMTPAuthenticationError as e:
            logger.error(f"Ошибка авторизации SMTP: {e}")
            _log_email_sent(org, template_name, "failed", f"Ошибка авторизации: {e}", session)
            raise  # пробрасываем выше чтобы остановить весь пакет

        except Exception as e:
            last_error = f"{type(e).__name__}: {e}"
            logger.warning(f"Попытка {attempt + 1}/3 — ошибка отправки на {org.email}: {last_error}")
            if attempt < 2:
                time.sleep(3 * (attempt + 1))

    _log_email_sent(org, template_name, "failed", f"Ошибка: {last_error}", session)
    return False


def _log_email_sent(org: Organization, send_type: str, result: str,
                    error_message: Optional[str], session: Session):
    log = EmailLog(
        organization_id=org.id,
        send_type=send_type,
        result=result,
        error_message=error_message,
    )
    session.add(log)
    session.commit()


def _update_org_status(org: Organization, template_name: str, session: Session):
    status_map = {
        "initial": "first_sent",
        "followup_7": "followup_7_sent",
        "followup_30": "followup_30_sent",
    }
    new_status = status_map.get(template_name)
    if new_status:
        org.status = new_status
        session.commit()


def send_batch(session: Session, send_type: str = "initial") -> dict:
    """Отправить пакет писем"""
    if settings.disable_sending:
        return {"sent": 0, "skipped": 0, "reason": "disabled"}

    if not is_working_time():
        logger.info("Вне рабочего времени, отправка отложена")
        return {"sent": 0, "skipped": 0, "reason": "outside_working_hours"}

    today_sent = get_today_sent_count(session)
    remaining = settings.limit_emails_per_day - today_sent

    if remaining <= 0:
        return {"sent": 0, "skipped": today_sent, "reason": "daily_limit"}

    getters = {
        "initial": get_organizations_for_initial,
        "followup_7": get_organizations_for_followup_7,
        "followup_30": get_organizations_for_followup_30,
    }
    getter = getters.get(send_type)
    if not getter:
        return {"sent": 0, "skipped": 0, "reason": "unknown_type"}

    orgs = getter(session, remaining)
    if not orgs:
        return {"sent": 0, "skipped": 0, "reason": "no_organizations"}

    sent_count = 0
    batch_limit = min(remaining, settings.email_batch_size)
    for org in orgs:
        try:
            if send_email(org, send_type, session):
                sent_count += 1
        except smtplib.SMTPAuthenticationError:
            logger.error("Остановка пакета: ошибка авторизации SMTP. Проверьте учётные данные.")
            return {"sent": sent_count, "failed": len(orgs) - sent_count,
                    "reason": "auth_error", "stopped": True}
        if sent_count >= batch_limit:
            break
        logger.info(f"Пауза {settings.email_send_delay}с перед следующим письмом...")
        time.sleep(settings.email_send_delay)

    logger.info(f"Batch done: отправлено {sent_count} из {len(orgs)}")
    return {"sent": sent_count, "remaining": remaining - sent_count}


def send_manual(session: Session, org_ids: list, template_name: str) -> dict:
    """Ручная отправка по выбранным организациям"""
    orgs = session.query(Organization).filter(
        Organization.id.in_(org_ids)
    ).all()

    sent_count = 0
    failed_count = 0
    for i, org in enumerate(orgs):
        if org.do_not_contact:
            logger.warning(f"Пропущена: {org.name} (do_not_contact)")
            continue
        try:
            if send_email(org, template_name, session):
                sent_count += 1
            else:
                failed_count += 1
        except smtplib.SMTPAuthenticationError:
            logger.error("Остановка: ошибка авторизации SMTP.")
            return {"sent": sent_count, "failed": failed_count + (len(org_ids) - sent_count - failed_count),
                    "total": len(org_ids), "reason": "auth_error", "stopped": True}
        if i < len(orgs) - 1:
            logger.info(f"Пауза {settings.email_send_delay}с перед следующим письмом...")
            time.sleep(settings.email_send_delay)

    return {"sent": sent_count, "failed": failed_count, "total": len(org_ids)}
