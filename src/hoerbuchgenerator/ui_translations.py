"""Die Worte der Oberflaeche, zusammen aus den Sprachdateien.

Eine Sprachdatei traegt die Worte einer Sprache. Diese Datei sammelt sie, prueft den
gemeinsamen Schluesselbestand und stellt die Worte fuer die Oberflaeche bereit. Sie haelt
keine eigenen Worte; sie haelt die Regel, nach der die Sprachdateien gelesen werden.

Die Sprache wird nicht in einer Liste genannt: Sie kommt aus den Sprachdateien, die zu diesem
Paket gehoeren, und aus Gradio, das die Worte fuer die Sprache holt.
"""

import importlib
import pathlib
import pkgutil

import gradio as gr

from hoerbuchgenerator import ui_translation_keys


def language_files():
    """Die Sprachdateien in der Reihenfolge, in der die Sprache angeboten wird.

    Der Fallback steht vorn, danach die Sprachen in ihrer Schluesselreihenfolge.
    """
    found = []
    for info in pkgutil.iter_modules([str(pathlib.Path(__file__).parent)]):
        if info.name.startswith("ui_translation_") and info.name != "ui_translation_keys":
            found.append(importlib.import_module(f"hoerbuchgenerator.{info.name}"))
    ordered = sorted(found, key=lambda file: file.LOCALE)
    fallback = [file for file in ordered if getattr(file, "FALLBACK", False)]
    if len(fallback) != 1:
        raise RuntimeError("Die Fallbacksprache muss in genau einer Sprachdatei ausgesprochen werden.")
    return tuple(fallback + [file for file in ordered if file not in fallback])


LANGUAGE_FILES = language_files()
UI_LOCALES = tuple(file.LOCALE for file in LANGUAGE_FILES)
UI_FALLBACK_LOCALE = LANGUAGE_FILES[0].LOCALE
UI_LOCALE_LABELS = {file.LOCALE: file.LABEL for file in LANGUAGE_FILES}

# Jeder Schluessel muss in jeder Sprache vorhanden sein. Fehlt ein Schluessel, zeigt die
# Oberflaeche den Schluessel selbst statt eines Wortes; das ist ein Fehler in der Sprachdatei.
# Die Werte werden nicht umgerechnet: die Zusammenfuehrung nimmt die Worte, wie sie dastehen.
CATALOG = {file.LOCALE: file.CATALOG for file in LANGUAGE_FILES}
for file in LANGUAGE_FILES:
    missing = [key for key in ui_translation_keys.UI_TRANSLATION_KEYS if key not in file.CATALOG]
    extra = [key for key in file.CATALOG if key not in ui_translation_keys.UI_TRANSLATION_KEYS]
    if missing or extra:
        raise RuntimeError(f"Die Sprachdatei {file.LOCALE} passt nicht zum Schluesselbestand: {missing} {extra}")

GRADIO_I18N = gr.I18n(**CATALOG)


def resolve_locale(value: str) -> str:
    """Zur Sprache gehen: die gewaehlte Sprache, wenn sie getragen wird, sonst der Fallback."""
    if value in CATALOG:
        return value
    parts = str(value or "").split("-")
    base = parts[0]
    if len(parts) > 1 and f"{base}-{parts[-1].upper()}" in CATALOG:
        return f"{base}-{parts[-1].upper()}"
    if base in CATALOG:
        return base
    return UI_FALLBACK_LOCALE


def word(key: str, locale: str | None = None):
    """Wort zu einem Schluessel holen.

    Ohne Sprache kommt das Wort so, wie Gradio es braucht: als Schluessel, den die Oberflaeche
    in der eingestellten Sprache liest. Mit Sprache kommt der Text dieser Sprache.
    """
    if locale is None:
        return GRADIO_I18N(key)
    return CATALOG[resolve_locale(locale)][key]


def word_with_value(key: str, value: str) -> str:
    """Wort mit einem Wert ergaenzen, zum Beispiel einer Zahl oder einem Namen.

    Nur der feste Teil ist uebersetzt; der bewegliche Teil bleibt, wie er ist.
    """
    return str(word(key)) + str(value)
