"""PC/SC reader discovery and read-only legacy card polling.

This module never authenticates YubiKeys, assigns employees or books time.
A YubiKey ATR is excluded from UID-based legacy authentication.
"""
from __future__ import annotations

from dataclasses import dataclass
import time

YUBIKEY_ATR_MARKER = bytes.fromhex("597562694B6579")


@dataclass(frozen=True)
class CardObservation:
    reader: str
    atr_hex: str
    uid_hex: str | None
    kind: str


def classify_atr(atr: bytes) -> str:
    """Fail closed for known YubiKey ATRs; unknown cards require enrollment."""
    return "security_key" if YUBIKEY_ATR_MARKER in atr else "legacy_candidate"


def list_pcsc_readers() -> list[str]:
    from smartcard.System import readers
    return [str(reader) for reader in readers()]


def read_card(reader) -> CardObservation | None:
    """Read a single present card; return None if none is present.

    Unknown and security-key cards are NOT automatically authenticated.
    """
    from smartcard.Exceptions import CardConnectionException, NoCardException

    connection = reader.createConnection()
    try:
        connection.connect()
        atr = bytes(connection.getATR())
        kind = classify_atr(atr)
        uid = None
        if kind == "legacy_candidate":
            data, sw1, sw2 = connection.transmit([0xFF, 0xCA, 0x00, 0x00, 0x00])
            if (sw1, sw2) == (0x90, 0x00) and data:
                uid = bytes(data).hex().upper()
        return CardObservation(str(reader), atr.hex().upper(), uid, kind)
    except (CardConnectionException, NoCardException):
        return None
    finally:
        try:
            connection.disconnect()
        except Exception:
            pass


def poll_cards(on_card, *, interval: float = 0.3, reader_name: str = "Feitian") -> None:
    """Hot-plug tolerant observer; calls on_card once per continuous presentation.

    on_card receives CardObservation, not an authenticated identity.
    """
    from smartcard.System import readers

    previous: tuple[str, str, str] | None = None
    while True:
        present = None
        try:
            for reader in readers():
                if reader_name.lower() not in str(reader).lower():
                    continue
                observation = read_card(reader)
                if observation is not None:
                    present = (observation.reader, observation.atr_hex, observation.uid_hex or "")
                    if present != previous:
                        on_card(observation)
                    break
        except Exception:
            # Reader can disappear while polling; rediscover on next pass.
            present = None
        previous = present
        time.sleep(interval)
