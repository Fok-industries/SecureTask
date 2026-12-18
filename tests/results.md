# Результаты ручного и автоматического тестирования

Дата проверки: 18.12.2026. Стенд Docker Compose, Keycloak 26.4.7, HTTP localhost:8081.

## Кластер

- 02:26:40, кластер Infinispan: два участника (ab991c2d103f-58006 и c5aa684aefa4-19590).
- При выполнении docker compose stop keycloak1: keycloak1 — Exited (143), keycloak2 — Up (healthy). Новый вход под alice успешен, задачи сохранены.
- После docker compose start keycloak1: в журнале 02:36:23 вновь два участника; docker compose ps показывает обе реплики healthy.

## Интеграционный тест

Запуск python tests/live.py на работающем стенде:

```text
OIDC upstreams: ['172.20.0.5:8080', '172.20.0.6:8080']
PASS: GET /api/tasks -> 401
PASS: GET /api/me -> 200
PASS: fresh login as alice
PASS: POST /api/tasks -> 201
PASS: DELETE /api/tasks/4 -> 403
PASS: GET /api/me -> 200
PASS: fresh login as bob
PASS: GET /api/tasks -> 200
PASS: Bob cannot see Alice's task
PASS: GET /api/me -> 200
PASS: fresh login as manager
PASS: GET /api/tasks -> 200
PASS: Manager can see Alice's task
PASS: DELETE /api/tasks/4 -> 200
PASS: new logins, role checks and task isolation
```

## Ресурсы

Однократный снимок docker stats --no-stream при малой нагрузке.

| Контейнер | CPU | RAM |
|---|---:|---:|
| keycloak1 | 0,27 % | 495,9 МиБ / 2 ГиБ |
| keycloak2 | 0,26 % | 551,4 МиБ / 2 ГиБ |
| nginx | 0,00 % | 10,43 МиБ |
| bff | 0,13 % | 45,17 МиБ |
| identity-db | 0,01 % | 49,58 МиБ |
| app-db | 0,01 % | 34,8 МиБ |

Общий объём памяти двух экземпляров Keycloak — 1047,3 МиБ. Суммарная память всех шести контейнеров SecureTask — 1187,28 МиБ. Это измерение при малой нагрузке, без включения других проектов и без нагрузочного теста.

## GitHub Actions

18.12.2026: запуск [SecureTask #2](https://github.com/Fok-industries/SecureTask/actions/runs/50213619526), коммит `6f07519`, завершился успешно. Продолжительность — 2 мин 26 с.
