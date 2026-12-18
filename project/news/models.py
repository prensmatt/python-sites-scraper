
from django.db import models


SOURCE_CHOICES = [
    ("milli.az", "Milli.az"),
    ("big.az", "Big.az"),
]


class News(models.Model):
    url = models.URLField(max_length=1000, unique=True)
    title = models.CharField(max_length=300)
    source = models.CharField(
        max_length=20,
        choices=SOURCE_CHOICES,
        default="milli.az",
        db_index=True,
    )
    published_at = models.DateTimeField(null=True, blank=True)
    description = models.TextField(blank=True)
    content = models.TextField(blank=True)
    img_url = models.URLField(max_length=1000, null=True, blank=True)
    scraped_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[{self.pk}] [{self.source}] {self.title}"


class UpdatedNews(models.Model):
    news = models.ForeignKey(
        News,
        on_delete=models.CASCADE,
        related_name="updates"
    )
    updated_at = models.DateTimeField()
    title = models.CharField(max_length=300)
    published_at = models.DateTimeField(null=True, blank=True)
    description = models.TextField(blank=True)
    content = models.TextField(blank=True)
    img_url = models.URLField(max_length=1000, null=True, blank=True)

    def __str__(self):
        return f"[{self.pk}] {self.title}"


class ArchivedNews(models.Model):
    url = models.URLField(max_length=1000, unique=True)
    title = models.CharField(max_length=300)
    source = models.CharField(
        max_length=20,
        choices=SOURCE_CHOICES,
        default="milli.az",
        db_index=True,
    )
    published_at = models.DateTimeField(null=True, blank=True)
    description = models.TextField(blank=True)
    content = models.TextField(blank=True)
    img_url = models.URLField(max_length=1000, null=True, blank=True)
    scraped_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[ARCHIVED] [{self.source}] {self.title}"


class Keyword(models.Model):
    name = models.CharField(max_length=50, unique=True)

    def __str__(self):
        return self.name


class NewsKeywordCombination(models.Model):
    news = models.ForeignKey(
        News,
        on_delete=models.CASCADE,
        related_name="keyword_combinations"
    )
    keyword = models.ForeignKey(
        Keyword,
        on_delete=models.CASCADE,
        related_name="news_combinations"
    )
    source = models.CharField(
        max_length=20,
        choices=SOURCE_CHOICES,
        default="milli.az",
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.news_id} - {self.keyword.name} [{self.source}]"


class SubscriberKeyword(models.Model):
    chat_id = models.CharField(max_length=64, db_index=True)
    keyword = models.ForeignKey(
        Keyword,
        on_delete=models.CASCADE,
        related_name="subscribers"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("chat_id", "keyword")

    def __str__(self):
        return f"{self.chat_id} -> {self.keyword.name}"


class TelegramNotification(models.Model):
    news = models.ForeignKey(
        News,
        on_delete=models.CASCADE,
        related_name="telegram_notifications"
    )
    chat_id = models.CharField(max_length=64, db_index=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["news", "chat_id"],
                name="unique_telegram_notification_per_news_chat"
            )
        ]

    def __str__(self):
        return f"{self.news_id} -> {self.chat_id}"


class EmailNotification(models.Model):
    news = models.ForeignKey(
        News,
        on_delete=models.CASCADE,
        related_name="email_notifications"
    )
    recipient = models.EmailField(db_index=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["news", "recipient"],
                name="unique_email_notification_per_news_recipient"
            )
        ]

    def __str__(self):
        return f"{self.news_id} -> {self.recipient}"


class EmailSubscriberKeyword(models.Model):
    email = models.EmailField(db_index=True)
    keyword = models.ForeignKey(
        Keyword,
        on_delete=models.CASCADE,
        related_name="email_subscribers"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["email", "keyword"],
                name="unique_email_subscriber_keyword"
            )
        ]

    def __str__(self):
        return f"{self.email} -> {self.keyword.name}"

class KeywordAlias(models.Model):
    keyword = models.ForeignKey(
        Keyword,
        on_delete=models.CASCADE,
        related_name="aliases",
    )
    alias = models.CharField(max_length=100, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.alias} -> {self.keyword.name}"
