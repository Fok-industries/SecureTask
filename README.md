# SecureTask

[![Docker Compose CI](https://github.com/Fok-industries/SecureTask/actions/workflows/compose.yml/badge.svg?branch=main)](https://github.com/Fok-industries/SecureTask/actions/workflows/compose.yml)

Учебный менеджер задач с авторизацией через Keycloak. Обычный пользователь работает со своими задачами, администратор приложения видит все задачи и может их удалять. Две реплики Keycloak позволяют проверить работу авторизации при остановке одного узла.

![Интерфейс SecureTask](docs/securetask.png)

## Архитектура

- React и Nginx — веб-интерфейс и обратный прокси.
- FastAPI — Backend for Frontend (BFF), управление сессиями и правами.
- PostgreSQL 16 — данные приложения и отдельная база Keycloak.
- Keycloak 26.4.7 — OpenID Connect, Authorization Code Flow с PKCE S256.
- Docker Compose — запуск шести сервисов.

```mermaid
flowchart TD
    Browser["Браузер"] --> Web["Nginx + React"]
    Web --> BFF["FastAPI BFF"]
    Web --> KC1["Keycloak 1"]
    Web --> KC2["Keycloak 2"]
    BFF --> AppDB[("PostgreSQL: tasks")]
    KC1 --> IdentityDB[("PostgreSQL: keycloak")]
    KC2 --> IdentityDB
```

BFF обменивает код авторизации на токены через Nginx, проверяет ID token и создаёт серверную сессию. Keycloak хранит пользователей и их роли в общей базе, а права на задачи проверяются в BFF.

## Запуск

Требуется Docker с Compose v2. Для комфортного запуска двух реплик желательно выделить Docker около 8 ГБ оперативной памяти.

```bash
git clone https://github.com/Fok-industries/SecureTask.git
cd SecureTask
docker compose up --build -d
docker compose ps
```

Дождитесь статуса `healthy` у обеих реплик Keycloak. Откройте [http://localhost:8081](http://localhost:8081).

### Тестовые учётные записи

| Пользователь | Пароль | Доступ |
| --- | --- | --- |
| alice | `Alice-demo-123` | Свои задачи |
| bob | `Bob-demo-123` | Свои задачи |
| manager | `Manager-demo-123` | Все задачи и удаление |

[Консоль Keycloak](http://localhost:8081/auth/admin/) — `admin` / `admin-demo-only`, realm `securetask`. Все пароли предназначены для локального стенда.

## Проверка

Для интеграционного теста нужен Python 3.10+ без дополнительных библиотек.

```bash
python tests/live.py
```

Тест проверяет вход трёх пользователей, изоляцию задач, ответы HTTP 401 и 403, создание и удаление тестовой задачи. Последняя строка при успешном запуске:

```text
PASS: new logins, role checks and task isolation
```

### Отказ одной реплики

```bash
docker compose stop keycloak1
```

Подождите 15 секунд и проверьте новый вход через оставшуюся реплику.

```bash
python tests/live.py --single
docker compose start keycloak1
docker compose up -d --wait --wait-timeout 300
docker compose ps
```

Состав кластера можно проверить в логах:

```bash
docker compose logs keycloak1 keycloak2
```

Также в проекте есть автоматическая проверка Docker Compose и интеграционных тестов в GitHub Actions. Подробные результаты ручной проверки, сведения о ресурсах и ссылка на успешный запуск CI находятся в [tests/results.md](tests/results.md).

## Структура

| Путь | Назначение |
| --- | --- |
| `frontend/` | React и конфигурация Nginx |
| `bff/` | FastAPI, OIDC и правила доступа |
| `keycloak/` | Настройки realm, роли и тестовые пользователи |
| `tests/` | Компонентный и интеграционный тесты, расчёт ресурсов |
| `compose.yaml` | Конфигурация контейнеров |

## Расчёт ресурсов

`tests/sizing.py` сравнивает время хэширования Argon2id и PBKDF2-HMAC-SHA512. Полученные значения используются для оценки числа vCPU при разной интенсивности входа. Для повторения микротеста:

```bash
python -m pip install "cryptography>=44"
python tests/sizing.py
```

Текущее потребление ресурсов контейнерами можно посмотреть командой `docker stats --no-stream`.

## Остановка и ограничения

```bash
docker compose down
```

Данные в Docker volumes сохраняются. Команда `docker compose down -v` предназначена для полного сброса с удалением данных.

При проблемах с запуском используйте `docker compose ps -a` и `docker compose logs --tail=100`. Порт 8081 должен быть свободен.

Проект предназначен для локального изучения OIDC и отказа одной реплики. Используются HTTP, демонстрационные пароли и общий хост. Для промышленной эксплуатации нужны HTTPS, управление секретами, резервирование базы и независимые хосты.
