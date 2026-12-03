"""Synchronize application text with Gradio's native language setting."""

import base64
import html
import json
from collections.abc import Callable, Sequence
from inspect import isasyncgenfunction
from functools import wraps
from pathlib import Path
from typing import Any

import gradio as gr
from gradio.i18n import I18nData

from hoerbuchgenerator.ui_translations import CATALOG, UI_FALLBACK_LOCALE


def _frontend_asset(pattern: str, export: str) -> str:
    assets = Path(gr.__file__).parent / "templates" / "frontend" / "assets"
    matches = [
        path for path in assets.glob(pattern)
        if export in path.read_text(encoding="utf-8")
    ]
    if len(matches) != 1:
        raise RuntimeError(f"Unsupported Gradio language integration: {pattern}")
    return f"/ui/assets/{matches[0].name}"


# Gradio 5.50 exposes these bundled modules, but no public default-locale option.
_LOCALE_MODULE = _frontend_asset("init-*.js", "ae as r,Go as s")
_MARKDOWN_MODULE = _frontend_asset("MarkdownCode-*.js", "qn as M")


def language_message(value: Any) -> str:
    # Keep Gradio's eager value translation from discarding the original key.
    encoded = base64.b64encode(str(value).encode("utf-8")).decode("ascii")
    return f'<div class="localized-message" data-ui-message="{html.escape(encoded)}"></div>'


def localize_outputs(
    callback: Callable[..., Any],
    indices: Sequence[int],
) -> Callable[..., Any]:
    def convert(result: Sequence[Any]) -> tuple[Any, ...]:
        values = list(result)
        for index in indices:
            if isinstance(values[index], (str, I18nData)):
                values[index] = language_message(values[index])
        return tuple(values)

    if isasyncgenfunction(callback):
        @wraps(callback)
        async def stream(*args, **kwargs):
            async for result in callback(*args, **kwargs):
                yield convert(result)
        return stream

    @wraps(callback)
    async def invoke(*args, **kwargs):
        return convert(await callback(*args, **kwargs))
    return invoke


LANGUAGE_BOOTSTRAP_SCRIPT = f"""<script>
window.__hoerbuchgeneratorCatalog = {json.dumps(CATALOG, ensure_ascii=True)};
</script>"""

LANGUAGE_INIT_JS = f"""async () => {{
    if (window.__hoerbuchgeneratorUi) return;
    const {{ r: locale }} = await import({json.dumps(_LOCALE_MODULE)});
    const {{ s: setupi18n }} = await import({json.dumps(_LOCALE_MODULE)});
    const {{ M: Markdown }} = await import({json.dumps(_MARKDOWN_MODULE)});
    const catalog = window.__hoerbuchgeneratorCatalog;
    const fallback = {json.dumps(UI_FALLBACK_LOCALE)};
    const storageKey = "hoerbuchgenerator.gradio-language";
    const renderers = new Map();
    const buttonKeys = {{
        "ui-cancel": "button.cancel",
        "ui-create": "button.voice.create",
        "ui-synthesize": "button.synthesis",
        "ui-transcribe": "button.transcribe"
    }};

    function resolveLocale(value) {{
        if (catalog[value]) return value;
        const base = String(value || "").split("-")[0];
        return catalog[base] ? base : fallback;
    }}

    function word(key, words) {{
        const language = resolveLocale(document.documentElement.lang);
        return (words || catalog)[language]?.[key] ?? catalog[fallback][key] ?? key;
    }}

    function translate(value) {{
        return value.replace(/__i18n__(\\{{[^{{}}]*\\}})/g, (marker, data) => {{
            const metadata = JSON.parse(data);
            return word(metadata.key);
        }});
    }}

    function render() {{
        document.querySelectorAll("[data-ui-message]").forEach((node) => {{
            const bytes = Uint8Array.from(atob(node.dataset.uiMessage), char => char.charCodeAt(0));
            const message = translate(new TextDecoder().decode(bytes));
            let renderer = renderers.get(node);
            if (!renderer) {{
                renderer = new Markdown({{
                    target: node,
                    props: {{ message, chatbot: false, sanitize_html: true, latex_delimiters: [] }}
                }});
                renderers.set(node, renderer);
            }} else if (renderer.message !== message) {{
                renderer.$set({{ message }});
            }}
        }});
        for (const [node, renderer] of renderers) {{
            if (!node.isConnected) {{
                renderer.$destroy();
                renderers.delete(node);
            }}
        }}
        for (const [id, key] of Object.entries(buttonKeys)) {{
            const button = document.getElementById(id);
            if (button && button.textContent !== word(key)) button.textContent = word(key);
        }}
        const languageControl = document.getElementById("ui-synthesis-language");
        if (languageControl) {{
            const key = "synthesis.language.auto";
            const labels = Object.values(catalog).map(words => words[key]);
            const input = languageControl.querySelector('input[role="listbox"]');
            if (input && labels.includes(input.value) && input.value !== word(key)) {{
                input.value = word(key);
            }}
            const option = languageControl.querySelector('[role="option"][data-index="0"]');
            if (option) {{
                option.setAttribute("aria-label", word(key));
                for (const node of option.childNodes) {{
                    if (node.nodeType === Node.TEXT_NODE && node.textContent.trim()
                        && node.textContent !== word(key)) node.textContent = word(key);
                }}
            }}
        }}
        const title = word("app.title");
        if (document.title !== title) document.title = title;
    }}

    window.__hoerbuchgeneratorUi = {{ word, resolveLocale }};
    let saved = null;
    try {{
        saved = JSON.parse(localStorage.getItem(storageKey));
    }} catch (error) {{
        console.error("Could not read the Gradio language preference.", error);
    }}
    const initial = resolveLocale(saved || fallback);
    await setupi18n(undefined, initial);
    await locale.set(initial);
    render();
    new MutationObserver(render).observe(document.body, {{ childList: true, subtree: true }});
    new MutationObserver(() => {{
        render();
        try {{
            localStorage.setItem(storageKey, JSON.stringify(document.documentElement.lang));
        }} catch (error) {{
            console.error("Could not save the Gradio language preference.", error);
        }}
    }}).observe(document.documentElement, {{ attributes: true, attributeFilter: ["lang"] }});
}}"""
