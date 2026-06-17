# 🔄 Миграция на PostgreSQL

## Зачем?

SQLite ограничивает проект до ~10k записей. PostgreSQL позволит:
- Работать с 100k+ организациями
- Параллельные запросы без блокировок
- Полнотекстовый поиск
- Репликация и бэкапы

## Шаги миграации

### 1. Установка PostgreSQL

**Windows:**
```powershell
# Скачать с https://www.postgresql.org/download/windows/
# Или использовать choco:
choco install postgresql15 --version=15.4
```

**Linux (Ubuntu/Debian):**
```bash
sudo apt update
sudo apt install postgresql postgresql-contrib
```

### 2. Создание базы данных

```bash
# Войти в PostgreSQL
psql -U postgres

# Создать базу и пользователя
CREATE DATABASE mailer_db;
CREATE USER mailer_user WITH PASSWORD 'your_secure_password';
GRANT ALL PRIVILEGES ON DATABASE mailer_db TO mailer_user;
\q
```

### 3. Настройка .env

```env
# Старое (SQLite)
DATABASE_URL=sqlite:///data/mailer.db

# Новое (PostgreSQL)
DATABASE_URL=postgresql://mailer_user:your_password@localhost:5432/mailer_db
```

### 4. Миграция данных

**Опция A: Экспорт/импорт через CSV**

```bash
# Из SQLite
python -c "
import sqlite3, csv
conn = sqlite3.connect('data/mailer.db')
cursor = conn.cursor()

for table in ['organizations', 'email_templates', 'industries', 'email_log']:
    cursor.execute(f'SELECT * FROM {table}')
    rows = cursor.fetchall()
    with open(f'data/{table}.csv', 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerows(rows)
    print(f'Exported {len(rows)} rows from {table}')
"

# В PostgreSQL
psql -U mailer_user -d mailer_db -c "\copy organizations FROM 'data/organizations.csv' WITH CSV"
psql -U mailer_user -d mailer_db -c "\copy email_templates FROM 'data/email_templates.csv' WITH CSV"
# и т.д.
```

**Опция B: Автоматическая миграция через SQLAlchemy**

```python
# scripts/migrate_to_postgres.py
from sqlalchemy import create_engine, text
from models import Base

sqlite_engine = create_engine("sqlite:///data/mailer.db")
pg_engine = create_engine("postgresql://mailer_user:password@localhost:5432/mailer_db")

# Создать таблицы в PostgreSQL
Base.metadata.create_all(pg_engine)

# Перенести данные
from sqlalchemy.orm import sessionmaker
SQLiteSession = sessionmaker(bind=sqlite_engine)
PGSession = sessionmaker(bind=pg_engine)

sqlite_session = SQLiteSession()
pg_session = PGSession()

from models import Organization, EmailTemplate, Industry, EmailLog

for model in [Industry, EmailTemplate, Organization, EmailLog]:
    data = sqlite_session.query(model).all()
    pg_session.add_all(data)
    print(f"Migrated {len(data)} {model.__name__}")

pg_session.commit()
print("Migration complete!")
```

### 5. Проверка

```bash
python main.py init_db  # Проверит, что БД работает
python main.py crawl_sources --limit 5  # Тестовый парсинг
```

### 6. Индексы (PostgreSQL-specific)

```sql
-- Добавить полнотекстовый поиск
ALTER TABLE organizations 
ADD COLUMN search_vector tsvector;

CREATE INDEX idx_search_vector ON organizations USING gin(search_vector);

-- Обновить вектор
UPDATE organizations SET search_vector = 
to_tsvector('russian', coalesce(name, '') || ' ' || coalesce(city, '') || ' ' || coalesce(region, ''));
```

## Откат на SQLite

Если что-то пошло не так:

```env
DATABASE_URL=sqlite:///data/mailer.db
```

Бэкапы PostgreSQL:

```bash
# Бэкап
pg_dump -U mailer_user mailer_db > backup.sql

# Восстановление
psql -U mailer_user mailer_db < backup.sql
```

## Мониторинг

```sql
-- Размер базы
SELECT pg_size_pretty(pg_database_size('mailer_db'));

-- Медленные запросы
SELECT query, calls, total_time/calls AS avg_time
FROM pg_stat_statements
ORDER BY avg_time DESC
LIMIT 10;

-- Активные соединения
SELECT count(*) FROM pg_stat_activity WHERE datname = 'mailer_db';
```

## Бэкапы

```bash
# Cron для ежедневного бэкапа
0 2 * * * pg_dump -U mailer_user mailer_db | gzip > /backups/mailer_$(date +\%Y\%m\%d).sql.gz
```
