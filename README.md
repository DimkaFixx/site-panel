# Site Admin — панель деплоя

Веб-панель для деплоя проектов на сервер через GitHub/GitVerse-репозитории и `docker-compose.prod.yml`. Даёт команде доступ к деплою без доступа к серверу.

## Возможности

- Вход по логину/паролю, несколько пользователей, роли `admin` / `member`.
- Один проект: репозиторий и ветка (выбором из списка). Создать второй проект нельзя.
- Репозиторий клонируется прямо в `DEPLOY_ROOT`; фиксированное имя контейнера задаётся в `.env`, приложение слушает порт `80`.
- Умная синхронизация git: `clone` / `pull` (fetch + hard reset) / полная перезаливка при смене репозитория.
- Деплой через `docker compose -p <slug> -f docker-compose.prod.yml up -d --build`.
- Live-логи деплоя (SSE) и история.
- Кнопка сброса БД PostgreSQL (удаляет все таблицы в `public`, саму БД не трогает).
- Страница с шаблоном/инструкцией для AI-агентов.
- Готовый `reverse_proxy`-upstream для серверного Caddy (домен настраивается заранее в Caddyfile).
- Маршрутизация проектов через общую Docker-сеть `proxy_net` (Caddy ходит по имени контейнера).

## Архитектура

```
Интернет
   │
   ▼
Caddy (контейнер, proxy_net)
   ├── panel.example.com  -> sites-admin-panel-1:80   (эта панель)
   └── app.example.com    -> app:80                   (задеплоенный проект)
                                   ▲
                          общая сеть proxy_net
```

Панель (`sites-admin-panel-1`) запускается в Docker, монтирует `/var/run/docker.sock` и каталог `DEPLOY_ROOT`, и управляет проектами через Docker CLI + Compose.

> Важно: `DEPLOY_ROOT` монтируется в контейнер **по тому же абсолютному пути**, что и на хосте. Иначе bind-mount'ы и build context внутри проектных `docker-compose.prod.yml` будут указывать в несуществующие пути.

## Требования

- Docker + Compose plugin на сервере.
- Внешняя Docker-сеть `proxy_net`, общая с Caddy:
  ```bash
  docker network create proxy_net
  ```
- PostgreSQL, если нужна кнопка сброса БД.

Docker CLI и Compose plugin копируются в образ из официального `docker:27-cli`, поэтому отдельная установка на хосте не нужна.

## Быстрый старт (разработка)

Бэкенд:

```bash
cd backend
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e .
cp ../.env.example ../.env   # поправь пути/пароль
uvicorn app.main:app --reload --port 8000
```

Фронтенд (Vite проксирует `/api` на `127.0.0.1:8000`):

```bash
cd frontend
npm install
npm run dev
```

Открой `http://localhost:5173`. Логин по умолчанию — из `ADMIN_USERNAME` / `ADMIN_PASSWORD`.

## Локальный запуск через Docker Compose

Поднимает backend с hot-reload, frontend (Vite) и локальный PostgreSQL для проверки сброса таблиц:

```bash
docker compose up --build
```

- UI: `http://localhost:5173`
- API: `http://localhost:8000`
- PostgreSQL: `localhost:5433` (`panel` / `panel`, база `app`)

Логин берётся из `.env` (`ADMIN_USERNAME` / `ADMIN_PASSWORD`) с дефолтом `admin` / `admin12345`. Админ создаётся при старте, если его ещё нет. Чтобы принудительно сменить пароль существующего админа из `.env`, поставь `ADMIN_PASSWORD_SYNC=true` и перезапусти backend.

```bash
docker compose down        # остановить
docker compose down -v     # снести sqlite панели, локальную БД и node_modules
```

> Локальный compose не монтирует `/var/run/docker.sock`, поэтому кнопка деплоя не запускает реальные контейнеры. Это стенд для UI/API и проверки сброса БД. Боевой запуск — через `docker-compose.prod.yml`.

## Деплой панели на сервер

1. Создай сеть (если ещё нет):
   ```bash
   docker network create proxy_net
   ```
2. Подготовь `.env` (рядом с `docker-compose.prod.yml`):
   ```bash
   cp .env.example .env
   # обязательно поменяй ADMIN_PASSWORD и укажи DEPLOY_ROOT / SSH_DIR
   ```
3. Собери и запусти:
   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   ```
4. Пропиши домены в Caddyfile серверного Caddy и перезагрузи его:
   ```caddyfile
   panel.example.com {
       encode zstd gzip
       reverse_proxy sites-admin-panel-1:80
   }

   # Домен проекта можно настроить заранее: имя контейнера фиксировано в .env.
   app.example.com {
       encode zstd gzip
       reverse_proxy app:80
   }
   ```
5. Открой `https://panel.example.com`.

## Контракт проекта, который деплоится

Панель ожидает `docker-compose.prod.yml` в корне репозитория. Полная инструкция для агентов — на странице **«Шаблон для агентов»** (редактируется админом). Кратко:

- только `docker-compose.prod.yml`;
- сервисы с внешним трафиком подключены к `proxy_net`;
- внешний сервис имеет `container_name: ${PROJECT_CONTAINER_NAME}` и слушает `0.0.0.0:80`;
- никаких публикаций `80/443` на хосте и своего TLS внутри проекта;
- секреты и `DATABASE_URL` — в `.env`;
- `restart: unless-stopped`, желательно healthcheck.

Панель передаёт `PROJECT_CONTAINER_NAME` в окружение `docker compose` и после запуска проверяет, что контейнер с этим именем работает. Если имя не совпало, деплой завершается ошибкой — иначе Caddy, настроенный заранее, не сможет достучаться до приложения.

## Git-синхронизация

При каждом деплое панель определяет действие:

| Ситуация | Действие |
| --- | --- |
| Папки/`.git` нет | `git clone` |
| `origin` совпадает с репозиторием | `git fetch` + `checkout` + `git reset --hard origin/<branch>` |
| `origin` отличается (сменили репозиторий) | остановка контейнеров, полная перезаливка, сохранение `.env`/`.env.*` |

Docker volumes по умолчанию сохраняются. Удалить их можно галочкой при деплое.

## Сброс БД

Кнопка/галочка при деплое выполняет для PostgreSQL:

```sql
DROP SCHEMA IF EXISTS public CASCADE;
CREATE SCHEMA public;
```

Все таблицы и объекты схемы `public` удаляются, база остаётся. Используется `DATABASE_URL` из `.env` панели или переопределение в настройках проекта.

Если БД на хосте, из контейнера используй `host.docker.internal` (уже добавлен в `extra_hosts`):

```env
DATABASE_URL=postgresql://user:password@host.docker.internal:5432/dbname
```

## Переменные окружения

| Переменная | Назначение |
| --- | --- |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | админ из `.env`: создаётся при старте, если такого пользователя нет |
| `ADMIN_PASSWORD_SYNC` | `true` — перезаписывать пароль/роль/активность `ADMIN_USERNAME` при старте; по умолчанию `false` |
| `SESSION_SECURE` | `true` для HTTPS (в проде) |
| `PANEL_DB_PATH` | SQLite панели (в compose — `/data/panel.db`) |
| `DEPLOY_ROOT` | абсолютный путь единственного проекта (репозиторий клонируется прямо в него) |
| `PROJECT_CONTAINER_NAME` | фиксированное имя контейнера проекта для Caddy, по умолчанию `app` |
| `PROXY_NETWORK` | внешняя сеть Caddy, по умолчанию `proxy_net` |
| `PANEL_CONTAINER_NAME` | имя контейнера панели (`sites-admin-panel-1`) |
| `SSH_DIR` | хостовый `~/.ssh`, монтируется в контейнер как `/root/.ssh` |
| `GIT_SSH_COMMAND` | команда SSH для git (ключ внутри контейнера) |
| `DATABASE_URL` | целевая PostgreSQL для сброса таблиц |
| `PUBLIC_BASE_URL` | публичный адрес панели (справочно) |

## Безопасность

- Пароли — argon2id, сессии — httpOnly/SameSite cookie, в БД только хеш токена.
- Rate-limit на логин, проверка `Origin` на изменяющих запросах.
- Команды выполняются без shell (массив аргументов), URL/ветки/пути валидируются.
- **`docker.sock` = фактически root на хосте.** Панель должна быть доступна только своей команде, за HTTPS (серверный Caddy), с сильным паролем. Не публикуй её без авторизации.

## Структура

```
backend/    FastAPI, SQLite, git/compose/db-сброс
frontend/   React + Vite + Tailwind
deploy/     пример Caddyfile
Dockerfile  multi-stage сборка панели
docker-compose.prod.yml
```

## Troubleshooting

- **Compose не находит проект**: убедись, что `DEPLOY_ROOT` смонтирован в контейнер по тому же пути, что и на хосте.
- **Caddy не видит контейнер**: проект и панель должны быть в одной external-сети `proxy_net`.
- **Ошибка `permission denied` на docker.sock**: контейнер запускается от root, сокет должен быть доступен.
- **Приватные репозитории**: проверь `SSH_DIR` и `GIT_SSH_COMMAND`; ключ должен быть добавлен в репозиторий.
