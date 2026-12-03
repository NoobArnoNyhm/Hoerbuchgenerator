"""Erzeugung sicherer Dateinamen (Slugs) aus Benutzernamen.

Der Slug wird an einer Stelle erzeugt, damit API, Dateisystem und Katalog
dieselbe Schreibweise verwenden (z. B. für Stimmprofile und Hörbuchausgaben).
"""

import re
import unicodedata

# Umlaute werden ASCII-freundlich umschrieben, damit Namen ohne Sonderzeichen auskommen.
_GERMAN_TRANSLATIONS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
# Namen, die unter Windows niemals als Dateiname erlaubt sind.
_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{number}" for number in range(1, 10)),
    *(f"LPT{number}" for number in range(1, 10)),
}


def make_slug(name: str, max_length: int = 120) -> str:
    """Umwandeln eines Anzeigenamens in einen kurzen, dateisystemsicheren Slug.

    Ablauf: normalisieren (klein, Umlaute umschreiben, NFKD), unerlaubte
    Zeichen zu `_` ersetzen, führende/abschließende ` ._-` entfernen.

    Raises:
        ValueError: wenn das Ergebnis leer ist oder einen Windows-reservierten
            Namen ergeben würde (zum Beispiel "CON").
    """
    if max_length < 1:
        raise ValueError("max_length muss mindestens 1 sein")

    # 1) Schreibweise vereinheitlichen, 2) auf ASCII reduzieren.
    normalized = name.strip().lower().translate(_GERMAN_TRANSLATIONS)
    normalized = unicodedata.normalize("NFKD", normalized).encode("ascii", "ignore").decode("ascii")

    # 3) Nur [a-z0-9._-] zulassen, alles andere wird zu Unterstrichen.
    slug = re.sub(r"[^a-z0-9._-]+", "_", normalized).strip(" ._-")

    # 4) Auf die maximale Länge kürzen und abgeschnittene Trennzeichen abwerfen.
    slug = slug[:max_length].rstrip(" ._-")

    if not slug:
        raise ValueError("Der Name ergibt keinen gültigen Dateinamen")
    # Für die Windows-Reservierung zählt nur der Teil vor der ersten Endung.
    if slug.split(".", 1)[0].upper() in _WINDOWS_RESERVED:
        raise ValueError("Der Name ist unter Windows reserviert")
    return slug
