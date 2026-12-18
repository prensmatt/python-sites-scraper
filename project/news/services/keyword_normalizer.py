import re
import unicodedata


AZ_CHAR_OPTIONS = {
    "ə": ["e", "a"],
    "ö": ["o"],
    "ü": ["u"],
    "ğ": ["gh", "g"],
    "ş": ["sh", "s"],
    "ç": ["ch", "c"],
    "ı": ["i"],
}


def normalize_keyword(value: str) -> str:
    if not value:
        return ""

    value = unicodedata.normalize("NFKC", value)
    value = value.casefold().strip()
    value = re.sub(r"\s+", " ", value)

    return value


def keyword_matches(input_value: str, stored_value: str) -> bool:
    input_value = normalize_keyword(input_value)
    stored_value = normalize_keyword(stored_value)

    if not input_value or not stored_value:
        return False

    if input_value == stored_value:
        return True

    # Convert the stored Azerbaijani spelling into a regular expression.
    pattern = ""

    for char in stored_value:
        alternatives = AZ_CHAR_OPTIONS.get(char)

        if alternatives:
            options = [char] + alternatives
            pattern += "(?:" + "|".join(
                re.escape(option) for option in options
            ) + ")"
        else:
            pattern += re.escape(char)

    return re.fullmatch(pattern, input_value) is not None