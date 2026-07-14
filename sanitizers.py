"""Funções determinísticas de normalização do schema Porsche Sales."""

from __future__ import annotations

import json
import math
import re
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable


DEFAULT_CONFIG = Path(__file__).with_name("schema_rules.json")


def load_config(path: str | Path = DEFAULT_CONFIG) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _clean_spaces(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value).strip())


def _ascii_lower(value: Any) -> str:
    text = unicodedata.normalize("NFKD", _clean_spaces(value))
    return "".join(char for char in text if not unicodedata.combining(char)).lower()


def _compact_key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", _ascii_lower(value))


ONES = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}
MONTHS = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}
TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}


def words_to_number(text: str) -> int | None:
    tokens = re.findall(r"[a-z]+", _ascii_lower(text).replace("-", " "))
    allowed = set(ONES) | set(TENS) | {"hundred", "thousand", "million", "and"}
    tokens = [token for token in tokens if token in allowed]
    if not tokens:
        return None

    total = 0
    current = 0
    for token in tokens:
        if token == "and":
            continue
        if token in ONES:
            current += ONES[token]
        elif token in TENS:
            current += TENS[token]
        elif token == "hundred":
            current = max(current, 1) * 100
        elif token == "thousand":
            total += max(current, 1) * 1_000
            current = 0
        elif token == "million":
            total += max(current, 1) * 1_000_000
            current = 0
    return total + current


def _parse_localized_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) else None

    token = re.sub(r"[^0-9,\.\-]", "", str(value))
    if not token or token in {"-", ".", ","}:
        return None

    sign = -1 if token.startswith("-") else 1
    token = token.lstrip("-")
    comma_positions = [index for index, char in enumerate(token) if char == ","]
    dot_positions = [index for index, char in enumerate(token) if char == "."]

    if comma_positions and dot_positions:
        last_sep = max(comma_positions[-1], dot_positions[-1])
        decimals = len(token) - last_sep - 1
        if decimals in (1, 2):
            integer_part = re.sub(r"[,.]", "", token[:last_sep])
            decimal_part = re.sub(r"[,.]", "", token[last_sep + 1 :])
            normalized = f"{integer_part}.{decimal_part}"
        else:
            normalized = re.sub(r"[,.]", "", token)
    else:
        sep = "," if comma_positions else "." if dot_positions else None
        if sep is None:
            normalized = token
        else:
            parts = token.split(sep)
            decimals = len(parts[-1])
            if len(parts) == 2 and decimals in (1, 2):
                normalized = f"{parts[0]}.{parts[1]}"
            elif len(parts) > 2 and decimals in (1, 2):
                normalized = f"{''.join(parts[:-1])}.{parts[-1]}"
            else:
                normalized = "".join(parts)
    try:
        return sign * float(normalized)
    except ValueError:
        return None


def _expand_year(year: int) -> int:
    if year < 100:
        return 2000 + year if year <= 69 else 1900 + year
    return year


def _format_date_parts(day: int, month: int, year: int) -> str:
    return f"{day:02d}/{month:02d}/{_expand_year(year):04d}"


def _validated_date(day: int, month: int, year: int, invalid: str) -> str:
    expanded_year = _expand_year(year)
    try:
        parsed = date(expanded_year, month, day)
    except ValueError:
        return invalid
    return _format_date_parts(parsed.day, parsed.month, parsed.year)


def sanitize_date(value: Any, config: dict[str, Any]) -> str:
    invalid = config["invalid_token"]
    fallback = config.get("date_unrecognized_fallback", invalid)
    if isinstance(value, datetime):
        return _format_date_parts(value.day, value.month, value.year)
    elif isinstance(value, date):
        return _format_date_parts(value.day, value.month, value.year)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            parsed = (datetime(1899, 12, 30) + timedelta(days=float(value))).date()
            return _format_date_parts(parsed.day, parsed.month, parsed.year)
        except (OverflowError, ValueError):
            return fallback

    raw = _clean_spaces(value)
    if not raw:
        return fallback
    if re.fullmatch(r"\d{5}(?:\.\d+)?", raw):
        try:
            parsed = (datetime(1899, 12, 30) + timedelta(days=float(raw))).date()
            return _format_date_parts(parsed.day, parsed.month, parsed.year)
        except (OverflowError, ValueError):
            return fallback

    clean = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", raw, flags=re.IGNORECASE)
    clean = clean.replace(",", "")
    clean = re.sub(r"\s+\d{1,2}:\d{2}:\d{2}$", "", clean)

    month_name_match = re.fullmatch(
        r"([A-Za-z]+)\s+(\d{1,2})\s+(\d{2,4})",
        clean,
        flags=re.IGNORECASE,
    )
    if month_name_match:
        month = MONTHS.get(month_name_match.group(1).lower())
        if month is not None:
            return _validated_date(
                int(month_name_match.group(2)),
                month,
                int(month_name_match.group(3)),
                invalid,
            )

    year_first_match = re.fullmatch(r"(\d{4})([-/.])(\d{1,2})\2(\d{1,2})", clean)
    if year_first_match:
        year = int(year_first_match.group(1))
        separator = year_first_match.group(2)
        middle = int(year_first_match.group(3))
        last = int(year_first_match.group(4))
        if separator == "/" and middle > 12 and 1 <= last <= 12:
            day, month = middle, last
        else:
            month, day = middle, last
        return _validated_date(day, month, year, invalid)

    year_last_match = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})", clean)
    if year_last_match:
        month, day, year = map(int, year_last_match.groups())
        return _validated_date(day, month, year, invalid)

    components = [int(component) for component in re.findall(r"\d+", clean)]
    if len(components) == 3:
        first, middle, last = components
        if first >= 1000:
            return _validated_date(last, middle, first, invalid)
        if last >= 0:
            return _validated_date(middle, first, last, invalid)
    return fallback


def _smart_title(value: Any) -> str:
    text = _clean_spaces(value).lower().title()
    replacements = {
        "St.": "St.",
        "Gt": "GT",
        "Gts": "GTS",
        "Rs": "RS",
        "4s": "4S",
        "E-Hybrid": "E-Hybrid",
    }
    tokens = text.split(" ")
    output: list[str] = []
    for token in tokens:
        replacement = replacements.get(token)
        if replacement:
            output.append(replacement)
        elif re.fullmatch(r"Gt\d+", token):
            output.append(token.upper())
        else:
            output.append(token)
    return " ".join(output)


def sanitize_model(value: Any, config: dict[str, Any]) -> str:
    if value is None or not _clean_spaces(value):
        return config["invalid_token"]
    canonical = {_compact_key(model): model for model in config["canonical_models"]}
    return canonical.get(_compact_key(value), _smart_title(value))


def sanitize_model_year(value: Any, config: dict[str, Any]) -> int | str:
    invalid = config["invalid_token"]
    year: int | None = None
    if isinstance(value, bool):
        return invalid
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        year = int(float(value))
    else:
        raw = _ascii_lower(value)
        digits = re.sub(r"\D", "", raw)
        if len(digits) == 4:
            year = int(digits)
        else:
            match = re.fullmatch(
                r"twenty\s+twenty(?:\s+(one|two|three|four|five|six|seven|eight|nine))?",
                raw,
            )
            if match:
                year = 2020 + (ONES.get(match.group(1), 0) if match.group(1) else 0)
            else:
                year = words_to_number(raw)
    if year is None or not config["model_year_min"] <= year <= config["model_year_max"]:
        return invalid
    return year


def sanitize_price(value: Any, config: dict[str, Any]) -> float | str:
    invalid = config["invalid_token"]
    if value is None or (isinstance(value, str) and not value.strip()):
        return invalid
    raw = _ascii_lower(value)
    multiplier = 1_000 if re.search(r"(?<=\d)\s*k\b", raw) else 1
    if re.search(r"\d", raw):
        number = _parse_localized_number(raw)
    else:
        number = words_to_number(raw)
        number = float(number) if number is not None else None
    if number is None or not math.isfinite(number) or number < 0:
        return invalid
    return round(number * multiplier + 1e-9, 2)


def sanitize_mileage(value: Any, config: dict[str, Any]) -> int | str:
    invalid = config["invalid_token"]
    if value is None or (isinstance(value, str) and not value.strip()):
        return invalid
    raw = _ascii_lower(value)
    if raw in {"new", "new car", "zero", "zero miles", "0 mi", "0 miles"}:
        return 0
    if re.search(r"\d", raw):
        number = _parse_localized_number(raw)
    else:
        parsed_words = words_to_number(raw)
        number = float(parsed_words) if parsed_words is not None else None
    if number is None or not math.isfinite(number) or number < 0:
        return invalid
    if re.search(r"\bkm\b|kilomet", raw):
        number *= config["km_to_miles"]
    return int(math.floor(number + 0.5))


def sanitize_payment(value: Any, config: dict[str, Any]) -> str:
    if value is None or not _clean_spaces(value):
        return config["invalid_token"]
    return config["payment_aliases"].get(_compact_key(value), _smart_title(value))


def sanitize_city(value: Any, config: dict[str, Any]) -> str:
    if value is None or not _clean_spaces(value):
        return config["invalid_token"]
    return _smart_title(value)


def sanitize_state(value: Any, config: dict[str, Any]) -> str:
    invalid = config["invalid_token"]
    if value is None or not _clean_spaces(value):
        return invalid
    raw = _ascii_lower(value)
    abbreviations = set(config["state_names"].values())
    if len(raw) == 2 and raw.upper() in abbreviations:
        return raw.upper()
    return config["state_names"].get(raw, invalid)


def sanitize_delivery(value: Any, config: dict[str, Any]) -> str:
    if value is None or not _clean_spaces(value):
        return config["invalid_token"]
    return config["delivery_aliases"].get(_compact_key(value), config["invalid_token"])


SANITIZERS: dict[str, Callable[[Any, dict[str, Any]], Any]] = {
    "sale_date": sanitize_date,
    "porsche_model": sanitize_model,
    "model_year": sanitize_model_year,
    "sale_price": sanitize_price,
    "vehicle_mileage": sanitize_mileage,
    "payment_method": sanitize_payment,
    "city": sanitize_city,
    "state": sanitize_state,
    "delivery_status": sanitize_delivery,
}


def sanitize_record(record: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for source, output in config["sanitized_columns"].items():
        result[output] = SANITIZERS[source](record.get(source), config)
    return result
