"""
Рендеринг шаблонов писем.
"""
from models import Organization, EmailTemplate
from config import settings


def render_template(template: EmailTemplate, org: Organization) -> tuple:
    """
    Рендерит тему и полное HTML-тело письма под конкретную организацию.
    
    Args:
        template: Шаблон письма (содержит subject и body_html без обёртки)
        org: Организация для персонализации
        
    Returns:
        tuple (subject, full_body_html)
    """
    placeholders = {
        "org_name": org.name or "Уважаемые коллеги",
        "city": org.city or "",
        "region": org.region or "",
        "industry": org.industry.name if org.industry else "",
        "my_company": settings.my_company,
        "my_name": settings.my_name,
        "my_position": settings.my_position,
        "my_phone": settings.my_phone,
        "my_site": settings.my_site,
        "unsubscribe_link": f"{settings.unsubscribe_base_url}?token={org.unsubscribe_token or ''}",
    }
    
    subject = template.subject
    body = template.body_html
    
    for key, value in placeholders.items():
        subject = subject.replace(f"{{{key}}}", str(value))
        body = body.replace(f"{{{key}}}", str(value))
    
    # Оборачиваем тело письма в общий HTML-шаблон
    full_body_html = f"""
    <html>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>{subject}</title>
        <style>
            body {{
                font-family: Arial, sans-serif;
                line-height: 1.6;
                color: #333;
                max-width: 600px;
                margin: 0 auto;
                padding: 20px;
            }}
            a {{
                color: #4361ee;
            }}
        </style>
    </head>
    <body>
        {body}
    </body>
    </html>
    """
    
    return subject, full_body_html
