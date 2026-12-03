"""Wörter für die Oberfläche in Deutsch und Englisch.

Die Texte sind nach Gebrauch gruppiert: app, button, voice, synthesis, transcription,
language, error, status, output. Die Gruppen sagen, an welcher Stelle der Oberfläche ein Wort
gebraucht wird.

Ein Teil der Werte ist kein vollständiger Satz, sondern ein Anfang, der zur Laufzeit mit
einem Wert ergänzt wird. Solche Werte enden deshalb auf einem Doppelpunkt oder Leerzeichen.
"""

import gradio as gr


# Sprachen, die die Oberfläche anbietet. Beide müssen dieselben Schlüssel haben.
UI_LOCALES = ("de", "en")
# Name im Speicher des Browsers; deshalb bleibt die Sprache nach einem Neuladen erhalten.
UI_LANGUAGE_STORAGE_KEY = "hoerbuchgenerator.ui-language"

# Beide Sprachen müssen denselben Schlüsselbestand haben. Fehlt ein Schlüssel, zeigt die
# Oberfläche den Schlüssel selbst statt eines Wortes.
TRANSLATIONS = {
    "de": {
        # Die Gruppennamen entsprechen den Bereichen der Oberfläche.
        "app.title": "Hoerbuchgenerator",
        "app.heading": "# Hoerbuchgenerator",
        "app.loading": "Modelle und Auftragsstatus werden geladen ...",
        "app.ready_models": "**Bereit** · Modelle: ",
        "app.loading_models": "**Modelle werden geladen** · Modelle: ",
        # Diese Gruppe ist der laufende Stand: Der Anfang wird zur Laufzeit mit Zahlen oder
        # Namen ergänzt.
        "app.active.voice_progress": "**Stimmerstellung laeuft · Schritte: ",
        "app.active.synthesis_progress": "**Sprachsynthese laeuft · Chunks: ",
        "app.active.transcription_progress": "**Audio wird transkribiert**",
        "app.active.voice_preparing": "**Stimme wird vorbereitet ...**",
        "app.active.synthesis_preparing": "**Synthese wird vorbereitet ...**",
        "app.active.transcription_preparing": "**Transkription wird vorbereitet ...**",
        "app.active.voice_cancel": "**Abbruch angefordert; Worker wird beendet und neu geladen.**",
        "app.active.synthesis_cancel": "**Abbruch angefordert; Worker wird beendet und neu geladen.**",
        "app.active.transcription_cancel": "**Abbruch angefordert; Worker wird beendet und neu geladen.**",
        "app.active.other": "**Auftrag wird verarbeitet**",
        "button.cancel": "Auftrag abbrechen",
        "button.voice.create": "Stimme erstellen",
        "button.synthesis": "Text synthetisieren",
        "button.transcribe": "Transkribieren",
        "voice.tab": "Stimmsynthese",
        "voice.heading": "Neue Stimme erstellen",
        "voice.name.label": "Stimmenname",
        "voice.name.placeholder": "Zum Beispiel: Meine Stimme",
        "voice.reference.label": "Referenzaufnahme (WAV oder MP3)",
        # Die Rechteerklärung gehört in den Stimmenbereich: eine fremde Stimme darf ohne
        # Einwilligung nicht geklont werden, und die Oberfläche soll das vor dem Hochladen zeigen.
        "voice.consent": (
            "**Achtung: Keine fremden Stimmen ohne Einwilligung verwenden!**\n\n"
            "Das Klonen und Verwenden einer fremden Stimme ohne Einwilligung "
            "kann illegal sein und Persoenlichkeitsrechte verletzen. "
            "Die Nutzung gegen den Willen der betroffenen Person ist moralisch "
            "hoechst verwerflich. Verwende ausschliesslich deine eigene Stimme "
            "oder Stimmen von Personen, die dem Klonen und der beabsichtigten "
            "Nutzung ausdruecklich zugestimmt haben. Oeffentlich zugaengliche "
            "Aufnahmen sind keine Einwilligung."
        ),
        "voice.idle": "Noch kein Stimmsyntheseauftrag.",
        "voice.list.heading": "Vorhandene Stimmen",
        "voice.preview.label": "Vorhandene Stimme",
        "voice.example.label": "Beispielaudio",
        "synthesis.tab": "Sprachsynthese",
        "synthesis.heading": "Text oder Dateien synthetisieren",
        "synthesis.text.label": "Text",
        "synthesis.name.label": "Ausgabename (bei direkter Texteingabe)",
        "synthesis.files.label": "TXT-, PDF- oder EPUB-Dateien (optional)",
        "synthesis.voice.label": "Stimme",
        "synthesis.language.label": "Sprache",
        "synthesis.language.auto": "Automatisch aus Stimme",
        "synthesis.format.label": "Ausgabeformat",
        "synthesis.idle": "Noch kein Sprachsyntheseauftrag.",
        "transcription.tab": "Audio zu Text",
        "transcription.heading": "Audio mit Whisper transkribieren",
        "transcription.audio.label": "Audiodatei (WAV oder MP3)",
        "transcription.idle": "Noch kein Transkriptionsauftrag.",
        "transcription.result.label": "Erkannter Text",
        "language.control.label": "Sprache der Oberflaeche",
        "language.control.error": "Die Sprache konnte nicht gewechselt werden. Bitte erneut versuchen.",
        "voice.upload_missing": "Bitte zuerst eine WAV- oder MP3-Datei hochladen.",
        "voice.name_missing": "Bitte einen Namen fuer die Stimme eingeben.",
        "voice.start_failed": "Stimme konnte nicht gestartet werden: ",
        "voice.file_unreadable": "Die hochgeladene Audiodatei ist nicht lesbar.",
        "voice.accepted": "Stimmenauftrag angenommen.",
        "synthesis.name_missing": "Bitte einen Ausgabenamen fuer den Text eingeben.",
        "synthesis.text_too_large": "Die Texteingabe ueberschreitet das Uploadlimit.",
        "synthesis.too_many_files": "Maximale Anzahl Eingabedateien: ",
        "synthesis.unsupported_files": "Erlaubt sind nur TXT-, PDF- und EPUB-Dateien.",
        "synthesis.file_check_failed": "Eine Eingabedatei konnte nicht geprueft werden.",
        "synthesis.file_unreadable": "Eine Eingabedatei konnte nicht gelesen werden.",
        "synthesis.upload_too_large": "Die Eingabedateien ueberschreiten gemeinsam das Uploadlimit.",
        "synthesis.no_input": "Bitte Text eingeben oder mindestens eine TXT-, PDF- oder EPUB-Datei hochladen.",
        "synthesis.voice_missing": "Bitte eine Stimme auswaehlen.",
        "synthesis.start_failed": "Synthese konnte nicht gestartet werden: ",
        "synthesis.accepted": "Syntheseauftrag angenommen.",
        "transcription.upload_missing": "Bitte zuerst eine WAV- oder MP3-Datei hochladen.",
        "transcription.unavailable": "Whisper-Transkription ist nicht verfuegbar.",
        "transcription.start_failed": "Transkription konnte nicht gestartet werden: ",
        "transcription.file_unreadable": "Die hochgeladene Audiodatei ist nicht lesbar.",
        "transcription.accepted": "Transkriptionsauftrag angenommen.",
        # Diese Gruppe spiegelt die Fehlerwerte der Annahme: Ein Fehlerwert aus der Antwort kann
        # direkt als Wort gezeigt werden.
        "error.busy": "Ein anderer Auftrag laeuft bereits.",
        "error.voice_service_not_initialized": "Der Sprachdienst ist noch nicht bereit.",
        "error.invalid_voice_name": "Der Stimmenname ist ungueltig: ",
        "error.unsupported_audio_format": "Erlaubt sind nur WAV- und MP3-Dateien.",
        "error.upload_too_large": "Die Audiodatei ueberschreitet das Uploadlimit.",
        "error.empty_audio": "Die Audiodatei ist leer.",
        "error.upload_staging_failed": "Die Audiodatei konnte nicht vorbereitet werden.",
        "error.invalid_voice": "Die ausgewaehlte Stimme ist ungueltig.",
        "error.voice_not_found": "Die ausgewaehlte Stimme wurde nicht gefunden.",
        "error.invalid_output_format": "Das Ausgabeformat ist ungueltig.",
        "error.unsupported_language": "Die ausgewaehlte Sprache wird nicht unterstuetzt.",
        "error.invalid_file_count": "Die Anzahl der Eingabedateien ist ungueltig.",
        "error.invalid_output_name": "Der Ausgabename ist ungueltig.",
        "error.unsupported_text_format": "Erlaubt sind nur TXT-, PDF- und EPUB-Dateien.",
        "error.duplicate_output_name": "Mehrere Dateien haben denselben Ausgabenamen.",
        "error.output_exists": "Eine Ausgabedatei mit diesem Namen ist bereits vorhanden.",
        "error.text_too_large": "Die Eingabedateien oder der extrahierte Text ueberschreiten das Uploadlimit.",
        "error.document_extraction_failed": "Aus dem Dokument konnte kein Text extrahiert werden.",
        "error.invalid_upload": "Die Audiodatei ist ungueltig.",
        "error.whisper_not_available": "Whisper-Transkription ist nicht verfuegbar.",
        "error.output_unavailable": "Der Output-Ordner ist nicht verfuegbar.",
        "error.output_not_found": "Das Hoerbuch wurde nicht gefunden.",
        "error.output_catalog_invalid": "Der Hoerbuchkatalog ist ungueltig oder unlesbar.",
        "error.output_changed": "Das Hoerbuch wurde geaendert. Bitte erneut auswaehlen.",
        "error.output_version_required": "Die Dateiversion fehlt. Bitte aktualisieren.",
        "error.output_catalog_write_failed": "Die Datei wurde entfernt, aber der Katalog konnte nicht aktualisiert werden.",
        "error.output_invalid_target": "Ungueltiges Ausgabeziel.",
        "error.output_io_failed": "Der Hoerbuchbestand konnte nicht verarbeitet werden.",
        "error.unknown": "Unbekannter Fehler",
        # Diese Gruppe ist der Auftragstand. Die Texte sind Anfänge, weil Zahlen, Namen und
        # Fehlerwerte erst zur Laufzeit dazukommen.
        "status.service_ready": "Status geladen",
        "status.worker_ready": "Bereit · Modelle",
        "status.voice_catalog_invalid": "Stimmenprofil ist ungueltig: ",
        "status.voice_created": "Stimme erstellt: ",
        "status.voice_failed": "Fehler bei der Stimmerstellung: ",
        "status.voice_cancelled": "Stimmerstellung abgebrochen.",
        "status.voice_cancel_requested": "Abbruch angefordert; Worker wird beendet und neu geladen.",
        "status.voice_queued": "Stimme wird vorbereitet ...",
        "status.voice_progress": "Stimmerstellung laeuft · Schritte: ",
        "status.synthesis_completed": "Sprachsynthese abgeschlossen.",
        "status.synthesis_outputs": "Sprachsynthese abgeschlossen · Ausgaben: ",
        "status.synthesis_cancelled": "Sprachsynthese abgebrochen.",
        "status.synthesis_failed": "Sprachsynthese fehlgeschlagen: ",
        "status.synthesis_cancel_requested": "Abbruch angefordert; Worker wird beendet und neu geladen.",
        "status.synthesis_progress": "Sprachsynthese · Chunks / Restzeit: ",
        "status.synthesis_progress_waiting": "Sprachsynthese · Chunks (Restzeit folgt): ",
        "status.transcription_completed": "Transkription abgeschlossen.",
        "status.transcription_language": "Transkription abgeschlossen · Sprache: ",
        "status.transcription_no_text": "Transkription fehlgeschlagen: Whisper lieferte keinen Text.",
        "status.transcription_failed": "Transkription fehlgeschlagen: ",
        "status.transcription_cancelled": "Transkription abgebrochen.",
        "status.transcription_cancel_requested": "Abbruch angefordert; Worker wird beendet und neu geladen.",
        "status.transcription_queued": "Transkription wird vorbereitet ...",
        "status.transcription_progress": "Transkription laeuft ...",
        "status.cancel.no_active_job": "Kein aktiver Auftrag.",
        "status.cancel.not_found": "Auftrag nicht gefunden.",
        "status.cancel.already_finished": "Der Auftrag ist bereits beendet.",
        "status.cancel.requested": "Abbruch angefordert; Worker wird beendet und neu geladen.",
        "output.title": "Erstellte Hoerbuecher",
        "output.loading": "Hoerbuecher werden geladen ...",
        "output.empty": "Noch keine Hoerbuecher vorhanden.",
        "output.delete.title": "Hoerbuch endgueltig loeschen?",
        "output.delete.description_prefix": "Die Datei ",
        "output.delete.description_suffix": " wird unwiderruflich aus Output geloescht. Dies kann nicht rueckgaengig gemacht werden.",
        "output.cancel": "Abbrechen",
        "output.delete.confirm": "Endgueltig loeschen",
        "output.download": "Herunterladen",
        "output.delete": "Loeschen",
        "output.audio_aria_prefix": "Hoerbuch ",
        "output.download.aria_suffix": " herunterladen",
        "output.delete.aria_suffix": " loeschen",
        "output.playback_error": "Audio kann nicht wiedergegeben werden. Download und Loeschen bleiben verfuegbar.",
        "output.load_error": "Hoerbuchbestand konnte nicht aktualisiert werden: ",
        "output.delete_error": "Loeschen fehlgeschlagen: ",
        "output.view_error": "Hoerbuchansicht konnte nicht geladen werden: ",
    },
    # Englische Fassung. Der Schlüsselbestand ist identisch; nur die Werte sind übersetzt.
    "en": {
        "app.title": "Audiobook Generator",
        "app.heading": "# Audiobook Generator",
        "app.loading": "Loading models and job status ...",
        "app.ready_models": "**Ready** · Models: ",
        "app.loading_models": "**Loading models** · Models: ",
        "app.active.voice_progress": "**Creating voice · steps: ",
        "app.active.synthesis_progress": "**Synthesizing speech · chunks: ",
        "app.active.transcription_progress": "**Transcribing audio**",
        "app.active.voice_preparing": "**Preparing voice ...**",
        "app.active.synthesis_preparing": "**Preparing synthesis ...**",
        "app.active.transcription_preparing": "**Preparing transcription ...**",
        "app.active.voice_cancel": "**Cancellation requested; restarting the worker.**",
        "app.active.synthesis_cancel": "**Cancellation requested; restarting the worker.**",
        "app.active.transcription_cancel": "**Cancellation requested; restarting the worker.**",
        "app.active.other": "**Processing job**",
        "button.cancel": "Cancel job",
        "button.voice.create": "Create voice",
        "button.synthesis": "Synthesize text",
        "button.transcribe": "Transcribe",
        "voice.tab": "Voice synthesis",
        "voice.heading": "Create a new voice",
        "voice.name.label": "Voice name",
        "voice.name.placeholder": "For example: My voice",
        "voice.reference.label": "Reference recording (WAV or MP3)",
        "voice.consent": (
            "**Warning: Do not use another person's voice without consent.**\n\n"
            "Cloning and using another person's voice without consent may be "
            "illegal and may violate their personal rights. Using a voice "
            "against the person's wishes is ethically reprehensible. Only use "
            "your own voice or voices of people who have explicitly consented "
            "to cloning and the intended use. Publicly available recordings "
            "do not constitute consent."
        ),
        "voice.idle": "No voice-creation job yet.",
        "voice.list.heading": "Available voices",
        "voice.preview.label": "Available voice",
        "voice.example.label": "Voice sample",
        "synthesis.tab": "Speech synthesis",
        "synthesis.heading": "Synthesize text or files",
        "synthesis.text.label": "Text",
        "synthesis.name.label": "Output name (for text input)",
        "synthesis.files.label": "TXT, PDF, or EPUB files (optional)",
        "synthesis.voice.label": "Voice",
        "synthesis.language.label": "Language",
        "synthesis.language.auto": "Use voice language",
        "synthesis.format.label": "Output format",
        "synthesis.idle": "No speech-synthesis job yet.",
        "transcription.tab": "Audio to text",
        "transcription.heading": "Transcribe audio with Whisper",
        "transcription.audio.label": "Audio file (WAV or MP3)",
        "transcription.idle": "No transcription job yet.",
        "transcription.result.label": "Recognized text",
        "language.control.label": "Interface language",
        "language.control.error": "Could not change the language. Please try again.",
        "voice.upload_missing": "Please upload a WAV or MP3 file first.",
        "voice.name_missing": "Please enter a name for the voice.",
        "voice.start_failed": "Could not start voice creation: ",
        "voice.file_unreadable": "The uploaded audio file cannot be read.",
        "voice.accepted": "Voice-creation job accepted.",
        "synthesis.name_missing": "Please enter an output name for the text.",
        "synthesis.text_too_large": "The text input exceeds the upload limit.",
        "synthesis.too_many_files": "Maximum number of input files: ",
        "synthesis.unsupported_files": "Only TXT, PDF, and EPUB files are allowed.",
        "synthesis.file_check_failed": "An input file could not be checked.",
        "synthesis.file_unreadable": "An input file could not be read.",
        "synthesis.upload_too_large": "The input files exceed the combined upload limit.",
        "synthesis.no_input": "Enter text or upload at least one TXT, PDF, or EPUB file.",
        "synthesis.voice_missing": "Please select a voice.",
        "synthesis.start_failed": "Could not start synthesis: ",
        "synthesis.accepted": "Synthesis job accepted.",
        "transcription.upload_missing": "Please upload a WAV or MP3 file first.",
        "transcription.unavailable": "Whisper transcription is unavailable.",
        "transcription.start_failed": "Could not start transcription: ",
        "transcription.file_unreadable": "The uploaded audio file cannot be read.",
        "transcription.accepted": "Transcription job accepted.",
        "error.busy": "Another job is already running.",
        "error.voice_service_not_initialized": "The voice service is not ready yet.",
        "error.invalid_voice_name": "The voice name is invalid: ",
        "error.unsupported_audio_format": "Only WAV and MP3 files are allowed.",
        "error.upload_too_large": "The audio file exceeds the upload limit.",
        "error.empty_audio": "The audio file is empty.",
        "error.upload_staging_failed": "The audio file could not be prepared.",
        "error.invalid_voice": "The selected voice is invalid.",
        "error.voice_not_found": "The selected voice was not found.",
        "error.invalid_output_format": "The output format is invalid.",
        "error.unsupported_language": "The selected language is not supported.",
        "error.invalid_file_count": "The number of input files is invalid.",
        "error.invalid_output_name": "The output name is invalid.",
        "error.unsupported_text_format": "Only TXT, PDF, and EPUB files are allowed.",
        "error.duplicate_output_name": "Multiple files have the same output name.",
        "error.output_exists": "An output file with this name already exists.",
        "error.text_too_large": "The input files or extracted text exceed the upload limit.",
        "error.document_extraction_failed": "No text could be extracted from the document.",
        "error.invalid_upload": "The audio file is invalid.",
        "error.whisper_not_available": "Whisper transcription is unavailable.",
        "error.output_unavailable": "The output folder is unavailable.",
        "error.output_not_found": "The audiobook was not found.",
        "error.output_catalog_invalid": "The audiobook catalog is invalid or unreadable.",
        "error.output_changed": "The audiobook has changed. Please select it again.",
        "error.output_version_required": "The file version is missing. Please refresh.",
        "error.output_catalog_write_failed": "The file was removed, but the catalog could not be updated.",
        "error.output_invalid_target": "Invalid output target.",
        "error.output_io_failed": "The audiobook library could not be processed.",
        "error.unknown": "Unknown error",
        "status.service_ready": "Status geladen",
        "status.worker_ready": "Bereit · Modelle",
        "status.voice_catalog_invalid": "Invalid voice profile: ",
        "status.voice_created": "Voice created: ",
        "status.voice_failed": "Voice creation failed: ",
        "status.voice_cancelled": "Voice creation cancelled.",
        "status.voice_cancel_requested": "Cancellation requested; restarting the worker.",
        "status.voice_queued": "Preparing voice ...",
        "status.voice_progress": "Creating voice · steps: ",
        "status.synthesis_completed": "Speech synthesis completed.",
        "status.synthesis_outputs": "Speech synthesis completed · outputs: ",
        "status.synthesis_cancelled": "Speech synthesis cancelled.",
        "status.synthesis_failed": "Speech synthesis failed: ",
        "status.synthesis_cancel_requested": "Cancellation requested; restarting the worker.",
        "status.synthesis_progress": "Speech synthesis · chunks / remaining time: ",
        "status.synthesis_progress_waiting": "Speech synthesis · chunks (remaining time pending): ",
        "status.transcription_completed": "Transcription completed.",
        "status.transcription_language": "Transcription completed · language: ",
        "status.transcription_no_text": "Transcription failed: Whisper returned no text.",
        "status.transcription_failed": "Transcription failed: ",
        "status.transcription_cancelled": "Transcription cancelled.",
        "status.transcription_cancel_requested": "Cancellation requested; restarting the worker.",
        "status.transcription_queued": "Preparing transcription ...",
        "status.transcription_progress": "Transcription in progress ...",
        "status.cancel.no_active_job": "There is no active job.",
        "status.cancel.not_found": "Job not found.",
        "status.cancel.already_finished": "The job has already finished.",
        "status.cancel.requested": "Cancellation requested; restarting the worker.",
        "output.title": "Created audiobooks",
        "output.loading": "Loading audiobooks ...",
        "output.empty": "No audiobooks yet.",
        "output.delete.title": "Permanently delete audiobook?",
        "output.delete.description_prefix": "The file ",
        "output.delete.description_suffix": " will be permanently deleted from Output. This cannot be undone.",
        "output.cancel": "Cancel",
        "output.delete.confirm": "Delete permanently",
        "output.download": "Download",
        "output.delete": "Delete",
        "output.audio_aria_prefix": "Audiobook ",
        "output.download.aria_suffix": " download",
        "output.delete.aria_suffix": " delete",
        "output.playback_error": "Audio cannot be played. Download and delete remain available.",
        "output.load_error": "Could not refresh the audiobook library: ",
        "output.delete_error": "Deletion failed: ",
        "output.view_error": "Could not load the audiobook view: ",
    },
}

# Die Prüfung geschieht beim Import: Ein Schlüssel, der nur in einer Sprache steht, fällt
# gleich auf, nicht erst beim Anzeigen.
if set(TRANSLATIONS["de"]) != set(TRANSLATIONS["en"]):
    raise RuntimeError("Die UI-Uebersetzungsschluessel fuer de und en stimmen nicht ueberein.")

GRADIO_I18N = gr.I18n(**TRANSLATIONS)


def ui_text(key: str):
    """Wort zu einem Schlüssel holen.

    Die Sprache wird nicht mitgegeben; sie kommt aus der Einstellung der Oberfläche.
    """
    return GRADIO_I18N(key)


def ui_text_with_value(key: str, value: str):
    """Wort mit einem Wert ergänzen, zum Beispiel eine Zahl oder einen Namen.

    Nur der feste Teil ist übersetzt; der bewegliche Teil bleibt, wie er ist.
    """
    return GRADIO_I18N(key) + value
