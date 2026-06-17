"""
AI-персонализация писем на русском языке.

Генерирует уникальные письма для каждой организации на основе:
- данных компании (название, город, отрасль)
- парсинга сайта (about_text, recent_insights)
- контекста шаблона

Использует heuristic-подход с возможностью замены на LLM (GPT, YandexGPT, etc.)
"""
import json
import re
from typing import Dict, List, Optional, Tuple


def parse_insights(insights_text: Optional[str]) -> List[str]:
    """Парсинг JSON инсайтов"""
    if not insights_text:
        return []
    try:
        data = json.loads(insights_text)
        if isinstance(data, list):
            return data
        elif isinstance(data, dict):
            return list(data.values())
    except:
        return []


def extract_company_context(org: Dict, industry: str = None) -> str:
    """Извлечение контекста компании для AI"""
    context_parts = []
    
    # Базовая информация
    context_parts.append(f"Название: {org.get('name', 'Компания')}")
    context_parts.append(f"Город: {org.get('city', '')}")
    context_parts.append(f"Регион: {org.get('region', '')}")
    
    if industry:
        context_parts.append(f"Отрасль: {industry}")
    
    # About text
    if org.get('about_text'):
        # Ограничиваем длину
        about = org['about_text'][:500].replace('\n', ' ')
        context_parts.append(f"О компании: {about}")
    
    # Recent insights
    if org.get('recent_insights'):
        insights = parse_insights(org['recent_insights'])
        if insights:
            context_parts.append(f"События: {'; '.join(insights[:3])}")
    
    return "\n".join(context_parts)


def generate_personalized_introduction(org: Dict, send_type: str) -> str:
    """
    Генерация персонализированного вступления.
    
    Args:
        org: Данные организации
        send_type: Тип письма (initial, followup_7, followup_30)
    
    Returns:
        Персонализированное вступление на русском
    """
    org_name = org.get('name', 'компания')
    city = org.get('city', '')
    region = org.get('region', '')
    
    # Вступление зависит от типа письма
    if send_type == "initial":
        if city and region:
            return f"Здравствуйте! Обратите внимание на {org_name} из {city} ({region})."
        else:
            return f"Здравствуйте! Хочу обсудить сотрудничество с {org_name}."
    
    elif send_type == "followup_7":
        return f"Напоминание о письме для {org_name}. Не пропустили?"
    
    elif send_type == "followup_30":
        return f"Финальное напоминание для {org_name}. Есть ещё возможность обсудить."
    
    return f"Здравствуйте! {org_name}."


def generate_personalized_bullets(org: Dict, industry: str = None) -> List[str]:
    """
    Генерация персонализированных буллетов.
    
    Args:
        org: Данные организации
        industry: Отрасль
    
    Returns:
        Список буллетов (1-3 предложения)
    """
    bullets = []
    
    # 1. Industry-specific рекомендации
    industry_tips = {
        "строительство": "В строительстве важны сроки, надёжность и соблюдение СНиП",
        "IT": "В IT важны технологичность, скорость внедрения и масштабируемость",
        "ритейл": "В ритейле важны оптимизация затрат и рост конверсии",
        "производство": "В производстве важны снижение издержек и повышение эффективности",
        "консалтинг": "В консалтинге важны экспертиза и репутация на рынке",
        "финансы": "В финансах важны безопасность и соответствие регуляториям",
        "образование": "В образовании важны качество и доступность услуг",
        "медицина": "В медицине важны соответствие стандартам и качество обслуживания",
        "логистика": "В логистике важны скорость и прозрачность цепочек поставок",
        "недвижимость": "В недвижимости важны ликвидность и маржинальность проектов",
    }
    
    if industry:
        industry_lower = industry.lower()
        for key, tip in industry_tips.items():
            if key in industry_lower:
                bullets.append(f"В {industry} {tip.lower()}.")
                break
    
    # 2. Insights-based рекомендации
    if org.get('recent_insights'):
        insights = parse_insights(org['recent_insights'])
        for insight in insights[:2]:
            # Форматируем инсайт как рекомендацию
            if "растём" in insight.lower() or "расширяемся" in insight.lower():
                bullets.append(f"Учитывая рост {org.get('name', 'компании')}, предлагаем решения для масштабирования.")
            elif "вакансия" in insight.lower():
                bullets.append(f"Активное наймование говорит о росте — предложим оптимизацию процессов.")
            elif "новый" in insight.lower() or "запустили" in insight.lower():
                bullets.append(f"Новые проекты требуют поддержки — предлагаем экспертизу.")
    
    # 3. Location-based рекомендации
    city = org.get('city', '')
    region = org.get('region', '')
    if city and region:
        bullets.append(f"Имеем опыт работы с компаниями в {city} и {region}.")
    
    # Fallback: универсальные буллеты
    if not bullets:
        bullets.append("Предлагаем оптимизацию бизнес-процессов.")
        bullets.append("Имеем успешный опыт в вашей отрасли.")
    
    return bullets[:3]  # Максимум 3 буллета


def generate_email_structure(org: Dict, template: Dict, send_type: str, 
                            industry: str = None, ai_prompt: str = None) -> Tuple[str, str]:
    """
    Генерация структуры письма с AI-персонализацией.
    
    Args:
        org: Данные организации
        template: Шаблон письма
        send_type: Тип письма (initial, followup_7, followup_30)
        industry: Отрасль организации
        ai_prompt: Дополнительная инструкция для AI (стиль, тон, оффер)
    
    Returns:
        (subject, body_html) — сгенерированные тема и тело письма
    """
    org_name = org.get('name', 'Компания')
    city = org.get('city', '')
    
    # 1. Персонализированная тема
    subject_templates = [
        f"Идея для {org_name}",
        f"Сотрудничество с {org_name}",
        f"{org_name}: возможность развития",
    ]
    
    if city:
        subject_templates.append(f"{org_name} из {city}: предложение")
    
    # Выбираем тему (можно сделать A/B тестирование)
    subject = subject_templates[0]
    
    # 2. Персонализированное вступление
    introduction = generate_personalized_introduction(org, send_type)
    
    # 3. Персонализированные буллеты
    bullets = generate_personalized_bullets(org, industry)
    bullets_html = "\n".join([f"<li>{bullet}</li>" for bullet in bullets])
    
    # 4. Основной оффер (из шаблона или дефолтный)
    base_body = template.get('body_html', '')
    
    # 5. Собранное письмо
    # Структура: вступление → буллеты → оффер → CTA
    body_parts = [
        f"<p>{introduction}</p>",
        f"<ul>{bullets_html}</ul>",
    ]
    
    # Добавляем базовый шаблон, если есть
    if base_body:
        body_parts.append(f"<p>{base_body}</p>")
    
    # CTA
    cta = "<p>Готовы обсудить детали? Напишите или позвоните нам.</p>"
    body_parts.append(cta)
    
    body_html = "\n".join(body_parts)
    
    return subject, body_html


def apply_fallback(template: Dict) -> Tuple[str, str]:
    """
    Fallback: использование базового шаблона без AI.
    
    Args:
        template: Шаблон письма
    
    Returns:
        (subject, body_html) — оригинальный шаблон
    """
    return template.get('subject', 'Сотрудничество'), template.get('body_html', '')


def generate_russian_email(org: Dict, template: Dict, send_type: str,
                          use_ai: bool = True) -> Tuple[str, str, bool]:
    """
    Основная функция генерации письма на русском языке.
    
    Args:
        org: Данные организации (из БД)
        template: Шаблон письма
        send_type: Тип письма (initial, followup_7, followup_30)
        use_ai: Использовать AI-персонализацию
    
    Returns:
        (subject, body_html, ai_used) — тема, тело, флаг использования AI
    
    Fallback: если AI недоступен или произошла ошибка, используется базовый шаблон.
    """
    try:
        if use_ai and template.get('use_ai_personalization', False):
            # Получаем контекст
            industry = org.get('industry_name')
            ai_prompt = template.get('ai_prompt')
            
            # Генерируем персонализированное письмо
            subject, body_html = generate_email_structure(
                org=org,
                template=template,
                send_type=send_type,
                industry=industry,
                ai_prompt=ai_prompt
            )
            
            # Ограничиваем длину (спам-контроль)
            body_html = limit_email_length(body_html, max_words=200)
            
            return subject, body_html, True
        
        else:
            # Fallback: базовый шаблон
            return apply_fallback(template)
    
    except Exception as e:
        # Логирование ошибки и fallback
        print(f"AI персонализация не удалась: {e}")
        return apply_fallback(template)


def limit_email_length(body_html: str, max_words: int = 200) -> str:
    """
    Ограничение длины письма (спам-контроль).
    
    Args:
        body_html: Тело письма в HTML
        max_words: Максимальное количество слов
    
    Returns:
        Укороченное тело письма
    """
    # Удаляем HTML теги для подсчета слов
    text = re.sub(r'<[^>]+>', ' ', body_html)
    words = text.split()
    
    if len(words) <= max_words:
        return body_html
    
    # Укорачиваем
    truncated_words = words[:max_words]
    truncated_text = ' '.join(truncated_words)
    
    # Восстанавливаем базовую HTML структуру
    truncated_html = f"<p>{truncated_text}</p><p><em>(письмо сокращено для краткости)</em></p>"
    
    return truncated_html


def validate_email_content(subject: str, body_html: str) -> Dict:
    """
    Валидация контента письма (спам-контроль).
    
    Args:
        subject: Тема письма
        body_html: Тело письма
    
    Returns:
        {"valid": bool, "issues": List[str]}
    """
    issues = []
    
    # 1. Проверка на CAPS LOCK
    if subject.isupper() and len(subject) > 5:
        issues.append("Тема письма содержит CAPS LOCK")
    
    # 2. Проверка на spam-триггеры
    spam_words = ["БЕСПЛАТНО", "100%", "ГАРАНТИЯ", "АКЦИЯ", "СРОЧНО", "КУПИТЬ"]
    text_combined = (subject + " " + re.sub(r'<[^>]+>', ' ', body_html)).upper()
    
    for word in spam_words:
        if word in text_combined:
            issues.append(f"Спам-слово: {word}")
    
    # 3. Проверка длины
    text = re.sub(r'<[^>]+>', ' ', body_html)
    word_count = len(text.split())
    if word_count > 300:
        issues.append(f"Слишком длинное письмо: {word_count} слов (максимум 200)")
    
    return {
        "valid": len(issues) == 0,
        "issues": issues
    }


# Пример использования
if __name__ == "__main__":
    # Тестирование
    org = {
        "name": "ООО Вектор",
        "city": "Воронеж",
        "region": "Воронежская область",
        "industry_name": "строительство",
        "recent_insights": json.dumps(["Растём на 30% в год", "Открыли новый офис"])
    }
    
    template = {
        "subject": "Сотрудничество",
        "body_html": "Предлагаем оптимизацию бизнес-процессов.",
        "use_ai_personalization": True,
        "ai_prompt": "Пиши коротко, на вы, без воды"
    }
    
    subject, body, ai_used = generate_russian_email(org, template, "initial")
    
    print(f"Тема: {subject}")
    print(f"AI использован: {ai_used}")
    print(f"\nТело письма:\n{body}")
    
    # Валидация
    validation = validate_email_content(subject, body)
    print(f"\nВалидация: {'✅ OK' if validation['valid'] else '❌ ' + str(validation['issues'])}")
