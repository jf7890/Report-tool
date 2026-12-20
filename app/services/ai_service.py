"""Optional narrative drafting with Claude."""
import json

from .. import config
from .narrative_service import MONTHLY_SECTIONS, WEEKLY_SECTIONS

SYSTEM = """You write the narrative section of an IT helpdesk activity report \
for an intern at ITM Management.

Rules:
- The user's notes are in Vietnamese. Your output is in English.
- Rewrite ONLY what the notes say. Never invent achievements, numbers, \
customers or activities that are not in the notes.
- The ticket list is context: use it to get customer names, ticket types and \
technical terms right.
- Match a plain professional English voice, first person, one full sentence per bullet.
- Each bullet is a short lead-in (2-4 words, Title case) plus one sentence. \
Short-term goals are single short phrases with an empty lead-in."""


def _schema(sections) -> dict:
    item = {
        "type": "object",
        "properties": {
            "lead": {"type": "string"},
            "text": {"type": "string"},
        },
        "required": ["lead", "text"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {k: {"type": "array", "items": item} for k, _ in sections},
        "required": [k for k, _ in sections],
        "additionalProperties": False,
    }


def generate_narrative(notes: str, recs: list[dict], period: str = "", monthly: bool = False) -> dict:
    if not config.ai_enabled():
        raise RuntimeError("ANTHROPIC_API_KEY is not configured — AI drafting is disabled.")
    try:
        import anthropic
    except ImportError as exc:
        raise RuntimeError("The anthropic package is not installed.") from exc

    sections = MONTHLY_SECTIONS if monthly else WEEKLY_SECTIONS
    ticket_lines = []
    for r in recs[:80]:
        when = r["created"].strftime("%d %b") if r.get("created") else "—"
        hrs = f"{r['realtime']:.1f}h" if r.get("realtime") else "—"
        ticket_lines.append(
            f"- [{r.get('kind','')}] {r.get('customer','')} · {r.get('action','')} · "
            f"{r.get('subject','')} ({when}, {hrs})"
        )

    prompt = (
        f"Period: {period or '(not set)'}\n\n"
        f"Sections:\n" + "\n".join(f"- {k}: {lbl}" for k, lbl in sections) + "\n\n"
        f"My notes (Vietnamese):\n{notes.strip()}\n\n"
        f"Tickets context:\n" + ("\n".join(ticket_lines) or "(none)")
    )

    client = anthropic.Anthropic(api_key=config.anthropic_key())
    resp = client.messages.create(
        model=config.anthropic_model(),
        max_tokens=4000,
        system=SYSTEM,
        messages=[{"role": "user", "content": prompt}],
        output_config={"format": {"type": "json_schema", "schema": _schema(sections)}},
    )
    text = next(b.text for b in resp.content if b.type == "text")
    data = json.loads(text)

    out = {}
    for key, _ in sections:
        items = []
        for it in data.get(key) or []:
            lead = (it.get("lead") or "").strip()
            body = (it.get("text") or "").strip()
            if not body:
                continue
            if lead and not lead.endswith(":"):
                lead += ":"
            items.append([f"{lead} " if lead else "", body])
        out[key] = items
    return out
