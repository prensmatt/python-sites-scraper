
from django.utils import timezone

from news.models import (
    EmailSubscriberKeyword,
    EmailNotification,
)

from email_bot.services import send_news_email


def notify_email_subscribers(news, matched_keywords):

    if not matched_keywords:
        return

    emails = (
        EmailSubscriberKeyword.objects.filter(
            keyword__in=matched_keywords
        )
        .values_list("email", flat=True)
        .distinct()
    )

    for email in emails:

        notification, created = (
            EmailNotification.objects.get_or_create(
                news=news,
                recipient=email,
            )
        )

        if not created and notification.sent_at is not None:
            print(
                f"[EMAIL SKIPPED] email={email} "
                f"| article_id={news.pk} | already sent"
            )
            continue

        try:
            send_news_email(
                recipient=email,
                title=news.title,
                description=news.description,
                url=news.url,
            )

            notification.sent_at = timezone.now()
            notification.save(update_fields=["sent_at"])

            print(
                f"[EMAIL SENT] email={email} "
                f"| article_id={news.pk}"
            )

        except Exception as exc:
            print(
                f"[EMAIL ERROR] email={email} "
                f"| article_id={news.pk} | {exc}"
            )
