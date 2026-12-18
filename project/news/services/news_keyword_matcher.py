from django.db.models import Prefetch

from news.models import (
    Keyword,
    KeywordAlias,
    NewsKeywordCombination,
)

from news.services.keyword_normalizer import normalize_keyword


def sync_news_keywords(news_obj, source):
    matched_keywords = []

    article_text = normalize_keyword(
        f"{news_obj.title} "
        f"{news_obj.description} "
        f"{news_obj.content}"
    )

    keywords = Keyword.objects.prefetch_related(
        Prefetch(
            "aliases",
            queryset=KeywordAlias.objects.all(),
        )
    )

    for keyword in keywords:
        search_terms = [keyword.name]

        search_terms.extend(
            alias.alias for alias in keyword.aliases.all()
        )

        matched = False

        for term in search_terms:
            normalized_term = normalize_keyword(term)

            if normalized_term and normalized_term in article_text:
                matched = True
                break

        if not matched:
            continue

        NewsKeywordCombination.objects.get_or_create(
            news=news_obj,
            keyword=keyword,
            defaults={
                "source": source,
            },
        )

        matched_keywords.append(keyword)

    return matched_keywords