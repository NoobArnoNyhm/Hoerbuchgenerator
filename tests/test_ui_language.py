"""Regeln fuer die Sprachsteuerung der Oberflaeche.

Die Sprachsteuerung steht im Quelltext, weil der Pruefer sie lesen muss.

Diese Datei nennt keine Sprache. Sie liest die Sprachen aus den Sprachdateien und prüft,
dass die Sprachsteuerung sie als Daten bekommt.
"""

import html
import importlib
import json
import re
from pathlib import Path

import hoerbuchgenerator
from hoerbuchgenerator import ui_translation_keys
from hoerbuchgenerator.ui_language import (
    LANGUAGE_BOOTSTRAP_SCRIPT,
    LANGUAGE_CONTROL_CSS,
    LANGUAGE_CONTROL_HTML,
    language_control_html,
)
from hoerbuchgenerator.ui_translations import (
    CATALOG,
    GRADIO_I18N,
    UI_FALLBACK_LOCALE,
    UI_LOCALE_LABELS,
    UI_LOCALES,
)

# Schluessel, deren Wert als SteuerungsText in der Sprachsteuerung steht.
CONTROL_KEYS = ("language.control.label", "language.control.error")

JS_SOURCE = Path(hoerbuchgenerator.__file__).parent / "static" / "output_library.js"
SOURCE = Path(hoerbuchgenerator.__file__).parent / "ui_language.py"


def _language_files():
    return [importlib.import_module(f"hoerbuchgenerator.ui_translation_{locale}") for locale in UI_LOCALES]


def test_options_are_generated_from_the_languages():
    options = re.findall(r'<option value="([^"]+)">', LANGUAGE_CONTROL_HTML)
    assert options == sorted(UI_LOCALES)
    assert len(options) == len(UI_LOCALES)


def test_control_text_and_titles_come_from_the_catalog():
    source = SOURCE.read_text(encoding="utf-8")
    html = language_control_html()

    for key in CONTROL_KEYS:
        # Der Schluessel steht im Quelltext; der Wert wird mit word() gelesen.
        assert f'word("{key}",' in source, key
        assert f'data-i18n-key="{key}"' in html or f'data-i18n-title="{key}"' in html, key

    # Ein Titel, der ein Schluessel ist, gehoert dem Leser; ein Titel, der ein Wert ist, kommt
    # aus dem Katalog.
    titles = re.findall(r'(?<!data-i18n-)title="([^"]*)"', html)
    assert titles, "Die Sprachsteuerung hat keine Titel."
    values = {module.CATALOG[key] for module in _language_files() for key in CONTROL_KEYS}
    for title in titles:
        assert title in values, title


def test_the_data_covers_every_language():
    attribute = re.search(r"data-catalog='([^']*)'", language_control_html()).group(1)
    data = json.loads(html.unescape(attribute))
    assert set(data) == set(UI_LOCALES)
    for locale, catalog in data.items():
        assert catalog == CATALOG[locale], locale


def test_the_control_receives_the_languages_as_data():
    attributes = dict(re.findall(r"data-(\w+)='([^']*)'", language_control_html()))
    assert json.loads(html.unescape(attributes["languages"])) == sorted(UI_LOCALES)
    assert json.loads(html.unescape(attributes["fallback"])) == UI_FALLBACK_LOCALE
    assert json.loads(html.unescape(attributes["labels"])) == UI_LOCALE_LABELS
    assert "window.__hoerbuchgeneratorUi" in LANGUAGE_BOOTSTRAP_SCRIPT


def test_no_language_stands_in_the_source_of_the_control():
    offenders = [
        value
        for value in re.findall(r"'([^']*)'", LANGUAGE_BOOTSTRAP_SCRIPT)
        if re.fullmatch(r"[a-z]{2}", value)
    ]
    assert offenders == [], offenders

    js = JS_SOURCE.read_text(encoding="utf-8")
    offenders = [value for value in re.findall(r'"([^"]*)"', js) if re.fullmatch(r"[a-z]{2}", value)]
    assert offenders == [], offenders


def test_translation_lookup_is_centralized():
    # Eine Stelle holt das Wort und eine Stelle waehlt die Sprache; der Rest ruft sie.
    assert "function word(key, words)" in LANGUAGE_BOOTSTRAP_SCRIPT
    assert "function resolveLocale(value)" in LANGUAGE_BOOTSTRAP_SCRIPT

    js = JS_SOURCE.read_text(encoding="utf-8")
    assert "window.__hoerbuchgeneratorUi" in js
    assert "ui.word(key, translations)" in js
    assert "function word(" not in js, "Der zweite Ort, der ein Wort holt."
    assert "function resolveLocale(" not in js, "Der zweite Ort, der eine Sprache waehlt."


def test_gradio_languages_cover_the_catalog():
    for locale, catalog in GRADIO_I18N.translations_dict.items():
        assert set(catalog) <= set(ui_translation_keys.UI_TRANSLATION_KEYS), locale


def test_control_stands_as_plain_text_in_its_own_lines():
    """Die Sprachsteuerung ist Text, keine Karte, kein Knopf und kein Rahmen."""
    offenders = [
        form
        for form in ("border", "background", "box-shadow", "padding", "outline", "font-weight", "font-size", "text-transform")
        if form in LANGUAGE_CONTROL_CSS
    ]
    assert offenders == [], offenders
    assert "flex-direction: column" in LANGUAGE_CONTROL_CSS, "Die Worte stehen nicht untereinander."

    markup = language_control_html()
    assert "style=" not in markup, "Die Sprachsteuerung malt sich ihr eigenes Aussehen."
    lines = [line.strip() for line in markup.splitlines() if line.strip()]
    index = {}
    for name, needle in (
        ("word", 'class="language-control-label"'),
        ("field", "<select"),
        ("message", 'class="language-error"'),
    ):
        hits = [i for i, line in enumerate(lines) if needle in line]
        assert len(hits) == 1, f"{name} steht nicht in genau einer Zeile"
        index[name] = hits[0]
    assert index["word"] < index["field"] < index["message"], "Wort, Feld und Meldung stehen in der falschen Reihenfolge."


def test_settings_block_is_found_through_the_control_not_through_titles():
    source = SOURCE.read_text(encoding="utf-8")
    assert 'data-i18n-key="language.control.label"' in source

    for module in _language_files():
        assert module.LABEL not in source, module.LABEL
