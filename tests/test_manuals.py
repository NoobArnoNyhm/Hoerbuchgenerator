"""Tests fuer die Bedienungshandbuecher.

Vor der Umsetzung fehlen das franzoesische und das polnische Handbuch. Die vorhandenen Handbuecher
weichen in Abschnitt 9 vom Katalog ab und zitieren Meldungen in Ersetzungsschreibweise.

Der Test kennt keine Sprache. Er prueft die Form: gleicher Aufbau, gleiche Anzahl, woertliche
Zitate aus dem Katalog der jeweiligen Sprache.
"""

import re
from pathlib import Path

import hoerbuchgenerator
from hoerbuchgenerator import ui_translation_keys
from hoerbuchgenerator.ui_translations import CATALOG
from spelling import WORD, real_spelling

# Handbuchname je Sprache, aus dem Katalog der Sprache abgeleitet.
MANUALS = {
    "de": "BEDIENUNGSANLEITUNG.md",
    "en": "USERMANUAL.md",
    "fr": "MODE_EMPLOI.md",
    "pl": "INSTRUKCJA_OBSLUGI.md",
}

SECTION_COUNT = 14
WORD_FORMS = {"Auftragsstatus", "Neue", "abgeschlossen", "Hoerbuchgenerator"}


def _message(value):
    """Der Wert ohne Markierung und ohne den Abschluss, der zur Laufzeit folgt."""
    return value.replace("**", "").strip()


def _language_files():
    import importlib

    names = sorted(
        path.stem
        for path in Path(hoerbuchgenerator.__file__).parent.glob("ui_translation_*.py")
        if path.stem != "ui_translation_keys"
    )
    return [importlib.import_module(f"hoerbuchgenerator.{name}") for name in names]


def _sections(text):
    parts = re.split(r"^## ", text, flags=re.MULTILINE)
    return [part for part in parts[1:]]


def _shape(section):
    lines = section.splitlines()
    return (
        sum(1 for line in lines if line.startswith("- ")),
        sum(1 for line in lines if re.match(r"^\d+\. ", line)),
        sum(1 for line in lines if line.startswith("|") and not set(line) <= {"|", "-", " "}),
    )


def test_every_language_has_a_manual():
    files = _language_files()
    assert sorted(module.LOCALE for module in files) == sorted(MANUALS)
    for locale, name in MANUALS.items():
        assert Path(name).is_file(), name


def test_first_paragraph_names_the_language_and_the_other_manuals():
    offenders = []
    for module in _language_files():
        name = MANUALS[module.LOCALE]
        blocks = Path(name).read_text(encoding="utf-8").split("\n\n")
        paragraph, references = blocks[1], blocks[2]
        if module.LABEL not in paragraph:
            offenders.append(f"{name}: {module.LABEL}")
        for other in _language_files():
            if other.LOCALE == module.LOCALE:
                continue
            if MANUALS[other.LOCALE] not in references:
                offenders.append(f"{name}: {MANUALS[other.LOCALE]}")
            if name in references:
                offenders.append(f"{name}: nennt sich selbst")
    assert offenders == [], offenders


def test_manuals_have_the_same_shape():
    shapes = {}
    for locale, name in MANUALS.items():
        sections = _sections(Path(name).read_text(encoding="utf-8"))
        assert len(sections) == SECTION_COUNT, name
        shapes[locale] = [_shape(section) for section in sections]

    first = shapes[next(iter(shapes))]
    offenders = [locale for locale, shape in shapes.items() if shape != first]
    assert offenders == [], offenders


def test_language_section_names_all_languages_and_stays_separate_from_speech():
    for module in _language_files():
        section = _sections(Path(MANUALS[module.LOCALE]).read_text(encoding="utf-8"))[8]

        for other in _language_files():
            assert other.LABEL in section, f"{module.LOCALE}: {other.LABEL}"

        # Der Handbuchtext nennt die Steuerung mit dem catalogischen Wert.
        assert module.CATALOG["language.control.label"] in section, module.LOCALE
        assert module.CATALOG["language.control.error"] in section, module.LOCALE


def test_message_table_matches_the_catalog():
    offenders = []
    for module in _language_files():
        text = Path(MANUALS[module.LOCALE]).read_text(encoding="utf-8")
        section = _sections(text)[10]
        rows = [line for line in section.splitlines() if line.startswith("|")]
        for line in rows[2:]:
            quoted = line.split("|")[1].strip().strip("*").strip()
            if quoted not in set(_message(value) for value in module.CATALOG.values()):
                offenders.append(f"{module.LOCALE}: {quoted}")
    assert offenders == [], offenders


def _quoted(text):
    """Die zitierten Teile eines Handbuchs, in Backticks oder fett."""
    return [
        (match.group(1) or match.group(2)).strip()
        for match in re.finditer(r"`([^`]*)`|\*\*([^*]*)\*\*", text)
    ]


def test_manuals_quote_catalog_values_verbatim():
    offenders = []
    for module in _language_files():
        text = Path(MANUALS[module.LOCALE]).read_text(encoding="utf-8")
        # Nur das Zitat wird geprueft, nicht der Handbuchtext drumherum.
        for segment in _quoted(text):
            for word in re.findall(WORD, segment):
                if real_spelling(word) != word and word not in WORD_FORMS:
                    offenders.append(f"{MANUALS[module.LOCALE]}: {word}")
    assert offenders == [], offenders


def test_manuals_link_each_other():
    for locale, name in MANUALS.items():
        text = Path(name).read_text(encoding="utf-8")
        for other, other_name in MANUALS.items():
            if other != locale:
                assert other_name in text, f"{name} verweist nicht auf {other_name}"


def test_word_forms_are_read_aloud_as_written():
    """Ein Handbuch schreibt ein Katalogwort so, wie es gesprochen wird."""
    offenders = []
    for module in _language_files():
        text = Path(MANUALS[module.LOCALE]).read_text(encoding="utf-8")
        for word in re.findall(WORD, text):
            if word not in WORD_FORMS and real_spelling(word) != word:
                offenders.append(f"{MANUALS[module.LOCALE]}: {word}")
    assert offenders == [], offenders


def test_word_forms_are_stable_across_languages():
    """Ein Handbuch schreibt in voller Schreibweise und nennt den Namen des Programms."""
    for module in _language_files():
        text = Path(MANUALS[module.LOCALE]).read_text(encoding="utf-8")
        offenders = [word for word in re.findall(WORD, text) if word not in WORD_FORMS and real_spelling(word) != word]
        assert offenders == [], f"{MANUALS[module.LOCALE]}: {offenders}"
        name = module.CATALOG["app.title"]
        assert name in text or name.split()[-1] in text, f"{MANUALS[module.LOCALE]}: {name}"


def test_readme_lists_the_manuals():
    text = Path("README.md").read_text(encoding="utf-8")
    for name in MANUALS.values():
        assert name in text, name
    for module in _language_files():
        assert module.LABEL in text, module.LABEL
