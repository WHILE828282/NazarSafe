"""Извлечение и повторная отправка медиа из сообщений."""
from aiogram import Bot
from aiogram.types import BufferedInputFile, Message

# тип -> (метод бота, имя параметра, имя файла по умолчанию)
SENDERS = {
    "photo": ("send_photo", "photo", "photo.jpg"),
    "video": ("send_video", "video", "video.mp4"),
    "animation": ("send_animation", "animation", "animation.mp4"),
    "voice": ("send_voice", "voice", "voice.ogg"),
    "video_note": ("send_video_note", "video_note", "video_note.mp4"),
    "audio": ("send_audio", "audio", "audio.mp3"),
    "document": ("send_document", "document", "file"),
    "sticker": ("send_sticker", "sticker", "sticker.webp"),
}

# как медиа называется внутри текста уведомления
MEDIA_LABELS = {
    "photo": "фото",
    "video": "видео",
    "animation": "гифка",
    "voice": "голосовое",
    "video_note": "кружок",
    "audio": "аудио",
    "document": "файл",
    "sticker": "стикер",
}

# заголовок для исчезающих медиа
TIMED_TITLES = {
    "photo": "Исчезающее фото",
    "video": "Исчезающее видео",
    "voice": "Исчезающее голосовое",
    "video_note": "Исчезающий кружок",
}
TIMED_TYPES = set(TIMED_TITLES)

NO_CAPTION = {"sticker", "video_note"}


def extract_media(m: Message) -> tuple[str | None, str | None]:
    if m.photo:
        return "photo", m.photo[-1].file_id
    for kind in ("video", "animation", "voice", "video_note", "audio", "document", "sticker"):
        obj = getattr(m, kind, None)
        if obj:
            return kind, obj.file_id
    return None, None


async def send_media(
    bot: Bot, chat_id: int, media_type: str, file_id: str,
    caption: str | None = None, download: bool = False,
) -> None:
    """Отправляет медиа по file_id. download=True — сначала скачать файл
    (нужно для исчезающих медиа, у которых file_id может перестать работать)."""
    method_name, param, filename = SENDERS[media_type]
    payload = file_id
    if download:
        f = await bot.get_file(file_id)
        buf = await bot.download_file(f.file_path)
        payload = BufferedInputFile(buf.read(), filename=filename)
    kwargs = {param: payload}
    if caption and media_type not in NO_CAPTION:
        kwargs["caption"] = caption[:1024]
    # у стикеров и кружков нет подписи — шлём текст перед ними
    if caption and media_type in NO_CAPTION:
        await bot.send_message(chat_id, caption)
    await getattr(bot, method_name)(chat_id, **kwargs)
