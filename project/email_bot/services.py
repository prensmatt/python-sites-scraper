from django.core.mail import send_mail
from django.conf import settings


def send_news_email(recipient, title, description, url):
    subject = f"New article: {title}"

    message = f"""
Hello!

A new article matching your interests has been published.

Title: {title}

Description:
{description}

Read more:
{url}
"""

    return send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[recipient],
        fail_silently=False,
    )