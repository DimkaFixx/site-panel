# Структура проекта для агентов

Этот документ описывает, как должен быть устроен репозиторий, чтобы панель деплоя смогла его запустить на сервере. Копируй правила в `AGENTS.md` / `CLAUDE.md` проекта.

Схема как у эталонного проекта: у каждого сайта есть **свой внутренний Caddy** на `:80`, а серверный `caddy_gateway` терминирует TLS и проксирует домен на этот внутренний Caddy по имени контейнера.

```
caddy_gateway (80/443, TLS, proxy_net)
└── → ${PROJECT_CADDY_CONTAINER_NAME}:80 → app:<внутренний порт>
```

## Жёсткие требования

1. **Запуск только через `docker-compose.prod.yml`** в корне репозитория. Другие compose-файлы не используются.
2. **Не публикуй порты `80` и `443`** (`ports:`) и не поднимай свой TLS. Внешний вход — только `caddy_gateway` на сервере.
3. В проекте обязателен **внутренний сервис `caddy`** (`caddy:2-alpine`):
   - `container_name: ${PROJECT_CADDY_CONTAINER_NAME}` — имя передаёт панель, по нему заранее настроен `caddy_gateway`;
   - слушает `:80` через `deploy/Caddyfile`;
   - подключён к внутренней сети проекта (`app-net`) **и** к внешней `proxy_net`.
4. Приложение и остальные сервисы подключаются только к `app-net`. Приложение слушает `0.0.0.0:<PORT>` (не `127.0.0.1`), порт может быть любым (`3000`, `8000`, `8080` и т.д.). Внутренний Caddy проксирует на этот порт.
5. Внешняя сеть `proxy_net`:
   ```yaml
   networks:
     proxy_net:
       external: true
   ```
6. Секреты и настройки — в `.env` **в корне проекта**, рядом с `docker-compose.prod.yml` (не коммить). Compose читает его автоматически. Не клади `.env` в подпапки: панель редактирует `.env` только в корне проекта (`DEPLOY_ROOT/<repo>/.env`).
7. У каждого долгоживущего сервиса: `restart: unless-stopped`, при возможности `healthcheck`.
8. Используй multi-stage сборку и `.dockerignore`, чтобы образ был маленьким.
9. БД — PostgreSQL. Строка подключения берётся из `DATABASE_URL`. Миграции/создание схемы должны запускаться при старте контейнера.

## Обязательный `docker-compose.prod.yml`

```yaml
services:
  app:
    build: .
    restart: unless-stopped
    env_file: .env
    environment:
      DATABASE_URL: ${DATABASE_URL}
    expose:
      - "3000"            # внутренний порт приложения
    networks:
      - app-net
    healthcheck:
      test: ["CMD-SHELL", "wget -qO- http://127.0.0.1:3000/health || exit 1"]
      interval: 10s
      timeout: 5s
      retries: 5

  caddy:
    image: caddy:2-alpine
    container_name: ${PROJECT_CADDY_CONTAINER_NAME:-project-caddy}
    restart: unless-stopped
    depends_on:
      - app
    volumes:
      - ./deploy/Caddyfile:/etc/caddy/Caddyfile:ro
      - caddy-data:/data
      - caddy-config:/config
    networks:
      - app-net
      - proxy_net

volumes:
  caddy-data:
  caddy-config:

networks:
  app-net:
  proxy_net:
    external: true
```

## Обязательный `deploy/Caddyfile`

```caddyfile
:80 {
    reverse_proxy app:3000
}
```

`app:3000` — имя сервиса из compose и его внутренний порт. Меняй только эти два значения, если у тебя другой сервис или порт.

## Как это связано с сервером

- Панель передаёт `PROJECT_CADDY_CONTAINER_NAME` в окружение `docker compose`, поэтому подстановка в `container_name` работает автоматически.
- В Caddyfile `caddy_gateway` блок для домена сайта проксирует на внутренний Caddy проекта:
  ```caddyfile
  encode zstd gzip
  reverse_proxy project-caddy:80
  ```
  где `project-caddy` — значение `PROJECT_CADDY_CONTAINER_NAME` из `.env` панели. Сам домен задаётся только в Caddyfile шлюза на сервере.
- После деплоя панель проверяет, что контейнер `${PROJECT_CADDY_CONTAINER_NAME}` запущен и подключён к `proxy_net`. Если это не так — деплой падает с ошибкой.

## Переменные окружения

`.env` обязан лежать в корне проекта — в той же папке, что и `docker-compose.prod.yml` (`DEPLOY_ROOT/<repo>/.env`). Этот файл админ редактирует из панели, и он должен переживать деплой.

Минимальный `.env`:

```env
DATABASE_URL=postgresql://user:password@db-host:5432/dbname
# добавь свои секреты: JWT_SECRET, API_KEY и т.д.
```

`DATABASE_URL` должна быть доступна из контейнера приложения.

## Dockerfile по языкам

Порты ниже — внутренние. Наружу их не публикуй; внутренний Caddy проксирует на них.

### Node.js

```dockerfile
FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:22-alpine
WORKDIR /app
ENV NODE_ENV=production
COPY package*.json ./
RUN npm ci --omit=dev
COPY --from=build /app/dist ./dist
ENV PORT=3000
EXPOSE 3000
CMD ["node", "dist/index.js"]
```

`deploy/Caddyfile`: `reverse_proxy app:3000`.

### Python

```dockerfile
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

`deploy/Caddyfile`: `reverse_proxy app:8000`.

### Go

```dockerfile
FROM golang:1.23-alpine AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -o /out/app ./...

FROM alpine:3.20
COPY --from=build /out/app /app
EXPOSE 8080
CMD ["/app"]
```

`deploy/Caddyfile`: `reverse_proxy app:8080`.

### Java (Maven)

```dockerfile
FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /src
COPY pom.xml ./
RUN mvn -q dependency:go-offline
COPY src ./src
RUN mvn -q package -DskipTests

FROM eclipse-temurin:21-jre
COPY --from=build /src/target/*.jar /app.jar
EXPOSE 8080
CMD ["java", "-jar", "/app.jar"]
```

`deploy/Caddyfile`: `reverse_proxy app:8080`.

### .NET

```dockerfile
FROM mcr.microsoft.com/dotnet/sdk:8.0 AS build
WORKDIR /src
COPY . .
RUN dotnet publish -c Release -o /out

FROM mcr.microsoft.com/dotnet/aspnet:8.0
WORKDIR /app
COPY --from=build /out .
ENV ASPNETCORE_URLS=http://+:8080
EXPOSE 8080
CMD ["dotnet", "MyApp.dll"]
```

`deploy/Caddyfile`: `reverse_proxy app:8080`.

### PHP

```dockerfile
FROM php:8.3-fpm-alpine
WORKDIR /var/www/html
COPY . .
RUN docker-php-ext-install pdo pdo_pgsql
EXPOSE 9000
```

Для PHP добавь внутренний сервис nginx (`listen 8080`) в `app-net` и проксируй Caddy на него: `reverse_proxy nginx:8080`. Сам PHP-FPM остаётся внутренним сервисом и в `proxy_net` не подключается.

### Статический сайт (React/Vue/Svelte)

```dockerfile
FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 8080
```

`nginx.conf` слушает внутренний `8080`, а Caddy проксирует `reverse_proxy frontend:8080`.

## Чек-лист перед деплоем

- [ ] `docker-compose.prod.yml` лежит в корне.
- [ ] Есть отдельный сервис `caddy` (`caddy:2-alpine`).
- [ ] У `caddy` стоит `container_name: ${PROJECT_CADDY_CONTAINER_NAME}`.
- [ ] `caddy` слушает `:80` и проксирует на внутренний сервис/порт приложения.
- [ ] `caddy` подключён к `app-net` и `proxy_net`; остальные сервисы — только к `app-net`.
- [ ] Нет публикации `80/443` (`ports:`) и своего TLS.
- [ ] `deploy/Caddyfile` существует и совпадает с именами сервисов/портами в compose.
- [ ] `.env` лежит в корне проекта (рядом с `docker-compose.prod.yml`) и содержит `DATABASE_URL` и нужные секреты.
- [ ] Есть `restart: unless-stopped` и healthcheck.
- [ ] У `caddy` есть volumes для `/data` и `/config`.
