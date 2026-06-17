"""
Инициализация базы данных.
"""
from sqlalchemy.orm import sessionmaker
from sqlalchemy import create_engine
import os
from config import settings
from models import Base


def get_engine():
    """Получить SQLAlchemy engine"""
    os.makedirs(os.path.dirname(settings.db_path), exist_ok=True)
    engine = create_engine(
        f"sqlite:///{settings.db_path}",
        connect_args={"check_same_thread": False},
        echo=False
    )
    return engine


# ─── Шаблоны писем ТехноРестарт ───────────────────────────────────────────────
# Переменные которые бот подставляет автоматически:
#   [Название компании]  → реальное название из базы
#   [Город]              → город компании
#   [Моё имя]            → из настроек (.env)
#   [Моя должность]      → из настроек
#   [Телефон]            → из настроек
#   [Сайт]               → из настроек
#   [Ссылка отписки]     → автоматически

# Внутренние коды переменных (используются в движке):
# {org_name} {city} {my_name} {my_position} {my_phone} {my_site} {unsubscribe_link}

EMAIL_TEMPLATES = {
    "initial": {
        "subject": "Ремонт телефонов и ноутбуков для сотрудников — ТехноРестарт",
        "body_html": """\
<div style="font-family:Arial,sans-serif;max-width:580px;margin:0 auto;color:#222;line-height:1.7;font-size:15px">

<p>Добрый день!</p>

<p>Меня зовут <strong>{my_name}</strong>, я представляю <strong>ТехноРестарт</strong> — сеть сервисных центров по ремонту техники в {city}.</p>

<p>Пишу, потому что у сотрудников любой компании регулярно ломаются телефоны, ноутбуки и другие гаджеты. Обычно это решается долго и дорого — мастер едет несколько дней, а работа стоит.</p>

<p>Мы предлагаем <strong>{org_name}</strong> корпоративное обслуживание:</p>

<ul style="padding-left:20px;margin:10px 0">
  <li><strong>Смартфоны и планшеты</strong> — разбитый экран, не заряжается, не включается. Ремонт в день обращения.</li>
  <li><strong>Ноутбуки</strong> — медленно работает, не включается, залили. Диагностика бесплатно.</li>
  <li><strong>Умные часы и наушники</strong> — Apple Watch, AirPods, Galaxy Buds и другие.</li>
  <li><strong>Забор и доставка</strong> — приедем в офис, заберём и привезём готовое.</li>
</ul>

<p><strong>Гарантия 3 месяца</strong> на все виды ремонта. Официальный договор и документы для бухгалтерии.</p>

<p>Если интересно — ответьте на это письмо или позвоните, всё обсудим за 5 минут.</p>

<p>С уважением,<br>
<strong>{my_name}</strong><br>
{my_position}, ТехноРестарт<br>
📞 {my_phone}<br>
🌐 {my_site}</p>

<p style="font-size:12px;color:#aaa;margin-top:30px;border-top:1px solid #eee;padding-top:10px">
Вы получили это письмо как представитель организации.<br>
<a href="{unsubscribe_link}" style="color:#aaa">Отписаться от рассылки</a>
</p>

</div>
""",
    },

    "followup_7": {
        "subject": "Напоминаю о себе — ТехноРестарт",
        "body_html": """\
<div style="font-family:Arial,sans-serif;max-width:580px;margin:0 auto;color:#222;line-height:1.7;font-size:15px">

<p>Добрый день!</p>

<p>Неделю назад я писал в <strong>{org_name}</strong> насчёт ремонта телефонов и ноутбуков для сотрудников. Письмо могло потеряться — напоминаю о себе.</p>

<p>Если сейчас у кого-то из команды:</p>
<ul style="padding-left:20px;margin:10px 0">
  <li>разбит экран телефона</li>
  <li>ноутбук тормозит или не включается</li>
  <li>телефон не держит заряд</li>
  <li>сломались наушники или умные часы</li>
</ul>

<p>— мы готовы помочь быстро. <strong>Заберём технику из вашего офиса и привезём готовую.</strong></p>

<p>Для новых клиентов — <strong>бесплатная диагностика</strong> первого устройства.</p>

<p>Напишите или позвоните — всё решим оперативно.</p>

<p>С уважением,<br>
<strong>{my_name}</strong>, ТехноРестарт<br>
📞 {my_phone}<br>
🌐 {my_site}</p>

<p style="font-size:12px;color:#aaa;margin-top:30px;border-top:1px solid #eee;padding-top:10px">
<a href="{unsubscribe_link}" style="color:#aaa">Отписаться от рассылки</a>
</p>

</div>
""",
    },

    "followup_30": {
        "subject": "Последнее письмо — сохраните контакты на будущее",
        "body_html": """\
<div style="font-family:Arial,sans-serif;max-width:580px;margin:0 auto;color:#222;line-height:1.7;font-size:15px">

<p>Добрый день!</p>

<p>Это моё последнее письмо для <strong>{org_name}</strong>. Если тема сейчас неактуальна — всё понимаю, больше не пишу.</p>

<p>Но когда у кого-то из сотрудников сломается телефон, ноутбук или планшет — сохраните наши контакты:</p>

<div style="background:#f5f5f5;border-radius:8px;padding:16px 20px;margin:16px 0">
  <strong>ТехноРестарт</strong> — сеть сервисных центров<br>
  📍 {city}<br>
  📞 <strong>{my_phone}</strong><br>
  🌐 <strong>{my_site}</strong><br>
  <br>
  Смартфоны, планшеты, ноутбуки, умные часы, наушники<br>
  Ремонт в день обращения · Гарантия 3 месяца · Забор и доставка
</div>

<p>Удачи и пусть техника не подводит! 🙂</p>

<p>С уважением,<br>
<strong>{my_name}</strong><br>
{my_position}, ТехноРестарт</p>

<p style="font-size:12px;color:#aaa;margin-top:30px;border-top:1px solid #eee;padding-top:10px">
<a href="{unsubscribe_link}" style="color:#aaa">Отписаться от рассылки</a>
</p>

</div>
""",
    },
}


def init_db():
    """Инициализировать базу данных"""
    engine = get_engine()
    os.makedirs(os.path.dirname(settings.db_path), exist_ok=True)
    Base.metadata.create_all(engine)

    Session = sessionmaker(bind=engine)
    session = Session()

    from models import Industry

    _upsert_templates(session)

    industries = [
        "Медицина", "Образование", "Производство", "Строительство",
        "Торговля", "Услуги", "Транспорт", "IT и телеком",
        "Финансы и право", "Общепит", "Недвижимость", "Другое",
    ]
    for ind in industries:
        if not session.query(Industry).filter_by(name=ind).first():
            session.add(Industry(name=ind))

    session.commit()
    session.close()
    print("OK: База данных инициализирована")


def reset_email_templates(session):
    """Сбросить шаблоны писем к дефолтным"""
    _upsert_templates(session)
    session.commit()


def _upsert_templates(session):
    """Создать или обновить шаблоны писем"""
    from models import EmailTemplate
    for name, data in EMAIL_TEMPLATES.items():
        tmpl = session.query(EmailTemplate).filter_by(name=name).first()
        if tmpl:
            tmpl.subject = data["subject"]
            tmpl.body_html = data["body_html"]
        else:
            session.add(EmailTemplate(
                name=name,
                subject=data["subject"],
                body_html=data["body_html"],
            ))
