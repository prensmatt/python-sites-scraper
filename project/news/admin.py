
from django.contrib import admin

from .models import (
    ArchivedNews,
    Keyword,
    News,
    NewsKeywordCombination,
    UpdatedNews,
    SubscriberKeyword,
    TelegramNotification,
    EmailNotification,
    EmailSubscriberKeyword,
)


@admin.register(News)
class NewsAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "source",
        "title",
        "url",
        "published_at",
        "scraped_at",
    )
    search_fields = ("title", "url", "description", "content")
    list_filter = ("source", "published_at", "scraped_at")
    raw_id_fields = ()
    ordering = ("-published_at", "-scraped_at", "-id")


@admin.register(UpdatedNews)
class UpdatedNewsAdmin(admin.ModelAdmin):
    list_display = ("id", "news", "title", "updated_at")
    search_fields = ("title", "news__url", "news__title")
    list_filter = ("updated_at",)
    raw_id_fields = ("news",)
    ordering = ("-updated_at", "-id")


@admin.register(ArchivedNews)
class ArchivedNewsAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "source",
        "title",
        "url",
        "published_at",
        "scraped_at",
        "archived_at",
    )
    search_fields = ("title", "url", "description", "content")
    list_filter = ("source", "published_at", "scraped_at", "archived_at")
    ordering = ("-published_at", "-archived_at", "-id")


@admin.register(Keyword)
class KeywordAdmin(admin.ModelAdmin):
    list_display = ("id", "name")
    search_fields = ("name",)
    ordering = ("name",)


@admin.register(NewsKeywordCombination)
class NewsKeywordCombinationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "source",
        "news",
        "keyword",
        "created_at",
    )
    search_fields = ("news__title", "news__url", "keyword__name")
    list_filter = ("source", "created_at", "keyword")
    raw_id_fields = ("news", "keyword")
    ordering = ("-created_at", "-id")


@admin.register(SubscriberKeyword)
class SubscriberKeywordAdmin(admin.ModelAdmin):
    list_display = ("id", "chat_id", "keyword")
    search_fields = ("chat_id", "keyword__name")
    list_filter = ("keyword",)
    raw_id_fields = ("keyword",)
    ordering = ("-id",)


@admin.register(TelegramNotification)
class TelegramNotificationAdmin(admin.ModelAdmin):
    list_display = (
        "id", "news", "chat_id", "sent_at", "created_at"
    )
    search_fields = ("chat_id", "news__title", "news__url")
    list_filter = ("sent_at", "created_at")
    raw_id_fields = ("news",)
    ordering = ("-created_at", "-id")


@admin.register(EmailSubscriberKeyword)
class EmailSubscriberKeywordAdmin(admin.ModelAdmin):
    list_display = ("id", "email", "keyword", "created_at")
    search_fields = ("email", "keyword__name")
    list_filter = ("keyword", "created_at")
    raw_id_fields = ("keyword",)
    ordering = ("-created_at", "-id")


@admin.register(EmailNotification)
class EmailNotificationAdmin(admin.ModelAdmin):
    list_display = (
        "id", "news", "recipient", "sent_at", "created_at"
    )
    search_fields = ("recipient", "news__title", "news__url")
    list_filter = ("sent_at", "created_at")
    raw_id_fields = ("news",)
    ordering = ("-created_at", "-id")


from news.models import KeywordAlias
admin.site.register(KeywordAlias)