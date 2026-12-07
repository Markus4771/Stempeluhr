#!/usr/bin/env python3
"""Read-only Cryptnox RFID employee mapping diagnostic. Never books or enrolls."""
from __future__ import annotations

import argparse
from sqlalchemy import text
from app.database import engine
from app.services.pcsc_reader import poll_cards
from app.services.pcsc_uid import uid_candidates


def lookup(uid_hex: str):
    candidates = uid_candidates(uid_hex)
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT m.uid, m.employee_id, e.employee_number, e.first_name, e.last_name
            FROM employee_rfid_media m JOIN employees e ON e.id = m.employee_id
            WHERE m.active = TRUE AND e.active = TRUE AND m.uid IN :uids
        """).bindparams(__import__("sqlalchemy").bindparam("uids", expanding=True)),
            {"uids": list(set(candidates.values()))}).fetchall()
    employees = {row.employee_id for row in rows}
    if len(employees) > 1:
        return "MEHRDEUTIG: mehrere Mitarbeiter passen zu verschiedenen UID-Formaten; keine Zuordnung"
    if not rows:
        return "NICHT ZUGEORDNET: Karte muss geprüft und ggf. neu eingelernt werden"
    row = rows[0]
    matched = ", ".join(name for name, value in candidates.items() if value == row.uid)
    return (f"ZUGEORDNET: Mitarbeiter-Nr. {row.employee_number}, "
            f"{row.first_name} {row.last_name} (Format: {matched}; gespeicherte UID: {row.uid})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uid", help="Einmalige Prüfung ohne angeschlossenen Leser (Hex-UID)")
    args = parser.parse_args()
    if args.uid:
        print(lookup(args.uid))
        return

    def on_card(card):
        if card.kind == "security_key":
            print("YubiKey erkannt: keine UID-Zuordnung, FIDO2-Prüfung erforderlich", flush=True)
        elif card.uid_hex:
            try:
                print(f"RFID {card.uid_hex}: {lookup(card.uid_hex)}", flush=True)
            except Exception as exc:
                print(f"DB-Abfrage fehlgeschlagen: {type(exc).__name__}: {exc}", flush=True)
        else:
            print("Karte ohne lesbare UID; keine Zuordnung", flush=True)

    print("Cryptnox Mitarbeiter-Zuordnung (nur lesen, KEINE Buchungen); Strg+C beendet.", flush=True)
    poll_cards(on_card)


if __name__ == "__main__":
    main()
