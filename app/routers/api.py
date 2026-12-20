"""Shared API routes (optional AI narrative drafting)."""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..services import ai_service, excel_service, narrative_service

router = APIRouter()


@router.post("/api/narrative")
async def api_narrative(request: Request):
    body = await request.json()
    notes = (body.get("notes") or "").strip()
    if not notes:
        return JSONResponse({"error": "Please enter your notes first."}, status_code=400)
    monthly = bool(body.get("monthly"))
    raw_tickets = body.get("tickets") or []
    recs = [excel_service.deserialize_ticket(t) for t in raw_tickets]
    try:
        result = ai_service.generate_narrative(
            notes=notes,
            recs=recs,
            period=body.get("period", ""),
            monthly=monthly,
        )
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=500)

    sections = narrative_service.MONTHLY_SECTIONS if monthly else narrative_service.WEEKLY_SECTIONS
    return JSONResponse({"text": narrative_service.narrative_to_form(result, sections)})
