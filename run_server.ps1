# Установить кодировку
[System.Console]::OutputEncoding = [System.Text.Encoding]::UTF8
[System.Console]::InputEncoding = [System.Text.Encoding]::UTF8

# Путь к python
$python = "python"

# Установить зависимости
Write-Host "Installing dependencies..."
& $python -m pip install Flask Werkzeug SQLAlchemy python-dotenv requests beautifulsoup4 lxml

# Инициализировать базу данных
Write-Host "Initializing database..."
& $python main.py init_db

# Запустить сервер
Write-Host "Starting web server..."
& $python main.py run_server
