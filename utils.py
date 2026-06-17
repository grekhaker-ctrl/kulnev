"""
Вспомогательные функции и константы.
"""

# Отображаемые названия статусов
STATUS_LABELS = {
    "not_contacted": "Не отправлено",
    "first_sent": "Первое отправлено",
    "followup_7_sent": "Follow-up 7 дней",
    "followup_30_sent": "Follow-up 30 дней"
}

# Цвета бейджей для статусов
STATUS_BADGES = {
    "not_contacted": "secondary",
    "first_sent": "primary",
    "followup_7_sent": "warning",
    "followup_30_sent": "success"
}

# Типы организаций
TYPE_LABELS = {
    "commercial": "Коммерческая",
    "government": "Государственная",
    "municipal": "Муниципальная"
}

# Типы писем
SEND_TYPE_LABELS = {
    "initial": "Первое письмо",
    "followup_7": "Follow-up через 7 дней",
    "followup_30": "Follow-up через 30 дней",
    "manual": "Ручная отправка"
}


def get_status_label(status: str) -> str:
    """Получить читаемое название статуса"""
    return STATUS_LABELS.get(status, status)


def get_status_badge(status: str) -> str:
    """Получить цвет бейджа для статуса"""
    return STATUS_BADGES.get(status, "secondary")


def get_type_label(org_type: str) -> str:
    """Получить читаемое название типа организации"""
    return TYPE_LABELS.get(org_type, org_type)


def get_send_type_label(send_type: str) -> str:
    """Получить читаемое название типа письма"""
    return SEND_TYPE_LABELS.get(send_type, send_type)
