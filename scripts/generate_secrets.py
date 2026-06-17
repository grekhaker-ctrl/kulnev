#!/usr/bin/env python
"""
Генерация секретных ключей для production.
"""
import secrets
from werkzeug.security import generate_password_hash

def generate_flask_secret():
    """Генерация секретного ключа для Flask"""
    return secrets.token_urlsafe(32)

def generate_password_hash(password: str):
    """Генерация хеша пароля"""
    return generate_password_hash(password)

if __name__ == "__main__":
    print("=" * 60)
    print("Генерация секретных ключей для СервисПлюс")
    print("=" * 60)
    
    # Flask secret
    flask_secret = generate_flask_secret()
    print(f"\nFLASK_SECRET_KEY={flask_secret}")
    print("\n# Добавьте в .env:")
    print(f"FLASK_SECRET_KEY={flask_secret}")
    
    # Password hash
    print("\n" + "-" * 60)
    password = input("Введите пароль администратора: ")
    password_hash = generate_password_hash(password)
    print(f"\nADMIN_PASSWORD_HASH={password_hash}")
    print("\n# Добавьте в .env:")
    print(f"ADMIN_PASSWORD_HASH={password_hash}")
    
    print("\n" + "=" * 60)
    print("Сохраните эти значения в .env файл!")
    print("=" * 60)
