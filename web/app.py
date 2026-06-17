"""
Flask веб-приложение (админ-панель).
"""
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file
from functools import wraps
from datetime import datetime, timedelta
from typing import Dict
from sqlalchemy.orm import Session
import io
import csv
import threading
import time as time_module
import logging

from database import get_engine
from models import Organization, EmailTemplate, EmailLog, Industry, Proposal, Base
from config import settings
from mailer.smtp_sender import send_batch, send_manual
from parser.manual_search import search_company_by_url, save_or_update_organization
from parser.sources import MANUAL_SOURCES, INDUSTRIES, get_manual_sources
from kp.generator import generate_proposal_html, INDUSTRY_CONTENT
from web.deliverability_routes import deliverability_bp

app = Flask(__name__)
app.secret_key = settings.flask_secret_key or "techno-restart-secret-2024"
app.register_blueprint(deliverability_bp)

# Создаём новые таблицы если их нет (безопасно для существующих БД)
with app.app_context():
    Base.metadata.create_all(get_engine())
    # Safe migration: добавляем новые колонки если их ещё нет
    from sqlalchemy import text as _sql_text
    _engine = get_engine()
    with _engine.connect() as _conn:
        for _col, _ddl in [
            ("has_reply",      "ALTER TABLE organizations ADD COLUMN has_reply BOOLEAN DEFAULT 0"),
            ("replied_at",     "ALTER TABLE organizations ADD COLUMN replied_at DATETIME"),
            ("reply_note",     "ALTER TABLE organizations ADD COLUMN reply_note TEXT"),
            ("lead_status",    "ALTER TABLE organizations ADD COLUMN lead_status VARCHAR(50)"),
            ("unsubscribed_at","ALTER TABLE organizations ADD COLUMN unsubscribed_at DATETIME"),
        ]:
            try:
                _conn.execute(_sql_text(_ddl))
                _conn.commit()
            except Exception:
                pass  # Колонка уже существует — игнорируем


# ==================== Фоновый планировщик follow-up ====================

_scheduler_log = logging.getLogger("scheduler")


def _followup_scheduler():
    """
    Фоновый поток: каждый час в рабочее время отправляет
    автоматические follow-up письма (7 и 30 дней).
    """
    time_module.sleep(60)  # Пауза при старте
    while True:
        try:
            from mailer.smtp_sender import is_working_time
            if is_working_time():
                engine = get_engine()
                with Session(engine) as s:
                    r7 = send_batch(s, "followup_7")
                    if r7.get("sent", 0) > 0:
                        _scheduler_log.info(f"Авто follow-up 7д: отправлено {r7['sent']}")
                    r30 = send_batch(s, "followup_30")
                    if r30.get("sent", 0) > 0:
                        _scheduler_log.info(f"Авто follow-up 30д: отправлено {r30['sent']}")
            # Синхронизируем ответы (отписки, позитивные ответы)
            try:
                from mailer.imap_sync import sync_imap
                engine2 = get_engine()
                with Session(engine2) as s2:
                    sync_imap(s2, max_emails=50, days_back=3)
            except Exception as ie:
                _scheduler_log.warning(f"Ошибка IMAP синхронизации: {ie}")
        except Exception as e:
            _scheduler_log.warning(f"Ошибка планировщика: {e}")
        time_module.sleep(60 * 60)  # Проверяем каждый час


_scheduler_thread = threading.Thread(target=_followup_scheduler, daemon=True, name="followup-scheduler")
_scheduler_thread.start()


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


@app.context_processor
def inject_globals():
    """Переменные доступные во всех шаблонах."""
    active_city = session.get("active_city", "")
    return {
        "cities_list": settings.cities_list,
        "active_city": active_city,
    }


@app.route("/city/switch", methods=["POST"])
@login_required
def city_switch():
    """Переключить активный город."""
    city = request.form.get("city", "").strip()
    if city and city in settings.cities_list:
        session["active_city"] = city
    else:
        session.pop("active_city", None)
    next_url = request.form.get("next") or request.referrer or url_for("dashboard")
    return redirect(next_url)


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
        
        # pending counts for quick-action buttons
        pending_first = s.query(Organization).filter(
            Organization.do_not_contact == False,
            Organization.email.isnot(None),
            Organization.status == "not_contacted"
        ).count()

        return render_template("dashboard.html",
                             total=total_orgs,
                             with_email=with_email,
                             sent_today=sent_today,
                             unsubscribed=unsubscribed,
                             status_counts=status_counts,
                             pending_first=pending_first,
                             settings=settings)


# ==================== Организации ====================

@app.route("/organizations")
@login_required
def organizations():
    """Страница организаций с фильтрами и ручной рассылкой"""
    with get_db_session() as s:
        city        = request.args.get("city", "")
        region      = request.args.get("region", "")
        status      = request.args.get("status", "")
        industry_id = request.args.get("industry_id", "")
        search      = request.args.get("search", "")

        query = s.query(Organization)

        # Глобальный фильтр по активному городу (из переключателя в шапке)
        active_city_f = session.get("active_city", "")
        if active_city_f and not city:
            query = query.filter(Organization.city.ilike(f"%{active_city_f}%"))

        if city:
            query = query.filter(Organization.city.contains(city))
        if region:
            query = query.filter(Organization.region.contains(region))
        if status:
            query = query.filter(Organization.status == status)
        if industry_id:
            query = query.filter(Organization.industry_id == int(industry_id))
        if search:
            query = query.filter(
                (Organization.name.contains(search)) |
                (Organization.email.contains(search))
            )

        orgs = query.order_by(Organization.created_at.desc()).limit(500).all()
        industries = s.query(Industry).order_by(Industry.name).all()

        # Счётчики для кнопок рассылки
        pending_first = s.query(Organization).filter(
            Organization.do_not_contact == False,
            Organization.email.isnot(None),
            Organization.status == "not_contacted"
        ).count()

        cutoff7 = datetime.utcnow() - timedelta(days=7)
        pending_followup7 = s.query(Organization).filter(
            Organization.do_not_contact == False,
            Organization.email.isnot(None),
            Organization.status == "first_sent",
            Organization.updated_at <= cutoff7
        ).count()

        cutoff30 = datetime.utcnow() - timedelta(days=30)
        pending_followup30 = s.query(Organization).filter(
            Organization.do_not_contact == False,
            Organization.email.isnot(None),
            Organization.status == "followup_7_sent",
            Organization.updated_at <= cutoff30
        ).count()

        return render_template("organizations.html",
                               organizations=orgs,
                               industries=industries,
                               settings=settings,
                               pending_first=pending_first,
                               pending_followup7=pending_followup7,
                               pending_followup30=pending_followup30,
                               filters={
                                   "city": city,
                                   "region": region,
                                   "status": status,
                                   "industry_id": industry_id,
                                   "search": search,
                               })


@app.route("/manual_search", methods=["GET", "POST"])
@login_required
def manual_search():
    """Страница ручного поиска компаний"""
    with get_db_session() as s:
        # Если есть POST запрос - искать
        if request.method == "POST":
            url = request.form.get("url", "").strip()
            default_city = session.get("active_city") or settings.target_city
            city = request.form.get("city", default_city)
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
        active_city_ms = session.get("active_city") or settings.target_city
        return render_template("manual_search.html",
                             sources=get_manual_sources(active_city_ms),
                             industries=industries,
                             settings=settings)


@app.route("/organizations/clear_all", methods=["POST"])
@login_required
def clear_all_organizations():
    """Удалить все компании, логи писем и КП из базы"""
    with get_db_session() as s:
        from models import EmailLog, Proposal
        s.query(EmailLog).delete()
        s.query(Proposal).delete()
        s.query(Organization).delete()
        s.commit()
    flash("База компаний очищена. Можно начинать поиск заново.", "success")
    return redirect(url_for("organizations"))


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
    

@app.route("/organizations/send_blast", methods=["POST"])
@login_required
def send_blast():
    """Пакетная отправка: первое письмо всем кто ещё не получал"""
    send_type = request.form.get("send_type", "initial")
    with get_db_session() as s:
        from mailer.smtp_sender import get_today_sent_count
        today_sent = get_today_sent_count(s)
        if today_sent >= settings.limit_emails_per_day:
            flash(f"Дневной лимит ({settings.limit_emails_per_day}) исчерпан", "error")
            return redirect(url_for("organizations"))

        result = send_batch(s, send_type)
        sent = result.get("sent", 0)
        reason = result.get("reason", "")

        if reason == "no_organizations":
            flash("Нет компаний для отправки по этому типу", "warning")
        elif reason == "outside_working_hours":
            flash("Сейчас не рабочее время. Рассылка будет выполнена автоматически.", "info")
        elif sent > 0:
            flash(f"✅ Отправлено писем: {sent}", "success")
        else:
            flash(f"Ничего не отправлено ({reason})", "warning")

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
        # Проверка дневного лимита (используем db-сессию, не Flask session)
        from mailer.smtp_sender import get_today_sent_count
        today_sent = get_today_sent_count(s)

        if today_sent >= settings.limit_emails_per_day:
            flash(f"Дневной лимит ({settings.limit_emails_per_day}) исчерпан", "error")
            return redirect(url_for("organizations"))

        result = send_manual(s, [int(i) for i in org_ids], template_name)
        sent = result.get('sent', 0)
        failed = result.get('failed', 0)
        msg = f"Отправлено: {sent}"
        if failed:
            msg += f", ошибок: {failed}"
        flash(msg, "success" if sent > 0 else "warning")
    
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
            template.subject = request.form.get("subject", "").strip()
            template.body_html = request.form.get("body_html", "").strip()
            s.commit()
            flash("Шаблон сохранён", "success")
            return redirect(url_for("templates"))

        return render_template("edit_template.html",
                               template=template,
                               settings=settings)


# ==================== Логи ====================

@app.route("/logs/clear", methods=["POST"])
@login_required
def clear_logs():
    """Очистить все логи отправки"""
    with get_db_session() as s:
        s.query(EmailLog).delete()
        s.commit()
    flash("Логи отправки очищены.", "success")
    return redirect(url_for("logs"))


@app.route("/logs")
@login_required
def logs():
    """Страница логов"""
    with get_db_session() as s:
        # Фильтры
        date_from = request.args.get("date_from", "")
        date_to = request.args.get("date_to", "")
        result = request.args.get("result", "")
        
        send_type = request.args.get("send_type", "")

        query = s.query(EmailLog).join(Organization)

        if date_from:
            query = query.filter(EmailLog.sent_at >= datetime.strptime(date_from, "%Y-%m-%d"))
        if date_to:
            query = query.filter(EmailLog.sent_at <= datetime.strptime(date_to, "%Y-%m-%d") + timedelta(days=1))
        if result:
            query = query.filter(EmailLog.result == result)
        if send_type:
            query = query.filter(EmailLog.send_type == send_type)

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
    """Ручная пометка: компания ответила на письмо."""
    reply_note = request.form.get("reply_note", "").strip()
    with get_db_session() as s:
        org = s.query(Organization).get(org_id)
        if org:
            org.has_reply  = True
            org.replied_at = datetime.utcnow()
            if reply_note:
                org.reply_note = reply_note
            s.commit()
            flash(f"Пометка «Ответил» добавлена для {org.name}", "success")
        else:
            flash("Компания не найдена", "error")
    next_url = request.form.get("next") or request.referrer or url_for("organizations")
    return redirect(next_url)


@app.route("/organizations/unmark_reply/<int:org_id>", methods=["POST"])
@login_required
def unmark_reply(org_id):
    """Снять пометку ответа."""
    with get_db_session() as s:
        org = s.query(Organization).get(org_id)
        if org:
            org.has_reply  = False
            org.replied_at = None
            org.reply_note = None
            s.commit()
    next_url = request.form.get("next") or request.referrer or url_for("organizations")
    return redirect(next_url)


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
        
        from sqlalchemy import func as sqlfunc

        # По регионам
        region_stats = s.query(Organization.region,
                               sqlfunc.count(Organization.id)).group_by(Organization.region).order_by(sqlfunc.count(Organization.id).desc()).all()

        # По городам
        city_stats = s.query(Organization.city,
                             sqlfunc.count(Organization.id)).group_by(Organization.city).order_by(sqlfunc.count(Organization.id).desc()).all()

        # Письма по дням (последние 7 дней)
        last_7_days = s.query(
            sqlfunc.date(EmailLog.sent_at).label("date"),
            sqlfunc.count(EmailLog.id).label("count")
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
    """Обработка отписки (без авторизации) — доступна всем по токену"""
    token = request.args.get("token", "").strip()

    if not token:
        return render_template("unsubscribe.html", status="error", org_name=None), 400

    org_name = None
    with get_db_session() as s:
        org = s.query(Organization).filter(
            Organization.unsubscribe_token == token
        ).first()

        if org:
            org_name = org.name
            if not org.do_not_contact:
                org.do_not_contact = True
                org.unsubscribed_at = datetime.utcnow()
                s.commit()
                return render_template("unsubscribe.html", status="success", org_name=org_name)
            else:
                return render_template("unsubscribe.html", status="already", org_name=org_name)

    return render_template("unsubscribe.html", status="not_found", org_name=None)


# ==================== Автопоиск компаний ====================

import secrets as _secrets

# Хранилище фоновых задач поиска: job_id → {status, found, results, ...}
_search_jobs: Dict = {}


def _run_search_job(job_id: str, keywords: list, city: str, region: str,
                    limit: int, generate_kp: bool, started_at: datetime):
    """Фоновый поиск — запускается в отдельном потоке."""
    try:
        from parser.crawler import crawl_sources

        engine = get_engine()
        with Session(engine) as s:
            crawl_sources(s, max_organizations=limit, keywords=keywords,
                          city=city, region=region)
            s.commit()

            new_orgs = (s.query(Organization)
                        .filter(Organization.created_at >= started_at)
                        .order_by(Organization.created_at.desc()).all())

            proposals_created = 0
            if generate_kp:
                for org in new_orgs:
                    if not org.email:
                        continue
                    existing = s.query(Proposal).filter_by(organization_id=org.id).first()
                    if not existing:
                        org_data = {"name": org.name, "city": org.city,
                                    "region": org.region,
                                    "industry_name": org.industry.name if org.industry else ""}
                        html = generate_proposal_html(org_data)
                        s.add(Proposal(organization_id=org.id, html_content=html, status="draft"))
                        proposals_created += 1
                s.commit()

            _search_jobs[job_id] = {
                "status": "done",
                "found": len(new_orgs),
                "proposals_created": proposals_created,
                "results": [
                    {"id": o.id, "name": o.name, "email": o.email or "",
                     "phone": o.phone or "", "website": o.website or "",
                     "city": o.city or "", "type": o.type or "commercial"}
                    for o in new_orgs
                ],
            }

    except Exception as e:
        import traceback
        _search_jobs[job_id] = {
            "status": "error",
            "error": str(e),
            "traceback": traceback.format_exc(),
            "found": 0,
            "results": [],
        }


@app.route("/auto_search", methods=["GET"])
@login_required
def auto_search():
    """Страница автопоиска компаний"""
    industry_labels = {k: v["label"] for k, v in INDUSTRY_CONTENT.items() if k != "other"}
    form = {
        "keywords": "",
        "city": settings.target_city,
        "region": settings.target_region,
        "limit": 50,
    }
    # Предупреждения о недостающих API ключах
    api_warnings = []
    if not settings.yandex_search_api_key:
        api_warnings.append("YANDEX_SEARCH_API_KEY")
    if not settings.twogis_api_key:
        api_warnings.append("TWOGIS_API_KEY")
    return render_template("auto_search.html", form=form, industries=industry_labels,
                           settings=settings, api_warnings=api_warnings)


@app.route("/auto_search/start", methods=["POST"])
@login_required
def auto_search_start():
    """Запускает поиск в фоне, сразу возвращает job_id."""
    from flask import jsonify
    from parser.sources import get_industry_keywords

    keywords_raw = request.form.get("keywords", "").strip()
    industry_key = request.form.get("industry", "")
    city = request.form.get("city", settings.target_city).strip() or settings.target_city
    region = request.form.get("region", settings.target_region).strip() or settings.target_region
    limit = min(int(request.form.get("limit", 50)), 200)
    generate_kp = request.form.get("generate_kp") == "1"

    if keywords_raw:
        keywords = [k.strip() for k in keywords_raw.replace(",", " ").split() if k.strip()]
    elif industry_key:
        keywords = get_industry_keywords(industry_key)[:6]
    else:
        keywords = get_industry_keywords()[:8]

    job_id = _secrets.token_hex(8)
    started_at = datetime.utcnow()
    _search_jobs[job_id] = {"status": "running", "found": 0, "results": [], "started_at": started_at}

    t = threading.Thread(
        target=_run_search_job,
        args=(job_id, keywords, city, region, limit, generate_kp, started_at),
        daemon=True,
    )
    t.start()

    return jsonify({"job_id": job_id})


@app.route("/auto_search/status/<job_id>")
@login_required
def auto_search_status(job_id):
    """Возвращает текущий статус задачи поиска и найденные компании."""
    from flask import jsonify

    job = _search_jobs.get(job_id)
    if not job:
        return jsonify({"status": "not_found"})

    if job["status"] == "running":
        try:
            started_at = job.get("started_at")
            with get_db_session() as s:
                q = s.query(Organization).order_by(Organization.created_at.desc())
                if started_at:
                    q = q.filter(Organization.created_at >= started_at)
                recent = q.limit(200).all()
                live = [
                    {"id": o.id, "name": o.name, "email": o.email or "",
                     "phone": o.phone or "", "website": o.website or "",
                     "city": o.city or "", "type": o.type or "commercial"}
                    for o in recent
                ]
            return jsonify({"status": "running", "found": len(live), "results": live})
        except Exception:
            pass

    return jsonify(job)


# ==================== Коммерческие предложения ====================

@app.route("/proposals")
@login_required
def proposals():
    """Список коммерческих предложений"""
    with get_db_session() as s:
        status_filter = request.args.get("status", "")
        search = request.args.get("search", "")

        query = s.query(Proposal).join(Organization)
        if status_filter:
            query = query.filter(Proposal.status == status_filter)
        if search:
            query = query.filter(Organization.name.contains(search))

        props = query.order_by(Proposal.created_at.desc()).limit(300).all()

        total = s.query(Proposal).count()
        draft = s.query(Proposal).filter_by(status="draft").count()
        sent = s.query(Proposal).filter_by(status="sent").count()
        no_kp = s.query(Organization).filter(
            Organization.email.isnot(None),
            ~Organization.id.in_(s.query(Proposal.organization_id))
        ).count()

        return render_template("proposals.html",
                               proposals=props,
                               stats={"total": total, "draft": draft, "sent": sent, "no_kp": no_kp})


@app.route("/proposals/<int:proposal_id>")
@login_required
def proposal_view(proposal_id):
    """Просмотр КП"""
    with get_db_session() as s:
        proposal = s.query(Proposal).get(proposal_id)
        if not proposal:
            flash("КП не найдено", "error")
            return redirect(url_for("proposals"))
        return render_template("proposal_view.html", proposal=proposal)


@app.route("/proposals/<int:proposal_id>/send", methods=["POST"])
@login_required
def proposal_send(proposal_id):
    """Отправить КП по email"""
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    from email.header import Header
    from email.utils import formataddr, make_msgid, formatdate
    from mailer.smtp_sender import _save_to_sent

    with get_db_session() as s:
        proposal = s.query(Proposal).get(proposal_id)
        if not proposal:
            flash("КП не найдено", "error")
            return redirect(url_for("proposals"))

        org = proposal.organization
        if not org.email:
            flash("У компании нет email", "error")
            return redirect(url_for("proposals"))

        if settings.disable_sending or settings.dry_run:
            proposal.status = "sent"
            proposal.sent_at = datetime.utcnow()
            s.commit()
            flash(f"[DRY RUN] КП помечено как отправленное для {org.email}", "info")
            return redirect(url_for("proposals"))

        subject = f"Коммерческое предложение от {settings.my_company} для {org.name}"
        domain = settings.from_email.split("@")[-1]

        msg = MIMEMultipart("alternative")
        msg["Message-ID"] = make_msgid(domain=domain)
        msg["Date"] = formatdate(localtime=True)
        msg["Subject"] = Header(subject, "utf-8")
        msg["From"] = formataddr((str(Header(settings.my_company, "utf-8")), settings.from_email))
        msg["To"] = org.email
        msg["Reply-To"] = settings.from_email

        msg.attach(MIMEText(proposal.html_content, "html", "utf-8"))

        try:
            if settings.smtp_use_ssl:
                server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port)
            else:
                server = smtplib.SMTP(settings.smtp_host, settings.smtp_port)
                if settings.smtp_use_tls:
                    server.starttls()

            server.login(settings.smtp_user, settings.smtp_password)
            msg_bytes = msg.as_bytes()
            server.sendmail(settings.from_email, [org.email], msg_bytes)
            server.quit()

            _save_to_sent(msg_bytes)

            proposal.status = "sent"
            proposal.sent_at = datetime.utcnow()

            log = EmailLog(organization_id=org.id, send_type="kp", result="success")
            s.add(log)
            s.commit()

            flash(f"КП успешно отправлено на {org.email}", "success")
        except Exception as e:
            log = EmailLog(organization_id=org.id, send_type="kp", result="failed", error_message=str(e))
            s.add(log)
            s.commit()
            flash(f"Ошибка отправки: {e}", "error")

    return redirect(url_for("proposals"))


@app.route("/proposals/<int:proposal_id>/delete", methods=["POST"])
@login_required
def proposal_delete(proposal_id):
    """Удалить КП"""
    with get_db_session() as s:
        proposal = s.query(Proposal).get(proposal_id)
        if proposal:
            s.delete(proposal)
            s.commit()
            flash("КП удалено", "success")
    return redirect(url_for("proposals"))


@app.route("/proposals/generate_bulk", methods=["POST"])
@login_required
def generate_proposals_bulk():
    """Создать КП для всех организаций с email без КП"""
    with get_db_session() as s:
        existing_ids = {r[0] for r in s.query(Proposal.organization_id).all()}
        q = s.query(Organization).filter(
            Organization.email.isnot(None),
            Organization.do_not_contact == False,
        )
        if existing_ids:
            q = q.filter(~Organization.id.in_(existing_ids))
        orgs = q.limit(200).all()

        count = 0
        for org in orgs:
            org_data = {
                "name": org.name,
                "city": org.city,
                "region": org.region,
                "industry_name": org.industry.name if org.industry else "",
            }
            html = generate_proposal_html(org_data)
            proposal = Proposal(organization_id=org.id, html_content=html, status="draft")
            s.add(proposal)
            count += 1

        s.commit()
        flash(f"Создано {count} коммерческих предложений", "success")

    return redirect(url_for("proposals"))


@app.route("/organizations/<int:org_id>/generate_kp", methods=["POST"])
@login_required
def generate_kp_for_org(org_id):
    """Создать КП для конкретной организации"""
    with get_db_session() as s:
        org = s.query(Organization).get(org_id)
        if not org:
            flash("Организация не найдена", "error")
            return redirect(url_for("organizations"))

        existing = s.query(Proposal).filter_by(organization_id=org_id).first()
        if existing:
            flash(f"КП для {org.name} уже существует", "info")
            return redirect(url_for("proposal_view", proposal_id=existing.id))

        org_data = {
            "name": org.name,
            "city": org.city,
            "region": org.region,
            "industry_name": org.industry.name if org.industry else "",
        }
        html = generate_proposal_html(org_data)
        proposal = Proposal(organization_id=org.id, html_content=html, status="draft")
        s.add(proposal)
        s.commit()
        flash(f"КП для {org.name} создано", "success")
        return redirect(url_for("proposal_view", proposal_id=proposal.id))


# ==================== CRM Воронка ====================

@app.route("/crm")
@login_required
def crm():
    """CRM-воронка: компании по стадиям рассылки"""
    with get_db_session() as s:
        # Cutoffs для определения готовности к следующему этапу
        cutoff7  = datetime.utcnow() - timedelta(days=7)
        cutoff30 = datetime.utcnow() - timedelta(days=30)

        # Город из переключателя в шапке
        active_city_f = session.get("active_city", "")
        def _cq(q):
            if active_city_f:
                return q.filter(Organization.city.ilike(f"%{active_city_f}%"))
            return q

        # Counts per stage
        cnt_new    = _cq(s.query(Organization).filter(Organization.status == "not_contacted")).count()
        cnt_sent1  = _cq(s.query(Organization).filter(Organization.status == "first_sent")).count()
        cnt_fu7    = _cq(s.query(Organization).filter(Organization.status == "followup_7_sent")).count()
        cnt_fu30   = _cq(s.query(Organization).filter(Organization.status == "followup_30_sent")).count()

        # Pending (eligible for next action)
        pending_first = _cq(s.query(Organization).filter(
            Organization.do_not_contact == False,
            Organization.email.isnot(None),
            Organization.status == "not_contacted"
        )).count()
        pending_followup7 = _cq(s.query(Organization).filter(
            Organization.do_not_contact == False,
            Organization.email.isnot(None),
            Organization.status == "first_sent",
            Organization.updated_at <= cutoff7
        )).count()
        pending_followup30 = _cq(s.query(Organization).filter(
            Organization.do_not_contact == False,
            Organization.email.isnot(None),
            Organization.status == "followup_7_sent",
            Organization.updated_at <= cutoff30
        )).count()

        # Top orgs per stage (max 25 each)
        def get_stage(status, limit=25):
            return _cq(s.query(Organization).filter(
                Organization.status == status
            )).order_by(Organization.updated_at.desc()).limit(limit).all()

        stage_new   = get_stage("not_contacted")
        stage_sent1 = get_stage("first_sent")
        stage_fu7   = get_stage("followup_7_sent")
        stage_fu30  = get_stage("followup_30_sent")

        # DNC count
        dnc_count = _cq(s.query(Organization).filter(
            Organization.do_not_contact == True
        )).count()

        return render_template("crm.html",
            cnt_new=cnt_new, cnt_sent1=cnt_sent1,
            cnt_fu7=cnt_fu7, cnt_fu30=cnt_fu30,
            pending_first=pending_first,
            pending_followup7=pending_followup7,
            pending_followup30=pending_followup30,
            stage_new=stage_new,
            stage_sent1=stage_sent1,
            stage_fu7=stage_fu7,
            stage_fu30=stage_fu30,
            dnc_count=dnc_count,
            settings=settings,
        )


# ==================== Сброс шаблонов ====================

@app.route("/templates/reset_defaults", methods=["POST"])
@login_required
def reset_templates():
    """Сбросить шаблоны писем к дефолтным (ремонт техники)"""
    from database import reset_email_templates
    with get_db_session() as s:
        reset_email_templates(s)
    flash("Шаблоны обновлены под тему ремонта техники", "success")
    return redirect(url_for("templates"))


# ==================== Запуск ====================

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
