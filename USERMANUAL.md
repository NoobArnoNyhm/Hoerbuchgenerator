# User Manual

This manual is in `English` and is for people who use the Audiobook Generator. It covers only operation: what to
enter, what the application does, which messages appear, and what to do when something fails.

Other manuals: [BEDIENUNGSANLEITUNG.md](BEDIENUNGSANLEITUNG.md) (Deutsch), [MODE_EMPLOI.md](MODE_EMPLOI.md) (Français),
[INSTRUKCJA_OBSLUGI.md](INSTRUKCJA_OBSLUGI.md) (Polski).

## 1. What the application does

The application works with your own voice. It has three areas:

1. **Voice Synthesis** - a reference recording is turned into a voice profile.
2. **Speech Synthesis** - text, TXT, PDF or EPUB files are turned into an audiobook.
3. **Audio to Text** - an audio file is written down and shown as text.

All three areas share one job slot. Only one job runs at a time. Jobs run in the background and
the interface shows the current state.

## 2. Preparation and start

Requirements:

- The models are initialized once (model weights are in the model folder under `data/`).
- FFmpeg and FFprobe are installed and reachable in the search path. Without them no audio file
  can be read.
- The application is running. In Docker the container is started with `initialize.sh` or
  `initialize.ps1`.

The interface is then reachable in the browser at `http://127.0.0.1:8000/ui`. All work is done
locally; a connection to Hugging Face is needed only for the first model download, not during
normal operation.

When the page opens, the top shows: **Loading models and job status ...**. Jobs can only be
started when it shows **Ready**. While the models are missing, the application stays usable but
jobs are refused.

## 3. The interface at a glance

- **Top:** the job state and the **Cancel** buttons.
- **Middle:** four tabs: Voices, Voice Synthesis, Speech Synthesis, Audio to Text. In the Speech
  Synthesis tab there is also the audiobook list with playback, download and delete.
- **Bottom:** Gradio settings with the language selector.

The state is refreshed every two seconds. New audiobooks appear while a job is still running.

## 4. Creating a voice

1. Open the **Voice Synthesis** tab.
2. Enter a **Voice name**, for example `My Voice`. The name is converted into a folder name;
   it may be at most 120 characters.
3. Select a file under **Reference audio (WAV or MP3)**.
4. Read the consent note. A foreign voice may not be cloned without the permission of the
   speaker.
5. Click **Create voice**.

What the application does:

- The file is stored safely and normalized to the same loudness.
- A window of about 30 seconds is selected (possible between 20 and 40 seconds).
- The window is transcribed and the language is detected.
- The profile is built from name, transcript, prompt and example audio.
- The profile appears only when all parts are complete. Until then it is not visible.

A good reference recording:

- only one person speaks, no music, no noise, no reverberation
- clearly spoken sentences, at least half a minute
- a short pause of at least 0.2 seconds at the start and at the end
- WAV is better than MP3; the file may be at most 100 MB and at most 4 hours long

The window is placed at word boundaries. If a word boundary falls outside a proven pause, it is
moved into the pause. If there is no usable boundary, a fallback window is taken from the word
boundaries. This is recorded as a note in the working folder.

Afterwards **Existing voices** shows the profile and **Example audio** is played.

## 5. Producing an audiobook

1. Open the **Speech Synthesis** tab.
2. Select a **Voice**.
3. Enter text **or** select TXT, PDF or EPUB files (at most 20 files).
4. Give an **Output filename** when the text was entered directly.
5. Select the **Synthesis language**: `Automatic (from voice)` or a language code such as `de`,
   `en`, `es`, `fr`, `it`, `ja`, `ko`, `pt`, `ru`, `zh`.
6. Select the **Output format**: `mp3` or `wav`.
7. Click **Synthesize text**.

Optionally set **Temperature (optional)** and **Top-p value (optional)**.
Temperature must be a finite number greater than 0; top-p must be between 0 and
1 inclusive. Use a decimal point, for example 0.8. Empty fields use the model
defaults. These values affect randomness but do not guarantee a consistent voice.

**Minimum chunk size (characters)** and **Maximum chunk size (characters)**
start at 400 and 600. Both must be positive integers, with the minimum smaller
than the maximum. The maximum is a target: long sentences may exceed it,
require more time and memory, or reach model limits. Very long chunks may
produce incomplete audio; completeness is not checked automatically.

What the application does:

- Within each paragraph, text is split at the last detected sentence end in
  the chosen range, or the first after it. A paragraph end may yield a
  shorter chunk.
  Common abbreviations and dates are considered when splitting sentences,
  but not every spelling can be recognized automatically.
- A short pause is inserted between chunks (0.3 seconds) and between paragraphs (0.7 seconds).
- Loudness is set to -20 LUFS and the true peak to -2 dBTP.
- The output is stored only after validation. An incomplete file is not shown.

Readable files:

- **TXT** is read as UTF-8; a byte order mark at the start is ignored.
- **PDF** is read only from an existing text layer. A scanned PDF without a text layer is not
  recognized. Repeated headers, footers, page numbers and roman page numbers are skipped.
- **EPUB** is read in reading order. Navigation, headers, footers, table of contents and hidden
  content are skipped. A path that points outside the archive is rejected.
- With several files, each file is named on its own. Duplicate output names produce a message.

The job state shows progress and the remaining time. While the remaining time is not yet known,
it shows `(remaining time follows)`.

## 6. Audiobook list

Under **Generated audiobooks** there are all WAV and MP3 files in the output folder, including
files that were added by hand. Upper case letters, spaces and umlauts are allowed. Subfolders,
hidden temporary files and symbolic links are not shown.

The newest file is at the top. The order is stored in a catalog file
(`data/config/output-catalog.json`) and stays the same after restarts. An unreadable catalog file
is reported as an error and is not replaced silently.

Each row has:

- a player that loads the file only when it is needed,
- **Download**,
- **Delete**.

**Delete cannot be undone.** The required dialog names exactly one file. **Permanently delete**
removes it only after that name is entered. **Cancel** or Escape closes the dialog without
deleting. There is no multi-selection and no bulk delete. A file that was replaced in the meantime
must be selected and confirmed again. A download cannot be undone.

## 7. Audio to Text

1. Open the **Audio to Text** tab.
2. Select a WAV or MP3 file.
3. Click **Transcribe**.

The whole file is transcribed. After completion the text and the detected language are shown. The
text is not stored as a file. Without text the application returns a message.

Transcription shares the job slot with the other jobs.

## 8. Job state and cancel

Possible states:

| State | Meaning |
|---|---|
| **Ready** · Models | both models are loaded |
| **Models are loading** | the models are being prepared |
| Preparing voice ... / Preparing transcription ... | the job was accepted |
| Creating voice · steps | the job is working |
| Speech synthesis · chunks / remaining time | a chunk is being spoken |
| Cancellation requested; restarting the worker | the cancel is taking effect and the models are loaded again |
| Voice created / Speech synthesis completed / Transcription completed | the job is finished |
| cancelled | the job was ended |
| failed | the job ended with a message |

**Cancel** is active only while a job runs. A cancel ends the model process at once. The models
are loaded again afterwards; during that time the job slot stays occupied. Unfinished files of the
cancelled job are removed. A voice profile that was already complete is kept.

## 9. Interface language

The interface starts in German. Use the native language selector in Gradio settings at the
bottom, not a separate dropdown. `Deutsch`, `English`, `Français`, and `Polski` are translated.
The choice is stored in the browser and stays after a reload. All application text, including
job status and the audiobook library, changes. This does **not** change the synthesis language
and does **not** change the transcription language.

## 10. Limits

| Item | Limit |
|---|---|
| Audio files (reference and transcription) | 100 MB, at most 4 hours |
| Format | WAV and MP3 |
| Input files for synthesis | TXT, PDF, EPUB, at most 20 files |
| Amount of text | 10 MB |
| Window for the voice | 20 to 40 seconds, target 30 seconds |
| Jobs at the same time | one |
| State refresh | every 2 seconds |

## 11. Messages and what they mean

| Message | Cause | What to do |
|---|---|---|
| **Another job is already running.** | only one job at a time | end the running job or wait |
| **The voice service is not ready yet.** | models are missing or not loaded | check the initialization, restart |
| **The audio file exceeds the upload limit.** | more than 100 MB | use a smaller file |
| **The audio file is empty.** | empty file | check the file |
| **Only WAV and MP3 files are allowed.** | wrong format | choose WAV or MP3 |
| **The selected voice was not found.** | profile is missing or the name changed | select the voice again |
| **No text could be extracted from the document.** | scanned PDF, empty file, unreadable EPUB | check the text layer, use another file |
| **Multiple files have the same output name.** | duplicate names | change the names |
| **An output file with this name already exists.** | name is taken | choose another name or delete the file |
| **The audiobook catalog is invalid or unreadable.** | catalog file is damaged | save the catalog file and rebuild it |
| **The audiobook has changed. Please select it again.** | the file was replaced outside the application | refresh, select the file again |
| **Whisper transcription is unavailable.** | Whisper is not loaded | check the models |

## 12. Folders and backup

Under `data/`:

- `data/voices/` - voice profiles with transcript, prompt and example audio,
- `data/output/` - finished audiobooks,
- `data/config/` - catalog file; the interface language stays in the browser,
- `data/models/` - model folder,
- `data/work/` - working folder; abandoned working folders are removed at start.

Back up `data/voices`, `data/output` and `data/config` together. The catalog belongs to the
outputs; without the catalog the order is not preserved. Backup is the responsibility of the
operator.

## 13. Common situations

- **The top does not show Ready.** The models are missing or incomplete. Repeat the
  initialization; the application does not download models during normal operation.
- **A job does not start.** Another job is still running.
- **Cancel takes a while.** The model process is ended and both models are loaded again.
- **Audio does not play.** Download and delete still work; check FFmpeg or the browser format.
- **An audiobook is not shown.** The file is in a subfolder, is hidden, or is a symbolic link.
  Those are not shown.
- **Two browser windows show different states.** The state is refreshed every two seconds; the
  other window shows it at the next update.
- **Long books take time.** The chunks are spoken one after another. The state shows chunks and
  remaining time.

## 14. Short overview

1. Start the application and wait for **Ready** at the top.
2. Create a voice: name, reference recording (clear speech, about 30 seconds, pause at the
   edges), **Create voice**.
3. Audiobook: select the voice, text or TXT/PDF/EPUB, output name, language, format,
   **Synthesize text**.
4. In the audiobook list: listen, download or delete. Delete cannot be undone.
5. Transcription: select the audio file, **Transcribe**.
6. If something fails: read the message, end the job, check the limits.
