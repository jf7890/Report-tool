"""Narrative <-> textarea conversion for weekly and monthly reports."""

WEEKLY_SECTIONS = [
    ("difficulties", "Difficulties"),
    ("learned", "What I learned"),
    ("next_week", "Plan for next week"),
    ("goals", "Short-term goals"),
]

MONTHLY_SECTIONS = [
    ("overview", "Monthly Overview"),
    ("learned", "What I learned"),
    ("next_month", "Plan for next month"),
]


def text_to_items(text: str) -> list:
    items = []
    for line in (text or "").splitlines():
        line = line.strip().lstrip("-•›").strip()
        if not line:
            continue
        head, sep, tail = line.partition(":")
        if sep and tail.strip():
            items.append([head.strip() + ": ", tail.strip()])
        else:
            items.append(["", line])
    return items


def items_to_text(items) -> str:
    lines = []
    for it in items or []:
        if isinstance(it, (list, tuple)) and len(it) == 2:
            lead = str(it[0]).strip().rstrip(":").strip()
            lines.append(f"{lead}: {it[1]}" if lead else str(it[1]))
        else:
            lines.append(str(it))
    return "\n".join(lines)


def narrative_from_form(form, sections) -> dict:
    return {key: text_to_items(form.get(f"narr_{key}", "")) for key, _ in sections}


def narrative_to_form(narrative: dict, sections) -> dict:
    narrative = narrative or {}
    return {key: items_to_text(narrative.get(key)) for key, _ in sections}
