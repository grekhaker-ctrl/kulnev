"""
Генератор коммерческих предложений ТехноРестарт.
Персонализирует КП под отрасль клиента — объясняет, почему именно этой
компании выгодно корпоративное обслуживание техники сотрудников.
"""
from datetime import datetime
from typing import Optional
from config import settings


# Контент по типам клиентов: их боли и решения ТехноРестарт
INDUSTRY_CONTENT = {
    "medical": {
        "label": "Медицина и здравоохранение",
        "icon": "🏥",
        "intro": "Медицинский персонал постоянно пользуется смартфонами и планшетами для связи, доступа к МИС и мессенджерам. Корпоративный ремонт устройств — это уверенность в том, что техника не подведёт в нужный момент",
        "pain_points": [
            "Разбитый экран смартфона у врача — невозможность принять звонок или записать пациента",
            "Планшет для обходов не включается — потеря доступа к электронным историям болезней",
            "Смартфон не держит заряд — сотрудник недоступен в течение рабочего дня",
            "Корпоративный iPhone или Samsung сломался — нет времени везти в официальный сервис",
        ],
        "services": [
            ("Ремонт смартфонов и планшетов", "Apple, Samsung, Huawei, Xiaomi — ремонт в день обращения. Замена экрана, аккумулятора, разъёма. Официальные запчасти."),
            ("Ремонт ноутбуков", "MacBook, HP, Dell, Lenovo — диагностика бесплатно, ремонт с гарантией 3 месяца."),
            ("Забор и доставка", "Забираем технику из клиники или больницы, привозим отремонтированную. Без отрыва от работы персонала."),
            ("Корпоративный договор", "Приоритетная очередь, фиксированные цены, персональный менеджер. Один звонок — и проблема решена."),
        ],
        "case": "Медицинский центр (28 сотрудников): корпоративный договор на обслуживание смартфонов — среднее время ремонта сократилось с 5 дней до 6 часов.",
    },
    "education": {
        "label": "Образование",
        "icon": "🎓",
        "intro": "Преподаватели и сотрудники учебных заведений активно используют ноутбуки и смартфоны в работе. Быстрый корпоративный ремонт — это непрерывность учебного процесса",
        "pain_points": [
            "Ноутбук преподавателя сломался перед занятием — урок срывается",
            "Планшет для дистанционного обучения не включается",
            "Смартфон администратора не работает — нет связи с родителями и сотрудниками",
            "Нет времени ехать в сервис — кто-то должен оставаться на рабочем месте",
        ],
        "services": [
            ("Ремонт ноутбуков", "Не включается, разбит экран, не заряжается — ремонт за 1 день. Все бренды."),
            ("Ремонт смартфонов и планшетов", "Замена экрана, аккумулятора, корпуса. Apple, Samsung и другие. Гарантия 3 месяца."),
            ("Выездной сервис", "Приедем в учебное заведение, заберём технику и привезём готовую."),
            ("Корпоративные условия", "Скидки от 10%, единый счёт, закрывающие документы для бухгалтерии."),
        ],
        "case": "Частная школа (45 сотрудников): корпоративный ремонт 12 ноутбуков за учебный год — все устройства отремонтированы без остановки учебного процесса.",
    },
    "trade": {
        "label": "Торговля и ритейл",
        "icon": "🛒",
        "intro": "Смартфоны менеджеров по продажам и торгового персонала — это инструмент связи с клиентами и партнёрами. Сломанный телефон = пропущенные сделки",
        "pain_points": [
            "Менеджер по продажам без смартфона — потерянные звонки и сделки",
            "Планшет для демонстрации каталога упал и разбился — встреча с клиентом под угрозой",
            "Корпоративный телефон не держит заряд — сотрудник недоступен в рабочее время",
            "Ноутбук для выставок и презентаций вышел из строя",
        ],
        "services": [
            ("Срочный ремонт смартфонов", "Разбитый экран, не включается, не держит заряд — ремонт в день обращения."),
            ("Ремонт ноутбуков и планшетов", "Для презентаций, выездной торговли, склада. Диагностика бесплатно."),
            ("Замена экранов Apple и Samsung", "Оригинальные или высококачественные комплектующие. Гарантия 3 месяца."),
            ("Корпоративный договор", "Скидки для юридических лиц, приоритет, единые закрывающие документы."),
        ],
        "case": "Оптовая компания: ремонт 8 корпоративных iPhone за квартал по корпоративным ценам — экономия 25% по сравнению с розничными сервисами.",
    },
    "services": {
        "label": "Сфера услуг",
        "icon": "💼",
        "intro": "Сотрудники сервисных компаний постоянно на связи — смартфон и ноутбук это их главные рабочие инструменты. Мы берём на себя заботу о технике вашей команды",
        "pain_points": [
            "Менеджер на выезде без рабочего смартфона — клиент не может дозвониться",
            "Разбитый экран ноутбука на встрече с клиентом — непрофессиональное впечатление",
            "Смартфон бухгалтера сломался в отчётный период — срыв дедлайна",
            "Каждый раз искать новый сервис — лотерея с качеством и сроками",
        ],
        "services": [
            ("Ремонт смартфонов любых брендов", "Apple, Samsung, Xiaomi, Huawei — ремонт в день обращения. Замена экрана за 30 минут."),
            ("Ремонт ноутбуков и MacBook", "Не включается, медленно работает, разбит экран — диагностика бесплатно."),
            ("Умные часы и наушники", "Apple Watch, Galaxy Watch, AirPods — замена аккумулятора, экрана, корпуса."),
            ("Корпоративное обслуживание", "Договор на обслуживание техники всех сотрудников. Забор и доставка. Фиксированные цены."),
        ],
        "case": "Консалтинговая компания (18 сотрудников): все ремонты через ТехноРестарт — среднее время без устройства сократилось с 4 дней до 8 часов.",
    },
    "construction": {
        "label": "Строительство и проектирование",
        "icon": "🏗️",
        "intro": "На стройке и в проектном бюро смартфоны и ноутбуки — это связь, фотофиксация, согласование. Поломка техники на объекте особенно критична",
        "pain_points": [
            "Смартфон прораба разбился на объекте — нет связи с командой и заказчиком",
            "Ноутбук со сметами не включается перед согласованием",
            "Планшет для чертежей упал — треснул экран, файлы недоступны",
            "Везти технику в сервис некогда, а доверять незнакомым мастерам страшно",
        ],
        "services": [
            ("Ремонт смартфонов с выездом или забором", "Приедем, заберём сломанный смартфон и привезём отремонтированный на объект или в офис."),
            ("Ремонт ноутбуков", "Ускорение, замена HDD на SSD, ремонт после падения. Все бренды."),
            ("Ремонт планшетов", "Замена экрана, аккумулятора. iPad, Samsung Tab, Lenovo — в день обращения."),
            ("Корпоративные условия", "Единый счёт на все устройства, закрывающие документы, скидки от 10%."),
        ],
        "case": "Строительная компания: корпоративный ремонт 6 смартфонов и 3 ноутбуков за год — все устройства отремонтированы без потери данных и с гарантией.",
    },
    "production": {
        "label": "Производство",
        "icon": "🏭",
        "intro": "Смартфоны и ноутбуки мастеров, технологов и менеджеров производства — это оперативная связь и доступ к данным. Мы обеспечиваем их быстрый ремонт",
        "pain_points": [
            "Смартфон технолога не работает — нет оперативной связи на производстве",
            "Ноутбук с технической документацией вышел из строя",
            "Планшет для контроля качества разбился при падении",
            "Нет корпоративного сервиса — каждый сотрудник ищет ремонт самостоятельно",
        ],
        "services": [
            ("Корпоративный ремонт смартфонов", "Apple, Samsung, Huawei, Xiaomi — ремонт в день обращения. Забор с производства."),
            ("Ремонт ноутбуков и планшетов", "Диагностика бесплатно. Ремонт после падений, залива, механических повреждений."),
            ("Замена аккумуляторов", "Смартфоны и ноутбуки не держат заряд — замена аккумулятора с гарантией 6 месяцев."),
            ("Договор для юридических лиц", "Единый счёт, закрывающие документы, приоритетный ремонт, фиксированные цены."),
        ],
        "case": "Производственное предприятие (32 сотрудника): договор на обслуживание — ремонт устройств в 2 раза быстрее, экономия 20% на запчастях.",
    },
    "transport": {
        "label": "Транспорт и логистика",
        "icon": "🚛",
        "intro": "Водители и диспетчеры полностью зависят от работающих смартфонов — это навигация, связь, ЭДО и маршрутные задания. Сломанный телефон = простой",
        "pain_points": [
            "Смартфон водителя не работает — нет навигации и связи с диспетчером",
            "Телефон диспетчера сломался — нарушена координация всего транспорта",
            "Корпоративные устройства часто падают и разбивают экраны",
            "Нет единого сервиса — каждый водитель чинит телефон где придётся",
        ],
        "services": [
            ("Срочный ремонт смартфонов", "Разбитый экран, не включается — ремонт в день обращения. Все модели."),
            ("Замена стекла и экрана", "Samsung, Xiaomi, Huawei — чаще всего нужна именно замена экрана. За 30–60 минут."),
            ("Корпоративный выезд", "Заберём технику у водителей или в диспетчерской, отремонтируем и вернём."),
            ("Договор для компании", "Единые корпоративные цены, счёт-фактура и акты для бухгалтерии."),
        ],
        "case": "Транспортная компания (15 водителей): договор на ремонт корпоративных смартфонов — среднее время ремонта 4 часа, ни одного простоя из-за отсутствия телефона.",
    },
    "it": {
        "label": "IT и технологии",
        "icon": "💻",
        "intro": "Даже ИТ-специалисты выбирают профессиональный сервис для ремонта своих MacBook, iPhone и гаджетов — это быстрее и надёжнее, чем делать самому",
        "pain_points": [
            "MacBook разработчика не включается — день потерян, дедлайн срывается",
            "iPhone сломался — потеря двухфакторной аутентификации и рабочих чатов",
            "AirPods или Galaxy Buds перестали работать — неудобно на созвонах",
            "Apple Watch не заряжается — нет уведомлений в рабочее время",
        ],
        "services": [
            ("Ремонт MacBook и ноутбуков", "Любой ремонт: материнская плата, дисплей, клавиатура, Touch ID, батарея."),
            ("Ремонт iPhone и смартфонов", "Замена экрана, батареи, корпуса. Оригинальные запчасти. Гарантия 3 месяца."),
            ("Ремонт Apple Watch и Galaxy Watch", "Замена экрана, аккумулятора, ремешков и корпуса."),
            ("Ремонт наушников и аксессуаров", "AirPods, Galaxy Buds, Sony WH — замена аккумулятора, корпуса, кейса."),
        ],
        "case": "IT-компания (22 сотрудника): корпоративный ремонт MacBook и iPhone — всё через ТехноРестарт с единым счётом и гарантией.",
    },
    "other": {
        "label": "Бизнес",
        "icon": "📱",
        "intro": "Смартфоны и гаджеты ваших сотрудников — это рабочие инструменты. ТехноРестарт берёт на себя их обслуживание, чтобы вы не отвлекались от бизнеса",
        "pain_points": [
            "Сломанный смартфон сотрудника = потеря связи с клиентами и коллегами",
            "Поиск надёжного сервиса отнимает время и нервы",
            "Нет гарантии качества у незнакомых мастеров",
            "Разные цены и сроки каждый раз — непредсказуемые расходы",
        ],
        "services": [
            ("Ремонт смартфонов и планшетов", "Apple, Samsung, Huawei, Xiaomi — ремонт в день обращения. Замена экрана от 30 минут."),
            ("Ремонт ноутбуков", "Диагностика бесплатно при ремонте. Гарантия 3 месяца. Все бренды."),
            ("Умные устройства", "Apple Watch, Galaxy Watch, AirPods, Galaxy Buds, Dyson, дроны — ремонтируем всё."),
            ("Корпоративный договор", "Приоритет, фиксированные цены, забор и доставка, закрывающие документы."),
        ],
        "case": "Компания 15 сотрудников: корпоративный договор — единое место для ремонта всей техники, скидка 10%, документы для бухгалтерии.",
    },
}


def _get_industry_content(industry_name: Optional[str]) -> dict:
    """Подобрать контент по отрасли клиента"""
    if not industry_name:
        return INDUSTRY_CONTENT["other"]
    name_lower = industry_name.lower()
    mapping = {
        "медицин": "medical", "клиника": "medical", "стоматол": "medical", "аптека": "medical",
        "образован": "education", "школа": "education", "детский сад": "education", "учебн": "education",
        "торговл": "trade", "магазин": "trade", "рознич": "trade", "супермаркет": "trade",
        "строительств": "construction", "проектн": "construction", "архитект": "construction",
        "производств": "production", "завод": "production", "фабрика": "production",
        "транспорт": "transport", "логистик": "transport", "склад": "transport", "перевозк": "transport",
        "it": "it", "разработк": "it", "программ": "it", "веб": "it", "диджитал": "it",
    }
    for keyword, key in mapping.items():
        if keyword in name_lower:
            return INDUSTRY_CONTENT[key]
    for key in INDUSTRY_CONTENT:
        if key in name_lower:
            return INDUSTRY_CONTENT[key]
    return INDUSTRY_CONTENT["other"]


def generate_proposal_html(org_data: dict) -> str:
    """
    Генерация HTML коммерческого предложения под ремонт техники.

    Args:
        org_data: name, city, region, industry_name (опционально)

    Returns:
        Полный HTML-документ
    """
    org_name = org_data.get("name", "Уважаемые партнёры")
    org_city = org_data.get("city", "")
    industry_name = org_data.get("industry_name", "")
    content = _get_industry_content(industry_name)

    my_company = settings.my_company or "СервисПлюс"
    my_name = settings.my_name or "Менеджер"
    my_position = settings.my_position or "Менеджер по работе с клиентами"
    my_phone = settings.my_phone or ""
    my_site = settings.my_site or ""

    city_phrase = f", {org_city}" if org_city else ""
    date_str = datetime.now().strftime("%d.%m.%Y")

    pain_points_html = "\n".join(f"<li>{p}</li>" for p in content["pain_points"])

    services_html = ""
    for title, desc in content["services"]:
        services_html += f"""
        <div class="svc-card">
          <div class="svc-icon">⚙️</div>
          <div>
            <div class="svc-title">{title}</div>
            <div class="svc-desc">{desc}</div>
          </div>
        </div>"""

    phone_btn = f'<a href="tel:{my_phone}" class="cta-btn">📞 Позвонить: {my_phone}</a>' if my_phone else '<div class="cta-btn" style="cursor:default">Свяжитесь с нами</div>'
    contact_lines = []
    if my_phone:
        contact_lines.append(f"📞 {my_phone}")
    if my_site:
        contact_lines.append(f'🌐 <a href="{my_site}" style="color:#7b8cde">{my_site}</a>')

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>КП — {my_company} для {org_name}</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:'Segoe UI',Arial,sans-serif;color:#222;background:#f0f4fb}}
.wrap{{max-width:800px;margin:0 auto;background:#fff}}

/* HEADER */
.hdr{{background:linear-gradient(135deg,#1e3a8a 0%,#3b82f6 100%);color:#fff;padding:48px 52px 40px}}
.hdr-logo{{font-size:13px;font-weight:700;letter-spacing:2px;text-transform:uppercase;opacity:.8;margin-bottom:6px}}
.hdr-company{{font-size:30px;font-weight:800;margin-bottom:28px}}
.hdr h1{{font-size:26px;font-weight:700;line-height:1.3;margin-bottom:10px}}
.hdr-sub{{font-size:15px;opacity:.85}}
.hdr-date{{font-size:12px;opacity:.6;margin-top:20px}}

/* BAND */
.band{{display:flex;align-items:center;gap:14px;background:#eff6ff;padding:18px 52px;border-bottom:3px solid #3b82f6}}
.band-icon{{font-size:32px}}
.band-label{{font-size:12px;color:#1e40af;font-weight:700;text-transform:uppercase;letter-spacing:1px}}
.band-name{{font-size:15px;font-weight:600;color:#1e293b}}

/* SECTIONS */
.sec{{padding:36px 52px}}
.sec-title{{font-size:20px;font-weight:700;color:#1e3a8a;margin-bottom:18px;padding-bottom:10px;border-bottom:2px solid #dbeafe}}
.intro{{font-size:15px;line-height:1.75;color:#374151}}
.intro strong{{color:#1e3a8a}}

/* PAINS */
.pain{{background:#fffbeb;border-left:4px solid #f59e0b;border-radius:0 10px 10px 0;padding:20px 24px;margin-top:20px}}
.pain-hdr{{font-weight:700;color:#92400e;margin-bottom:10px;font-size:14px}}
.pain ul{{padding-left:18px}}
.pain li{{margin-bottom:7px;color:#555;font-size:14px;line-height:1.5}}

/* SERVICES */
.svc-grid{{display:flex;flex-direction:column;gap:12px;margin-top:4px}}
.svc-card{{display:flex;gap:14px;align-items:flex-start;background:#f8faff;border:1px solid #dbeafe;border-radius:12px;padding:18px 20px}}
.svc-icon{{font-size:22px;margin-top:2px;flex-shrink:0}}
.svc-title{{font-size:15px;font-weight:700;color:#1e3a8a;margin-bottom:4px}}
.svc-desc{{font-size:13px;color:#555;line-height:1.55}}

/* BENEFITS */
.bens{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:4px}}
.ben{{text-align:center;padding:18px 12px;background:#f8faff;border:1px solid #dbeafe;border-radius:12px}}
.ben-icon{{font-size:28px;margin-bottom:8px}}
.ben-title{{font-size:13px;font-weight:700;color:#1e3a8a;margin-bottom:5px}}
.ben-text{{font-size:12px;color:#666;line-height:1.5}}

/* CASE */
.case-box{{background:#f0fdf4;border:1px solid #bbf7d0;border-radius:12px;padding:20px 24px;margin-top:4px}}
.case-label{{font-size:12px;font-weight:700;color:#15803d;text-transform:uppercase;letter-spacing:1px;margin-bottom:8px}}
.case-text{{font-size:14px;color:#166534;line-height:1.6;font-style:italic}}

/* CTA */
.cta{{background:linear-gradient(135deg,#1e3a8a 0%,#3b82f6 100%);color:#fff;padding:44px 52px;text-align:center}}
.cta h2{{font-size:24px;font-weight:700;margin-bottom:12px}}
.cta p{{font-size:15px;opacity:.9;margin-bottom:28px;line-height:1.6}}
.cta-btn{{display:inline-block;background:#fff;color:#1e3a8a;font-weight:700;font-size:16px;padding:14px 36px;border-radius:50px;text-decoration:none;box-shadow:0 4px 16px rgba(0,0,0,.2)}}

/* FOOTER */
.ftr{{background:#0f172a;color:#94a3b8;padding:30px 52px}}
.ftr-name{{font-size:17px;font-weight:700;color:#fff;margin-bottom:4px}}
.ftr-pos{{font-size:13px;opacity:.7;margin-bottom:14px}}
.ftr-contacts{{font-size:14px;line-height:2}}
.ftr-contacts a{{color:#60a5fa;text-decoration:none}}
.ftr-copy{{margin-top:18px;font-size:11px;opacity:.4;border-top:1px solid #1e293b;padding-top:14px}}

@media(max-width:620px){{
  .hdr,.sec,.cta,.ftr,.band{{padding-left:20px;padding-right:20px}}
  .bens{{grid-template-columns:1fr 1fr}}
}}
</style>
</head>
<body>
<div class="wrap">

<div class="hdr">
  <div class="hdr-logo">Коммерческое предложение</div>
  <div class="hdr-company">⚙️ {my_company}</div>
  <h1>Корпоративный ремонт смартфонов,<br>ноутбуков и гаджетов</h1>
  <div class="hdr-sub">Специальное предложение для {org_name}{city_phrase}</div>
  <div class="hdr-date">Дата подготовки: {date_str}</div>
</div>

<div class="band">
  <div class="band-icon">{content['icon']}</div>
  <div>
    <div class="band-label">Специализация для отрасли</div>
    <div class="band-name">{content['label']}</div>
  </div>
</div>

<div class="sec">
  <div class="sec-title">О нашем предложении</div>
  <div class="intro">
    <p>Уважаемые коллеги из <strong>{org_name}</strong>!</p><br>
    <p><strong>{my_company}</strong> — сеть сервисных центров по ремонту смартфонов, ноутбуков,
    планшетов, умных часов, наушников и другой техники в Воронеже.
    {content['intro']}.</p>
  </div>
  <div class="pain">
    <div class="pain-hdr">⚡ Типичные проблемы в вашей сфере:</div>
    <ul>{pain_points_html}</ul>
  </div>
</div>

<div class="sec" style="background:#f8faff;border-top:1px solid #e0e7ff;border-bottom:1px solid #e0e7ff">
  <div class="sec-title">Что мы предлагаем</div>
  <div class="svc-grid">{services_html}</div>
</div>

<div class="sec">
  <div class="sec-title">Случай из практики</div>
  <div class="case-box">
    <div class="case-label">✅ Кейс</div>
    <div class="case-text">{content['case']}</div>
  </div>
</div>

<div class="sec" style="border-top:1px solid #e0e7ff">
  <div class="sec-title">Почему выбирают нас</div>
  <div class="bens">
    <div class="ben"><div class="ben-icon">⚡</div><div class="ben-title">Ремонт в день</div><div class="ben-text">Смартфоны и планшеты — ремонт в день обращения. Экран за 30–60 минут</div></div>
    <div class="ben"><div class="ben-icon">💰</div><div class="ben-title">Честная цена</div><div class="ben-text">Диагностика бесплатно. Цена называется до ремонта — никаких сюрпризов</div></div>
    <div class="ben"><div class="ben-icon">🛡️</div><div class="ben-title">Гарантия 3 мес.</div><div class="ben-text">На все виды ремонта. Запчасти от проверенных поставщиков</div></div>
    <div class="ben"><div class="ben-icon">📋</div><div class="ben-title">Документы</div><div class="ben-text">Официальный договор, счёт-фактура и акты выполненных работ</div></div>
    <div class="ben"><div class="ben-icon">🚗</div><div class="ben-title">Забор и доставка</div><div class="ben-text">Заберём сломанную технику из офиса и привезём готовую</div></div>
    <div class="ben"><div class="ben-icon">📱</div><div class="ben-title">Все бренды</div><div class="ben-text">Apple, Samsung, Huawei, Xiaomi, Sony, Dyson — ремонтируем всё</div></div>
  </div>
</div>

<div class="cta">
  <h2>Готовы к сотрудничеству?</h2>
  <p>Позвоните или напишите нам — обсудим ваши задачи<br>и подберём удобный формат работы</p>
  {phone_btn}
</div>

<div class="ftr">
  <div class="ftr-name">{my_name}</div>
  <div class="ftr-pos">{my_position} · {my_company}</div>
  <div class="ftr-contacts">{'<br>'.join(contact_lines)}</div>
  <div class="ftr-copy">{my_company} · КП подготовлено {date_str} · Действует 30 дней</div>
</div>

</div>
</body>
</html>"""
