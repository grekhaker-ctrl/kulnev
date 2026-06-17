{% extends "base.html" %}

{% block title %}IMAP синхронизация — СервисПлюс{% endblock %}

{% block content %}
<h1 class="page-title">
    <i class="bi bi-inbox"></i> Синхронизация IMAP
</h1>

<div class="row">
    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <i class="bi bi-gear"></i> Настройки подключения
            </div>
            <div class="card-body">
                {% if imap_configured %}
                    <div class="alert alert-success">
                        <i class="bi bi-check-circle"></i> IMAP настроен
                    </div>
                {% else %}
                    <div class="alert alert-warning">
                        <i class="bi bi-exclamation-triangle"></i> IMAP не настроен. Добавьте настройки в файл .env
                    </div>
                {% endif %}

                <table class="table table-borderless">
                    <tr>
                        <td><strong>IMAP хост:</strong></td>
                        <td>{{ imap_host }}</td>
                    </tr>
                    <tr>
                        <td><strong>Пользователь:</strong></td>
                        <td>{{ imap_user }}</td>
                    </tr>
                </table>

                <div class="alert alert-light border">
                    <i class="bi bi-info-circle"></i> Настройки задаются в файле <code>.env</code>
                </div>
            </div>
        </div>
    </div>

    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <i class="bi bi-arrow-repeat"></i> Запустить синхронизацию
            </div>
            <div class="card-body">
                <form method="POST">
                    <input type="hidden" name="action" value="sync">

                    <div class="mb-3">
                        <label class="form-label">Период проверки (дней)</label>
                        <input type="number" name="days_back" class="form-control" value="7" min="1" max="90">
                        <div class="form-text">Сколько дней назад проверять письма</div>
                    </div>

                    <div class="mb-3">
                        <label class="form-label">Максимум писем</label>
                        <input type="number" name="max_emails" class="form-control" value="100" min="1" max="1000">
                        <div class="form-text">Максимальное количество писем для обработки</div>
                    </div>

                    <button type="submit" class="btn btn-primary" {{ 'disabled' if not imap_configured }}>
                        <i class="bi bi-arrow-repeat"></i> Запустить синхронизацию
                    </button>
                </form>
            </div>
        </div>
    </div>
</div>

{% if result %}
<div class="row mt-4">
    <div class="col-12">
        <div class="card">
            <div class="card-header">
                <i class="bi bi-clipboard-data"></i> Результат последней синхронизации
            </div>
            <div class="card-body">
                <div class="row text-center">
                    <div class="col-md-2">
                        <div class="stat-card blue">
                            <h3>{{ result.get('processed', 0) }}</h3>
                            <p>Обработано</p>
                        </div>
                    </div>
                    <div class="col-md-2">
                        <div class="stat-card purple">
                            <h3>{{ result.get('replies_found', 0) }}</h3>
                            <p>Найдено ответов</p>
                        </div>
                    </div>
                    <div class="col-md-2">
                        <div class="stat-card green">
                            <h3>{{ result.get('positive', 0) }}</h3>
                            <p>Позитивных</p>
                        </div>
                    </div>
                    <div class="col-md-2">
                        <div class="stat-card red">
                            <h3>{{ result.get('negative', 0) }}</h3>
                            <p>Отказов</p>
                        </div>
                    </div>
                    <div class="col-md-2">
                        <div class="stat-card orange">
                            <h3>{{ result.get('unsubscribed', 0) }}</h3>
                            <p>Отписок</p>
                        </div>
                    </div>
                    <div class="col-md-2">
                        <div class="stat-card" style="background: linear-gradient(135deg, #6c757d 0%, #495057 100%);">
                            <h3>{{ result.get('autoreplies', 0) }}</h3>
                            <p>Автоответов</p>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>
</div>
{% endif %}

<div class="row mt-4">
    <div class="col-12">
        <div class="card">
            <div class="card-header">
                <i class="bi bi-question-circle"></i> Как это работает
            </div>
            <div class="card-body">
                <ol>
                    <li>Система подключается к вашему почтовому ящику по IMAP</li>
                    <li>Проверяет входящие письма за указанный период</li>
                    <li>Ищет email-адреса отправителей в базе организаций</li>
                    <li>Классифицирует ответы по теме письма:</li>
                    <ul>
                        <li><span class="badge bg-success">Позитивные</span> — "интересно", "давайте обсудим", "спасибо"</li>
                        <li><span class="badge bg-danger">Негативные</span> — "не интересно", "не звоните"</li>
                        <li><span class="badge bg-warning text-dark">Отписки</span> — "отписаться", "прекратите"</li>
                        <li><span class="badge bg-secondary">Автоответы</span> — "out of office", "в отпуске"</li>
                    </ul>
                    <li>Автоматически обновляет статусы лидов в базе</li>
                </ol>

                <div class="alert alert-info mt-3">
                    <i class="bi bi-info-circle"></i>
                    <strong>Важно:</strong> Для Яндекс.Почты нужно включить IMAP и использовать пароль приложения.
                    <a href="IMAP_SETUP.md" target="_blank">Инструкция</a>
                </div>
            </div>
        </div>
    </div>
</div>
{% endblock %}

