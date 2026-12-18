"""Recognize explicit Spanish calendar and shift conditions in questions and evidence."""

import re
from datetime import date

from consulta_documental.documentos.tables import terms

MONTHS = (
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
).split()
MONTH = r"\b(?:" + "|".join(MONTHS) + r")\b"
DATE = re.compile(rf"\b(\d{{1,2}}) de ({MONTH[2:-2]})(?: de(?:l)? (\d{{4}}))?\b")
SHIFTS = {"diurn": "dia", "nocturn": "noche"}
CHANNEL = re.compile(r"\b(?:por(?: medio de)?|via|mediante)\s+(?:el\s+)?(correo|telefono|sms)\b")
MODAL_CAUSE = re.compile(r"\bpor que (?:se )?podri\w* ([a-z]{3,}?)(?:ar|er|ir)(?:l[ao]s?|se)?\b")


def dates(text: str) -> set[tuple[int | None, int, int]]:
    result = set()
    for day, month, year in DATE.findall(terms(text)):
        try:
            validated = date(int(year or 2000), MONTHS.index(month) + 1, int(day))
        except ValueError:
            continue
        result.add((int(year) if year else None, validated.month, validated.day))
    return result


def months(text: str) -> set[str]:
    return set(re.findall(MONTH, terms(text)))


def shifts(text: str) -> set[str]:
    normalized = terms(text)
    return {
        label
        for prefix, label in SHIFTS.items()
        if re.search(rf"\b{prefix}\w*\b|\bturnos? (?:de )?{label}\b", normalized)
    }


def compatible(question: str, context: str, *, require_month: bool = False) -> bool:
    requested_dates = dates(question)
    if requested_dates and not any(
        wanted[1:] == found[1:] and (wanted[0] is None or wanted[0] == found[0])
        for wanted in requested_dates
        for found in dates(context)
    ):
        return False
    for extract, require in ((months, require_month), (shifts, False)):
        expected, actual = extract(question), extract(context)
        if expected and (require or actual) and expected.isdisjoint(actual):
            return False
    return True


def supports_requested_cause(question: str, quotes: list[str]) -> bool:
    """For an explicit modal action, require a citation about that action and its reason."""
    normalized = [terms(quote) for quote in quotes]
    for action in MODAL_CAUSE.findall(terms(question)):
        mention = re.compile(rf"\b{re.escape(action)}\w*\b")
        reason = re.compile(r"\b(?:para|por|porque|debido|motivo|causa|finalidad)\b")
        if not any(mention.search(quote) and reason.search(quote) for quote in normalized):
            return False
    return True


def supports_requested_channel(question: str, quotes: list[str]) -> bool:
    requested = set(CHANNEL.findall(terms(question)))
    return requested.issubset(CHANNEL.findall(terms(" ".join(quotes))))
