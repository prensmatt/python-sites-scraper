from django.core.management.base import BaseCommand

from telegram_bot.bot import create_bot


class Command(BaseCommand):
    help = "Starts the Telegram notification bot"

    def handle(self, *args, **kwargs):
        self.stdout.write(
            self.style.SUCCESS("Starting Telegram bot...")
        )

        application = create_bot()
        application.run_polling()