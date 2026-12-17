
from datetime import datetime
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import django
import requests
from bs4 import BeautifulSoup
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

SOURCE = "milli.az"

SITEMAP_URL = "https://news.milli.az/sitemap-news.xml"

ALLOWED_HOST = "milli.az"

KEYWORDS = [
    "iqtisadiyyat",
    "məhkəmə",
    "səhiyyə",
    "texnologiya",
    "idman",
    "ronaldo",
    "real_madrid",
    "futbolçu",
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


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/158.0.0.0 Safari/537.36"
    )
}


# --------------------------------------------------
# DOMAIN VALIDATION
# --------------------------------------------------

def is_milli_url(url):

    hostname = urlparse(url).hostname

    if not hostname:
        return False

    hostname = hostname.lower()

    return (
        hostname == ALLOWED_HOST
        or hostname.endswith("." + ALLOWED_HOST)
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

    matched_keywords = []

    for kw_name, kw_obj in kw_map.items():

        if kw_name in haystack:

            NewsKeywordCombination.objects.get_or_create(
                news=news_obj,
                keyword=kw_obj,
                defaults={
                    "source": SOURCE,
                },
            )

            matched_keywords.append(kw_obj)

    return matched_keywords


# --------------------------------------------------
# ARCHIVE EXCESS MILLI.AZ NEWS
# --------------------------------------------------

def archive_excess_news(keep_latest=20):

    news_items = list(
        News.objects.filter(
            source=SOURCE
        ).order_by(
            "-published_at",
            "-scraped_at",
            "-id",
        )
    )

    excess_news = news_items[keep_latest:]

    archived_count = 0

    for news in excess_news:

        ArchivedNews.objects.update_or_create(
            url=news.url,
            defaults={
                "title": news.title,
                "source": SOURCE,
                "published_at": news.published_at,
                "description": news.description,
                "content": news.content,
                "img_url": news.img_url,
                "scraped_at": news.scraped_at,
            },
        )

        news.delete()
        archived_count += 1

    return archived_count


# --------------------------------------------------
# GET NEW URLS FROM SITEMAP
# --------------------------------------------------

def get_new_article_urls(limit=20):

    seen_urls = set(
        News.objects.values_list("url", flat=True)
    ) | set(
        ArchivedNews.objects.values_list("url", flat=True)
    )

    response = requests.get(
        SITEMAP_URL,
        headers=HEADERS,
        timeout=15,
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "xml",
    )

    urls = soup.find_all("url")

    new_url_list = []
    sitemap_titles = {}

    skipped_count = 0
    invalid_domain_count = 0

    for item in urls:

        loc = item.find("loc")

        if not loc:
            continue

        article_url = loc.get_text(strip=True)

        if not article_url:
            continue

        if not is_milli_url(article_url):

            invalid_domain_count += 1
            continue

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

        if len(new_url_list) >= limit:
            break

    print(
        f"Sitemap articles: {len(urls)}"
    )

    print(
        f"Already in database: {skipped_count}"
    )

    print(
        f"Rejected non-Milli URLs: {invalid_domain_count}"
    )

    print(
        f"New Milli.az articles: {len(new_url_list)}"
    )

    return new_url_list, sitemap_titles


# --------------------------------------------------
# EXTRACT ARTICLE
# --------------------------------------------------

def extract_article(article_soup, article_url, sitemap_title):

    # ----------------------------------------------
    # TITLE
    # ----------------------------------------------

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
        or sitemap_title
    )[:300]

    # ----------------------------------------------
    # DESCRIPTION
    # ----------------------------------------------

    meta_desc = article_soup.find(
        "meta",
        attrs={"name": "description"},
    )

    description = (
        meta_desc.get("content", "").strip()
        if meta_desc and meta_desc.get("content")
        else ""
    )

    # ----------------------------------------------
    # CONTENT
    # ----------------------------------------------

    content_tag = article_soup.find(
        class_="article_text"
    )

    content = (
        content_tag.get_text("\n", strip=True)
        if content_tag
        else ""
    )

    # ----------------------------------------------
    # IMAGE
    # ----------------------------------------------

    img_tag = article_soup.find(
        "img",
        class_="content-img",
    )

    img_url = (
        img_tag.get("src", "").strip() or None
        if img_tag
        else None
    )

    # ----------------------------------------------
    # PUBLICATION DATE
    # ----------------------------------------------

    published_at_tag = article_soup.find(
        class_="date-info"
    )

    raw_date = (
        published_at_tag.get_text(" ", strip=True)
        if published_at_tag
        else ""
    )

    published_at = parse_milli_html_date(raw_date)

    return {
        "title": title,
        "published_at": published_at,
        "description": description,
        "content": content,
        "img_url": img_url,
        "source": SOURCE,
    }


# --------------------------------------------------
# MAIN SCRAPER
# --------------------------------------------------

def main(limit: int = 20, keep_latest: int = 20):

    print("\nStarting Milli.az scraper...\n")

    kw_map = seed_keywords()

    new_url_list, sitemap_titles = get_new_article_urls(
        limit=limit
    )

    created_count = 0
    error_count = 0
    rejected_redirects = 0

    with requests.Session() as session:

        session.headers.update(HEADERS)

        for article_url in new_url_list:

            try:

                response = session.get(
                    article_url,
                    timeout=15,
                )

                response.raise_for_status()

                if not is_milli_url(response.url):

                    rejected_redirects += 1

                    print(
                        f"[SKIPPED] Redirected outside Milli.az: "
                        f"{article_url} -> {response.url}"
                    )

                    continue

                article_soup = BeautifulSoup(
                    response.text,
                    "html.parser",
                )

                data = extract_article(
                    article_soup,
                    article_url,
                    sitemap_titles.get(article_url, article_url),
                )

                if not data["title"]:

                    print(
                        f"[SKIPPED] Article without title: {article_url}"
                    )

                    continue

                data["source"] = SOURCE

                news_obj, created = News.objects.get_or_create(
                    url=article_url,
                    defaults=data,
                )

                if not created:
                    continue

                created_count += 1

                matched_kws = sync_news_keywords(
                    news_obj,
                    kw_map,
                )

                print(
                    f"\n[CREATED] id={news_obj.pk}"
                )

                print(
                    f"Source: {news_obj.source}"
                )

                print(
                    f"Published: {news_obj.published_at}"
                )

                print(
                    f"Keywords: {[k.name for k in matched_kws]}"
                )

                print(
                    f"Title: {news_obj.title[:100]}"
                )

                notify_telegram_subscribers(
                    news_obj,
                    matched_kws,
                )

                notify_email_subscribers(
                    news_obj,
                    matched_kws,
                )

            except requests.RequestException as exc:

                error_count += 1

                print(
                    f"[ERROR] Failed to fetch "
                    f"{article_url}: {exc}"
                )

            except Exception as exc:

                error_count += 1

                print(
                    f"[ERROR] Processing {article_url}: {exc}"
                )

    # ----------------------------------------------
    # ARCHIVING
    # ----------------------------------------------

    archived_count = archive_excess_news(
        keep_latest=keep_latest
    )

    # ----------------------------------------------
    # SUMMARY
    # ----------------------------------------------

    print("\n--------------------------------")
    print("Milli.az scraping completed.")
    print(f"New articles: {created_count}")
    print(f"Rejected redirects: {rejected_redirects}")
    print(f"Archived articles: {archived_count}")
    print(f"Errors: {error_count}")

    print(
        "Active Milli.az articles:",
        News.objects.filter(source=SOURCE).count(),
    )

    print(
        "Archived Milli.az articles:",
        ArchivedNews.objects.filter(source=SOURCE).count(),
    )

    print("--------------------------------\n")


# --------------------------------------------------
# ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":
    main(limit=20, keep_latest=20)
