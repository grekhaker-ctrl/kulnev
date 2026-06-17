# Установить кодировку UTF-8
[System.Console]::OutputEncoding = [System.Text.Encoding]::UTF8
[System.Console]::InputEncoding = [System.Text.Encoding]::UTF8

# Установить зависимости
python -m pip install -r requirements.txt
