
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
)
from django.conf import settings
from asgiref.sync import sync_to_async

from news.models import Keyword, SubscriberKeyword

from email_bot.commands import (
    subscribe_email,
    unsubscribe_email,
    get_email_subscriptions,
)


# --------------------------------------------------
# START COMMAND
# --------------------------------------------------

async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    chat_id = update.effective_chat.id

    await update.message.reply_text(
        f"Welcome to News Notification Bot!\n\n"
        f"Your Telegram Chat ID: {chat_id}\n\n"
        f"Use /help to see available commands."
    )


# --------------------------------------------------
# HELP COMMAND
# --------------------------------------------------

async def help_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = """
Available commands:

GENERAL:
 /start - Start the bot
 /help - Show commands
 /keywords - Show available keywords

TELEGRAM SUBSCRIPTIONS:
 /subscribe keyword
 /unsubscribe keyword
 /mysubscriptions

EMAIL SUBSCRIPTIONS:
 /subscribe_email email keyword
 /unsubscribe_email email keyword
 /my_email_subscriptions email
"""

    await update.message.reply_text(message)


# --------------------------------------------------
# SHOW KEYWORDS
# --------------------------------------------------

async def keywords_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    keywords = await sync_to_async(list)(
        Keyword.objects.values_list("name", flat=True)
    )

    if not keywords:
        await update.message.reply_text(
            "No keywords available."
        )
        return

    message = "Available keywords:\n\n"

    for keyword in keywords:
        message += f"- {keyword}\n"

    await update.message.reply_text(message)


# --------------------------------------------------
# TELEGRAM SUBSCRIBE
# --------------------------------------------------

async def subscribe(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if len(context.args) != 1:
        await update.message.reply_text(
            "Usage: /subscribe keyword"
        )
        return

    keyword_name = context.args[0].strip().lower()
    chat_id = str(update.effective_chat.id)

    keyword = await sync_to_async(
        Keyword.objects.filter(name=keyword_name).first
    )()

    if keyword is None:
        await update.message.reply_text(
            "Keyword not found."
        )
        return

    _, created = await sync_to_async(
        SubscriberKeyword.objects.get_or_create
    )(
        chat_id=chat_id,
        keyword=keyword,
    )

    if created:
        message = f"Subscribed to {keyword.name}."
    else:
        message = f"Already subscribed to {keyword.name}."

    await update.message.reply_text(message)


# --------------------------------------------------
# TELEGRAM UNSUBSCRIBE
# --------------------------------------------------

async def unsubscribe(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if len(context.args) != 1:
        await update.message.reply_text(
            "Usage: /unsubscribe keyword"
        )
        return

    keyword_name = context.args[0].strip().lower()
    chat_id = str(update.effective_chat.id)

    deleted, _ = await sync_to_async(
        SubscriberKeyword.objects.filter(
            chat_id=chat_id,
            keyword__name=keyword_name,
        ).delete
    )()

    if deleted:
        message = f"Unsubscribed from {keyword_name}."
    else:
        message = "Subscription not found."

    await update.message.reply_text(message)


# --------------------------------------------------
# SHOW TELEGRAM SUBSCRIPTIONS
# --------------------------------------------------

async def mysubscriptions(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    chat_id = str(update.effective_chat.id)

    subscriptions = await sync_to_async(list)(
        SubscriberKeyword.objects.filter(
            chat_id=chat_id
        ).select_related("keyword").values_list(
            "keyword__name",
            flat=True,
        )
    )

    if not subscriptions:
        await update.message.reply_text(
            "You have no Telegram subscriptions."
        )
        return

    message = "Your Telegram subscriptions:\n\n"

    for keyword in subscriptions:
        message += f"- {keyword}\n"

    await update.message.reply_text(message)


# --------------------------------------------------
# EMAIL SUBSCRIBE
# --------------------------------------------------

async def subscribe_email_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if len(context.args) != 2:
        await update.message.reply_text(
            "Usage: /subscribe_email email keyword"
        )
        return

    email, keyword = context.args

    success, message = await subscribe_email(
        email,
        keyword,
    )

    await update.message.reply_text(message)


# --------------------------------------------------
# EMAIL UNSUBSCRIBE
# --------------------------------------------------

async def unsubscribe_email_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if len(context.args) != 2:
        await update.message.reply_text(
            "Usage: /unsubscribe_email email keyword"
        )
        return

    email, keyword = context.args

    success, message = await unsubscribe_email(
        email,
        keyword,
    )

    await update.message.reply_text(message)


# --------------------------------------------------
# SHOW EMAIL SUBSCRIPTIONS
# --------------------------------------------------

async def my_email_subscriptions_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if len(context.args) != 1:
        await update.message.reply_text(
            "Usage: /my_email_subscriptions email"
        )
        return

    email = context.args[0]

    subscriptions = await get_email_subscriptions(email)

    if not subscriptions:
        await update.message.reply_text(
            "You have no email subscriptions."
        )
        return

    message = (
        f"Email subscriptions for {email}:\n\n"
    )

    for keyword in subscriptions:
        message += f"- {keyword}\n"

    await update.message.reply_text(message)


# --------------------------------------------------
# CREATE BOT
# --------------------------------------------------

def create_bot():

    application = (
        Application.builder()
        .token(settings.TELEGRAM_BOT_TOKEN)
        .build()
    )

    # General commands
    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        CommandHandler("help", help_command)
    )

    application.add_handler(
        CommandHandler("keywords", keywords_command)
    )

    # Telegram subscription commands
    application.add_handler(
        CommandHandler("subscribe", subscribe)
    )

    application.add_handler(
        CommandHandler("unsubscribe", unsubscribe)
    )

    application.add_handler(
        CommandHandler("mysubscriptions", mysubscriptions)
    )

    # Email subscription commands
    application.add_handler(
        CommandHandler(
            "subscribe_email",
            subscribe_email_command,
        )
    )

    application.add_handler(
        CommandHandler(
            "unsubscribe_email",
            unsubscribe_email_command,
        )
    )

    application.add_handler(
        CommandHandler(
            "my_email_subscriptions",
            my_email_subscriptions_command,
        )
    )

    return application
