# NazarSafe — бот для Telegram Business

Сохраняет удалённые и изменённые сообщения собеседников и исчезающие медиа.

## Запуск
1. В @BotFather: создайте бота → **Bot Settings → Business Mode → Turn on**.
2. `cp .env.example .env` и впишите `BOT_TOKEN`.
3. `pip install -r requirements.txt && python -m bot`
   или `docker build -t multimod . && docker run -d --env-file .env -v $PWD/data:/app/data multimod`

## Подключение (пользователю, нужен Premium)
Настройки → Telegram Business → Чат-боты → @ваш_бот.

## Функции
- 🗑 удалённые сообщения (текст и медиа)
- ✏️ изменённые сообщения (было / стало)
- 🔥 исчезающие фото/видео/голосовые/кружки — ответьте на них любым сообщением
- ⚙️ /settings — вкл/выкл каждого типа уведомлений, /stats — для админов

## Запуск через GitHub Actions (без сервера)
1. Settings → Secrets and variables → Actions: добавьте `BOT_TOKEN` и `ADMIN_IDS`.
2. Actions → **Run bot** → Run workflow (или просто запушьте в `main`).

Каждый запуск работает ~5ч45м, следующий стартует из очереди. База хранится
зашифрованной в кэше Actions. Между запусками бывает пауза в несколько секунд,
а если в репозитории 60 дней нет коммитов, GitHub отключает расписание.
