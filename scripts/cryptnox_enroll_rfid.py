#!/usr/bin/env python3
"""Cryptnox RFID-Karte kontrolliert einem Mitarbeiter zuordnen (keine Zeitbuchung)."""
from __future__ import annotations

import argparse
import sys
from sqlalchemy import select
from app.database import SessionLocal
from app.models import Employee, AuditLog
from app.services.rfid_media import EmployeeRfidMedia, add_rfid_medium, normalize_rfid_uid
from app.services.pcsc_reader import read_card


def scan_once():
    from smartcard.System import readers
    available = [r for r in readers() if "Feitian" in str(r) or "Cryptnox" in str(r)]
    if len(available) != 1:
        raise ValueError(f"Genau ein Cryptnox/Feitian-Leser erforderlich; gefunden: {len(available)}")
    print("RFID-Karte auflegen und liegen lassen (max. 30 Sekunden) ...", flush=True)
    import time
    until = time.monotonic() + 30
    while time.monotonic() < until:
        observation = read_card(available[0])
        if observation:
            if observation.kind == "security_key":
                raise ValueError("Yubico/FIDO2-Schlüssel dürfen nicht als RFID-Karte eingelernt werden")
            if not observation.uid_hex:
                raise ValueError("Karte hat keine lesbare UID")
            return observation.uid_hex
        time.sleep(0.3)
    raise TimeoutError("Keine Karte erkannt")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--employee", required=True, help="Mitarbeiternummer")
    parser.add_argument("--uid", help="Hex-UID aus Cryptnox-Monitor (statt Live-Scan)")
    parser.add_argument("--name", default="Cryptnox RFID-Karte", help="Bezeichnung")
    args = parser.parse_args()
    with SessionLocal() as db:
        employee = db.scalar(select(Employee).where(Employee.employee_number == args.employee, Employee.active.is_(True)))
        if not employee:
            raise ValueError("Aktiver Mitarbeiter mit dieser Mitarbeiternummer nicht gefunden")
        uid = normalize_rfid_uid(args.uid) if args.uid else scan_once()
        if not uid or len(uid) % 2 or any(c not in "0123456789ABCDEF" for c in uid):
            raise ValueError("Cryptnox UID muss eine gültige Hex-Bytefolge sein")
        existing = db.scalar(select(EmployeeRfidMedia).where(EmployeeRfidMedia.uid == uid))
        print(f"Mitarbeiter: {employee.employee_number} – {employee.first_name} {employee.last_name}")
        print(f"Cryptnox UID: {uid}")
        if existing:
            print(f"Bereits registriert: Mitarbeiter-ID {existing.employee_id} ({'aktiv' if existing.active else 'gesperrt'})")
            if existing.employee_id != employee.id:
                raise ValueError("UID ist einem anderen Mitarbeiter zugeordnet; Abbruch")
            print("Keine Änderung erforderlich.")
            return
        print("Die bestehende FONGWAH-Zuordnung bleibt unverändert.")
        if input("Diese Karte diesem Mitarbeiter zusätzlich zuordnen? [ja/NEIN]: ").strip().lower() != "ja":
            print("Abgebrochen; keine Änderung.")
            return
        add_rfid_medium(db, employee.id, uid, name=args.name, media_type="rfid")
        db.add(AuditLog(actor="local-admin", action="cryptnox_rfid_enroll",
                        entity="employee_rfid_media", entity_id=str(employee.id),
                        details=f"UID {uid} zu Mitarbeiternummer {employee.employee_number} hinzugefügt"))
        db.commit()
        print("Karte zugeordnet. Keine Zeitbuchung erstellt.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TimeoutError) as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        sys.exit(1)
