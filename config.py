"""
Конфигурация приложения.
Загружает настройки из .env файла.
"""
from dataclasses import dataclass
import os
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    """Настройки приложения"""
    
    # SMTP
    smtp_host: str = os.getenv("SMTP_HOST", "smtp.yandex.ru")
    smtp_port: int = int(os.getenv("SMTP_PORT", "465"))
    smtp_user: str = os.getenv("SMTP_USER", "")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    smtp_use_tls: bool = os.getenv("SMTP_USE_TLS", "false").lower() in ("true", "1", "yes")
    smtp_use_ssl: bool = os.getenv("SMTP_USE_SSL", "true").lower() in ("true", "1", "yes")
    from_email: str = os.getenv("FROM_EMAIL", "")
    
    # IMAP
    imap_host: str = os.getenv("IMAP_HOST", "imap.yandex.ru")
    imap_port: int = int(os.getenv("IMAP_PORT", "993"))
    imap_user: str = os.getenv("IMAP_USER", "")
    imap_password: str = os.getenv("IMAP_PASSWORD", "")
    imap_folder: str = os.getenv("IMAP_FOLDER", "INBOX")
    
    # Лимиты
    limit_emails_per_day: int = int(os.getenv("LIMIT_EMAILS_PER_DAY", "50"))
    working_hours_start: int = int(os.getenv("WORKING_HOURS_START", "9"))
    working_hours_end: int = int(os.getenv("WORKING_HOURS_END", "18"))
    dry_run: bool = os.getenv("DRY_RUN", "false").lower() in ("true", "1", "yes")
    disable_sending: bool = os.getenv("DISABLE_SENDING", "false").lower() in ("true", "1", "yes")
    email_send_delay: int = int(os.getenv("EMAIL_SEND_DELAY", "300"))  # секунд между письмами
    email_batch_size: int = int(os.getenv("EMAIL_BATCH_SIZE", "2"))    # писем за один запуск
    
    # Админка
    admin_login: str = os.getenv("ADMIN_LOGIN", "admin")
    admin_password: str = os.getenv("ADMIN_PASSWORD", "")
    
    # Отписка
    unsubscribe_base_url: str = os.getenv("UNSUBSCRIBE_BASE_URL", "http://localhost:5000/unsubscribe")
    
    # Данные компании
    my_company: str = os.getenv("MY_COMPANY", "СервисПлюс")
    my_name: str = os.getenv("MY_NAME", "")
    my_position: str = os.getenv("MY_POSITION", "")
    my_phone: str = os.getenv("MY_PHONE", "")
    my_site: str = os.getenv("MY_SITE", "")
    
    # Flask
    flask_secret_key: str = os.getenv("FLASK_SECRET_KEY", "techno-restart-secret-2024")

    # Регион (основной)
    target_city: str = os.getenv("TARGET_CITY", "Воронеж")
    target_region: str = os.getenv("TARGET_REGION", "Воронежская область")

    # Мульти-город: CITIES=Воронеж,Москва,Липецк
    cities: str = os.getenv("CITIES", "")

    # API ключи
    yandex_search_api_key: str = os.getenv("YANDEX_SEARCH_API_KEY", "")
    twogis_api_key: str = os.getenv("TWOGIS_API_KEY", "")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    
    # Пути
    base_dir: str = os.path.dirname(os.path.abspath(__file__))
    db_path: str = os.path.join(base_dir, "data", "mailer.db")
    logs_dir: str = os.path.join(base_dir, "logs")


    @property
    def cities_list(self) -> list:
        """Список городов для мульти-города. Если CITIES не задан — используется TARGET_CITY."""
        if self.cities:
            return [c.strip() for c in self.cities.split(",") if c.strip()]
        return [self.target_city] if self.target_city else []


settings = Settings()
