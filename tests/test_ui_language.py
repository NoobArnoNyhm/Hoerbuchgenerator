import asyncio
import base64
import re

import gradio as gr

from hoerbuchgenerator.main import create_app
from hoerbuchgenerator.ui_language import language_message, localize_outputs
from hoerbuchgenerator.ui_translations import word


def decode_message(value):
    encoded = re.search(r'data-ui-message="([^"]*)"', value).group(1)
    return base64.b64decode(encoded).decode("utf-8")


def test_message_keeps_translation_key_and_dynamic_markdown_until_browser_rendering():
    source = str(word("status.voice_created")) + "**Gr\u00fc\u00dfe & <script>**"
    message = language_message(source)

    assert decode_message(message) == source
    assert "__i18n__" not in message
    assert "<script>" not in message


def test_localized_callback_preserves_skips_buttons_and_non_text_outputs():
    async def callback():
        return "job-id", word("voice.accepted"), gr.skip(), gr.update(interactive=False)

    result = asyncio.run(localize_outputs(callback, [1, 2])())

    assert result[0] == "job-id"
    assert decode_message(result[1]) == str(word("voice.accepted"))
    assert result[2] == gr.skip()
    assert result[3] == gr.update(interactive=False)


def test_stream_localizes_new_status_without_changing_download_signal():
    async def callback():
        yield word("status.synthesis_completed"), "job-id"

    async def collect():
        return [item async for item in localize_outputs(callback, [0])()]

    result = asyncio.run(collect())
    assert decode_message(result[0][0]) == str(word("status.synthesis_completed"))
    assert result[0][1] == "job-id"


def test_ui_has_no_additional_language_selector_and_initializes_before_status():
    app = create_app()
    ui = next(route.app for route in app.routes if route.path == "/ui").get_blocks()
    html = "".join(
        component["props"].get("value", "")
        for component in ui.config["components"]
        if component["type"] == "html"
    )
    assert "language-select" not in html
    assert "language-control" not in html
    initialization = next(
        item for item in ui.config["dependencies"]
        if item.get("js") and "r: locale" in item["js"]
    )
    status = next(
        item for item in ui.config["dependencies"]
        if item["id"] in ui.fns
        and ui.fns[item["id"]].fn is not None
        and ui.fns[item["id"]].fn.__name__ == "refresh_voice_ui"
    )
    assert status["id"] == initialization["id"]
