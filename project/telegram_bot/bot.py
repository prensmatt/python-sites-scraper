from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
)
from django.conf import settings
from asgiref.sync import sync_to_async
from django.db import transaction

from news.models import Keyword, SubscriberKeyword
from news.services.keyword_normalizer import normalize_keyword
from news.services.keyword_resolver import resolve_keyword

from email_bot.commands import (
    subscribe_email,
    unsubscribe_email,
    get_email_subscriptions,
)


MAX_TELEGRAM_KEYWORDS = 5


# --------------------------------------------------
# DATABASE OPERATIONS
# --------------------------------------------------

def subscribe_telegram_keyword(chat_id, keyword_name):
    with transaction.atomic():
        keyword = resolve_keyword(keyword_name)

        if keyword is None:
            normalized = normalize_keyword(keyword_name)

            if not normalized:
                return "invalid", None

            keyword, _ = Keyword.objects.get_or_create(
                name=normalized
            )

        existing = SubscriberKeyword.objects.filter(
            chat_id=chat_id,
            keyword=keyword,
        ).exists()

        if existing:
            return "already", keyword.name

        count = SubscriberKeyword.objects.filter(
            chat_id=chat_id
        ).count()

        if count >= MAX_TELEGRAM_KEYWORDS:
            return "limit", count

        SubscriberKeyword.objects.create(
            chat_id=chat_id,
            keyword=keyword,
        )

        return "created", keyword.name


# --------------------------------------------------
# START
# --------------------------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id

    await update.message.reply_text(
        f"Welcome to News Notification Bot!\n\n"
        f"Your Telegram Chat ID: {chat_id}\n\n"
        f"You can subscribe to up to 5 custom keywords.\n"
        f"Use /help to see available commands."
    )


# --------------------------------------------------
# HELP
# --------------------------------------------------

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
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

Maximum: 5 keywords per Telegram user.
You can use custom and multi-word keywords.

EMAIL SUBSCRIPTIONS:
/subscribe_email email keyword
/unsubscribe_email email keyword
/my_email_subscriptions email
"""

    await update.message.reply_text(message)


# --------------------------------------------------
# SHOW KEYWORDS
# --------------------------------------------------

async def keywords_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keywords = await sync_to_async(list)(
        Keyword.objects.values_list("name", flat=True)
    )

    if not keywords:
        await update.message.reply_text("No keywords available.")
        return

    message = "Available keywords:\n\n"
    message += "\n".join(f"- {keyword}" for keyword in keywords)

    await update.message.reply_text(message)


# --------------------------------------------------
# TELEGRAM SUBSCRIBE
# --------------------------------------------------

async def subscribe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "Usage: /subscribe keyword\n"
            "Example: /subscribe artificial intelligence"
        )
        return

    keyword_name = " ".join(context.args).strip()
    chat_id = str(update.effective_chat.id)

    if not keyword_name:
        await update.message.reply_text("Keyword cannot be empty.")
        return

    status, result = await sync_to_async(
        subscribe_telegram_keyword
    )(chat_id, keyword_name)

    if status == "created":
        message = f"Successfully subscribed to '{result}'."

    elif status == "already":
        message = f"You are already subscribed to '{result}'."

    elif status == "invalid":
        message = "Keyword cannot be empty."

    else:
        message = (
            f"Subscription limit reached ({MAX_TELEGRAM_KEYWORDS}).\n"
            "Unsubscribe from a keyword before adding another."
        )

    await update.message.reply_text(message)


# --------------------------------------------------
# TELEGRAM UNSUBSCRIBE
# --------------------------------------------------

async def unsubscribe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "Usage: /unsubscribe keyword"
        )
        return

    keyword_name = " ".join(context.args).strip()
    chat_id = str(update.effective_chat.id)

    keyword = await sync_to_async(resolve_keyword)(keyword_name)

    if keyword is None:
        await update.message.reply_text("Subscription not found.")
        return

    deleted, _ = await sync_to_async(
        SubscriberKeyword.objects.filter(
            chat_id=chat_id,
            keyword=keyword,
        ).delete
    )()

    if deleted:
        message = f"Unsubscribed from '{keyword.name}'."
    else:
        message = "Subscription not found."

    await update.message.reply_text(message)


# --------------------------------------------------
# MY TELEGRAM SUBSCRIPTIONS
# --------------------------------------------------

async def mysubscriptions(update: Update, context: ContextTypes.DEFAULT_TYPE):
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

    message = (
        f"Your Telegram subscriptions "
        f"({len(subscriptions)}/{MAX_TELEGRAM_KEYWORDS}):\n\n"
    )

    message += "\n".join(f"- {keyword}" for keyword in subscriptions)

    await update.message.reply_text(message)


# --------------------------------------------------
# EMAIL SUBSCRIBE
# --------------------------------------------------

async def subscribe_email_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if len(context.args) != 2:
        await update.message.reply_text(
            "Usage: /subscribe_email email keyword"
        )
        return

    email, keyword = context.args

    success, message = await subscribe_email(email, keyword)

    await update.message.reply_text(message)


# --------------------------------------------------
# EMAIL UNSUBSCRIBE
# --------------------------------------------------

async def unsubscribe_email_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if len(context.args) != 2:
        await update.message.reply_text(
            "Usage: /unsubscribe_email email keyword"
        )
        return

    email, keyword = context.args

    success, message = await unsubscribe_email(email, keyword)

    await update.message.reply_text(message)


# --------------------------------------------------
# MY EMAIL SUBSCRIPTIONS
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

    message = f"Email subscriptions for {email}:\n\n"
    message += "\n".join(f"- {keyword}" for keyword in subscriptions)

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

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("keywords", keywords_command))

    application.add_handler(CommandHandler("subscribe", subscribe))
    application.add_handler(CommandHandler("unsubscribe", unsubscribe))
    application.add_handler(CommandHandler("mysubscriptions", mysubscriptions))

    application.add_handler(
        CommandHandler("subscribe_email", subscribe_email_command)
    )
    application.add_handler(
        CommandHandler("unsubscribe_email", unsubscribe_email_command)
    )
    application.add_handler(
        CommandHandler("my_email_subscriptions", my_email_subscriptions_command)
    )

    return application