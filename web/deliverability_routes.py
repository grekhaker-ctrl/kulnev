"""
Маршруты аналитики доставляемости писем.
"""
from flask import Blueprint, render_template, session, redirect, url_for
from functools import wraps
from datetime import datetime, timedelta
from sqlalchemy.orm import Session as DBSession
from sqlalchemy import func

from database import get_engine
from models import Organization, EmailLog

deliverability_bp = Blueprint("deliverability", __name__)

BENCHMARKS = {
    "open_rate_min": 20,
    "open_rate_target": 30,
    "reply_rate_min": 1,
    "reply_rate_target": 4,
    "bounce_rate_max": 2,
    "unsubscribe_rate_max": 0.5,
}


def _login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def _get_db():
    return DBSession(get_engine())


@deliverability_bp.route("/deliverability")
@_login_required
def deliverability():
    """Страница доставляемости писем"""
    with _get_db() as s:
        now = datetime.utcnow()
        last_30 = now - timedelta(days=30)
        last_7  = now - timedelta(days=7)

        # Всего успешно и с ошибкой за 30 дней
        success_count = s.query(EmailLog).filter(
            EmailLog.result == "success",
            EmailLog.sent_at >= last_30,
        ).count()

        failed_count = s.query(EmailLog).filter(
            EmailLog.result == "failed",
            EmailLog.sent_at >= last_30,
        ).count()

        total_sent = success_count + failed_count

        # Bounce rate = доля недоставленных
        bounce_rate = 0.0
        if total_sent > 0:
            bounce_rate = round(failed_count / total_sent * 100, 1)

        # Delivery rate = доля успешно доставленных
        delivery_rate = round(100.0 - bounce_rate, 1) if total_sent > 0 else 0.0

        # Отписки за 30 дней
        unsubscribed_30 = s.query(Organization).filter(
            Organization.do_not_contact == True,
            Organization.unsubscribed_at >= last_30,
        ).count()

        unsubscribe_rate = 0.0
        if success_count > 0:
            unsubscribe_rate = round(unsubscribed_30 / success_count * 100, 2)

        # Ответы за 30 дней (только размеченные через has_reply)
        replies_30 = s.query(Organization).filter(
            Organization.has_reply == True,
            Organization.replied_at >= last_30,
        ).count()

        reply_rate = 0.0
        if success_count > 0:
            reply_rate = round(replies_30 / success_count * 100, 1)

        # Open Rate: нет пиксельного трекинга — грубая оценка ~3× reply rate,
        # но не больше 80% и не меньше 0%
        open_rate = min(80.0, round(reply_rate * 3, 1))

        # Письма по дням (последние 7 дней)
        sent_by_day = s.query(
            func.date(EmailLog.sent_at).label("day"),
            func.count(EmailLog.id).label("cnt"),
        ).filter(
            EmailLog.result == "success",
            EmailLog.sent_at >= last_7,
        ).group_by("day").order_by("day").all()

        failed_by_day = s.query(
            func.date(EmailLog.sent_at).label("day"),
            func.count(EmailLog.id).label("cnt"),
        ).filter(
            EmailLog.result == "failed",
            EmailLog.sent_at >= last_7,
        ).group_by("day").order_by("day").all()

        # Топ ошибок
        error_rows = s.query(
            EmailLog.error_message,
            func.count(EmailLog.id).label("cnt"),
        ).filter(
            EmailLog.result == "failed",
            EmailLog.sent_at >= last_30,
            EmailLog.error_message.isnot(None),
        ).group_by(EmailLog.error_message).order_by(
            func.count(EmailLog.id).desc()
        ).limit(5).all()

        # Оценка здоровья рассылки
        health_issues = []
        if bounce_rate > BENCHMARKS["bounce_rate_max"]:
            health_issues.append(
                f"Bounce rate {bounce_rate}% превышает норму {BENCHMARKS['bounce_rate_max']}%"
            )
        if unsubscribe_rate > BENCHMARKS["unsubscribe_rate_max"]:
            health_issues.append(
                f"Высокий процент отписок {unsubscribe_rate}% (норма < {BENCHMARKS['unsubscribe_rate_max']}%)"
            )
        if total_sent == 0:
            health_issues.append("Нет отправленных писем за 30 дней")

        if not health_issues:
            health_status = "good"
        elif len(health_issues) == 1:
            health_status = "warning"
        else:
            health_status = "bad"

        # DNS настройки: Яндекс и Mail.ru добавляют SPF/DKIM автоматически при регистрации домена
        from config import settings
        smtp_host_lower = (settings.smtp_host or "").lower()
        spf_configured   = any(h in smtp_host_lower for h in ("yandex", "mail.ru"))
        dkim_configured  = any(h in smtp_host_lower for h in ("yandex", "mail.ru"))
        dmarc_configured = False  # DMARC настраивается вручную в DNS

        return render_template(
            "deliverability.html",
            health_status=health_status,
            health_issues=health_issues,
            open_rate=open_rate,
            reply_rate=reply_rate,
            bounce_rate=bounce_rate,
            unsubscribe_rate=unsubscribe_rate,
            delivery_rate=delivery_rate,
            total_sent=success_count,
            success_count=success_count,
            failed_count=failed_count,
            unsubscribed_30=unsubscribed_30,
            replies_30=replies_30,
            sent_by_day=[(str(r.day), r.cnt) for r in sent_by_day],
            failed_by_day=[(str(r.day), r.cnt) for r in failed_by_day],
            error_rows=error_rows,
            benchmarks=BENCHMARKS,
            spf_configured=spf_configured,
            dkim_configured=dkim_configured,
            dmarc_configured=dmarc_configured,
        )
