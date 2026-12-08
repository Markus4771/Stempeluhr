#!/usr/bin/env python3
"""Read-only Cryptnox card monitor. No time bookings are created."""
from __future__ import annotations

from app.services.pcsc_reader import poll_cards


def show(card):
    if card.kind == "security_key":
        print(f"[{card.reader}] YubiKey erkannt; FIDO2-Prüfung noch nicht implementiert", flush=True)
    elif card.uid_hex:
        print(f"[{card.reader}] RFID-Kandidat UID={card.uid_hex} ATR={card.atr_hex}", flush=True)
    else:
        print(f"[{card.reader}] Karte ohne lesbare UID ATR={card.atr_hex}", flush=True)


if __name__ == "__main__":
    print("Cryptnox PC/SC Beobachtung gestartet; Strg+C beendet.", flush=True)
    try:
        poll_cards(show)
    except KeyboardInterrupt:
        pass
