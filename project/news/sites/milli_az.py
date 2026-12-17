
from datetime import datetime
import os
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

import django
import requests
from bs4 import BeautifulSoup
from django.db import transaction
from django.utils import timezone


# --------------------------------------------------
# DJANGO INITIALIZATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

django.setup()


# --------------------------------------------------
# DJANGO MODELS AND SERVICES
# --------------------------------------------------

from news.models import (
    ArchivedNews,
    Keyword,
    News,
    NewsKeywordCombination,
)

from telegram_bot.dispatcher import notify_telegram_subscribers
from email_bot.dispatcher import notify_email_subscribers


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

KEYWORDS = [
    "iqtisadiyyat",
    "məhkəmə",
    "səhiyyə",
    "texnologiya",
    "idman",
    "ronaldo",
    "real_madrid",
    "futbolçu"
]


AZ_MONTHS = {
    "yanvar": 1,
    "fevral": 2,
    "mart": 3,
    "aprel": 4,
    "may": 5,
    "iyun": 6,
    "iyul": 7,
    "avqust": 8,
    "sentyabr": 9,
    "oktyabr": 10,
    "noyabr": 11,
    "dekabr": 12,
}


DATE_PATTERN = re.compile(
    r"^\s*(\d{1,2})\s+([A-Za-zəöüğıçşƏÖÜĞIÇŞ]+)\s+(\d{4})\s+(\d{1,2}):(\d{2})\s*$"
)


# --------------------------------------------------
# TEXT NORMALIZATION
# --------------------------------------------------

def normalize_az(text: str) -> str:
    return (
        (text or "")
        .replace("İ", "i")
        .replace("I", "ı")
        .lower()
        .strip()
    )


# --------------------------------------------------
# DATE PARSING
# --------------------------------------------------

def parse_milli_html_date(raw: str):
    match = DATE_PATTERN.match(raw or "")

    if not match:
        return None

    day = int(match.group(1))
    month_name = match.group(2).lower()
    year = int(match.group(3))
    hour = int(match.group(4))
    minute = int(match.group(5))

    month = AZ_MONTHS.get(month_name)

    if not month:
        return None

    try:
        naive_dt = datetime(
            year,
            month,
            day,
            hour,
            minute,
        )

        return timezone.make_aware(
            naive_dt,
            ZoneInfo("Asia/Baku"),
        )

    except ValueError:
        return None


# --------------------------------------------------
# KEYWORD SEEDING
# --------------------------------------------------

def seed_keywords() -> dict[str, Keyword]:
    kw_map: dict[str, Keyword] = {}

    for raw_kw in KEYWORDS:
        clean_name = normalize_az(raw_kw)[:50]

        if not clean_name:
            continue

        kw_obj, _ = Keyword.objects.get_or_create(
            name=clean_name
        )

        kw_map[clean_name] = kw_obj

    return kw_map


# --------------------------------------------------
# NEWS KEYWORD MATCHING
# --------------------------------------------------

def sync_news_keywords(
    news_obj: News,
    kw_map: dict[str, Keyword],
) -> list[Keyword]:

    haystack = normalize_az(
        f"{news_obj.title} "
        f"{news_obj.description} "
        f"{news_obj.content}"
    )

    matched_keywords: list[Keyword] = []

    for kw_name, kw_obj in kw_map.items():

        if kw_name in haystack:

            NewsKeywordCombination.objects.get_or_create(
                news=news_obj,
                keyword=kw_obj,
            )

            matched_keywords.append(kw_obj)

    return matched_keywords


# --------------------------------------------------
# ARCHIVE EXCESS NEWS
# --------------------------------------------------

def archive_excess_news(keep_latest: int = 20) -> int:

    ordered_qs = News.objects.order_by(
        "-published_at",
        "-scraped_at",
        "-id",
    )

    overflow_ids = list(
        ordered_qs.values_list("id", flat=True)[keep_latest:]
    )

    if not overflow_ids:
        return 0

    overflow_qs = News.objects.filter(id__in=overflow_ids)

    moved_count = 0

    with transaction.atomic():

        for item in overflow_qs.iterator(chunk_size=100):

            ArchivedNews.objects.get_or_create(
                url=item.url,
                defaults={
                    "title": item.title,
                    "published_at": item.published_at,
                    "description": item.description,
                    "content": item.content,
                    "img_url": item.img_url,
                    "scraped_at": item.scraped_at,
                },
            )

            moved_count += 1

        overflow_qs.delete()

    return moved_count


# --------------------------------------------------
# MAIN SCRAPER
# --------------------------------------------------

def main(limit: int = 20, keep_latest: int = 20):

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/158.0.0.0 Safari/537.36"
        )
    }

    # Prepare keywords
    kw_map = seed_keywords()

    # Find existing article URLs
    seen_urls = set(
        News.objects.values_list("url", flat=True)
    ) | set(
        ArchivedNews.objects.values_list("url", flat=True)
    )

    # Fetch sitemap
    rss_url = "https://news.milli.az/sitemap-news.xml"

    r = requests.get(
        rss_url,
        headers=headers,
        timeout=15,
    )

    r.raise_for_status()

    soup = BeautifulSoup(r.text, "xml")

    urls = soup.find_all("url")[:limit]

    sitemap_titles: dict[str, str] = {}
    new_url_list: list[str] = []

    skipped_count = 0

    # Collect new article URLs
    for item in urls:

        loc = item.find("loc")

        if not loc or not loc.get_text(strip=True):
            continue

        article_url = loc.get_text(strip=True)

        if article_url in seen_urls:
            skipped_count += 1
            continue

        title_tag = item.find("news:title")

        sitemap_title = (
            title_tag.get_text(strip=True)[:300]
            if title_tag and title_tag.get_text(strip=True)
            else article_url
        )

        sitemap_titles[article_url] = sitemap_title

        new_url_list.append(article_url)

        seen_urls.add(article_url)

    print(
        f"Sitemap checked: {len(urls)} | "
        f"Skipped already in DB: {skipped_count} | "
        f"New to fetch: {len(new_url_list)}"
    )

    # Fetch and process articles
    with requests.Session() as session:

        session.headers.update(headers)

        for article_url in new_url_list:

            try:
                res = session.get(
                    article_url,
                    timeout=15,
                )

                res.raise_for_status()

            except requests.RequestException as exc:

                print(
                    f"[ERROR] Failed to fetch "
                    f"{article_url}: {exc}"
                )

                continue

            article_soup = BeautifulSoup(
                res.text,
                "html.parser",
            )

            # Extract title
            meta_title = article_soup.find(
                "meta",
                attrs={"name": "title"},
            )

            og_title = article_soup.find(
                "meta",
                attrs={"property": "og:title"},
            )

            h1_title = article_soup.find("h1")

            title = (
                (
                    meta_title.get("content", "").strip()
                    if meta_title and meta_title.get("content")
                    else ""
                )
                or (
                    og_title.get("content", "").strip()
                    if og_title and og_title.get("content")
                    else ""
                )
                or (
                    h1_title.get_text(" ", strip=True)
                    if h1_title
                    else ""
                )
                or sitemap_titles.get(article_url, "")
            )[:300]

            # Extract description
            meta_desc = article_soup.find(
                "meta",
                attrs={"name": "description"},
            )

            description = (
                meta_desc.get("content", "").strip()
                if meta_desc and meta_desc.get("content")
                else ""
            )

            # Extract article content
            content_tag = article_soup.find(
                class_="article_text"
            )

            content = (
                content_tag.get_text("\n", strip=True)
                if content_tag
                else ""
            )

            # Extract image
            img_tag = article_soup.find(
                "img",
                class_="content-img",
            )

            img_url = (
                img_tag.get("src", "").strip() or None
                if img_tag
                else None
            )

            # Extract publication date
            published_at_tag = article_soup.find(
                class_="date-info"
            )

            raw_date = (
                published_at_tag.get_text(" ", strip=True)
                if published_at_tag
                else ""
            )

            published_at = parse_milli_html_date(
                raw_date
            )

            # Save article
            news_obj, created = News.objects.get_or_create(
                url=article_url,
                defaults={
                    "title": title,
                    "published_at": published_at,
                    "description": description,
                    "content": content,
                    "img_url": img_url,
                },
            )

            # Process newly created articles
            if created:

                matched_kws = sync_news_keywords(
                    news_obj,
                    kw_map,
                )

                print(
                    f"[CREATED] id={news_obj.pk} | "
                    f"keywords={[k.name for k in matched_kws]} | "
                    f"{news_obj.title[:60]}"
                )

                # Send Telegram notifications
                notify_telegram_subscribers(
                    news_obj,
                    matched_kws,
                )

                # Send email notifications
                notify_email_subscribers(
                    news_obj,
                    matched_kws,
                )

    # Archive excess articles
    archived_count = archive_excess_news(
        keep_latest=keep_latest
    )

    print(
        f"Active News: {News.objects.count()} | "
        f"Archived this run: {archived_count} | "
        f"Total ArchivedNews: {ArchivedNews.objects.count()}"
    )


# --------------------------------------------------
# ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":
    main(limit=20, keep_latest=20)
