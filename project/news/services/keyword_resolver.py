from news.models import Keyword, KeywordAlias
from news.services.keyword_normalizer import keyword_matches


def resolve_keyword(keyword_name: str):
    if not keyword_name or not keyword_name.strip():
        return None

    matched_keywords = {}

    # Check canonical keyword names.
    for keyword in Keyword.objects.all():
        if keyword_matches(keyword_name, keyword.name):
            matched_keywords[keyword.id] = keyword

    # Check keyword aliases.
    aliases = KeywordAlias.objects.select_related("keyword").all()

    for alias in aliases:
        if keyword_matches(keyword_name, alias.alias):
            matched_keywords[alias.keyword.id] = alias.keyword

    # Resolve only if there is exactly one unique canonical keyword.
    if len(matched_keywords) == 1:
        return next(iter(matched_keywords.values()))

    return None