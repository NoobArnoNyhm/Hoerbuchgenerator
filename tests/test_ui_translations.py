"""Pruefungen fuer die Sprachdateien und ihre Zusammenfuehrung.

Die Pruefungen lesen die Sprachdateien als Daten und nennen keine Sprache: die Sprachen
kommen aus den Dateien selbst. Eine Sprachdatei hat einen Sprachkod, ihren Namen, ihre
Werte und den Ausweichfall; genau eine Datei spricht den Ausweichfall aus. Die
Zusammenfuehrung bringt die Dateien zusammen und rechnet keinen Wert um.
"""

import html
import json
import re
from pathlib import Path

import gradio
from hoerbuchgenerator import ui_translation_keys, ui_translations
from hoerbuchgenerator.ui_outputs import OUTPUT_LIBRARY_HTML, _OUTPUT_TRANSLATION_KEYS
from hoerbuchgenerator.ui_translations import (
    CATALOG,
    GRADIO_I18N,
    LANGUAGE_FILES,
    UI_FALLBACK_LOCALE,
    UI_LOCALE_LABELS,
    UI_LOCALES,
)
from spelling import ACCEPTED, WORD, real_spelling

PACKAGE_DIR = Path(ui_translations.__file__).parent

# Ein Wort, das in allen Sprachen dasselbe Wort ist. Jetzt ist keines mehr gleich.
SHARED_WORDS: set[str] = set()

# Die Werte, die als fester Teil vor einem beweglichen Teil stehen.
PREFIX_KEYS = (
    "app.ready_models",
    "app.loading_models",
    "app.active.voice_progress",
    "app.active.synthesis_progress",
    "status.voice_created",
    "status.voice_failed",
    "status.voice_progress",
    "status.synthesis_progress",
    "status.synthesis_progress_waiting",
    "error.invalid_voice_name",
    "output.audio_aria_prefix",
    "output.delete.description_prefix",
)

# Die Werte, die als fester Teil nach einem beweglichen Teil stehen.
SUFFIX_KEYS = (
    "output.delete.description_suffix",
    "output.download.aria_suffix",
    "output.delete.aria_suffix",
)

KEYS = set(ui_translation_keys.UI_TRANSLATION_KEYS)
FORM = ("LOCALE", "LABEL", "CATALOG", "FALLBACK")
JS = Path(ui_translations.__file__).parent / "static" / "output_library.js"


def _separated_by_code():
    """Die Stellen, wo das Aneinanderfuegen den Raum setzt: im Skript oder im Markup."""
    joined = {m.group(1) for m in re.finditer(r'word\("([^"]+)"\) \+ " "', JS.read_text(encoding="utf-8"))}
    joined |= {m.group(1) for m in re.finditer(r'data-i18n-key="([^"]+)"[^>]*></span>\s*<', OUTPUT_LIBRARY_HTML)}
    return joined


def language_files():
    """Die Sprachdateien, als Datei und Modul, in der Reihenfolge der Zusammenfuehrung."""
    found = {Path(module.__file__): module for module in LANGUAGE_FILES}
    return [(path, found[path]) for path in sorted(found)]


def _control_html() -> str:
    """Die Sprachsteuerung, wie das Startskript sie liest, ohne die HTML-Zeichen."""
    from hoerbuchgenerator.ui_language import language_control_html

    return html.unescape(language_control_html())


def _control_data() -> dict:
    """Die Daten der Sprachsteuerung, als Merkmalswert und als Wert der Sprache."""
    text = _control_html()
    data = {m.group(1): m.group(2) for m in re.finditer(r"data-([\w-]+)=\"([^\"]*)\"", text)}
    data |= {m.group(1): m.group(2) for m in re.finditer(r"data-([\w-]+)='([^']*)'", text)}
    return data


def _embedded_translations() -> dict:
    """Die Werte, wie das Startskript sie in die Ausgabeseite schreibt."""
    match = re.search(r'data-translations="([^"]+)"', OUTPUT_LIBRARY_HTML)
    assert match, "Die Ausgabeuebersetzung ist nicht eingebettet."
    assert '"' not in match.group(1), "Das JSON im Merkmal ist nichtescaped."
    return json.loads(html.unescape(match.group(1)))


def _gradio_names() -> dict:
    """Die Eigennamen, die Gradio in seinen Sprachdateien pflegt."""
    assets = Path(gradio.__file__).parent / "templates" / "frontend" / "assets"
    names = {}
    for path in sorted(assets.glob("*.js")):
        match = re.search(r"locales:\{([^}]+)\}", path.read_text(encoding="utf-8"))
        if match:
            names[match.group(1).split(",")[0]] = match.group(1).split(",")[1]
    return names


def test_every_language_file_has_the_shared_form():
    offenders = []
    for path, module in language_files():
        source = path.read_text(encoding="utf-8")
        if not path.name.startswith("ui_translation_"):
            offenders.append(f"{path.name}: kein Sprachdateiname")
        for name in FORM:
            if not hasattr(module, name):
                offenders.append(f"{path.name}: {name} fehlt")
        if re.search(r"\bdef \w+\(", source):
            offenders.append(f"{path.name}: eine Sprachdatei rechnet nichts")
        if re.search(r"^\s*import \w+", source, re.MULTILINE):
            offenders.append(f"{path.name}: eine Sprachdatei ist Daten, keine Zusammenfuehrung")
    assert offenders == [], offenders


def test_exactly_one_file_declares_the_fallback():
    declared = [module for _, module in language_files() if module.FALLBACK]
    assert len(declared) == 1, [Path(module.__file__).name for module in declared]
    assert UI_FALLBACK_LOCALE == declared[0].LOCALE
    assert CATALOG[UI_FALLBACK_LOCALE] is declared[0].CATALOG
    assert UI_LOCALE_LABELS[UI_FALLBACK_LOCALE] == declared[0].LABEL
    data = _control_data()
    assert json.loads(data["languages"]) == sorted(UI_LOCALES)
    assert json.loads(data["fallback"]) == declared[0].LOCALE
    assert json.loads(data["labels"])[declared[0].LOCALE] == declared[0].LABEL
    # Die Steuerung zeigt die Worte der Ausweichsprache, nicht eigene Worte.
    for key in ("language.control.label", "language.control.error"):
        assert f">{declared[0].CATALOG[key]}</span>" in _control_html(), key


def test_files_share_the_key_list():
    offenders = []
    for path, module in language_files():
        keys = set(module.CATALOG)
        missing = KEYS - keys
        extra = keys - KEYS
        if missing or extra:
            offenders.append(f"{path.name}: fehlt {sorted(missing)} zuviel {sorted(extra)}")
        if tuple(module.CATALOG) != tuple(ui_translation_keys.UI_TRANSLATION_KEYS):
            offenders.append(f"{path.name}: andere Reihenfolge")
    assert len(KEYS) == len(set(KEYS)), "Der Schluesselbestand hat Doppelungen."
    assert offenders == [], offenders


def test_gradio_and_catalog_agree_on_languages():
    assert set(GRADIO_I18N.translations_dict) == set(UI_LOCALES), "Gradio nennt andere Sprachen."
    names = _gradio_names()
    offenders = []
    for path, module in language_files():
        gradio_name = names.get(module.LOCALE)
        if gradio_name and gradio_name != module.LABEL:
            offenders.append(f"{path.name}: {module.LABEL} gegen {gradio_name}")
    assert offenders == [], offenders


def test_values_are_not_empty():
    offenders = []
    for path, module in language_files():
        for key, value in module.CATALOG.items():
            if not value.strip():
                offenders.append(f"{path.name}: {key}")
    assert offenders == [], offenders


def test_one_word_is_the_same_in_all_languages():
    offenders = []
    for key in sorted(KEYS):
        if key in SHARED_WORDS:
            continue
        same = [path.name for path, module in language_files() if module.CATALOG[key] == CATALOG[UI_FALLBACK_LOCALE][key]]
        if len(same) == len(language_files()):
            offenders.append(f"{key} ist überall dasselbe Wort")
    assert offenders == [], offenders


def test_prefix_values_keep_the_separator():
    """Der feste Teil holt den beweglichen Teil mit einem Leerzeichen ab."""
    offenders = []
    code = _separated_by_code()
    for path, module in language_files():
        for key in PREFIX_KEYS:
            value = module.CATALOG[key]
            if key in code:
                # Das Aneinanderfuegen setzt den Raum; der Wert haelt ihn nicht doppelt.
                if value.endswith(" "):
                    offenders.append(f"{path.name}: {key} {value!r}")
            elif not value.endswith(" "):
                offenders.append(f"{path.name}: {key} {value!r}")
        for key in SUFFIX_KEYS:
            if not module.CATALOG[key].startswith(" "):
                offenders.append(f"{path.name}: {key} {module.CATALOG[key]!r}")
    assert offenders == [], offenders


def test_assembler_does_not_rewrite_values():
    for _, module in language_files():
        # Der Katalog zeigt auf die Werte der Sprachdatei, nicht auf eine umgerechnete Kopie.
        assert CATALOG[module.LOCALE] is module.CATALOG
    assert len(CATALOG) == len(language_files()), "Die Zusammenfuehrung deckt nicht alle Dateien ab."


def test_output_translations_cover_the_languages():
    data = _embedded_translations()
    assert set(data) == set(CATALOG), "Die Ausgabeuebersetzung deckt nicht alle Sprachen ab."
    assert set(_OUTPUT_TRANSLATION_KEYS) <= set(KEYS), "Die Ausgabe nutzt Schluessel ausserhalb des Bestands."
    assert "\u0026" not in json.dumps(data), "Das Startskript gibt HTML-Zeichen unveraendert zurueck."
    offenders = []
    for path, module in language_files():
        for key in _OUTPUT_TRANSLATION_KEYS:
            if data[module.LOCALE][key] != module.CATALOG[key]:
                offenders.append(f"{path.name}: {key}")
    assert offenders == [], offenders


def test_output_translation_text_is_not_in_js():
    js = Path(ui_translations.__file__).parent / "static" / "output_library.js"
    text = js.read_text(encoding="utf-8")
    offenders = []
    for word, value in (
        ("play", CATALOG[UI_FALLBACK_LOCALE]["output.download"]),
        ("delete", CATALOG[UI_FALLBACK_LOCALE]["output.delete"]),
        ("cancel", CATALOG[UI_FALLBACK_LOCALE]["output.cancel"]),
        ("confirm", CATALOG[UI_FALLBACK_LOCALE]["output.delete.confirm"]),
    ):
        if value in text:
            offenders.append(f"{word}: {value}")
    assert offenders == [], offenders


def test_values_use_the_real_character_set():
    """Kein Katalogwert steht in Ersetzungsschreibweise, ausser den benannten Ausnahmen."""
    offenders = []
    for path, module in language_files():
        for key, value in module.CATALOG.items():
            for word in re.findall(WORD.pattern, value):
                if real_spelling(word) != word and word not in ACCEPTED:
                    offenders.append(f"{path.name}: {key} {word}")
    assert ACCEPTED, "Ohne benannte Ausnahme ist keine Ersetzungsschreibweise erlaubt."
    assert offenders == [], offenders
