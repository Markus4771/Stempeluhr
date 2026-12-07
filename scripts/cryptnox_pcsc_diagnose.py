#!/usr/bin/env python3
"""Read-only PC/SC diagnostic for the Cryptnox NFC reader.

No authentication or time booking is performed here.  The reader and card
are probed through PC/SC; a UID is shown only when the card supports the
standard PC/SC GET DATA command (FF CA 00 00 00).
"""
from __future__ import annotations
import argparse
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description="Cryptnox NFC / PCSC Diagnose")
    parser.add_argument("--uid", action="store_true", help="Versuche Karten-UID auszulesen (nur Diagnose)")
    args = parser.parse_args()
    try:
        from smartcard.System import readers
        from smartcard.Exceptions import CardConnectionException, NoCardException
    except ImportError:
        print("Fehlt: pyscard. Installation: sudo apt install python3-pyscard pcscd libccid pcsc-tools", file=sys.stderr)
        return 2

    devices = readers()
    if not devices:
        print("Kein PC/SC-Leser gefunden. Prüfe USB, pcscd und libccid.")
        return 1
    print("PC/SC-Leser:")
    for index, device in enumerate(devices):
        print(f"  [{index}] {device}")
        connection = device.createConnection()
        try:
            connection.connect()
            print("    Karte erkannt; ATR:", bytes(connection.getATR()).hex().upper())
            if args.uid:
                try:
                    data, sw1, sw2 = connection.transmit([0xFF, 0xCA, 0x00, 0x00, 0x00])
                    if (sw1, sw2) == (0x90, 0x00) and data:
                        print("    UID (hex):", bytes(data).hex().upper())
                        print("    Achtung: UID ist kein FIDO2-Nachweis und keine sichere Authentifizierung.")
                    else:
                        print(f"    UID nicht verfügbar (Status {sw1:02X}{sw2:02X}).")
                except Exception as exc:
                    print(f"    UID-Abfrage nicht unterstützt: {exc}")
        except (CardConnectionException, NoCardException) as exc:
            print(f"    Keine Karte aufgelegt: {exc}")
        except Exception as exc:
            print(f"    Kartenprüfung fehlgeschlagen: {exc}")
        finally:
            try:
                connection.disconnect()
            except Exception:
                pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
