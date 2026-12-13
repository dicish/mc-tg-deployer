# mc-tg-deployer

Telegram-бот для быстрого развёртывания и управления Minecraft-серверами в Docker на домашнем ноутбуке или Linux-сервере.

Выбираешь в боте **ядро**, **версию**, **ОЗУ**, закидываешь **архив с модами** или **карту** (до **2 ГБ** прямо в Telegram через локальный Bot API) — бот сам поднимает сервер на базе `itzg/docker-minecraft-server`, настраивает его и выдаёт адрес для подключения.

---

## Возможности

- **Мастер создания сервера в Telegram:**
  - Ядра: `Vanilla`, `Paper`, `Purpur`, `Fabric`, `Forge`, `NeoForge`
  - Любая версия Minecraft (нужная версия Java подтягивается автоматически внутри Docker-образа)
  - Настройка ОЗУ и режима (`лицензия` / `пиратка`)
  - Загрузка архивов с модами (`.zip` / `.jar`) и миров (`.zip` с автопоиском `level.dat`) **до 2 ГБ**
- **Удобное управление:**
  - Старт / Стоп / Рестарт (с автоостановкой предыдущего активного сервера, чтобы не забивать ОЗУ)
  - Просмотр последних логов консоли
  - Отправка команд через RCON (`/op`, `/whitelist`, `/gamemode` и т.д.)
  - Бэкап мира в `.zip`
  - Мониторинг ресурсов ноута (CPU / RAM / диск)
- **Безопасность:** доступ только по белому списку Telegram ID (`ALLOWED_USERS`)
- **Гибкая сеть:** поддержка `playit.gg`, своего VPS (`frp`) и моста для `Radmin VPN`

---

## Архитектура

```text
Telegram App ──▶ Local Telegram Bot API (до 2 ГБ) ──▶ mc-tg-bot (aiogram + Docker SDK)
                                                               │
                                                               ▼
                                                itzg/docker-minecraft-server (:25565)
                                                               │
                                          ┌────────────────────┼────────────────────┐
                                          ▼                    ▼                    ▼
                                      playit.gg           VPS (frpc/frps)     Radmin Bridge
```

---

## Быстрый старт

### 1. Подготовка

Нужны установленные **Docker** и **Docker Compose** (на Linux-ноуте).

1. Получи токен бота у [@BotFather](https://t.me/BotFather).
2. Получи `API_ID` и `API_HASH` на [my.telegram.org](https://my.telegram.org) (нужны для локального Bot API, чтобы кидать архивы до 2 ГБ).
3. Узнай свой Telegram ID (например, через [@userinfobot](https://t.me/userinfobot)).

### 2. Настройка `.env`

```bash
cp .env.example .env
nano .env
```

Обязательно заполни:
- `BOT_TOKEN`
- `ALLOWED_USERS`
- `TELEGRAM_API_ID` и `TELEGRAM_API_HASH`
- `HOST_SERVERS_DIR` — абсолютный путь к папке `servers` на хосте (например, `/home/api/mc-tg-deployer/servers`)
- `TUNNEL_MODE` и `SERVER_PUBLIC_ADDRESS`

### 3. Запуск

Базовый запуск (бот + локальный Bot API):
```bash
docker compose up -d --build
```

С туннелем **playit.gg**:
```bash
docker compose --profile playit up -d --build
```

С туннелем через **свой VPS (FRP)**:
```bash
docker compose --profile frp up -d --build
```

---

## Варианты сети (как друзья подключаются)

### Вариант 1: `playit.gg` (проще всего для друзей)
Друзьям **ничего не нужно устанавливать**.

1. Запусти с профилем `playit`:
   ```bash
   docker compose --profile playit up -d
   ```
2. Посмотри логи агента, чтобы получить ссылку привязки:
   ```bash
   docker logs mc-tunnel-playit
   ```
3. Перейди по ссылке, создай в личном кабинете playit.gg туннель **Minecraft Java** на локальный порт `25565`.
4. Скопируй выданный адрес (`something.gl.joinmc.link`) в `.env` → `SERVER_PUBLIC_ADDRESS` и `SECRET_KEY` в `PLAYIT_SECRET_KEY`.

### Вариант 2: Свой VPS (`frp`) — минимальный пинг и свой IP
1. На VPS скопируй папку `deploy/frp/vps/`, создай `frps.toml` из `frps.toml.example`, задай свой секретный `auth.token` и запусти:
   ```bash
   docker compose up -d
   ```
   Открой на VPS порты `7000/tcp` (для туннеля) и `25565/tcp` (для Minecraft).
2. На ноуте скопируй `deploy/frp/frpc.toml.example` → `deploy/frp/frpc.toml`, укажи IP своего VPS и тот же `auth.token`.
3. В `.env` пропиши `TUNNEL_MODE=frp` и `SERVER_PUBLIC_ADDRESS=ВАШ_VPS_IP:25565`.
4. Запусти `docker compose --profile frp up -d`.

### Вариант 3: `Radmin VPN` (важный нюанс для Linux)
У **Radmin VPN нет нативного клиента под Linux**, поэтому напрямую на Linux-ноуте его поставить нельзя. Есть 2 решения:

1. **Мост через твой Windows-ПК** (если ты сам играешь с Windows, где стоит Radmin VPN):
   Запусти от имени Администратора скрипт `deploy/radmin-bridge/windows-bridge.ps1`:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\deploy\radmin-bridge\windows-bridge.ps1 -Action enable -LaptopIp 192.168.68.68 -Port 25565
   ```
   В `.env` укажи `TUNNEL_MODE=radmin` и `SERVER_PUBLIC_ADDRESS=<Radmin-IP-твоего-ПК>:25565`.
2. **Linux-аналог Radmin VPN — ZeroTier / Tailscale:** ставится на ноут и друзьям за 1 минуту, работает напрямую без Windows-посредника (`TUNNEL_MODE=zerotier`).

---

## Прокси для Telegram (если на ноуте нет VPN)

Если `api.telegram.org` не открывается напрямую с ноута, можно пустить через прокси **только Telegram** — игровой трафик Minecraft останется прямым без лишнего пинга.

Добавь в `.env`:
```env
TG_PROXY_URL=http://user:pass@proxy-host:port
# или SOCKS5:
# TG_PROXY_URL=socks5://user:pass@proxy-host:port
```

- При `USE_LOCAL_BOT_API=true` прокси автоматически пробрасывается в контейнер `telegram-bot-api` (`TELEGRAM_PROXY`).
- При `USE_LOCAL_BOT_API=false` прокси используется напрямую в `aiogram` через `aiohttp-socks`.

---

## Cloudflare Worker + Веб-загрузчик (работа без VPN и без лимита 20 МБ)

Если `api.telegram.org` не открывается с ноута напрямую и нет прокси/VPN:

1. Зайди на [dash.cloudflare.com](https://dash.cloudflare.com/) → **Workers & Pages** → **Create Worker**.
2. Вставь код из `deploy/cloudflare-worker/worker.js` и нажми **Deploy**.
3. Скопируй выданный URL (`https://<name>.<subdomain>.workers.dev`) в `.env`:
   ```env
   USE_LOCAL_BOT_API=false
   BOT_API_URL=https://<name>.<subdomain>.workers.dev
   WEB_UPLOAD_ENABLED=true
   WEB_UPLOAD_PORT=8090
   WEB_UPLOAD_PUBLIC_URL=http://192.168.68.68:8090
   ```
4. Запусти `docker compose up -d --build`.

Теперь бот работает 24/7 через бесплатный Cloudflare Worker, а для больших сборок модов и карт (хоть 5 ГБ) бот выдаёт временную ссылку на встроенную веб-страницу Drag & Drop на порту `8090`.

---

## Статус разработки

- [x] Каркас проекта, Docker Compose, локальный Bot API, конфиги туннелей (`playit`, `frp`, `radmin-bridge`)
- [x] Движок управления Docker-контейнерами Minecraft, RCON и распаковкой архивов
- [x] Telegram-бот на `aiogram` (мастер создания + панель управления)
- [ ] Тестирование и деплой на ноуте
