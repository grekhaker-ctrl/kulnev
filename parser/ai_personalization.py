"""
Flask веб-приложение (админ-панель).
"""
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file
from functools import wraps
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
import io
import csv

from database import get_engine
from models import Organization, EmailTemplate, EmailLog, Industry
from config import settings
from mailer.smtp_sender import send_batch, send_manual
from parser.manual_search import search_company_by_url, save_or_update_organization
from parser.sources import MANUAL_SOURCES

app = Flask(__name__)
app.secret_key = "change-this-in-production-secure-key"


def get_db_session():
    """Получить сессию БД"""
    engine = get_engine()
    return Session(engine)


def login_required(f):
    """Декоратор для защиты маршрутов админки"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


# ==================== Авторизация ====================

@app.route("/login", methods=["GET", "POST"])
def login():
    """Страница входа"""
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        if username == settings.admin_login and password == settings.admin_password:
            session["admin_logged_in"] = True
            return redirect(url_for("dashboard"))

        flash("Неверный логин или пароль", "error")

    return render_template("login.html")


@app.route("/logout")
def logout():
    """Выход"""
    session.clear()
    return redirect(url_for("login"))


# ==================== Дашборд ====================

@app.route("/")
@app.route("/dashboard")
@login_required
def dashboard():
    """Главная страница"""
    with get_db_session() as s:
        total_orgs = s.query(Organization).count()
        with_email = s.query(Organization).filter(Organization.email.isnot(None)).count()

        today = datetime.utcnow().date()
        sent_today = s.query(EmailLog).filter(
            EmailLog.sent_at >= today,
            EmailLog.result == "success"
        ).count()

        unsubscribed = s.query(Organization).filter(
            Organization.do_not_contact == True
        ).count()

        # Статусы
        status_counts = {}
        for status in ["not_contacted", "first_sent", "followup_7_sent", "followup_30_sent"]:
            status_counts[status] = s.query(Organization).filter_by(status=status).count()

        return render_template("dashboard.html",
                             total=total_orgs,
                             with_email=with_email,
                             sent_today=sent_today,
                             unsubscribed=unsubscribed,
                             status_counts=status_counts)


# ==================== Организации ====================

@app.route("/organizations")
@login_required
def organizations():
    """Страница организаций с фильтрами и ручной рассылкой"""
    with get_db_session() as s:
        # Фильтры
        city = request.args.get("city", "")
        region = request.args.get("region", "")
        status = request.args.get("status", "")
        do_not = request.args.get("do_not_contact", "")
        search = request.args.get("search", "")

        query = s.query(Organization)

        if city:
            query = query.filter(Organization.city.contains(city))
        if region:
            query = query.filter(Organization.region.contains(region))
        if status:
            query = query.filter_by(status=status)
        if do_not == "true":
            query = query.filter_by(do_not_contact=True)
        if search:
            query = query.filter(
                (Organization.name.contains(search)) |
                (Organization.email.contains(search))
            )

        orgs = query.order_by(Organization.created_at.desc()).all()
        industries = s.query(Industry).all()

        return render_template("organizations.html",
                             organizations=orgs,
                             industries=industries,
                             filters={
                                 "city": city,
                                 "region": region,
                                 "status": status,
                                 "do_not_contact": do_not,
                                 "search": search
                             })


@app.route("/manual_search")
@login_required
def manual_search():
    """Страница ручного поиска компаний"""
    with get_db_session() as s:
        # Если есть POST запрос - искать
        if request.method == "POST":
            url = request.form.get("url", "").strip()
            city = request.form.get("city", settings.target_city)
            region = request.form.get("region", settings.target_region)

            if url:
                data = search_company_by_url(url, s)
                if data:
                    org, created = save_or_update_organization(data, city, region, s)
                    if created:
                        flash(f"✅ Компания добавлена: {org.name}", "success")
                    else:
                        flash(f"ℹ️ Компания обновлена: {org.name}", "info")
                    return redirect(url_for("organizations"))
                else:
                    flash("❌ Не удалось найти компанию по ссылке", "error")

        industries = s.query(Industry).all()
        return render_template("manual_search.html",
                             sources=MANUAL_SOURCES,
                             industries=industries)


@app.route("/organizations/toggle_dnc/<int:org_id>")
@login_required
def toggle_dnc(org_id):
    """Переключить do_not_contact"""
    with get_db_session() as s:
        org = s.query(Organization).get(org_id)
        if org:
            org.do_not_contact = not org.do_not_contact
            s.commit()
    return redirect(url_for("organizations"))


@app.route("/organizations/send_manual", methods=["POST"])
@login_required
def send_manual_emails():
    """Ручная отправка по выбранным организациям"""
    org_ids = request.form.getlist("org_ids")
    template_name = request.form.get("template", "initial")

    if not org_ids:
        flash("Не выбрано организаций", "error")
        return redirect(url_for("organizations"))

    with get_db_session() as s:
        # Проверка дневного лимита
        today_sent = session.query(EmailLog).filter(
            EmailLog.sent_at >= datetime.utcnow().date()
        ).count()

        if today_sent >= settings.limit_emails_per_day:
            flash(f"Дневной лимит ({settings.limit_emails_per_day}) исчерпан", "error")
            return redirect(url_for("organizations"))

        # Отправка
        result = send_manual(s, [int(i) for i in org_ids], template_name)
        flash(f"Отправлено писем: {result['sent']} из {result['total']}", "success")

    return redirect(url_for("organizations"))


# ==================== Шаблоны ====================

@app.route("/templates")
@login_required
def templates():
    """Страница шаблонов"""
    with get_db_session() as s:
        tmpl = s.query(EmailTemplate).all()
        return render_template("templates.html", templates=tmpl)


@app.route("/templates/edit/<int:tmpl_id>", methods=["GET", "POST"])
@login_required
def edit_template(tmpl_id):
    """Редактирование шаблона"""
    with get_db_session() as s:
        template = s.query(EmailTemplate).get(tmpl_id)

        if request.method == "POST":
            template.subject = request.form.get("subject")
            template.body_html = request.form.get("body_html")
            s.commit()
            flash("Шаблон сохранён", "success")
            return redirect(url_for("templates"))

        placeholders = [
            "org_name", "city", "region", "industry",
            "my_company", "my_name", "my_position", "my_phone", "my_site",
            "unsubscribe_link"
        ]

        return render_template("edit_template.html",
                             template=template,
                             placeholders=placeholders)


# ==================== Логи ====================

@app.route("/logs")
@login_required
def logs():
    """Страница логов"""
    with get_db_session() as s:
        # Фильтры
        date_from = request.args.get("date_from", "")
        date_to = request.args.get("date_to", "")
        result = request.args.get("result", "")

        query = s.query(EmailLog).join(Organization)

        if date_from:
            query = query.filter(EmailLog.sent_at >= datetime.strptime(date_from, "%Y-%m-%d"))
        if date_to:
            query = query.filter(EmailLog.sent_at <= datetime.strptime(date_to, "%Y-%m-%d") + timedelta(days=1))
        if result:
            query = query.filter_by(result=result)

        logs_list = query.order_by(EmailLog.sent_at.desc()).limit(500).all()

        return render_template("logs.html", logs=logs_list)


# ==================== IMAP синхронизация ====================

@app.route("/imap", methods=["GET", "POST"])
@login_required
def imap_sync_page():
    """Страница синхронизации IMAP"""
    result = None

    if request.method == "POST":
        action = request.form.get("action", "")

        if action == "sync":
            # Запускаем синхронизацию
            from database import get_engine
            from sqlalchemy.orm import sessionmaker
            from mailer.imap_sync import sync_imap

            days_back = int(request.form.get("days_back", 7))
            max_emails = int(request.form.get("max_emails", 100))

            Session = sessionmaker(bind=get_engine())
            with Session() as session:
                result = sync_imap(session, max_emails=max_emails, days_back=days_back)

            if result.get("error"):
                flash(f"Ошибка: {result['error']}", "error")
            else:
                flash(f"Синхронизация завершена. Найдено ответов: {result.get('replies_found', 0)}", "success")

    # Показываем статус настроек IMAP
    imap_configured = bool(settings.imap_user and settings.imap_password)

    return render_template("imap.html",
                         imap_configured=imap_configured,
                         imap_host=settings.imap_host,
                         imap_user=settings.imap_user,
                         result=result)


# ==================== Ручная пометка ответа ====================

@app.route("/organizations/mark_reply/<int:org_id>", methods=["POST"])
@login_required
def mark_reply(org_id):
    """Ручная пометка организации с ответом"""
    reply_type = request.form.get("reply_type", "in_progress")

    from database import get_engine
    from sqlalchemy.orm import sessionmaker
    from mailer.imap_sync import mark_as_replied

    Session = sessionmaker(bind=get_engine())
    with Session() as session:
        try:
            mark_as_replied(session, org_id, reply_type)
            flash("Организация обновлена", "success")
        except ValueError as e:
            flash(str(e), "error")

    return redirect(url_for("organizations"))


# ==================== Аналитика ====================

@app.route("/analytics")
@login_required
def analytics():
    """Страница аналитики"""
    with get_db_session() as s:
        # Всего
        total_orgs = s.query(Organization).count()
        with_email = s.query(Organization).filter(Organization.email.isnot(None)).count()

        # По статусам
        status_counts = {}
        for status in ["not_contacted", "first_sent", "followup_7_sent", "followup_30_sent"]:
            status_counts[status] = s.query(Organization).filter_by(status=status).count()

        # По регионам
        region_stats = s.query(Organization.region,
                               s.func.count(Organization.id)).group_by(Organization.region).all()

        # По городам
        city_stats = s.query(Organization.city,
                             s.func.count(Organization.id)).group_by(Organization.city).all()

        # Письма по дням (последние 7 дней)
        from sqlalchemy import func
        last_7_days = s.query(
            func.date(EmailLog.sent_at).label("date"),
            func.count(EmailLog.id).label("count")
        ).filter(
            EmailLog.sent_at >= datetime.utcnow() - timedelta(days=7)
        ).group_by("date").all()

        # Отписки
        unsubscribed = s.query(Organization).filter(
            Organization.do_not_contact == True
        ).count()

        # Успех/ошибки
        success_count = s.query(EmailLog).filter_by(result="success").count()
        failed_count = s.query(EmailLog).filter_by(result="failed").count()

        return render_template("analytics.html",
                             total_orgs=total_orgs,
                             with_email=with_email,
                             status_counts=status_counts,
                             region_stats=region_stats,
                             city_stats=city_stats,
                             last_7_days=last_7_days,
                             unsubscribed=unsubscribed,
                             success_count=success_count,
                             failed_count=failed_count)


# ==================== Экспорт ====================

@app.route("/export/organizations")
@login_required
def export_organizations():
    """Экспорт организаций в CSV"""
    with get_db_session() as s:
        orgs = s.query(Organization).all()

        output = io.StringIO()
        writer = csv.writer(output)

        writer.writerow(["ID", "Name", "Type", "City", "Region", "Email", "Phone",
                        "Industry", "Status", "Created", "DoNotContact"])

        for org in orgs:
            writer.writerow([
                org.id, org.name, org.type, org.city, org.region,
                org.email, org.phone,
                org.industry.name if org.industry else "",
                org.status,
                org.created_at.strftime("%Y-%m-%d"),
                org.do_not_contact
            ])

        output.seek(0)
        return send_file(
            io.BytesIO(output.getvalue().encode("utf-8")),
            mimetype="text/csv",
            as_attachment=True,
            download_name="organizations.csv"
        )


# ==================== Отписка ====================

@app.route("/unsubscribe")
def unsubscribe():
    """Обработка отписки (без авторизации)"""
    token = request.args.get("token")

    if not token:
        return "<h2>Некорректная ссылка</h2>", 400

    with get_db_session() as s:
        org = s.query(Organization).filter(
            Organization.unsubscribe_token == token
        ).first()

        if org:
            org.do_not_contact = True
            org.unsubscribed_at = datetime.utcnow()
            s.commit()

    return """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <title>Отписано</title>
    </head>
    <body style="font-family: Arial, sans-serif; text-align: center; padding: 50px;">
        <h2 style="color: #4CAF50;">Вы отписались от рассылки</h2>
        <p>Больше никаких писем от нас.</p>
    </body>
    </html>
    """, 200


# ==================== Onboarding Wizard ====================

@app.route("/onboarding", methods=["GET", "POST"])
def onboarding():
    """Мастер первичной настройки"""
    step = request.args.get("step", "1")

    if request.method == "POST":
        # Обработка шагов (в будущем - сохранение в БД)
        action = request.form.get("action")

        if action == "next":
            step = str(int(step) + 1)
            return redirect(url_for("onboarding", step=step))
        elif action == "complete":
            flash("Настройка завершена! Вы можете начать использовать систему.", "success")
            return redirect(url_for("dashboard"))

    # Шаги мастера
    steps_data = {
        "1": {
            "title": "Данные вашей компании",
            "description": "Укажите информацию о вашей компании для подписи писем",
            "fields": ["company_name", "company_site", "your_name", "your_position", "your_phone"]
        },
        "2": {
            "title": "Настройка SMTP",
            "description": "Добавьте SMTP-аккаунт для отправки писем",
            "fields": ["smtp_host", "smtp_port", "smtp_user", "smtp_password"]
        },
        "3": {
            "title": "Выбор региона и источников",
            "description": "Укажите регионы для парсинга и источники данных",
            "fields": ["target_city", "target_region", "sources"]
        },
        "4": {
            "title": "Создание первого шаблона",
            "description": "Создайте шаблон первого письма (initial)",
            "fields": ["template_subject", "template_body"]
        }
    }

    current_step = steps_data.get(step, steps_data["1"])
    total_steps = len(steps_data)

    return render_template("onboarding.html",
                         step=step,
                         total_steps=total_steps,
                         step_data=current_step)


# ==================== Запуск ====================

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)

