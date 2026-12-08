from __future__ import annotations

import json
import secrets
import time
from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Terminal
from app.services.terminal_protocol import (
    PROTOCOL_VERSION,
    TerminalCapability,
    normalize_capabilities,
    protocol_response,
)

router = APIRouter(prefix="/api/v2/terminals", tags=["terminal-protocol"])

_DISPLAY_EVENTS = {}



def _terminal_code(data: dict) -> str:
    return str(data.get("terminal_code") or data.get("hostname") or "").strip()[:100]


@router.post("/register")
async def register_terminal(request: Request, db: Session = Depends(get_db)):
    try:
        data = await request.json()
    except Exception:
        data = {}

    code = _terminal_code(data)
    if not code:
        return JSONResponse({"status": "error", "message": "terminal_code oder hostname fehlt"}, status_code=400)

    terminal = db.query(Terminal).filter(Terminal.terminal_code == code).first()
    created = terminal is None
    supplied_key = str(data.get("api_key") or "").strip()
    generated_key = False

    if terminal is None:
        terminal = Terminal(
            name=str(data.get("name") or data.get("hostname") or code)[:100],
            terminal_code=code,
            api_key=secrets.token_urlsafe(32),
            active=True,
            created_at=datetime.now(),
        )
        generated_key = True
        db.add(terminal)
        db.flush()
    elif not terminal.api_key:
        terminal.api_key = secrets.token_urlsafe(32)
        generated_key = True
    elif not supplied_key or not secrets.compare_digest(terminal.api_key, supplied_key):
        # Ein bereits bekanntes Terminal kann seinen lokalen State verlieren
        # (Neuinstallation, defekte/gelöschte State-Datei). In diesem Fall
        # wird bei der expliziten Neuregistrierung ein neuer Schlüssel erzeugt.
        # Der alte Schlüssel wird damit sofort ungültig und nicht offengelegt.
        terminal.api_key = secrets.token_urlsafe(32)
        generated_key = True

    terminal.active = True
    terminal.last_seen = datetime.now()
    terminal.last_ip = str(data.get("ip_address") or (request.client.host if request.client else ""))[:100]
    terminal.app_version = str(data.get("agent_version") or data.get("app_version") or "")[:50]

    capabilities = normalize_capabilities(data.get("capabilities"))
    db.query(TerminalCapability).filter(TerminalCapability.terminal_id == terminal.id).delete(synchronize_session=False)
    for item in capabilities:
        db.add(TerminalCapability(
            terminal_id=terminal.id,
            capability=item["name"],
            enabled=item["enabled"],
            details=json.dumps(item.get("details"), ensure_ascii=False) if item.get("details") is not None else None,
            detected_at=datetime.now(),
            updated_at=datetime.now(),
        ))
    db.commit()

    result = protocol_response(terminal_id=terminal.id)
    result.update({
        "created": created,
        "terminal_code": terminal.terminal_code,
        "api_key": terminal.api_key if generated_key else None,
        "capabilities": [item["name"] for item in capabilities if item["enabled"]],
    })
    return result


@router.post("/heartbeat")
async def terminal_heartbeat(request: Request, db: Session = Depends(get_db)):
    try:
        data = await request.json()
    except Exception:
        data = {}

    code = _terminal_code(data)
    if not code:
        return JSONResponse({"status": "error", "message": "Terminalkennung fehlt"}, status_code=400)

    terminal = db.query(Terminal).filter(Terminal.terminal_code == code).first()
    if terminal is None:
        return JSONResponse({
            "status": "registration_required",
            "protocol_version": PROTOCOL_VERSION,
            "message": "Terminal ist noch nicht registriert",
        }, status_code=409)

    supplied_key = str(data.get("api_key") or "")
    if not terminal.api_key or not supplied_key or not secrets.compare_digest(terminal.api_key, supplied_key):
        return JSONResponse({"status": "error", "message": "Ungültiger oder fehlender Terminal-Schlüssel"}, status_code=403)

    terminal.last_seen = datetime.now()
    terminal.last_ip = str(data.get("ip_address") or (request.client.host if request.client else ""))[:100]
    terminal.app_version = str(data.get("agent_version") or data.get("app_version") or "")[:50]
    db.commit()

    # In Phase 2 bleibt die bestehende Befehlswarteschlange kompatibel. Die
    # generische Queue wird in Phase 3 auf eigene Command-Datensätze migriert.
    return protocol_response(terminal_id=terminal.id, command=None)


@router.get("/{terminal_id}/capabilities")
def terminal_capabilities(terminal_id: int, db: Session = Depends(get_db)):
    terminal = db.query(Terminal).filter(Terminal.id == terminal_id).first()
    if terminal is None:
        return JSONResponse({"status": "error", "message": "Terminal nicht gefunden"}, status_code=404)
    rows = db.query(TerminalCapability).filter(TerminalCapability.terminal_id == terminal_id).order_by(TerminalCapability.capability).all()
    return {
        "status": "ok",
        "terminal": {
            "id": terminal.id,
            "name": terminal.name,
            "terminal_code": terminal.terminal_code,
            "last_seen": terminal.last_seen.isoformat() if terminal.last_seen else None,
            "online": bool(terminal.last_seen and (datetime.now() - terminal.last_seen).total_seconds() < 90),
        },
        "capabilities": [
            {
                "name": row.capability,
                "enabled": row.enabled,
                "details": json.loads(row.details) if row.details else None,
            }
            for row in rows
        ],
    }


@router.post("/rfid-booking")
async def terminal_rfid_booking(request: Request, db: Session = Depends(get_db)):
    """Authenticated terminal RFID booking. Disabled until explicitly enabled on server."""
    from fastapi import HTTPException
    from app.services.settings_service import get_setting
    from app.services.rfid_media import resolve_employee_by_rfid
    from app.services.booking_state import determine_auto_entry_type, latest_entry
    from app.routes.common import create_time_entry, is_fixed_admin_employee
    import os

    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Ungültiges JSON")
    code = _terminal_code(data)
    terminal = db.query(Terminal).filter(Terminal.terminal_code == code, Terminal.active.is_(True)).first()
    supplied_key = str(data.get("api_key") or "")
    if not terminal or not terminal.api_key or not supplied_key or not secrets.compare_digest(terminal.api_key, supplied_key):
        raise HTTPException(status_code=403, detail="Terminal nicht autorisiert")
    uid = str(data.get("uid") or "").strip()
    if not uid or len(uid) > 128:
        raise HTTPException(status_code=400, detail="Ungültige UID")
    # PC/SC terminal mode sends hex only. Never accept card type assertions as FIDO2 proof.
    if not all(c in "0123456789ABCDEFabcdef" for c in uid) or len(uid) % 2:
        raise HTTPException(status_code=400, detail="PC/SC UID muss hexadezimal sein")
    employee, medium = resolve_employee_by_rfid(db, uid)
    if not employee or not medium or is_fixed_admin_employee(employee):
        db.rollback()
        return {"status": "unknown", "booked": False, "message": "Kein aktives RFID-Medium zugeordnet"}
    entry_type = determine_auto_entry_type(db, employee.id)
    enabled = os.getenv("STEMPELUHR_PCSC_BOOKING_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
    if not enabled:
        db.rollback()
        return {"status": "preview", "booked": False, "employee_number": employee.employee_number, "employee_name": f"{employee.first_name} {employee.last_name}", "next_entry_type": entry_type}
    previous_entry = latest_entry(db, employee.id)
    try:
        cooldown_seconds = max(8, min(3600, int(get_setting(db, "booking_rfid_cooldown_seconds", "60"))))
    except (ValueError, TypeError):
        cooldown_seconds = 60
    if previous_entry and (datetime.now() - previous_entry.timestamp).total_seconds() < cooldown_seconds:
        db.rollback()
        return {"status": "cooldown", "booked": False, "message": f"RFID-Schutzfrist von {cooldown_seconds} Sekunden aktiv"}
    entry, previous = create_time_entry(db, employee, entry_type, method="rfid", terminal=code)
    if entry is None:
        db.rollback()
        return {"status": "rejected", "booked": False, "message": "Doppelbuchung oder unzulässiger Zustandswechsel"}
    result = {"status": "booked", "booked": True, "employee_number": employee.employee_number, "employee_name": f"{employee.first_name} {employee.last_name}", "entry_type": entry.entry_type, "entry_id": entry.id}
    try:
        duration = max(1, min(60, int(get_setting(db, "booking_status_display_seconds", "5"))))
    except (ValueError, TypeError):
        duration = 5
    _DISPLAY_EVENTS[code] = {"id": secrets.token_hex(8), "created": time.monotonic(), "duration": duration, **result}
    return result


@router.get("/rfid-display/latest")
def latest_rfid_display(request: Request, terminal_code: str = ""):
    """Kiosk feedback is available only from localhost."""
    if not request.client or request.client.host not in ("127.0.0.1", "::1"):
        return JSONResponse({"status": "forbidden"}, status_code=403)
    event = _DISPLAY_EVENTS.get(terminal_code.strip()[:100])
    if not event or time.monotonic() - event["created"] > event["duration"]:
        return {"status": "idle"}
    return {k: v for k, v in event.items() if k != "created"}
