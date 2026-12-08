"""PC/SC NFC UID conversion for legacy RFID compatibility.

A PC/SC GET DATA UID is usually hexadecimal bytes; older keyboard-wedge
readers may have emitted a decimal integer in either byte order.  Never
silently pick a candidate: require a unique match to an enrolled legacy UID.
This is ONLY for ordinary RFID cards, never for FIDO2 authenticators.
"""
from __future__ import annotations


def uid_candidates(uid_hex: str) -> dict[str, str]:
    """Return possible legacy UID formats without guessing a single format."""
    raw = bytes.fromhex("".join(uid_hex.split()))
    if not raw:
        raise ValueError("Leere UID")
    if len(raw) > 16:
        raise ValueError("Ungewöhnlich lange UID")
    return {
        "hex": raw.hex().upper(),
        "decimal_big_endian": str(int.from_bytes(raw, "big")),
        "decimal_little_endian": str(int.from_bytes(raw, "little")),
    }


def match_legacy_uid(uid_hex: str, enrolled_uids: set[str]) -> tuple[str, str] | None:
    """Match only when exactly one enrolled identity corresponds to the UID.

    Raises ValueError for ambiguous mappings rather than assigning the wrong
    employee. Caller must additionally verify the media is an ordinary RFID
    card, not a FIDO2 authenticator.
    """
    matches = [(fmt, value) for fmt, value in uid_candidates(uid_hex).items() if value in enrolled_uids]
    unique_values = {value for _, value in matches}
    if len(unique_values) > 1:
        raise ValueError("Mehrdeutige UID-Zuordnung; Karte manuell prüfen")
    return matches[0] if matches else None
