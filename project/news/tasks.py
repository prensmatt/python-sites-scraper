from celery import shared_task

from news.sites.milli_az import main as scrape_milli
from news.sites.big_az import main as scrape_big


@shared_task
def scrape_news():
    scrape_milli(limit=20, keep_latest=20)
    scrape_big(limit=20, keep_latest=20)

    return "Milli.az and Big.az scraping completed"
