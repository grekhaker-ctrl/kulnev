"""
Точка входа и CLI команды.
"""
import argparse
import sys
import os
from datetime import datetime

# Добавляем текущую директорию в путь
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import init_db
from parser.crawler import crawl_sources
from mailer.smtp_sender import send_batch
from web.app import app
from config import settings


def setup_logging():
    """Настройка логирования"""
    os.makedirs(settings.logs_dir, exist_ok=True)
    
    import logging
    
    # Общий формат
    formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(name)s: %(message)s')
    
    # Обработчик для парсера
    parser_handler = logging.FileHandler(os.path.join(settings.logs_dir, 'parser.log'), encoding='utf-8')
    parser_handler.setLevel(logging.INFO)
    parser_handler.setFormatter(formatter)
    
    # Обработчик для mailer
    mailer_handler = logging.FileHandler(os.path.join(settings.logs_dir, 'mailer.log'), encoding='utf-8')
    mailer_handler.setLevel(logging.INFO)
    mailer_handler.setFormatter(formatter)
    
    # Консоль
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    
    # Логгеры
    parser_logger = logging.getLogger('parser')
    parser_logger.addHandler(parser_handler)
    parser_logger.addHandler(console_handler)
    parser_logger.setLevel(logging.INFO)
    
    mailer_logger = logging.getLogger('mailer')
    mailer_logger.addHandler(mailer_handler)
    mailer_logger.addHandler(console_handler)
    mailer_logger.setLevel(logging.INFO)


def main():
    parser = argparse.ArgumentParser(description="СервисПлюс - система рассылки")
    subparsers = parser.add_subparsers(dest="command", help="Доступные команды")
    
    # init_db
    subparsers.add_parser("init_db", help="Инициализация базы данных")
    
    # crawl_sources
    crawl_parser = subparsers.add_parser("crawl_sources", help="Парсинг источников")
    crawl_parser.add_argument("--limit", type=int, default=500, help="Максимальное количество организаций")
    
    # send_emails
    send_parser = subparsers.add_parser("send_emails", help="Отправка писем")
    send_parser.add_argument("--type", choices=["initial", "followup_7", "followup_30"], 
                            default="initial", help="Тип отправки")
    
    # run_server
    subparsers.add_parser("run_server", help="Запуск веб-сервера")
    
    # sync_imap
    imap_parser = subparsers.add_parser("sync_imap", help="Синхронизация IMAP (ответы на письма)")
    imap_parser.add_argument("--max-emails", type=int, default=100, help="Макс. количество писем")
    imap_parser.add_argument("--days-back", type=int, default=7, help="Период проверки (дней)")
    
    args = parser.parse_args()
    
    # Настройка логирования
    setup_logging()
    
    if args.command == "init_db":
        print("Инициализация базы данных...")
        init_db()
        print("OK: Готово!")
    
    elif args.command == "crawl_sources":
        print(f"Парсинг источников для {settings.target_city}, {settings.target_region}...")
        
        from database import get_engine
        from sqlalchemy.orm import sessionmaker
        
        Session = sessionmaker(bind=get_engine())
        with Session() as session:
            count = crawl_sources(session, args.limit)
        
        print(f"OK: Готово! Создано/обновлено: {count}")
    
    elif args.command == "send_emails":
        print(f"Отправка писем типа: {args.type}")
        print(f"Режим: {'DRY RUN' if settings.dry_run else 'ACTUAL'}")
        
        from database import get_engine
        from sqlalchemy.orm import sessionmaker
        
        Session = sessionmaker(bind=get_engine())
        with Session() as session:
            result = send_batch(session, args.type)
        
        print(f"OK: Отправлено: {result.get('sent', 0)}")
        if result.get('reason'):
            print(f"Причина: {result['reason']}")
    
    elif args.command == "run_server":
        print(f"Запуск веб-сервера на http://0.0.0.0:5000")
        print(f"Логин: {settings.admin_login}")
        app.run(host="0.0.0.0", port=5000, debug=False)
    
    elif args.command == "sync_imap":
        print(f"Синхронизация IMAP (последние {args.days_back} дн.)...")
        
        from database import get_engine
        from sqlalchemy.orm import sessionmaker
        from mailer.imap_sync import sync_imap
        
        Session = sessionmaker(bind=get_engine())
        with Session() as session:
            result = sync_imap(session, max_emails=args.max_emails, days_back=args.days_back)
        
        print(f"OK: Обработано: {result.get('processed', 0)}")
        print(f"   Найдено ответов: {result.get('replies_found', 0)}")
        print(f"   Позитивных: {result.get('positive', 0)}")
        print(f"   Отказов: {result.get('negative', 0)}")
        print(f"   Отписок: {result.get('unsubscribed', 0)}")
        print(f"   Автответов: {result.get('autoreplies', 0)}")
        if result.get('error'):
            print(f"   Ошибка: {result['error']}")
    
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
