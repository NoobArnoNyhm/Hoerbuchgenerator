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
    LANGUAGE_CONTROL_CSS,
    LANGUAGE_CONTROL_HTML,
)
from hoerbuchgenerator.ui_outputs import OUTPUT_LIBRARY_HTML, OUTPUT_LIBRARY_REFRESH_JS
from hoerbuchgenerator.ui_translations import word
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
        css=LANGUAGE_CONTROL_CSS,
        head=LANGUAGE_BOOTSTRAP_SCRIPT,
    ) as ui:
        gr.Markdown(word("app.heading"))
        with gr.Row():
            status = gr.Markdown(word("app.loading"))
            active_job_status = gr.Markdown()
            with gr.Column(scale=0, min_width=180):
                cancel_button = gr.Button(
                    word("button.cancel"),
                    interactive=False,
                )
        job_id = gr.State("")
        ui_state = gr.State({})
        with gr.Tabs():
            with gr.Tab(word("voice.tab")):
                gr.Markdown(word("voice.heading"))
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
                gr.Markdown(word("voice.consent"))
                create_button = gr.Button(
                    word("button.voice.create"),
                    variant="primary",
                )
                voice_status = gr.Markdown(word("voice.idle"))
                gr.Markdown(word("voice.list.heading"))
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
                gr.Markdown(word("synthesis.heading"))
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
                            (word("synthesis.language.auto"), "auto"),
                            *[(language, language) for language in sorted(QWEN_LANGUAGES)],
                        ],
                        value="auto",
                    )
                    synthesis_format = gr.Dropdown(
                        label=word("synthesis.format.label"),
                        choices=["mp3", "wav"],
                        value="mp3",
                    )
                synthesis_button = gr.Button(
                    word("button.synthesis"),
                    variant="primary",
                )
                synthesis_status = gr.Markdown(word("synthesis.idle"))
                gr.HTML(OUTPUT_LIBRARY_HTML, padding=False)
            with gr.Tab(word("transcription.tab")):
                gr.Markdown(word("transcription.heading"))
                transcription_audio = gr.File(
                    label=word("transcription.audio.label"),
                    file_types=[".wav", ".mp3"],
                    type="filepath",
                )
                transcription_button = gr.Button(
                    word("button.transcribe"),
                    variant="primary",
                )
                transcription_status = gr.Markdown(
                    word("transcription.idle")
                )
                transcription_text = gr.Textbox(
                    label=word("transcription.result.label"),
                    lines=12,
                )
        gr.HTML(LANGUAGE_CONTROL_HTML)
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
        ui.load(fn=None, js=OUTPUT_LIBRARY_REFRESH_JS)
        output_refresh_signal.change(fn=None, js=OUTPUT_LIBRARY_REFRESH_JS)
    # Die Warteschlange erlaubt mehrere gleichzeitige Ereignisse; Verlauf wird nicht
    # gespeichert, weil Formulare Audiodateien und Texte enthalten.
    ui.queue(api_open=False)
    ui.run_history = False
    return ui
