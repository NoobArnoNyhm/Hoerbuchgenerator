"""Die Sprache der Oberflaeche und ihre Umschaltung im Browser.

Die Worte stehen in den Sprachdateien. Diese Datei legt fest, welche Sprache die Oberflaeche
zeigt, und schaltet sie um. Sie nennt keine Sprache; die Sprachen kommen als Daten herein.
"""

import html
import json

from fastapi import FastAPI

from hoerbuchgenerator.ui_translations import (
    CATALOG,
    UI_FALLBACK_LOCALE,
    UI_LOCALE_LABELS,
    UI_LOCALES,
    word,
)

# Name im Speicher des Browsers; deshalb bleibt die Sprache nach einem Neuladen erhalten.
UI_LANGUAGE_STORAGE_KEY = "hoerbuchgenerator.ui-language"


def language_control_data():
    """Die Daten der Sprachwahl: Sprachen, Fallback, Namen und Worte in jeder Sprache.

    Dieselben Worte, die im Katalog stehen, stehen hier in einer Form, die der Leser versteht:
    der Browser, der Gradio-Leser und der Pruefer lesen dieselben Daten.
    """
    return {
        "languages": sorted(UI_LOCALES),
        "fallback": UI_FALLBACK_LOCALE,
        "labels": UI_LOCALE_LABELS,
        "catalog": CATALOG,
    }


def _data(value) -> str:
    """Daten als Merkmalwert. quote=True, weil das Merkmal in Anfuehrungszeichen steht."""
    return html.escape(json.dumps(value, ensure_ascii=False), quote=True)


def language_control_html() -> str:
    """Die Sprachwahl, aufgebaut aus dem Sprachbestand."""
    options = "".join(
        f'      <option value="{locale}">{UI_LOCALE_LABELS[locale]}</option>\n' for locale in UI_LOCALES
    )
    data = language_control_data()
    return f"""
<div class="language-control"
     data-languages='{_data(data["languages"])}'
     data-fallback='{_data(data["fallback"])}'
     data-labels='{_data(data["labels"])}'
     data-catalog='{_data(data["catalog"])}'>
  <span class="language-control-label" data-i18n-key="language.control.label">{word("language.control.label", UI_FALLBACK_LOCALE)}</span>
  <select class="language-select" data-i18n-title="language.control.label" title="{word("language.control.label", UI_FALLBACK_LOCALE)}">
{options}  </select>
  <span class="language-error" role="status" data-i18n-title="language.control.error" title="{word("language.control.error", UI_FALLBACK_LOCALE)}">{word("language.control.error", UI_FALLBACK_LOCALE)}</span>
</div>
"""


# Die Sprachwahl steht in den Einstellungen. Der Pruefer findet sie an ihrem Schluessel, nicht
# an einem uebersetzten Titel; deshalb braucht die Datei keine Titelliste.
LANGUAGE_CONTROL_HTML = language_control_html()


LANGUAGE_CONTROL_CSS = """
.language-control { display: flex; flex-direction: column; align-items: baseline; gap: 6px; }
.language-control-label { color: var(--body-text-color, #222); }
.language-error { color: var(--color-status-error, #b00020); }
.language-control select { min-width: 180px; }
"""


LANGUAGE_BOOTSTRAP_SCRIPT = f"""
(function () {{
  const STORAGE_KEY = {json.dumps(UI_LANGUAGE_STORAGE_KEY, ensure_ascii=False)};
  let control = null;
  let data = null;

  function readData() {{
    control = control || document.querySelector('.language-control');
    if (!control) return null;
    data = {{
      languages: new Set(JSON.parse(control.dataset.languages)),
      fallback: JSON.parse(control.dataset.fallback),
      labels: JSON.parse(control.dataset.labels),
      catalog: JSON.parse(control.dataset.catalog)
    }};
    return data;
  }}

  function resolveLocale(value) {{
    const known = readData();
    if (!known) return value;
    if (known.languages.has(value)) return value;
    const parts = String(value || '').split('-');
    const base = parts[0];
    const full = parts.length > 1 ? base + '-' + parts[parts.length - 1].toUpperCase() : '';
    if (full && known.languages.has(full)) return full;
    if (known.languages.has(base)) return base;
    return known.fallback;
  }}

  function word(key, words) {{
    const known = readData();
    const wordsInLanguage = words || (known ? known.catalog[resolveLocale(document.documentElement.lang)] : null);
    const value = wordsInLanguage ? wordsInLanguage[key] : undefined;
    return value === undefined ? key : value;
  }}

  window.__hoerbuchgeneratorUi = {{ word: word, resolveLocale: resolveLocale, storageKey: STORAGE_KEY }};

  function readSaved() {{
    try {{
      return JSON.parse(window.localStorage.getItem(STORAGE_KEY));
    }} catch (error) {{
      return null;
    }}
  }}

  function applyText() {{
    document.body.querySelectorAll('[data-i18n-key]').forEach((node) => {{
      const key = node.getAttribute('data-i18n-key');
      const text = word(key);
      if (node.tagName === 'INPUT') {{
        node.placeholder = text;
      }} else {{
        node.textContent = text;
      }}
    }});
    document.body.querySelectorAll('[data-i18n-title]').forEach((node) => {{
      node.title = word(node.getAttribute('data-i18n-title'));
    }});
  }}

  function hideNativeLanguageSetting() {{
    const row = document.querySelector('[data-i18n-key="language.control.label"]');
    if (row) row.closest('.block')?.remove();
  }}

  function applyLanguage(value) {{
    const language = resolveLocale(value);
    document.documentElement.lang = language;
    try {{
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(language));
    }} catch (error) {{
      // Ohne Speicher bleibt die Sprache nur fuer diese Seite.
    }}

    const select = control.querySelector('select');
    if (select) select.value = language;
    applyText();

    // Der feste Teil ist uebersetzt, der bewegliche Teil ist der gemerkte Wert.
    const error = control.querySelector('.language-error');
    const saved = readSaved();
    error.textContent = saved && saved !== language ? word('language.control.error') + saved : word('language.control.error');
    document.title = word('app.title');
    document.dispatchEvent(new CustomEvent('hoerbuchgenerator:language', {{
      detail: {{
        language: language,
        requested: new URLSearchParams(window.location.search).get('gradioLanguage') || saved || language
      }}
    }}));
  }}

  function start() {{
    if (!readData()) {{
      setTimeout(start, 50);
      return;
    }}
    const params = new URLSearchParams(window.location.search);
    applyLanguage(params.get('gradioLanguage') || readSaved() || data.fallback);
    const select = control.querySelector('select');
    if (select) select.addEventListener('change', () => applyLanguage(select.value));
    const observer = new MutationObserver(applyText);
    observer.observe(document.body, {{
      subtree: true,
      childList: true,
      attributes: true,
      attributeFilter: ['data-i18n-key', 'data-i18n-title']
    }});
  }}

  start();
}})();
"""


def register_language_control(app: FastAPI) -> None:
    """Sprachwahl und Fehlerfarbe in die Seite bringen."""

    @app.get("/sprache")
    def language_page() -> str:
        """Die Seite der Sprache, in der gewaehlten Sprache."""
        return f"""<!doctype html>
<html lang="{UI_FALLBACK_LOCALE}">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{html.escape(word("app.title", UI_FALLBACK_LOCALE))} · {html.escape(word("language.page", UI_FALLBACK_LOCALE))}</title>
    <style>{LANGUAGE_CONTROL_CSS}</style>
  </head>
  <body>
    {LANGUAGE_CONTROL_HTML}
    <script>
{LANGUAGE_BOOTSTRAP_SCRIPT}
    </script>
  </body>
</html>"""
