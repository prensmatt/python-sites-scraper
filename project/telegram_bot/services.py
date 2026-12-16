from telegram import Bot
from django.conf import settings


async def send_news_telegram(chat_id, title, description, url):
    bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)

    message = (
        "New article matching your interests!\n\n"
        f"Title: {title}\n\n"
        f"Description:\n{description}\n\n"
        f"Read more:\n{url}"
    )

    async with bot:
        await bot.send_message(
            chat_id=chat_id,
            text=message
        )