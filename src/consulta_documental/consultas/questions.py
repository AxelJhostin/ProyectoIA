"""Identify two explicit requests that can be searched separately."""

import re

from consulta_documental.consultas.conditions import dates

INTERROGATIVE = r"(?:(?:de|en|con|para|por)\s+)?(?:qu[eé]|qui[eé]n(?:es)?|cu[aá]l(?:es)?|c[oó]mo|cu[aá]ndo|d[oó]nde|cu[aá]nt[oa]s?)"
SEPARATOR = re.compile(r"\s+y\s+|\?\s*(?=¿)", re.IGNORECASE)
STARTS_QUESTION = re.compile(rf"^{INTERROGATIVE}\b", re.IGNORECASE)


def question_parts(question: str) -> tuple[str, ...]:
    if dates(question):
        return ()
    text = question.strip(" ¿?")
    boundaries = [
        match
        for match in SEPARATOR.finditer(text)
        if STARTS_QUESTION.match(text[match.end() :].lstrip(" ¿"))
    ]
    if len(boundaries) != 1:
        return ()
    boundary = boundaries[0]
    parts = (text[: boundary.start()].strip(" ¿?,"), text[boundary.end() :].strip(" ¿?"))
    if any(len(part.split()) < 4 for part in parts):
        return ()
    return tuple(f"¿{part[0].upper()}{part[1:]}?" for part in parts)
