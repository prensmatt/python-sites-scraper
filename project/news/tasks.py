from celery import shared_task
from news.sites.milli_az import main


@shared_task
def scrape_news():
    main(limit=20, keep_latest=20)
    return "News scraping completed"