"""Die echte Schreibweise der deutschen Katalogwerte.

Katalogwerte sind Benutzertext und stehen in voller Zeichenschreibung. Eine Ersetzungsschreibweise
(ae, oe, ue, ss) darf in einem Katalogwert nicht stehen. Die Liste ist die Referenz: sie nennt die
Worte, die im deutschen Katalog umgeschrieben wurden, und ihre echte Schreibweise.

Worte, die diese Schreibweise wirklich tragen (Neue, Auftragsstatus, zuerst, abgeschlossen), stehen
nicht auf der Liste. Der Programmname ist erlaubt, wie er dasteht; er steht unter ACCEPTED.
Kommentare, Dokumentation und Codezeichenketten bleiben davon unberuehrt.
"""

import re

WORD = re.compile(r"[A-Za-zÄÖÜäöüß]+")

# Worte, die erlaubt sind, wie sie dastehen: der Programmname.
ACCEPTED = {"Hoerbuchgenerator"}

REAL_SPELLING = {
    "Endgueltig": "Endgültig",
    "Hoerbuch": "Hörbuch",
    "Hoerbuchansicht": "Hörbuchansicht",
    "Hoerbuchbestand": "Hörbuchbestand",
    "Hoerbuchkatalog": "Hörbuchkatalog",
    "Hoerbuecher": "Hörbücher",
    "Loeschen": "Löschen",
    "Oberflaeche": "Oberfläche",
    "Oeffentlich": "Öffentlich",
    "Persoenlichkeitsrechte": "Persönlichkeitsrechte",
    "Ungueltiges": "Ungültiges",
    "ausdruecklich": "ausdrücklich",
    "ausgewaehlte": "ausgewählte",
    "ausschliesslich": "ausschließlich",
    "auswaehlen": "auswählen",
    "endgueltig": "endgültig",
    "fuer": "für",
    "geaendert": "geändert",
    "geloescht": "gelöscht",
    "geprueft": "geprüft",
    "hoechst": "höchst",
    "laeuft": "läuft",
    "loeschen": "löschen",
    "rueckgaengig": "rückgängig",
    "ueberschreiten": "überschreiten",
    "ueberschreitet": "überschreitet",
    "ungueltig": "ungültig",
    "unterstuetzt": "unterstützt",
    "verfuegbar": "verfügbar",
    "zugaengliche": "zugängliche",
}


def real_spelling(value: str) -> str:
    """Die Wertform in echter Schreibweise, Wort fuer Wort, ohne Zeichen zu verlieren."""
    return "".join(
        part if part in ACCEPTED else REAL_SPELLING.get(part, part)
        for part in re.findall(WORD.pattern + r"|.", value, re.DOTALL)
    )
