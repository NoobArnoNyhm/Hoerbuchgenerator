"""Oberfläche aufbauen und Ereignisse verbinden.

Die Funktionen für die Ereignisse kommen von außen (ui_callbacks), damit dieselbe
Oberfläche mit einer Testimplementierung aufgebaut werden kann, ohne Modelle oder
Dateisystem zu benutzen.
"""

from collections.abc import Callable
from typing import Any

import gradio as gr

from hoerbuchgenerator.ui_callbacks import create_ui_callbacks as create_ui_callbacks
from hoerbuchgenerator.ui_language import (
    LANGUAGE_BOOTSTRAP_SCRIPT,
    LANGUAGE_INIT_JS,
    language_message,
    localize_outputs,
)
from hoerbuchgenerator.ui_outputs import OUTPUT_LIBRARY_HTML, OUTPUT_LIBRARY_REFRESH_JS
from hoerbuchgenerator.ui_translations import UI_FALLBACK_LOCALE, word
from hoerbuchgenerator.voice_profiles import QWEN_LANGUAGES


def create_ui(
    submit_voice: Callable[..., Any],
    submit_synthesis: Callable[..., Any],
    refresh_voice: Callable[..., Any],
    cancel_voice: Callable[..., Any],
    load_voice_example: Callable[..., Any],
    stream_job: Callable[..., Any],
    submit_transcription: Callable[..., Any],
) -> gr.Blocks:
    """Oberfläche erstellen.

    Zwei Speicherfelder (gr.State) begleiten die Sitzung: die Auftragsnummer und der
    Zustand der Oberfläche. Beide sind nötig, weil ein Klick keine Werte aus dem Formular
    übernimmt, sondern den laufenden Auftrag weiterverfolgt.
    """
    with gr.Blocks(
        title=word("app.title"),
        analytics_enabled=False,
        head=LANGUAGE_BOOTSTRAP_SCRIPT,
    ) as ui:
        def message(value=""):
            return gr.HTML(language_message(value), padding=False)

        submit_voice = localize_outputs(submit_voice, [1])
        submit_synthesis = localize_outputs(submit_synthesis, [1])
        submit_transcription = localize_outputs(submit_transcription, [1])
        refresh_voice = localize_outputs(refresh_voice, [1, 2, 3, 11, 14])
        cancel_voice = localize_outputs(cancel_voice, [0, 1, 2])
        stream_job = localize_outputs(stream_job, [1, 2, 3, 11, 14])

        message(word("app.heading"))
        with gr.Row():
            status = message(word("app.loading"))
            active_job_status = message()
            with gr.Column(scale=0, min_width=180):
                cancel_button = gr.Button(
                    word("button.cancel"),
                    interactive=False,
                    elem_id="ui-cancel",
                )
        job_id = gr.State("")
        ui_state = gr.State({})
        with gr.Tabs():
            with gr.Tab(word("voice.tab")):
                message(word("voice.heading"))
                with gr.Row():
                    voice_name = gr.Textbox(
                        label=word("voice.name.label"),
                        placeholder=word("voice.name.placeholder"),
                        max_length=120,
                    )
                    voice_audio = gr.File(
                        label=word("voice.reference.label"),
                        file_types=[".wav", ".mp3"],
                        type="filepath",
                    )
                message(word("voice.consent"))
                create_button = gr.Button(
                    word("button.voice.create"),
                    variant="primary",
                    elem_id="ui-create",
                )
                voice_status = message(word("voice.idle"))
                message(word("voice.list.heading"))
                preview_voice = gr.Dropdown(
                    label=word("voice.preview.label"),
                    choices=[],
                    value=None,
                )
                example = gr.Audio(
                    label=word("voice.example.label"),
                    type="filepath",
                    interactive=False,
                )
            # Der Reiter mit der Hörbuchseite wird sofort aufgebaut, obwohl er nicht geöffnet
            # ist: das eingebettete HTML und sein Skript brauchen ein vorhandenes Ziel.
            with gr.Tab(word("synthesis.tab"), render_children=True):
                message(word("synthesis.heading"))
                synthesis_text = gr.Textbox(
                    label=word("synthesis.text.label"),
                    lines=8,
                )
                synthesis_name = gr.Textbox(
                    label=word("synthesis.name.label")
                )
                synthesis_files = gr.File(
                    label=word("synthesis.files.label"),
                    file_types=[".txt", ".pdf", ".epub"],
                    file_count="multiple",
                    type="filepath",
                )
                with gr.Row():
                    synthesis_voice = gr.Dropdown(
                        label=word("synthesis.voice.label"),
                        choices=[],
                        value=None,
                    )
                    synthesis_language = gr.Dropdown(
                        label=word("synthesis.language.label"),
                        choices=[
                            (word("synthesis.language.auto", UI_FALLBACK_LOCALE), "auto"),
                            *[(language, language) for language in sorted(QWEN_LANGUAGES)],
                        ],
                        value="auto",
                        elem_id="ui-synthesis-language",
                    )
                    synthesis_format = gr.Dropdown(
                        label=word("synthesis.format.label"),
                        choices=["mp3", "wav"],
                        value="mp3",
                    )
                with gr.Row():
                    synthesis_temperature = gr.Textbox(
                        label=word("synthesis.temperature.label"),
                        info=word("synthesis.temperature.info"),
                        value="",
                    )
                    synthesis_top_p = gr.Textbox(
                        label=word("synthesis.top_p.label"),
                        info=word("synthesis.top_p.info"),
                        value="",
                    )
                with gr.Row():
                    synthesis_min_chunk = gr.Textbox(
                        label=word("synthesis.min_chunk.label"),
                        info=word("synthesis.min_chunk.info"),
                        value="400",
                    )
                    synthesis_max_chunk = gr.Textbox(
                        label=word("synthesis.max_chunk.label"),
                        info=word("synthesis.max_chunk.info"),
                        value="600",
                    )
                synthesis_button = gr.Button(
                    word("button.synthesis"),
                    variant="primary",
                    elem_id="ui-synthesize",
                )
                synthesis_status = message(word("synthesis.idle"))
                gr.HTML(OUTPUT_LIBRARY_HTML, padding=False)
            with gr.Tab(word("transcription.tab")):
                message(word("transcription.heading"))
                transcription_audio = gr.File(
                    label=word("transcription.audio.label"),
                    file_types=[".wav", ".mp3"],
                    type="filepath",
                )
                transcription_button = gr.Button(
                    word("button.transcribe"),
                    variant="primary",
                    elem_id="ui-transcribe",
                )
                transcription_status = message(
                    word("transcription.idle")
                )
                transcription_text = gr.Textbox(
                    label=word("transcription.result.label"),
                    lines=12,
                )
        # Unsichtbares Feld, das nur als Auslöser dient: wenn ein Auftrag endet, wird sein
        # Wert gesetzt und das Browser-Skript lädt die Hörbuchseite neu.
        output_refresh_signal = gr.Textbox(value="", visible=False)
        # Diese Liste wird mehrfach benutzt, damit jedes Ereignis dieselben Felder aktualisiert
        # und nicht jede Stelle eine eigene Auswahl pflegt.
        status_outputs = [
            job_id,
            status,
            voice_status,
            synthesis_status,
            example,
            create_button,
            cancel_button,
            synthesis_button,
            preview_voice,
            synthesis_voice,
            ui_state,
            transcription_status,
            transcription_text,
            transcription_button,
            active_job_status,
        ]
        stream_outputs = [*status_outputs, output_refresh_signal]
        stream_inputs = [job_id, preview_voice, synthesis_voice]

        # Nach dem Senden hängt die Ereigniskette an den Stream: der Auftrag läuft weiter und
        # die Felder bleiben aktuell, ohne dass neu geklickt werden muss.
        create_event = create_button.click(
            submit_voice,
            inputs=[voice_audio, voice_name],
            outputs=[
                job_id,
                voice_status,
                create_button,
                synthesis_button,
                transcription_button,
            ],
        )
        create_event.then(
            stream_job,
            inputs=stream_inputs,
            outputs=stream_outputs,
        )
        cancel_button.click(
            cancel_voice,
            inputs=[job_id],
            outputs=[
                voice_status,
                synthesis_status,
                transcription_status,
            ],
        )
        # Der Aufruf beim Aufbau der Seite zeigt den Stand, ohne etwas zu senden.
        load_event = ui.load(
            refresh_voice,
            inputs=[job_id, preview_voice, synthesis_voice, ui_state],
            outputs=status_outputs,
            js=f"async (...args) => {{ await ({LANGUAGE_INIT_JS})(); return args; }}",
        )
        load_event.then(
            stream_job,
            inputs=stream_inputs,
            outputs=stream_outputs,
        )
        synthesis_event = synthesis_button.click(
            submit_synthesis,
            inputs=[
                synthesis_text,
                synthesis_name,
                synthesis_files,
                synthesis_voice,
                synthesis_language,
                synthesis_format,
                synthesis_temperature,
                synthesis_top_p,
                synthesis_min_chunk,
                synthesis_max_chunk,
            ],
            outputs=[
                job_id,
                synthesis_status,
                synthesis_button,
                create_button,
                transcription_button,
            ],
        )
        synthesis_event.then(
            stream_job,
            inputs=stream_inputs,
            outputs=stream_outputs,
        )
        transcription_event = transcription_button.click(
            submit_transcription,
            inputs=[transcription_audio],
            outputs=[
                job_id,
                transcription_status,
                transcription_text,
                transcription_button,
                create_button,
                synthesis_button,
            ],
        )
        transcription_event.then(
            stream_job,
            inputs=stream_inputs,
            outputs=stream_outputs,
        )
        preview_voice.change(
            load_voice_example,
            inputs=[preview_voice],
            outputs=[example],
        )
        load_event.then(fn=None, js=OUTPUT_LIBRARY_REFRESH_JS)
        output_refresh_signal.change(fn=None, js=OUTPUT_LIBRARY_REFRESH_JS)
    # Die Warteschlange erlaubt mehrere gleichzeitige Ereignisse; Verlauf wird nicht
    # gespeichert, weil Formulare Audiodateien und Texte enthalten.
    ui.queue(api_open=False)
    ui.run_history = False
    return ui
