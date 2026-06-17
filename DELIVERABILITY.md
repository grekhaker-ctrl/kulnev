# 📧 Deliverability: Настройка доставляемости писем

## Почему это важно

В 2026 году deliverability — это не просто "техническая настройка", а **ключевая метрика успеха** холодных рассылок. Даже лучший контент не сработает, если письмо попадёт в спам.

## Что реализовано в СервисПлюс

### 1. Базовые лимиты ✅
- Дневной лимит отправки (по умолчанию 50 писем/день)
- Разделение на initial/followup_7/followup_30
- Автоматический follow-up с задержкой 7/30 дней

### 2. Мониторинг метрик ✅
Система автоматически считает:
- **Bounce rate** — процент ошибок доставки (норма: <2%)
- **Unsubscribe rate** — процент отписок (норма: <0.5%)
- **Reply rate** — процент ответов (норма: 1-4%, топ: 4-8%)
- **Open rate** — процент открытий (норма: 20-30%, топ: 35-50%)

### 3. Готовность к inbox rotation 🚧
В БД заложены таблицы:
- `mailboxes` — несколько SMTP-аккаунтов для распределения нагрузки
- `deliverability_configs` — настройки SPF/DKIM/DMARC для каждого домена

---

## 🔧 Настройка для production

### Шаг 1: SPF/DKIM/DMARC

**SPF (Sender Policy Framework)** — разрешает вашему серверу отправлять письма от имени домена.

```txt
v=spf1 include:_spf.yandex.net ~all
```

**DKIM (DomainKeys Identified Mail)** — цифровая подпись для каждого письма.

```txt
yandex._domainkey.yourdomain.com.  IN  TXT  "v=DKIM1; k=rsa; p=MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQ..."
```

**DMARC (Domain-based Message Authentication, Reporting & Conformance)** — политика обработки неавторизованных писем.

```txt
_dmarc.yourdomain.com.  IN  TXT  "v=DMARC1; p=quarantine; rua=mailto:dmarc@yourdomain.com"
```

**Инструменты проверки:**
- [MXToolbox](https://mxtoolbox.com/)
- [Mail-Tester](https://www.mail-tester.com/)
- [Google Postmaster Tools](https://postmaster.google.com/)

### Шаг 2: Warm-up домена

Если домен новый, **не начинайте с больших объёмов**:

| День | Письма/день |
|------|-------------|
| 1-3  | 10-20       |
| 4-7  | 20-30       |
| 8-14 | 30-50       |
| 15+  | 50+         |

**Автоматический warm-up** (в планах):
- Модуль `warmup.py` будет постепенно увеличивать лимит
- Интеграция с сервисами типа [Lemwarm](https://lemwarm.com/) или [Mailflow](https://mailflow.io/)

### Шаг 3: Inbox Rotation

Для крупных кампаний (1000+ писем/месяц) используйте несколько доменов:

```
campaign1@yourdomain.com
campaign2@yourdomain2.com
campaign3@yourdomain3.com
```

**Распределение:**
- 33% на каждый домен
- Ротация при достижении лимита
- Мониторинг репутации каждого домена

---

## 📊 Метрики и бенчмарки (2026)

### По индустриям

| Индустрия | Open Rate | Reply Rate |
|-----------|-----------|------------|
| SaaS      | 28%       | 3.2%       |
| E-commerce| 24%       | 2.1%       |
| B2B Услуги| 31%       | 4.5%       |
| Консалтинг| 35%       | 5.2%       |

### По сегментам

| Сегмент | Cold Email | Warm Email |
|---------|------------|------------|
| CEO     | 1.5%       | 8-12%      |
| CTO     | 2.8%       | 6-10%      |
| Manager | 3.5%       | 4-8%       |
| HR      | 4.2%       | 5-9%       |

**Источник:** [Outreach.io Benchmarks 2026](https://outreach.io/resources/benchmarks)

---

## 🚨 Чек-лист перед запуском

### Технический
- [ ] SPF запис настроена
- [ ] DKIM ключ сгенерирован и добавлен в DNS
- [ ] DMARC политика установлена (p=quarantine или p=reject)
- [ ] PTR record (reverse DNS) соответствует домену
- [ ] SSL/T сертификат для SMTP активен

### Контентный
- [ ] Тема письма не содержит CAPS LOCK и spam-триггеров ("БЕСПЛАТНО", "АКЦИЯ", "100%")
- [ ] Текст письма < 200 слов (короткие письма лучше доставляются)
- [ ] Нет более 2 ссылок в письме
- [ ] Есть ссылка для отписки (ФЗ-38 compliance)
- [ ] Подпись с реальными контактами

### Репутационный
- [ ] Домен старше 3 месяцев (новые домены имеют худшую репутацию)
- [ ] Нет истории спам-жалоб
- [ ] Bounce rate < 2%
- [ ] Unsubscribe rate < 0.5%

---

## 🛠 Инструменты СервисПлюс

### Deliverability Dashboard

В админке (`/analytics`) отображаются:
- **Health Status** — общий статус (good/warning/bad)
- **Bounce Rate** — с подсказкой, если выше нормы
- **Reply Rate** — со сравнением с бенчмарками
- **Unsubscribe Rate** — с предупреждением при росте

### SPF/DKIM Checker (в планах)

```python
# scripts/check_deliverability.py
from mailer.deliverability import check_spf, check_dkim, check_dmarc

domain = "yourdomain.com"
spf_result = check_spf(domain)
dkim_result = check_dkim(domain)
dmarc_result = check_dmarc(domain)

print(f"SPF: {'✅' if spf_result['valid'] else '❌'}")
print(f"DKIM: {'✅' if dkim_result['valid'] else '❌'}")
print(f"DMARC: {'✅' if dmarc_result['valid'] else '❌'}")
```

### Email Verifier (в планах)

Интеграция с сервисами верификации email:
- [ZeroBounce](https://www.zerobounce.net/)
- [Hunter.io](https://hunter.io/)
- [NeverBounce](https://neverbounce.com/)

---

## 📈 Оптимизация deliverability

### 1. A/B тестирование тем писем

```python
# subject A: "Сотрудничество с вашей компанией"
# subject B: "Идея для [Company Name] из [City]"

# Сравниваем open rate:
# Subject B обычно на 15-25% лучше
```

### 2. Персонализация на уровне инсайтов

**Плохо:**
> "Уважаемый коллега, предлагаем сотрудничество..."

**Хорошо:**
> "Привет, [Имя]! Увидел, что [Company] открыл 3 вакансии на [City] — видимо, растёте? У нас есть опыт масштабирования [Industry]..."

**Как получить инсайты:**
- Парсинг страницы "О компании"
- Мониторинг вакансий (hh.ru API)
- Google News API
- LinkedIn Company Page

### 3. Timing и частота

**Лучшее время для B2B:**
- Вторник-четверг
- 10:00-11:00 или 14:00-15:00
- Избегать понедельника и пятницы

**Частота follow-up:**
- Initial → Day 0
- Follow-up 1 → Day 3-5 (не 7!)
- Follow-up 2 → Day 10-14 (не 30!)
- Follow-up 3 → Day 21-30

---

## 🎯 Бенчмарки для СервисПлюс

| Метрика | Минимум | Норма | Топ |
|---------|---------|-------|-----|
| **Open Rate** | 15% | 25% | 35%+ |
| **Reply Rate** | 1% | 3% | 5%+ |
| **Bounce Rate** | - | <2% | <1% |
| **Unsubscribe** | - | <0.5% | <0.2% |
| **Spam Complaint** | - | <0.1% | <0.05% |

**Цель для MVP:** 25% open rate, 3% reply rate

---

## 🔗 Полезные ссылки

- [Mail-Tester](https://www.mail-tester.com/) — проверка качества письма
- [MXToolbox](https://mxtoolbox.com/) — DNS записи
- [Google Postmaster](https://postmaster.google.com/) — репутация домена
- [SendGrid Best Practices](https://sendgrid.com/docs/Glossary/best-practices.html)
- [Outreach.io Blog](https://outreach.io/blog) — стратегии cold outreach

---

*Последнее обновление: 2025-04-29*
