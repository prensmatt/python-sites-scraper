
from django.utils import timezone

from news.models import (
    SubscriberKeyword,
    TelegramNotification,
)

from telegram_bot.services import send_news_telegram


def notify_telegram_subscribers(news, matched_keywords):

    if not matched_keywords:
        return

    chat_ids = (
        SubscriberKeyword.objects.filter(
            keyword__in=matched_keywords
        )
        .values_list("chat_id", flat=True)
        .distinct()
    )

    for chat_id in chat_ids:

        notification, created = (
            TelegramNotification.objects.get_or_create(
                news=news,
                chat_id=chat_id,
            )
        )

        if not created and notification.sent_at is not None:
            print(
                f"[TELEGRAM SKIPPED] chat_id={chat_id} "
                f"| article_id={news.pk} | already sent"
            )
            continue

        try:
            import asyncio

            asyncio.run(
                send_news_telegram(
                    chat_id=chat_id,
                    title=news.title,
                    description=news.description,
                    url=news.url,
                )
            )

            notification.sent_at = timezone.now()
            notification.save(update_fields=["sent_at"])

            print(
                f"[TELEGRAM SENT] chat_id={chat_id} "
                f"| article_id={news.pk}"
            )

        except Exception as exc:
            print(
                f"[TELEGRAM ERROR] chat_id={chat_id} "
                f"| article_id={news.pk} | {exc}"
            )
