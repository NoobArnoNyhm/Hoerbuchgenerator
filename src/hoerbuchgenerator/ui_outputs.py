"""Baustein der Hörbuchseite: HTML und der Ladevorgang.

Die Texte kommen aus derselben Übersetzungsliste wie der Rest der Anwendung. Damit das
Browser-JavaScript dieselben Texte benutzt, werden sie als JSON in ein Datenmerkmal
   geschrieben; das JSON wird beim Schreiben escaped, damit ein Text das Merkmal nicht
aufbrechen kann.

Die Seite bleibt zunächst unsichtbar, bis der Ladevorgang Texte und Dateien gesetzt hat -
sonst wäre ein Moment mit leeren, unübersetzten Feldern sichtbar.
"""

import html
import json

from hoerbuchgenerator.ui_translation_keys import UI_TRANSLATION_KEYS
from hoerbuchgenerator.ui_translations import CATALOG, UI_LOCALES


# Nur die keys, die die Bestandsseite braucht; die Auswahl hält das eingebettete JSON klein.
_OUTPUT_TRANSLATION_KEYS = (
    "output.title",
    "output.loading",
    "output.empty",
    "output.delete.title",
    "output.delete.description_prefix",
    "output.delete.description_suffix",
    "output.cancel",
    "output.delete.confirm",
    "output.download",
    "output.delete",
    "output.playback_error",
    "output.load_error",
    "output.delete_error",
    "output.view_error",
    "output.audio_aria_prefix",
    "output.download.aria_suffix",
    "output.delete.aria_suffix",
    "error.output_unavailable",
    "error.output_not_found",
    "error.output_catalog_invalid",
    "error.output_changed",
    "error.output_version_required",
    "error.output_catalog_write_failed",
    "error.output_invalid_target",
    "error.output_io_failed",
)

# Die Auswahl ist ein Teil des gemeinsamen Schluesselbestands; sie darf sich nicht davon
# entfernen.
assert all(key in UI_TRANSLATION_KEYS for key in _OUTPUT_TRANSLATION_KEYS)

_OUTPUT_TRANSLATIONS = {
    locale: {
        key: CATALOG[locale][key]
        for key in _OUTPUT_TRANSLATION_KEYS
    }
    for locale in UI_LOCALES
}
_OUTPUT_TRANSLATIONS_JSON = html.escape(
    json.dumps(_OUTPUT_TRANSLATIONS, ensure_ascii=False),
    # quote=True ist nötig, weil das JSON in ein HTML-Merkmal geschrieben wird.
    quote=True,
)

OUTPUT_LIBRARY_HTML = f"""
<style>
# Nach dem ersten Füllen wird die Seite sichtbar.
.output-library {{ color: var(--body-text-color, #222); visibility: hidden; }}
.output-library h2 {{ font-size: 1.25rem; font-weight: 600; margin-bottom: .75rem; }}
.output-library .output-list {{ display: grid; gap: .75rem; }}
.output-library .output-row {{
    display: grid; grid-template-columns: minmax(0, 1fr) minmax(220px, 2fr) auto auto;
    align-items: center; gap: .75rem; padding: .75rem;
    border: 1px solid var(--border-color-primary, #aaa); border-radius: .5rem;
}}
.output-library .output-name {{ overflow-wrap: anywhere; min-width: 0; }}
.output-library .output-player {{ min-width: 0; }}
.output-library audio {{ width: 100%; display: block; }}
.output-library .output-error {{ color: var(--error-text-color, #b91c1c); overflow-wrap: anywhere; }}
.output-library .output-button {{
    cursor: pointer; display: inline-block; text-align: center;
    padding: .5rem .75rem; border: 1px solid var(--border-color-primary, #aaa);
    border-radius: .4rem; color: inherit; background: var(--button-secondary-background-fill, #eee);
    font: inherit; text-decoration: none;
}}
.output-library .output-button:focus-visible {{ outline: 2px solid currentColor; outline-offset: 2px; }}
.output-library .output-button:disabled {{ opacity: .6; cursor: wait; }}
.output-library dialog {{
    margin: auto; padding: 1.25rem; width: min(32rem, calc(100vw - 2rem));
    max-height: calc(100vh - 2rem); overflow: auto; box-sizing: border-box;
    border: 1px solid var(--border-color-primary, #aaa); border-radius: .5rem;
    color: inherit; background: var(--body-background-fill, #fff);
}}
.output-library dialog::backdrop {{ background: rgb(0 0 0 / 55%); }}
.output-library dialog h3 {{ font-weight: 600; font-size: 1.1rem; }}
.output-library dialog p {{ margin: .75rem 0; overflow-wrap: anywhere; }}
.output-library .output-dialog-actions {{ display: flex; flex-wrap: wrap; gap: .75rem; justify-content: flex-end; }}
@media (max-width: 640px) {{
    .output-library .output-row {{ grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }}
    .output-library .output-name, .output-library .output-player {{ grid-column: 1 / -1; }}
}}
</style>
# Die Zeile bleibt leer; die Texte werden erst im Browser gesetzt, damit dieselbe
# Übersetzung wie im Rest der Anwendung gilt und nichts doppelt gepflegt wird.
<section id="output-library" class="output-library"
         aria-labelledby="output-library-title"
         data-translations="{_OUTPUT_TRANSLATIONS_JSON}">
    <h2 id="output-library-title" data-i18n-key="output.title"></h2>
    <p class="output-status" role="status" data-i18n-key="output.loading"></p>
    <p class="output-empty" hidden data-i18n-key="output.empty"></p>
    <div class="output-list"></div>
    <dialog aria-labelledby="output-delete-title" aria-describedby="output-delete-description">
        <h3 id="output-delete-title" data-i18n-key="output.delete.title"></h3>
        <p id="output-delete-description">
            <span data-i18n-key="output.delete.description_prefix"></span>
            <strong class="output-delete-name"></strong>
            <span data-i18n-key="output.delete.description_suffix"></span>
        </p>
        <p class="output-dialog-error output-error" role="alert"></p>
        <div class="output-dialog-actions">
            <button type="button" class="output-button output-cancel"
                    data-i18n-key="output.cancel"></button>
            <button type="button" class="output-button output-confirm"
                    data-i18n-key="output.delete.confirm"></button>
        </div>
    </dialog>
</section>
"""

OUTPUT_LIBRARY_REFRESH_JS = """async () => {
    try {
        # Import erst beim Aufruf: so hängt die Seite nicht an einem großen Skript, das
        # beim Aufbau der Oberfläche geladen werden müsste.
        const library = await import("/assets/output-library.js");
        await library.refresh();
    } catch (error) {
        const root = document.querySelector("#output-library");
        const status = root?.querySelector(".output-status");
        if (root && status) {
            # Der Fehlertext kommt aus dem eingebetteten JSON, damit die Fehlermeldung in der
            # gewählten Sprache erscheint.
            const translations = JSON.parse(root.dataset.translations);
            status.textContent = window.__hoerbuchgeneratorUi.word("output.view_error", translations) + error.message;
            status.setAttribute("role", "alert");
            root.style.visibility = "visible";
        }
        console.error("Audiobook library failed to load.", error);
    }
}"""
