"""Sprache der Oberfläche: eigenes Einstellen und das Einstellen bei Gradio.

Es gibt zwei Stellen. Eine ist das eigene Einstellen in dieser Datei; die andere ist die
Spracheinstellung, die Gradio selbst mitbringt. Die eigene wird gezeigt, die von Gradio wird
verdeckt, aber weiter benutzt: das eigene Einstellen wirkt über sie.

Der Ablauf liegt im Browser, weil die Sprache dort entschieden wird. Ein Neuladen der Seite
soll die gewählte Sprache behalten.

In den Texten dieser Datei stehen keine Kommentare, weil der Text unverändert in die Seite
gelegt wird.
"""

import json

from hoerbuchgenerator.ui_translations import UI_LANGUAGE_STORAGE_KEY


# Beide Sprachtexte stehen im Aufbau; die gerade nicht gebrauchte ist verborgen. Der Stand
# wird über role=status und aria-live gemeldet, damit eine Meldung gelesen werden kann.
LANGUAGE_CONTROL_HTML = """
<div id="ui-language-control">
  <label for="ui-language-select">
    <span data-ui-locale="de">Sprache der Oberflaeche</span>
    <span data-ui-locale="en" hidden>Interface language</span>
  </label>
  <select id="ui-language-select" aria-label="Sprache der Oberflaeche">
    <option value="de">Deutsch</option>
    <option value="en">English</option>
  </select>
  <span id="ui-language-error" role="status" aria-live="polite" hidden>
    <span data-ui-locale="de">Die Sprache konnte nicht gewechselt werden. Bitte erneut versuchen.</span>
    <span data-ui-locale="en" hidden>Could not change the language. Please try again.</span>
  </span>
</div>
"""

# Die verborgene Gradio-Einstellung wird nicht mit display:none entfernt, sondern neben die
# Seite gestellt. Sie bleibt dadurch ein Teil der Seite, und Gradio kann sie weiter lesen und
# ändern; nur der Weg über die Tastatur ist abgeschlossen.
LANGUAGE_CONTROL_CSS = """
#ui-language-control {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 0.75rem;
    padding: 0.75rem 0;
}
#ui-language-control select {
    color: var(--body-text-color, #222);
    background: var(--input-background-fill, #fff);
    border: 1px solid var(--border-color-primary, #aaa);
    border-radius: 0.4rem;
    padding: 0.4rem 0.6rem;
    font: inherit;
}
#ui-language-control #ui-language-error {
    color: var(--error-text-color, #b91c1c);
}
.ui-native-language-setting-hidden {
    position: fixed !important;
    left: -10000px !important;
    top: 0 !important;
    width: 1px !important;
    height: 1px !important;
    overflow: hidden !important;
    opacity: 0 !important;
}
"""

# Der Aufbau wird als Text gebaut und in die Seite gelegt. Der Sprachname wird als Wert
# eingesetzt, damit ein Sonderzeichen im Speicherwert den Text nicht beschädigt. Der Ablauf
# arbeitet in drei Teilen: der gespeicherte Wert wird gelesen, Gradios eigene Einstellung wird
# verdeckt, und das Auswahlfeld wird an den Wechsel gebunden.
LANGUAGE_BOOTSTRAP_SCRIPT = f"""<script>
(() => {{
    const storageKey = {json.dumps(UI_LANGUAGE_STORAGE_KEY)};
    const supported = new Set(["de", "en"]);
    const localeLabels = {{de: "Deutsch", en: "English"}};
    const pageTitles = {{de: "Hoerbuchgenerator", en: "Audiobook Generator"}};
    let locale = "de";

    try {{
        const saved = window.localStorage.getItem(storageKey);
        locale = supported.has(saved) ? saved : "de";
        if (saved !== locale) window.localStorage.setItem(storageKey, locale);
    }} catch (error) {{
        console.error("Could not read the saved interface language.", error);
    }}

    try {{
        Object.defineProperty(navigator, "language", {{
            configurable: true,
            get: () => locale
        }});
        Object.defineProperty(navigator, "languages", {{
            configurable: true,
            get: () => [locale]
        }});
    }} catch (error) {{
        console.error("Could not set the Gradio interface language.", error);
    }}
    document.documentElement.lang = locale;

    function updateControlLanguage() {{
        const current = document.documentElement.lang === "en" ? "en" : "de";
        if (document.title !== pageTitles[current]) {{
            document.title = pageTitles[current];
        }}
        const control = document.getElementById("ui-language-control");
        if (!control) return;
        const select = control.querySelector("#ui-language-select");
        if (select) {{
            if (select.value !== current) select.value = current;
            select.setAttribute(
                "aria-label",
                current === "en" ? "Interface language" : "Sprache der Oberflaeche"
            );
        }}
        for (const element of control.querySelectorAll("[data-ui-locale]")) {{
            element.hidden = element.dataset.uiLocale !== current;
        }}
    }}

    function getNativeLanguageInput() {{
        const section = Array.from(document.querySelectorAll(".banner-wrap")).find(
            element => ["Language", "Sprache"].includes(
                element.querySelector("h2")?.textContent.trim()
            )
        );
        return section?.querySelector('[role="listbox"]') ?? null;
    }}

    function hideNativeLanguageSetting() {{
        const input = getNativeLanguageInput();
        const section = input?.closest(".banner-wrap");
        if (!input || !section) return;
        section.classList.add("ui-native-language-setting-hidden");
        section.setAttribute("aria-hidden", "true");
        input.tabIndex = -1;
    }}

    function waitFor(getValue, timeout = 2000) {{
        return new Promise(resolve => {{
            const started = Date.now();
            function check() {{
                const value = getValue();
                if (value) return resolve(value);
                if (Date.now() - started >= timeout) return resolve(null);
                requestAnimationFrame(check);
            }}
            check();
        }});
    }}

    async function applyLanguage(nextLocale, select) {{
        const previousLocale = document.documentElement.lang === "en" ? "en" : "de";
        const errorMessage = document.getElementById("ui-language-error");
        if (!supported.has(nextLocale) || nextLocale === previousLocale) return;

        let input = getNativeLanguageInput();
        let openedSettings = false;
        if (!input) {{
            const settingsButton = document.querySelector("button.settings");
            if (!settingsButton) {{
                if (errorMessage) errorMessage.hidden = false;
                select.value = previousLocale;
                return;
            }}
            settingsButton.click();
            openedSettings = true;
            input = await waitFor(getNativeLanguageInput);
        }}

        if (!input) {{
            if (errorMessage) errorMessage.hidden = false;
            select.value = previousLocale;
            return;
        }}

        hideNativeLanguageSetting();
        input.focus();
        input.click();
        const option = await waitFor(() => Array.from(
            document.querySelectorAll('[data-testid="dropdown-option"]')
        ).find(element => element.getAttribute("aria-label") === localeLabels[nextLocale]));
        if (!option) {{
            if (errorMessage) errorMessage.hidden = false;
            select.value = previousLocale;
            if (openedSettings) document.querySelector("button.settings")?.click();
            return;
        }}
        option.click();
        const applied = await waitFor(
            () => document.documentElement.lang === nextLocale,
            1000
        );

        if (!applied) {{
            if (errorMessage) errorMessage.hidden = false;
            select.value = previousLocale;
            if (openedSettings) document.querySelector("button.settings")?.click();
            return;
        }}

        locale = nextLocale;
        if (errorMessage) errorMessage.hidden = true;
        try {{
            window.localStorage.setItem(storageKey, nextLocale);
        }} catch (error) {{
            console.error("Could not save the interface language.", error);
            if (errorMessage) errorMessage.hidden = false;
        }}
        if (openedSettings) document.querySelector("button.settings")?.click();
        updateControlLanguage();
    }}

    const treeObserver = new MutationObserver(() => {{
        hideNativeLanguageSetting();
        updateControlLanguage();
        const select = document.getElementById("ui-language-select");
        if (select && !select.dataset.languageBound) {{
            select.dataset.languageBound = "true";
            select.addEventListener("change", () => {{
                const errorMessage = document.getElementById("ui-language-error");
                if (errorMessage) errorMessage.hidden = true;
                void applyLanguage(select.value, select);
            }});
        }}
    }});
    treeObserver.observe(document.documentElement, {{
        childList: true,
        subtree: true
    }});

    const localeObserver = new MutationObserver(updateControlLanguage);
    localeObserver.observe(document.documentElement, {{
        attributes: true,
        attributeFilter: ["lang"]
    }});
    document.addEventListener("DOMContentLoaded", updateControlLanguage);
}})();
</script>"""
