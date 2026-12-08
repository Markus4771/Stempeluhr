# Cryptnox NFC + Yubico Security Key C NFC

## Status
Dies ist die **erste Hardware-Diagnosestufe**. Noch keine produktive FIDO2-Zeitbuchung.
Das bestehende FONGWAH-RFID-Verfahren bleibt unverändert.

## Debian / Raspberry Pi
```bash
sudo apt update
sudo apt install -y pcscd libccid pcsc-tools python3-pyscard
sudo systemctl enable --now pcscd.socket
pcsc_scan
python3 scripts/cryptnox_pcsc_diagnose.py --uid
```

Alte Karte und Yubico nacheinander auflegen. Der Diagnosetest liest nur
PC/SC-Geräteinformationen und gegebenenfalls die UID. Ein wechselnder
Yubico-NFC-Wert darf **niemals** als feste Mitarbeiterkennung gespeichert werden.
Die UID-Darstellung des neuen Lesers kann vom FONGWAH abweichen; vor einer
Migration müssen Byte-Reihenfolge und Zahlenformat verglichen werden.

## FIDO2
Cryptnox bietet die Linux-HID-Bridge unter
https://github.com/cryptnox/cryptnox-fido2-bridge an.
Sie benötigt Python >= 3.12, PC/SC und ein Linux-UHID-Gerät.
**Wichtig:** Die Bridge ist vom Hersteller primär mit Cryptnox-FIDO2-Karten
dokumentiert. Die konkrete Kombination mit dem Yubico Security Key C NFC
muss am Gerät getestet werden.

Für WebAuthn ist eine HTTPS-Origin (oder localhost) erforderlich.
Die Stempeluhr muss später Challenge, Origin, RP-ID, Signatur,
Public Key und Signaturzähler serverseitig prüfen. Die bestehende
Plugin-Methode mit `webauthn_verified` ist **kein eigenständiger
Sicherheitsnachweis** und darf nicht direkt aus einer Terminalanfrage
übernommen werden.

## Noch umzusetzen
1. Zuverlässige UID-Normalisierung für bestehende Karten.
2. FIDO2-WebAuthn-Registrierung mit öffentlichem Schlüssel pro Mitarbeiter.
3. Serverseitige Assertion-Verifikation und Replay-Schutz.
4. Integration in den Terminal-Buchungsablauf samt Fehleranzeige.
5. Tests mit Cryptnox, alten Karten und Security Key C NFC.
