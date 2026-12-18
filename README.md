# SecureTask — Keycloak OAuth 2.0 / OIDC
Учебный стенд: React, Nginx, FastAPI BFF, две БД PostgreSQL, две реплики Keycloak 26.4.7. Только локальный HTTP; не для production.

## Запуск (Windows / Linux)
Установите Docker Desktop с Compose v2 (Linux — Docker Engine и Compose plugin). Выделите Docker 8 ГБ RAM и 4–6 CPU. Распакуйте архив, откройте терминал в каталоге SecureTask.

```sh
docker compose config --quiet
docker compose up --build -d
docker compose ps
docker compose logs -f keycloak1 keycloak2
```
Дождитесь healthy у обеих реплик. Ctrl+C прекращает просмотр логов, не контейнеры. Откройте **http://localhost:8081** (не 127.0.0.1:8081, поскольку redirect URI фиксирован). Консоль: http://localhost:8081/auth/admin/ — admin / admin-demo-only. Realm securetask создаётся при первом запуске первой реплики. Повторный запуск не перезаписывает realm.

| Пользователь | Пароль | Права |
|---|---|---|
| alice | Alice-demo-123 | свои задачи, создание |
| bob | Bob-demo-123 | свои задачи, создание |
| manager | Manager-demo-123 | все задачи, создание, удаление |

## Проверка
1. Без входа `curl -i http://localhost:8081/api/tasks` (в Windows `curl.exe`) должен вернуть 401.
2. Войти как alice, создать задачу. Выйти (при необходимости подтвердить выход в Keycloak). Войти как bob, убедиться, что задача alice не видна. Создать другую задачу. Войти как manager, проверить обе задачи и удаление.
3. Проверка 403: под alice в консоли браузера DevTools выполнить `fetch('/api/tasks/1',{method:'DELETE'}).then(r=>console.log(r.status))`.
4. Посмотреть `docker compose logs keycloak1 keycloak2` и найти сообщения JGroups/ISPN о представлении кластера из двух членов. Запустить несколько запросов `curl.exe -i http://localhost:8081/auth/realms/securetask/.well-known/openid-configuration` и сравнить заголовок X-Keycloak-Upstream. На Linux заменить curl.exe на curl.
5. `docker compose stop keycloak1` — повторить discovery и вход в новом приватном окне. Ожидается работа через keycloak2; незавершённый запрос в момент отказа может потребовать повторного входа. Существующая BFF-сессия работает независимо до истечения срока. `docker compose start keycloak1` — восстановить, проверить состав кластера. Аналогично остановить keycloak2 после восстановления первой.
6. `docker compose down` и `docker compose up -d` — проверить сохранение задач. `docker compose down -v` удаляет обе БД и все данные (только для полного сброса).

## Эксплуатация и ограничения
BFF проверяет подпись ID token (JWKS), issuer, audience, срок, nonce; code flow использует state, PKCE S256 и секрет клиента. В браузере только временная подписанная cookie состояния и непрозрачный идентификатор сессии, не OAuth-токены. Сессия хранится в app-db не дольше 5 минут, затем нужен повторный вход (SSO может его упростить). Роль фиксируется на срок сессии; немедленный отзыв и refresh не реализованы. Проверка Origin защищает изменяющие запросы. Пароли в realm и compose заведомо демонстрационные. Для production нужны HTTPS, защищённые cookies, секреты вне репозитория, поддерживаемая актуальная версия, резервирование БД, BFF и proxy на независимых хостах, мониторинг и резервные копии. Две реплики на одной машине не дают полной HA.

Если запуск не удался: `docker compose ps -a`, `docker compose logs --tail=150 keycloak1 keycloak2 bff nginx identity-db app-db`. Если порт 8081 занят, освободите его (смена порта требует согласованной правки issuer и redirect URI). Если не хватает памяти, увеличьте лимит Docker. Не удаляйте volumes без необходимости.

## GitHub
Создайте пустой репозиторий SecureTask на GitHub. В каталоге проекта:
```sh
git init
git add .
git commit -m "Keycloak clustered OIDC demo"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/SecureTask.git
git push -u origin main
```
Замените YOUR_USERNAME. Проверьте README на GitHub и приложите ссылку к реферату. Публикуйте только демонстрационные данные.

## Проверки и демонстрация
В архиве есть скрытая папка .github. При push в GitHub сценарий Actions → SecureTask запускает Compose, проверяет два адреса upstream, вход через HTML-форму Keycloak и права трёх пользователей. Затем останавливает первую реплику, заново входит через оставшуюся и возвращает первую в строй. Workflow требует включённых Actions и доступа к публичным образам. Используйте отдельный учебный репозиторий. При наличии GitHub CLI и авторизации вместо ручного создания репозитория после git commit можно выполнить:
```sh
gh repo create SecureTask --public --source=. --remote=origin --push
```
Команда делает код общедоступным. Если передаёте архив через учебную систему, приложите весь ZIP.

После запуска стенда локально (Python 3.10+ без пакетов, в Linux команда python3):
```sh
python tests/live.py
docker compose stop keycloak1
# Подождите 15 секунд
python tests/live.py --single
docker compose start keycloak1
docker compose up -d --wait --wait-timeout 300
python tests/live.py
```
Тест создаёт и удаляет свою задачу. При прерывании может остаться запись CI. Два upstream подтверждают балансировку. Для проверки членства нужны также сообщения ISPN000094 с двумя узлами. Для отчёта сохраните docker compose ps, журнал кластера, окно manager и результат --single.

## Что проверено при подготовке
Сборка Vite и tests/bff_test.py с PostgreSQL 16.2 прошли. В этом тесте обмен OIDC имитируется с генерацией ключа RSA. Docker, tests/live.py и Actions требуют отдельного запуска. Для повторения компонентного теста используйте пустую тестовую БД, переменную TEST_DATABASE_URL с её PostgreSQL URI и Python 3.12:
```sh
python -m pip install -r bff/requirements.txt
python tests/bff_test.py
python -m pip install "cryptography>=44"
python tests/sizing.py
```
Последний скрипт измеряет только хэширование. В tests/measurement.txt сохранены медианы в мс и строки с числом пользователей, входами/с, оценкой vCPU и лимитом на реплику. Приняты 30% входов за 600 с, 20 мс CPU на прочие операции, целевая загрузка 70%, минимум 2 vCPU. Параметры алгоритмов для сравнения заданы в скрипте. Политика паролей realm остаётся штатной. Лимиты стенда 2 CPU и 2 ГиБ на узел рассчитаны на демонстрацию.

## Если раньше SecureTask запускался на порту 8080

В существующей БД Keycloak сохранены старые адреса клиента: стартовый импорт realm их не заменяет. Данные и volumes удалять не требуется.

1. В консоли http://localhost:8081/auth/admin/ войдите под admin / admin-demo-only.
2. Выберите realm securetask (не master), затем Clients → securetask-bff → Settings → Access settings.
3. В Valid redirect URIs замените прежнюю запись на `http://localhost:8081/api/callback`.
4. В Valid post logout redirect URIs замените запись на `http://localhost:8081/`.
5. Нажмите Save. Откройте http://localhost:8081 в новом приватном окне и проверьте вход alice / Alice-demo-123.

## Тёмная тема SecureTask

Стили приложения находятся в frontend/index.html. Если обновляете только этот файл в уже работающем проекте, выполните `docker compose up -d --build nginx`, затем Ctrl+F5 в браузере. Страница входа Keycloak оформляется отдельно средствами Keycloak.
