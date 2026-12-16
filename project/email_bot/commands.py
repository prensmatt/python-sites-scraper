
from asgiref.sync import sync_to_async
from django.core.validators import validate_email
from django.core.exceptions import ValidationError

from news.models import Keyword, EmailSubscriberKeyword


def normalize_email(email):
    email = email.strip().lower()

    try:
        validate_email(email)
    except ValidationError:
        return None

    return email


async def subscribe_email(email, keyword_name):
    email = normalize_email(email)

    if email is None:
        return False, "Invalid email address."

    keyword_name = keyword_name.strip().lower()

    keyword = await sync_to_async(
        Keyword.objects.filter(name=keyword_name).first
    )()

    if keyword is None:
        return False, "Keyword not found."

    _, created = await sync_to_async(
        EmailSubscriberKeyword.objects.get_or_create
    )(
        email=email,
        keyword=keyword,
    )

    if created:
        return True, f"{email} subscribed to {keyword.name}."

    return True, f"{email} is already subscribed to {keyword.name}."


async def unsubscribe_email(email, keyword_name):
    email = normalize_email(email)

    if email is None:
        return False, "Invalid email address."

    keyword_name = keyword_name.strip().lower()

    deleted, _ = await sync_to_async(
        EmailSubscriberKeyword.objects.filter(
            email=email,
            keyword__name=keyword_name,
        ).delete
    )()

    if deleted:
        return True, f"{email} unsubscribed from {keyword_name}."

    return False, "Subscription not found."


async def get_email_subscriptions(email):
    email = normalize_email(email)

    if email is None:
        return []

    return await sync_to_async(list)(
        EmailSubscriberKeyword.objects.filter(
            email=email
        ).select_related("keyword").values_list(
            "keyword__name",
            flat=True,
        )
    )
