@echo off
chcp 65001 >nul
title СервисПлюс — Запуск

echo.
echo  ██████████████████████████████████████████
echo       СервисПлюс — Рассылка для клиентов
echo  ██████████████████████████████████████████
echo.

:: Проверяем Python
python --version >nul 2>&1
if errorlevel 1 (
    py --version >nul 2>&1
    if errorlevel 1 (
        echo [ОШИБКА] Python не найден!
        echo Скачайте Python с https://www.python.org/downloads/
        pause
        exit /b 1
    )
    set PYTHON=py
) else (
    set PYTHON=python
)

echo [1/3] Проверяем зависимости...
%PYTHON% -m pip install -r requirements.txt -q --disable-pip-version-check
if errorlevel 1 (
    echo [ОШИБКА] Не удалось установить зависимости
    pause
    exit /b 1
)

echo [2/3] Инициализируем базу данных...
%PYTHON% main.py init_db 2>nul

echo [3/3] Запускаем сервер...
echo.
echo  Откройте браузер: http://localhost:5000
echo  Логин: admin
echo  Пароль: change-me-123 (изменить в .env)
echo.
echo  Для остановки нажмите Ctrl+C
echo.

set FLASK_APP=web/app.py
%PYTHON% -m flask run --host=0.0.0.0 --port=5000

pause
