
import os
import re
import sys
import django

import requests

from datetime import datetime
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup


# --------------------------------------------------
# DJANGO SETUP
# --------------------------------------------------

BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
)

sys.path.append(BASE_DIR)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()


# --------------------------------------------------
# IMPORTS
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

BASE_URL = "https://big.az/"
SOURCE = "big.az"

BAKU_TZ = ZoneInfo("Asia/Baku")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

TIMEOUT = 15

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


# --------------------------------------------------
# HTTP SESSION
# --------------------------------------------------

session = requests.Session()
session.headers.update(HEADERS)


# --------------------------------------------------
# TEXT NORMALIZATION
# --------------------------------------------------

def normalize_az(text):

    if not text:
        return ""

    text = text.lower().strip()

    replacements = {
        "ə": "e",
        "ı": "i",
        "ö": "o",
        "ü": "u",
        "ş": "s",
        "ç": "c",
        "ğ": "g",
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    return re.sub(r"\s+", " ", text)


# --------------------------------------------------
# DATE PARSER
# --------------------------------------------------

def parse_big_date(text):
    """
    Extract publication date from a Big.az article page.

    Example:
    Tarix: 17 dekabr 2026
    """

    if not text:
        return None

    text = text.lower().strip()

    pattern = (
        r"(\d{1,2})\s+"
        r"(yanvar|fevral|mart|aprel|may|iyun|iyul|"
        r"avqust|sentyabr|oktyabr|noyabr|dekabr)"
        r"\s+(\d{4})"
    )

    match = re.search(pattern, text)

    if not match:
        return None

    day = int(match.group(1))
    month_name = match.group(2)
    year = int(match.group(3))

    month = AZ_MONTHS.get(month_name)

    if not month:
        return None

    try:
        return datetime(
            year,
            month,
            day,
            0,
            0,
            tzinfo=BAKU_TZ,
        )

    except ValueError:
        return None


# --------------------------------------------------
# ARTICLE URL HELPERS
# --------------------------------------------------

def get_article_path(url):
    return urlparse(url).path.rstrip("/")


def is_article_url(url):

    path = get_article_path(url)

    return bool(
        re.match(
            r"^/\d+-[^/]+\.html$",
            path,
            re.IGNORECASE,
        )
    )


# --------------------------------------------------
# EXTRACT EXACT TIME FROM ARTICLE LISTING
# --------------------------------------------------

def extract_listing_time(soup, article_url):
    """
    Find the matching article on the homepage.

    Big.az displays publication times next to article links.
    We search the smallest parent containing only one
    article link, so we don't accidentally take another
    article's time.
    """

    target_path = get_article_path(article_url)

    time_pattern = re.compile(
        r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)"
    )

    for link in soup.find_all("a", href=True):

        current_url = urljoin(
            BASE_URL,
            link["href"].strip(),
        )

        if get_article_path(current_url) != target_path:
            continue

        # Search from the closest parent outwards.
        for parent in link.parents:

            if parent.name in ("body", "html"):
                break

            article_links = []

            for candidate in parent.find_all(
                "a",
                href=True,
            ):

                candidate_url = urljoin(
                    BASE_URL,
                    candidate["href"].strip(),
                )

                if is_article_url(candidate_url):
                    article_links.append(candidate)

            # Avoid containers that include multiple articles.
            if len(article_links) != 1:
                continue

            card_text = parent.get_text(
                " ",
                strip=True,
            )

            match = time_pattern.search(card_text)

            if match:

                hour = int(match.group(1))
                minute = int(match.group(2))

                print(
                    f"Found publication time: "
                    f"{article_url} -> {hour:02d}:{minute:02d}"
                )

                return hour, minute

        print(
            f"Warning: Exact publication time not found: "
            f"{article_url}"
        )

        return None

    print(
        f"Warning: Article not found on homepage: "
        f"{article_url}"
    )

    return None


# --------------------------------------------------
# KEYWORDS
# --------------------------------------------------

def seed_keywords():
    """
    Return all database keywords, including custom
    Telegram and email subscription keywords.
    """

    return list(Keyword.objects.all())


def sync_news_keywords(news_obj, keywords):

    matched_keywords = []

    article_text = normalize_az(
        f"{news_obj.title} "
        f"{news_obj.description} "
        f"{news_obj.content}"
    )

    for keyword in keywords:

        keyword_text = normalize_az(keyword.name)

        if keyword_text and keyword_text in article_text:

            NewsKeywordCombination.objects.get_or_create(
                news=news_obj,
                keyword=keyword,
                defaults={
                    "source": SOURCE,
                },
            )

            matched_keywords.append(keyword)

    return matched_keywords


# --------------------------------------------------
# ARCHIVE OLD NEWS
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
                "source": news.source,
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
# GET ARTICLE URLS AND PUBLICATION TIMES
# --------------------------------------------------


def get_article_urls():

    response = session.get(
        BASE_URL,
        timeout=TIMEOUT,
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "html.parser",
    )

    article_times = {}

    for link in soup.find_all("a", href=True):

        href = link["href"].strip()
        article_url = urljoin(BASE_URL, href)

        if not is_article_url(article_url):
            continue

        if article_url in article_times:
            continue

        listing_time = extract_listing_time(
            soup,
            article_url,
        )

        article_times[article_url] = listing_time

        if len(article_times) >= 20:
            break

    print(f"Found {len(article_times)} article URLs.")

    return article_times


# --------------------------------------------------
# EXTRACT ARTICLE CONTENT
# --------------------------------------------------

def extract_article(url, listing_time=None):

    response = session.get(
        url,
        timeout=TIMEOUT,
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "html.parser",
    )

    # ----------------------------------------------
    # TITLE
    # ----------------------------------------------

    title_tag = soup.find("h1")

    if not title_tag:

        title_tag = soup.find(
            "meta",
            attrs={"property": "og:title"},
        )

    if title_tag:

        title = (
            title_tag.get("content", "").strip()
            if title_tag.name == "meta"
            else title_tag.get_text(" ", strip=True)
        )

    else:
        title = ""

    # ----------------------------------------------
    # DESCRIPTION
    # ----------------------------------------------

    description_tag = soup.find(
        "meta",
        attrs={"name": "description"},
    )

    if not description_tag:

        description_tag = soup.find(
            "meta",
            attrs={"property": "og:description"},
        )

    description = (
        description_tag.get("content", "").strip()
        if description_tag
        else ""
    )

    # ----------------------------------------------
    # IMAGE
    # ----------------------------------------------

    image_tag = soup.find(
        "meta",
        attrs={"property": "og:image"},
    )

    if image_tag:

        img_url = image_tag.get("content", "").strip()

    else:

        image_tag = soup.find("img")

        img_url = (
            urljoin(BASE_URL, image_tag.get("src", ""))
            if image_tag
            else ""
        )

    # ----------------------------------------------
    # PUBLICATION DATE
    # ----------------------------------------------

    published_at = None

    date_container = soup.find(
        "div",
        class_="datespan",
    )

    if date_container:

        published_at = parse_big_date(
            date_container.get_text(" ", strip=True)
        )

    # Fallback: other date-related elements.
    if not published_at:

        date_elements = soup.find_all(
            class_=lambda value: (
                value and "date" in str(value).lower()
            )
        )

        for element in date_elements:

            published_at = parse_big_date(
                element.get_text(" ", strip=True)
            )

            if published_at:
                break

    # Fallback: whole page.
    if not published_at:

        published_at = parse_big_date(
            soup.get_text(" ", strip=True)
        )

    # ----------------------------------------------
    # APPLY EXACT LISTING TIME
    # ----------------------------------------------

    if published_at and listing_time:

        hour, minute = listing_time

        published_at = published_at.replace(
            hour=hour,
            minute=minute,
        )

    elif published_at:

        print(
            f"Warning: Exact time unavailable; "
            f"only the date was found: {url}"
        )

    else:

        print(
            f"Warning: Publication date not found: {url}"
        )

    # ----------------------------------------------
    # ARTICLE CONTENT
    # ----------------------------------------------

    content = ""

    content_selectors = [
        ".news-content",
        ".news_content",
        ".news-text",
        ".news_text",
        ".article-content",
        ".article_text",
        ".text",
        "article",
    ]

    for selector in content_selectors:

        content_element = soup.select_one(selector)

        if content_element:

            for unwanted in content_element.select(
                "script, style, iframe, .social, .share"
            ):
                unwanted.decompose()

            extracted_text = content_element.get_text(
                " ",
                strip=True,
            )

            if len(extracted_text) > len(content):
                content = extracted_text

    # ----------------------------------------------
    # RETURN DATA
    # ----------------------------------------------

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

def main(limit=20, keep_latest=20):

    print("\nStarting Big.az scraper...\n")

    keywords = seed_keywords()

    article_times = get_article_urls()

    print(
        f"Found {len(article_times)} article URLs."
    )

    known_urls = set(
        News.objects.values_list("url", flat=True)
    )

    archived_urls = set(
        ArchivedNews.objects.values_list("url", flat=True)
    )

    known_urls.update(archived_urls)

    new_urls = [
        url
        for url in article_times
        if url not in known_urls
    ]

    new_urls = new_urls[:limit]

    print(
        f"New articles to process: {len(new_urls)}"
    )

    created_count = 0
    error_count = 0

    for url in new_urls:

        try:

            data = extract_article(
                url,
                listing_time=article_times.get(url),
            )

            if not data["title"]:

                print(
                    f"Skipped article without title: {url}"
                )

                continue

            news_obj, created = News.objects.get_or_create(
                url=url,
                defaults=data,
            )

            if news_obj.source != SOURCE:

                news_obj.source = SOURCE

                news_obj.save(
                    update_fields=["source"]
                )

            if not created:
                continue

            created_count += 1

            print(f"\nSaved: {news_obj.title}")

            print(
                f"Published: {news_obj.published_at}"
            )

            matched_keywords = sync_news_keywords(
                news_obj,
                keywords,
            )

            if matched_keywords:

                print(
                    "Matched keywords:",
                    ", ".join(
                        keyword.name
                        for keyword in matched_keywords
                    ),
                )

                notify_telegram_subscribers(
                    news_obj,
                    matched_keywords,
                )

                notify_email_subscribers(
                    news_obj,
                    matched_keywords,
                )

            else:

                print("No matching keywords.")

        except requests.RequestException as error:

            error_count += 1

            print(
                f"Request error for {url}: {error}"
            )

        except Exception as error:

            error_count += 1

            print(
                f"Error processing {url}: {error}"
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

    print("\n------------------------------")
    print("Big.az scraping completed.")
    print(f"New articles: {created_count}")
    print(f"Archived articles: {archived_count}")
    print(f"Errors: {error_count}")
    print("------------------------------\n")


# --------------------------------------------------
# RUN
# --------------------------------------------------

if __name__ == "__main__":
    main(limit=20, keep_latest=20)
