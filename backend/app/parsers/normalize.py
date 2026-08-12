"""Нормализация названий, номеров серий, длительностей и дат.

Здесь собран весь «грязный» разбор человеческих строк с чужих сайтов, чтобы адаптеры
занимались только тем, откуда взять данные, а не тем, как их понять.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone

# мусор, который сайты добавляют к названию тайтла
_NOISE_PATTERNS = [
    r"смотреть\s+онлайн",
    r"смотреть\s+все\s+серии",
    r"все\s+серии(\s+подряд)?",
    r"\d+[-–]\d+\s+сери[яйи]",
    r"\bсери[яйи]\s*\d+",
    r"\b\d+\s*сезон\b",
    r"в\s+хорошем\s+качестве",
    r"\b(1080p?|720p?|480p?|bdrip|hdtv|webrip|tvrip)\b",
    r"\bбез\s+рекламы\b",
    r"\bна\s+русском\b",
    r"\bсубтитр(ы|ами)\b",
    r"\bозвучка\b",
    r"\banime\b",
    r"\bаниме\b",
]
_NOISE_RE = re.compile("|".join(_NOISE_PATTERNS), re.IGNORECASE)

_SEPARATORS = re.compile(r"\s*[|/·—–-]{1,2}\s*$")
_MULTISPACE = re.compile(r"\s+")
_TRAILING_STOPWORDS = re.compile(
    r"(?:\s+(?:в|на|с|со|и|от|до|для|по|у|о|об|the|a|an|in|on|of))+$", re.IGNORECASE
)

# порядок важен: более специфичные шаблоны идут первыми
EPISODE_PATTERNS = [
    re.compile(r"(?:сери[яию]|серию)\s*[№#]?\s*(\d{1,4})(?:[.,](\d))?", re.IGNORECASE),
    re.compile(r"(\d{1,4})(?:[.,](\d))?\s*(?:-?[яй]\s*)?сери[яйи]", re.IGNORECASE),
    re.compile(r"episode\s*(\d{1,4})(?:[.,](\d))?", re.IGNORECASE),
    re.compile(r"\bep\.?\s*(\d{1,4})(?:[.,](\d))?\b", re.IGNORECASE),
    re.compile(r"第(\d{1,4})話"),
    re.compile(r"/episode[-_/](\d{1,4})(?:[.,](\d))?", re.IGNORECASE),
    re.compile(r"/(?:seriya|series|episode)-(\d{1,4})(?:[.,](\d))?", re.IGNORECASE),
    re.compile(r"^\s*(\d{1,4})(?:[.,](\d))?\s*$"),
]

SEASON_PATTERNS = [
    re.compile(r"(\d{1,2})\s*[-–]?\s*(?:й\s+)?сезон", re.IGNORECASE),
    re.compile(r"season\s*(\d{1,2})", re.IGNORECASE),
    re.compile(r"\bs(\d{1,2})\b(?!\d)", re.IGNORECASE),
    re.compile(r"第(\d{1,2})期"),
]

CATEGORY_MARKERS = {
    "movie": (r"\bфильм\b", r"\bmovie\b", r"\bgekijouban\b", r"劇場版"),
    "special": (r"\bспешл\b", r"\bspecial\b", r"\bsp\b", r"\bспецвыпуск\b"),
    "ova": (r"\bova\b", r"\bона\b", r"\bona\b", r"\boad\b"),
}

_RU_MONTHS = {
    "янв": 1, "фев": 2, "мар": 3, "апр": 4, "мая": 5, "май": 5, "июн": 6,
    "июл": 7, "авг": 8, "сен": 9, "окт": 10, "ноя": 11, "дек": 12,
}

_DATE_RU = re.compile(r"(\d{1,2})\s+([а-яё]{3,8})\.?\s*(\d{4})?", re.IGNORECASE)
_DATE_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_DATE_DOTTED = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")

_DURATION_HMS = re.compile(r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})")
_DURATION_MIN = re.compile(r"(\d{1,4})\s*(?:мин|min)", re.IGNORECASE)


def normalize_title(raw: str | None) -> str:
    """Приводит название к сравнимому виду: без регистра, ё→е, без мусорных хвостов."""
    if not raw:
        return ""

    text = unicodedata.normalize("NFKC", raw).lower().replace("ё", "е")
    text = _NOISE_RE.sub(" ", text)
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    text = _MULTISPACE.sub(" ", text).strip()
    # после вырезания мусора вроде «в 1080p» на конце остаётся висящий предлог,
    # из-за которого одно и то же название перестаёт совпадать само с собой
    text = _TRAILING_STOPWORDS.sub("", text).strip()
    return text


def clean_display_title(raw: str | None) -> str:
    """Чистит название для показа, сохраняя регистр и пунктуацию."""
    if not raw:
        return ""
    text = unicodedata.normalize("NFC", raw)
    text = _NOISE_RE.sub("", text)
    text = _MULTISPACE.sub(" ", text).strip()
    text = _SEPARATORS.sub("", text).strip()
    return text


def detect_category(text: str | None) -> str:
    if not text:
        return "regular"
    lowered = text.lower()
    for category, patterns in CATEGORY_MARKERS.items():
        if any(re.search(p, lowered, re.IGNORECASE) for p in patterns):
            return category
    return "regular"


def parse_season(text: str | None) -> int:
    if not text:
        return 1
    for pattern in SEASON_PATTERNS:
        match = pattern.search(text)
        if match:
            value = int(match.group(1))
            if 1 <= value <= 40:
                return value
    return 1


def parse_episode_number(text: str | None) -> tuple[int, int] | None:
    """Возвращает (номер, дробную часть). 12.5 → (12, 5), иначе None."""
    if not text:
        return None
    for pattern in EPISODE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        number = int(match.group(1))
        sub = 0
        if match.lastindex and match.lastindex >= 2 and match.group(2):
            sub = int(match.group(2))
        if 0 < number <= 5000:
            return number, sub
    return None


def parse_duration(value: str | int | None) -> int | None:
    """Секунды из «24:12», «24 мин» или готового числа."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        seconds = int(value)
        # значения меньше 300 почти наверняка заданы в минутах
        return seconds * 60 if 0 < seconds < 300 else seconds

    text = str(value).strip()
    match = _DURATION_HMS.search(text)
    if match:
        hours = int(match.group(1) or 0)
        minutes = int(match.group(2))
        seconds = int(match.group(3))
        return hours * 3600 + minutes * 60 + seconds

    match = _DURATION_MIN.search(text)
    if match:
        return int(match.group(1)) * 60

    if text.isdigit():
        return parse_duration(int(text))
    return None


def parse_air_date(value: str | int | None, *, default_year: int | None = None) -> datetime | None:
    """Дата выхода из ISO, «21 марта», «21.03.2024» или unix-времени."""
    if value is None or value == "":
        return None

    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(int(value), tz=timezone.utc)
        except (OSError, OverflowError, ValueError):
            return None

    text = str(value).strip()

    match = _DATE_ISO.search(text)
    if match:
        try:
            return datetime(
                int(match.group(1)), int(match.group(2)), int(match.group(3)), tzinfo=timezone.utc
            )
        except ValueError:
            return None

    match = _DATE_DOTTED.search(text)
    if match:
        try:
            return datetime(
                int(match.group(3)), int(match.group(2)), int(match.group(1)), tzinfo=timezone.utc
            )
        except ValueError:
            return None

    match = _DATE_RU.search(text)
    if match:
        month_key = match.group(2)[:3].lower()
        month = _RU_MONTHS.get(month_key)
        year = int(match.group(3)) if match.group(3) else default_year
        if month and year:
            try:
                return datetime(year, month, int(match.group(1)), tzinfo=timezone.utc)
            except ValueError:
                return None
    return None


def absolute_to_seasonal(
    absolute: int, seasons: list[int]
) -> tuple[int, int]:
    """Сквозной номер серии → (сезон, номер внутри сезона) по длинам сезонов."""
    remaining = absolute
    for index, length in enumerate(seasons, start=1):
        if remaining <= length:
            return index, remaining
        remaining -= length
    return len(seasons) or 1, remaining


def slugify(value: str, *, max_length: int = 80) -> str:
    """Слаг для адреса тайтла: кириллица транслитерируется."""
    table = {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
        "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
        "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
        "ф": "f", "х": "h", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sch",
        "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    }
    text = unicodedata.normalize("NFKC", value or "").lower()
    text = "".join(table.get(ch, ch) for ch in text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:max_length].strip("-") or "title"


def quality_from_label(label: str | int | None) -> str:
    """Нормализует «1080», «1080p», «FullHD» к единому виду."""
    if label is None:
        return ""
    text = str(label).lower().strip()
    if text in {"fullhd", "full hd", "fhd"}:
        return "1080p"
    if text in {"hd"}:
        return "720p"
    if text in {"4k", "uhd"}:
        return "2160p"
    match = re.search(r"(\d{3,4})", text)
    if not match:
        return ""
    return f"{match.group(1)}p"
