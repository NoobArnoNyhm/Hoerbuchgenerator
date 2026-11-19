import html
import json
import re

from hoerbuchgenerator.ui_language import LANGUAGE_CONTROL_HTML
from hoerbuchgenerator.ui_outputs import OUTPUT_LIBRARY_HTML
from hoerbuchgenerator.ui_translations import TRANSLATIONS, UI_LOCALES


def test_translation_catalogs_have_matching_keys():
    assert UI_LOCALES == ("de", "en")
    assert set(TRANSLATIONS["de"]) == set(TRANSLATIONS["en"])


def test_language_control_only_offers_german_and_english():
    values = re.findall(r'<option value="([^"]+)">', LANGUAGE_CONTROL_HTML)

    assert values == ["de", "en"]


def test_output_library_uses_both_locales_and_localized_known_errors():
    match = re.search(r'data-translations="([^"]+)"', OUTPUT_LIBRARY_HTML)
    assert match is not None
    translations = json.loads(html.unescape(match.group(1)))

    assert set(translations) == {"de", "en"}
    assert translations["de"]["output.delete.confirm"] == "Endgueltig loeschen"
    assert translations["en"]["output.delete.confirm"] == "Delete permanently"
    assert translations["de"]["error.output_changed"]
    assert translations["en"]["error.output_changed"]
