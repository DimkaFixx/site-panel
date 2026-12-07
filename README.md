# Site Admin — панель деплоя

Веб-панель для деплоя проектов на сервер через GitHub/GitVerse-репозитории и `docker-compose.prod.yml`. Даёт команде доступ к деплою без доступа к серверу.

## Возможности

- Вход по логину/паролю, несколько пользователей, роли `admin` / `member`.
- Один проект: репозиторий и ветка (выбором из списка). Задаётся через `PROJECT_REPO_URL` в `.env` и создаётся автоматически при первом старте; создавать и удалять проекты из панели нельзя.
- Репозиторий клонируется в `DEPLOY_ROOT/<repo>`; у проекта есть свой внутренний Caddy на `:80`, его имя задаётся в `.env`.
- У панели тоже есть внутренний Caddy; наружный `caddy_gateway` терминирует TLS и проксирует домены по именам контейнеров.
- Умная синхронизация git: `clone` / `pull` (fetch + hard reset) / полная перезаливка при смене репозитория.
- Деплой через `docker compose -p <slug> -f docker-compose.prod.yml up -d --build`.
- Остановка проекта одной кнопкой: контейнеры гасятся, данные в volumes сохраняются; повторный деплой поднимает стек заново.
- Live-логи деплоя (SSE) и история.
- Live-логи контейнеров проекта (все сервисы или выбранный сервис) через `docker compose logs --follow`.
- Редактирование `.env` проекта из панели — файл в корне проекта, доступ только у `admin`; изменения применяются при следующем деплое/перезапуске.
- Журнал аудита изменений настроек проекта и правок `.env` (страница «Аудит», только `admin`).
- Кнопка сброса БД PostgreSQL (удаляет все таблицы в `public`, саму БД не трогает).
- Страница с шаблоном/инструкцией для AI-агентов.
- Готовый `reverse_proxy`-upstream для серверного шлюза (домен настраивается заранее в Caddyfile).
- Маршрутизация через общую Docker-сеть `proxy_net`: `caddy_gateway` → внутренний Caddy сайта → приложение.

## Архитектура

```
Интернет
   │
   ▼
caddy_gateway (80/443, TLS, proxy_net)   ← общий шлюз сервера
   ├── домен панели -> sites-admin-panel-caddy:80 -> admin-panel:80
   └── домен сайта  -> project-caddy:80           -> app:<порт>

каждый сайт: внутренний Caddy (caddy:2-alpine) в app-net + proxy_net
```

Панель (`sites-admin-panel-1`) и её внутренний Caddy (`sites-admin-panel-caddy`) запускаются из `docker-compose.prod.yml`. Панель монтирует `/var/run/docker.sock` и каталог `DEPLOY_ROOT`, управляет проектом через Docker CLI + Compose. TLS заканчивается на `caddy_gateway`; внутренние Caddy слушают только `:80` и не публикуют порты.

`DEPLOY_ROOT` — **родительский каталог**. Проект клонируется в `DEPLOY_ROOT/<repo>`, где `<repo>` — имя репозитория из `PROJECT_REPO_URL` (без `.git`). Корень проекта — эта папка, и `.env` должен лежать в ней рядом с `docker-compose.prod.yml`. Старая схема, когда проект лежит прямо в `DEPLOY_ROOT`, тоже поддерживается.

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

Открой `http://localhost:5173`. Логин по умолчанию — из `ADMIN_USERNAME` / `ADMIN_PASSWORD`. Чтобы появился проект, задай `PROJECT_REPO_URL` (и при необходимости `PROJECT_BRANCH`) в `.env` до запуска — единственный проект создастся при старте.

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

Панель и задеплоенный сайт работают на том же сервере, где запущен серверный `caddy_gateway`. Домены в репозитории не хранятся — блоки с ними живут только в Caddyfile шлюза на сервере.

1. Создай сеть (если ещё нет):
   ```bash
   docker network create proxy_net
   ```
2. Подготовь `.env` (рядом с `docker-compose.prod.yml`):
   ```bash
   cp .env.example .env
   # обязательно поменяй ADMIN_PASSWORD, укажи DEPLOY_ROOT,
   # PANEL_CADDY_CONTAINER_NAME, PROJECT_CADDY_CONTAINER_NAME и PROJECT_REPO_URL
   ```
3. Собери и запусти:
   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   ```
   Поднимутся `sites-admin-panel-1` (панель) и `sites-admin-panel-caddy` (её внутренний Caddy). Если задан `PROJECT_REPO_URL`, единственный проект создастся автоматически при первом старте.
4. В Caddyfile **серверного шлюза** `caddy_gateway` добавь блоки для своих доменов. Внутри блока панели `reverse_proxy` должен смотреть на `sites-admin-panel-caddy:80`, внутри блока сайта — на `project-caddy:80`:
   ```caddyfile
   # внутри блока домена панели
   reverse_proxy sites-admin-panel-caddy:80

   # внутри блока домена сайта
   reverse_proxy project-caddy:80
   ```
   Сами домены задаются только в этом файле на сервере.
5. Перезагрузи шлюз. Без reload он продолжит отдавать старый конфиг, и для нового домена будет ошибка TLS:
   ```bash
   docker exec caddy_gateway caddy validate --config /etc/caddy/Caddyfile
   docker exec caddy_gateway caddy reload --config /etc/caddy/Caddyfile
   ```
6. Открой панель по её домену по HTTPS.

> Панель не управляет `caddy_gateway` и не редактирует его Caddyfile. Внутренний Caddy панели — `deploy/panel.Caddyfile`.

## Контракт проекта, который деплоится

Панель ожидает `docker-compose.prod.yml` в корне репозитория. Полная инструкция для агентов — на странице **«Шаблон для агентов»** (редактируется админом). Кратко:

- только `docker-compose.prod.yml`;
- в проекте есть сервис `caddy` (`caddy:2-alpine`) с `container_name: ${PROJECT_CADDY_CONTAINER_NAME}`;
- `caddy` слушает `:80` через `deploy/Caddyfile` и проксирует на приложение;
- `caddy` подключён к внутренней сети проекта и к внешней `proxy_net`, приложение — только к внутренней;
- приложение слушает любой внутренний порт (`0.0.0.0:<PORT>`), панель его не спрашивает;
- никаких публикаций `80/443` на хосте и своего TLS внутри проекта;
- секреты и `DATABASE_URL` — в `.env`;
- `restart: unless-stopped`, желательно healthcheck.

Панель передаёт `PROJECT_CADDY_CONTAINER_NAME` в окружение `docker compose` и после запуска проверяет, что контейнер с этим именем работает и подключён к `proxy_net`. Если проверка не прошла, деплой завершается ошибкой — иначе `caddy_gateway`, настроенный заранее, не сможет достучаться до сайта. Полный пример compose и Caddyfile — на странице **«Шаблон для агентов»**.

## Git-синхронизация

При каждом деплое панель определяет действие:

| Ситуация | Действие |
| --- | --- |
| Папки/`.git` нет | `git clone` |
| `origin` совпадает с репозиторием | `git fetch` + `checkout` + `git reset --hard origin/<branch>` |
| `origin` отличается (сменили репозиторий) | остановка контейнеров, полная перезаливка, сохранение `.env`/`.env.*` |

Docker volumes по умолчанию сохраняются. Удалить их можно галочкой при деплое.

## Редактирование `.env`

На странице проекта администратор может открыть и сохранить `.env`. Требования:

- файл лежит **в корне проекта**, рядом с `docker-compose.prod.yml`, то есть `DEPLOY_ROOT/<repo>/.env`;
- если файла нет, панель предложит его создать;
- изменения только записываются в файл и применяются при следующем деплое или перезапуске контейнеров;
- `.env` переживает обычный деплой (`git reset --hard` не трогает неотслеживаемые файлы) и полную перезаливку в той же папке (`.env`/`.env.*` сохраняются); при смене `PROJECT_REPO_URL` папка проекта меняется, поэтому `.env` нужно будет перенести;
- доступ только у роли `admin`; содержимое не пишется в логи, в аудит попадают только размер и sha256.

## Аудит

Изменения настроек проекта (`repo_url`, `branch`, `name`, `db_url`) и правки `.env` пишутся в журнал аудита: кто, когда, IP, какие поля, old→new (URL и пароли маскируются). Смотреть — страница **«Аудит»**, доступна только `admin`.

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
| `DEPLOY_ROOT` | абсолютный родительский каталог; проект клонируется в `DEPLOY_ROOT/<repo>`, `.env` — в корне проекта |
| `PROJECT_NAME` | отображаемое имя единственного проекта при автосиде |
| `PROJECT_REPO_URL` | репозиторий единственного проекта; при пустой БД проект создаётся при старте |
| `PROJECT_BRANCH` | ветка по умолчанию для автосида (по умолчанию `main`) |
| `PANEL_CADDY_CONTAINER_NAME` | имя внутреннего Caddy панели, по умолчанию `sites-admin-panel-caddy` |
| `PROJECT_CADDY_CONTAINER_NAME` | имя внутреннего Caddy проекта, по умолчанию `project-caddy` |
| `PROXY_NETWORK` | внешняя сеть Caddy, по умолчанию `proxy_net` |
| `PANEL_CONTAINER_NAME` | имя контейнера панели (`sites-admin-panel-1`) |
| `DATABASE_URL` | целевая PostgreSQL для сброса таблиц |
| `PUBLIC_BASE_URL` | публичный адрес панели (справочно) |

## Безопасность

- Пароли — argon2id, сессии — httpOnly/SameSite cookie, в БД только хеш токена.
- Rate-limit на логин, проверка `Origin` на изменяющих запросах, лимит размера тела.
- Команды выполняются без shell (массив аргументов), URL/ветки/пути валидируются; пароли в URL маскируются в логах.
- `.env` читает/пишет только `admin`, через фиксированный путь в корне проекта: симлинки отвергаются, запись атомарная с правами `0600`, итоговый путь обязан лежать внутри `DEPLOY_ROOT`.
- Раздача фронтенда защищена от path traversal: отдаются только файлы внутри собранного `dist`.
- **`docker.sock` = фактически root на хосте.** Панель должна быть доступна только своей команде, за HTTPS (серверный Caddy), с сильным паролем. Не публикуй её без авторизации.
- **Модель доверия:** любой авторизованный пользователь может менять `repo_url` и деплоить, то есть фактически запускать свой код с доступом к `docker.sock`. Admin-only `.env` — это защита от случайного просмотра, а не граница против злонамеренного участника. Все изменения `repo_url`/`branch`/`db_url` и правки `.env` пишутся в аудит. Добавляй в панель только доверенных людей.
- Блокируй destructive-опции для `member`: сброс БД и удаление volumes доступны только `admin`.

## Структура

```
backend/    FastAPI, SQLite, git/compose/db-сброс
frontend/   React + Vite + Tailwind
deploy/     panel.Caddyfile (внутренний Caddy панели)
Dockerfile  multi-stage сборка панели
docker-compose.prod.yml
```

## Troubleshooting

- **Compose не находит проект**: убедись, что `DEPLOY_ROOT` смонтирован в контейнер по тому же пути, что и на хосте, а проект лежит в `DEPLOY_ROOT/<repo>` (или legacy — прямо в `DEPLOY_ROOT`).
- **Редактор `.env` не видит файл**: проверь, что проект склонирован в `DEPLOY_ROOT/<repo>` и `.env` лежит в корне рядом с `docker-compose.prod.yml`. Если проект ещё не деплоился — сохранить `.env` нельзя, сначала деплой.
- **Caddy не видит контейнер**: внутренний Caddy сайта и `caddy_gateway` должны быть в одной external-сети `proxy_net`; проверь `container_name` и `docker network inspect proxy_net`.
- **`SSL_ERROR_INTERNAL_ERROR_ALERT` / нет сертификата**: у шлюза нет сертификата для запрошенного домена. Проверь, что домен добавлен в Caddyfile `caddy_gateway`, шлюз перезагружен (`docker exec caddy_gateway caddy reload --config /etc/caddy/Caddyfile`), A/AAAA-запись домена указывает на сервер, а порты 80/443 доступны извне и не заняты другим процессом. Логи выпуска: `docker logs -f caddy_gateway`.
- **`502 Bad Gateway`**: TLS уже работает, но шлюз не достучался до апстрима. `reverse_proxy` должен указывать на `sites-admin-panel-caddy:80` (панель) или `project-caddy:80` (сайт); контейнер должен быть в `proxy_net` и запущен. Диагностика: `docker logs --tail 80 caddy_gateway`, `docker network inspect proxy_net`, `docker exec caddy_gateway wget -qO- http://sites-admin-panel-caddy/api/health`. Остановленный проект тоже даёт 502 у шлюза — это ожидаемо.
- **Ошибка `permission denied` на docker.sock**: контейнер запускается от root, сокет должен быть доступен.
- **Репозиторий не клонируется**: панель не использует SSH-ключи. Репозиторий должен клонироваться без интерактивного ввода — публичный HTTPS, либо HTTPS-URL с токеном/credential helper.
