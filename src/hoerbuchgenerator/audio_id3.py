"""Feste ID3-Tags fuer MP3-Ausgaben.

Die Tags werden beim MP3-Schreiben durch ffmpeg gesetzt. Es gibt keine Eingabefelder und
keine Bearbeitung: Titel und Interpret stammen aus der Eingabe bzw. der verwendeten Stimme,
die uebrigen drei Werte sind Konstanten. Bestehende Dateien werden nicht veraendert, und
WAV-Ausgaben erhalten keine Tags.
"""

# Kommentar ist die Repository-URL; dadurch ist das Werkzeug an der Datei erkennbar.
REPO_URL = "https://github.com/NoobArnoNyhm/Hoerbuchgenerator"
ALBUM = "unknown"
# "Audiobook" ist Nummer 183 der erweiterten Genre-Liste. In ID3v2 wird der Text
# geschrieben; die klassische ID3v1-Liste kennt nur Werte bis 147 und wuerde 183 falsch
# anzeigen.
GENRE = "Audiobook"

# Obergrenze eines ID3v2-Textframes.
MAX_TAG_CHARS = 255

# Feste Reihenfolge der Felder. Die Namen sind die ffmpeg-Metadatenschluessel und erscheinen
# in derselben Schreibweise bei ffprobe.
TAG_KEYS = ("title", "artist", "album", "genre", "comment")


def clean_tag_value(value: object) -> str:
    """Einen Tagwert aufbereiten.

    Nicht-Text gilt als fehlender Wert. Steuerzeichen werden zu Leerzeichen, damit
    Wortgrenzen erhalten bleiben; anschliessend wird Whitespace zu einem Leerzeichen
    zusammengezogen und das Ergebnis auf MAX_TAG_CHARS gekuerzt. Ein leeres Ergebnis bleibt
    leer und wird spaeter ausgelassen.
    """
    if not isinstance(value, str):
        return ""

    text = "".join(char if 32 <= ord(char) != 127 else " " for char in value)
    return " ".join(text.split())[:MAX_TAG_CHARS]


def build_tags(
    *,
    title: object,
    artist: object,
    title_fallback: str = "",
    artist_fallback: str = "",
) -> dict[str, str]:
    """Die fünf Felder zusammenstellen.

    Titel und Interpret fallen auf den Fallback zurueck, wenn kein brauchbarer Wert da ist
    (Ausgabename ohne Endung bzw. Stimm-Slug). Album, Genre und Kommentar sind Konstanten.
    Leere Werte werden nicht als leerer String geschrieben, sondern ausgelassen.
    """
    values = {
        "title": clean_tag_value(title) or clean_tag_value(title_fallback),
        "artist": clean_tag_value(artist) or clean_tag_value(artist_fallback),
        "album": clean_tag_value(ALBUM),
        "genre": clean_tag_value(GENRE),
        "comment": clean_tag_value(REPO_URL),
    }
    return {key: value for key, value in values.items() if value}


def build_tag_arguments(tags: dict[str, str]) -> list[str]:
    """ffmpeg-Argumente in fester Reihenfolge aufbauen.

    Nur Felder mit einem Wert kommen in die Liste. ffmpeg liest den Wert als eigenes
    Argument, deshalb wird das Paar aus Schluessel und `key=value` getrennt uebergeben; die
    Verbindung aus Schluessel und Wert bleibt ein Argument, damit ein Wert mit fuehrendem
    Bindestrich nicht als Option gelesen wird.
    """
    arguments: list[str] = []
    for key in TAG_KEYS:
        value = clean_tag_value(tags.get(key))
        if value:
            arguments.extend(["-metadata", f"{key}={value}"])
    return arguments
