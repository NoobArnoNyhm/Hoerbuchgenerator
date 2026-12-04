# Hoerbuchgenerator

Offline-Webanwendung für lokale Qwen3-TTS-Stimmklonierung und
Whisper-Transkription. Der Prototyp bietet einen asynchronen API-Ablauf zum
Anlegen von Stimmenprofilen mit Transkript, wiederverwendbarem Qwen-Prompt und
Beispielaudio. Die Gradio-Oberfläche und die versionierte API verwenden
denselben Stimmenauftrag und Jobstatus. Qwen und Whisper laufen in einem
separaten Worker-Prozess. Hoerbuchsynthese ist verfügbar; automatischer
Modelldownload erfolgt über den separaten Online-Initialisierungsschritt.

## Handbücher

Ein Handbuch ist je Sprache da, in echter Schreibweise, als Ausweis der Datei:

- [BEDIENUNGSANLEITUNG.md](BEDIENUNGSANLEITUNG.md) – `Deutsch`
- [USERMANUAL.md](USERMANUAL.md) – `English`
- [MODE_EMPLOI.md](MODE_EMPLOI.md) – `Français`
- [INSTRUKCJA_OBSLUGI.md](INSTRUKCJA_OBSLUGI.md) – `Polski`

Die Handbücher sind im Aufbau gleich und verweisen aufeinander.

## Verantwortung und Einwilligung

Fremde Stimmen duerfen nur mit ausdruecklicher Einwilligung der betroffenen
Person für das Klonen und die beabsichtigte Nutzung verwendet werden.
Eine Nutzung ohne Einwilligung kann illegal sein und Persönlichkeitsrechte
verletzen; eine Nutzung gegen den Willen der betroffenen Person ist moralisch
höchst verwerflich. Öffentlich zugängliche Aufnahmen sind keine
Einwilligung. Der Tab **Stimmsynthese** zeigt diesen Hinweis unmittelbar vor
**Stimme erstellen** an. Eine tatsaechliche Einwilligung wird durch die
Anwendung nicht technisch geprüft.

## Docker-Laufzeit

Fuer die GPU-Laufzeit werden Docker Compose v2 und eine von Docker erreichbare
NVIDIA-GPU mit passendem NVIDIA Container Toolkit benoetigt. Die Modellgewichte
werden separat initialisiert und nicht in das Image eingebaut.

```powershell
Copy-Item .env.example .env
.\initialize.ps1
```

Unter Linux `.env` mit `cp .env.example .env` anlegen und einmalig
`sh initialize.sh` ausfuehren. Beide Initialisierungsskripte bauen das
Runtime-Image, initialisieren die in `.env` ausgewaehlten Modelle und starten
den App-Container mit Compose. Anschliessend pruefen sie bis zu fuenf Minuten
lang zyklisch den Status-Endpunkt, bis beide Modelle vollstaendig geladen sind.
Erst dann zeigen sie die Links zur UI und zur interaktiven API-Dokumentation an.
Bei einem Fehler `get_logger() takes 1 positional argument` muss das
Runtime-Image mit dem Initialisierungsskript neu gebaut werden. Die Abhängigkeit
`opentelemetry-api` ist auf die mit FastAPI kompatible Version begrenzt.
Fuer den Modellabruf ist Netzwerkzugriff auf Hugging Face erforderlich. Falls
Modellzugriff ein Token benoetigt, `HF_TOKEN` nur in der lokalen `.env` setzen.
Der Runtime-Container verwendet die lokalen Modell-Caches, den
Hugging-Face-/Transformers-Offline-Modus und deaktivierte Telemetrie;
automatische Modellabrufe sind im Betrieb damit abgeschaltet.
Docker blockiert ausgehende Netzwerkverbindungen nicht. Der App-Port wird nur
an `127.0.0.1:${APP_PORT}` gebunden; der Healthcheck wird nach dem Modellstart
`healthy`.

Beim App-Start erscheint im Dockerlog zusaetzlich zur Uvicorn-Bind-Adresse
die Browseradresse `http://127.0.0.1:8000/ui`. Bei abweichendem `APP_PORT`
zeigt sie den konfigurierten Host-Port an; der Container lauscht intern
weiterhin auf Port 8000. Die Adresse gilt für den Docker-Host, nicht für
Remote-Hosts oder Reverse-Proxys, und ist keine Meldung über
Modellbereitschaft. Bei direktem Uvicorn-Start mit abweichendem Port muss
`APP_PORT` für die Loganzeige passend gesetzt werden; die Variable aendert
nicht den Uvicorn-Listen-Port.

Der weitere Betrieb erfolgt direkt mit Docker Compose, ohne zusaetzliche
Skripte:

```powershell
docker compose ps
docker compose logs hoerbuchgenerator
docker compose down
```

Stimmen, Ausgaben, Modelle und Konfiguration bleiben unter `data/` erhalten;
Backups dieses Verzeichnisses sind die Verantwortung des Betreibers.

## Voraussetzungen

- Python 3.11 oder neuer
- FFmpeg und FFprobe muessen für die Audioverarbeitung im `PATH` liegen

## Lokaler Prototyp

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,whisper,qwen]"
uvicorn hoerbuchgenerator.main:app --app-dir src --host 127.0.0.1 --port 8000
```

Die UI ist unter <http://127.0.0.1:8000/ui> erreichbar. Der versionierte
Status-Endpunkt ist <http://127.0.0.1:8000/api/v1/status>. Datenverzeichnisse
werden beim Start unter `data/` erstellt; `APP_DATA_DIR` kann den Pfad
ueberschreiben. Liegen beide lokalen Modelle in `data/models/`, werden Qwen
`Qwen3-TTS-12Hz-0.6B-Base` und Whisper `base` beim Start geladen. Die Auswahl
kann über `QWEN_MODEL` und `WHISPER_MODEL`, das Whisper-Geraet über
`WHISPER_DEVICE` und `WHISPER_COMPUTE_TYPE` konfiguriert werden. Qwen verwendet
standardmaessig CUDA, BF16 und SDPA; `QWEN_DEVICE_MAP` kann das Geraet anpassen.
Nicht unterstuetzte Modellnamen brechen den Start mit einer konkreten Meldung
ab. Fehlen lokale Modell-Caches, startet die Anwendung ohne Modellservice,
protokolliert die erwarteten Cachepfade und meldet den Status als
`not_initialized`; es werden keine Modelle heruntergeladen. Waehrend der
Anwendungslaufzeit erzwingt sie Hugging-Face-/Transformers-Offline-Modus und
deaktiviert Hub-Telemetrie; die vorherigen Prozessumgebungswerte werden beim
Herunterfahren wiederhergestellt. Ein Modellworker startet erst, wenn die
erforderlichen lokalen Konfigurations-, Gewichts- und Tokenizerdateien
vorhanden und nicht leer sind; fehlende, leere oder nicht lesbare Dateien
werden protokolliert. Verwaiste Dateien und Auftragsverzeichnisse in
`data/work/` werden beim Start bereinigt; Stimmenprofile und fertige Ausgaben
bleiben dabei unangetastet.

In der UI koennen Sie einen Stimmenname und eine WAV-/MP3-Referenzaufnahme
angeben. Der Auftrag wird angenommen, der gemeinsame Status alle zwei Sekunden
aktualisiert und nach erfolgreichem Abschluss das synthetisierte Beispielaudio
angezeigt. Fuer die Synthese waehlen Sie ein vorhandenes Stimmenprofil aus der
automatisch aktualisierten Stimmenauswahl; das zugehoerige Beispielaudio wird
in der UI als Vorschau abgespielt. Im dritten Tab **Audio zu Text** koennen Sie
eine WAV- oder MP3-Datei vollstaendig mit Whisper transkribieren lassen. Der
erkannte Text und die Sprache erscheinen nach Abschluss in der UI; der Auftrag
teilt sich den globalen Auftragsslot und wird nicht als Datei gespeichert. Die
Oberfläche startet auf Deutsch. Die native Gradio-Sprachauswahl unter
**Einstellungen** wechselt auch die Anwendungstexte und die Hörbuchliste.
Deutsch, Englisch, Französisch und Polnisch sind übersetzt; die Auswahl wird
lokal im Browser gespeichert.
Die UI-Sprache ändert weder die Synthese- noch die Transkriptionssprache. Die
API-Aufrufe bleiben weiterhin verfügbar:

Stimme per REST anlegen:

```powershell
curl.exe -F "name=Meine Stimme" -F "audio=@referenz.wav" http://127.0.0.1:8000/api/v1/voices
```

Die Annahme liefert HTTP 202 mit einer Job-ID. Den Abschluss und das Ergebnis
liefert `GET /api/v1/jobs/{id}`. Profile werden erst nach erfolgreicher
Transkription, Promptserialisierung und Beispielaudioerzeugung atomar unter
`data/voices/<slug>/` sichtbar. Ein Abbruch waehrend einer laufenden
Modellinferenz beendet den Worker-Prozess sofort. Der Worker wird anschliessend
neu gestartet und laedt beide lokalen Modelle erneut; waehrenddessen bleibt der
globale Auftragsslot belegt. Nicht veroeffentlichte Profil- und Arbeitsdateien
des abgebrochenen Auftrags werden entfernt.

Vorhandene Profile samt Sprache, Modell und Beispielaudio-URL liefert
`GET /api/v1/voices`. Das Beispiel ist über
`GET /api/v1/voices/{slug}/example` abrufbar; Transkript und Referenzaufnahme
werden nicht in der Stimmenliste ausgegeben.

Kurzen Text als WAV synthetisieren und Ergebnis herunterladen:

```powershell
curl.exe -F "text=Ein kurzer Beispieltext." -F "name=Kapitel Eins" `
  -F "voice=meine_stimme" -F "format=wav" `
  -F "min_chunk_chars=400" -F "max_chunk_chars=600" `
  http://127.0.0.1:8000/api/v1/synthesis/text
curl.exe -o kapitel_eins.wav `
  http://127.0.0.1:8000/api/v1/output/kapitel_eins.wav
```

Mehrere TXT-, PDF- und EPUB-Dateien koennen gesammelt über
`POST /api/v1/synthesis/files` mit wiederholten `files=@kapitel.pdf`-Feldern
eingereicht werden. PDFs werden ausschließlich aus ihrem vorhandenen Textlayer
gelesen; es gibt keine OCR. Seitenkopf/-fusszeilen, EPUB-Navigation,
semantische Kopf-/Fusszeilen und Seitenumbruchmarker werden ausgelassen.
`voice` ist der Stimmen-Slug; `language` ist optional und akzeptiert einen
Sprachcode wie `de` oder `en` (standardmaessig die erkannte Stimmensprache).
`format` ist `wav` oder `mp3` und standardmaessig `mp3`.
Beide Endpunkte verlangen `min_chunk_chars` und `max_chunk_chars` als positive
Ganzzahlen; das Minimum muss kleiner als das Maximum sein. Fehlende oder
ungültige Angaben ergeben HTTP 422. Bestehende API-Clients müssen beide Felder
ergänzen. Im Gradio-Frontend sind 400 und 600 Zeichen vorbelegt.

```powershell
curl.exe -F "files=@kapitel.pdf" -F "voice=meine_stimme" `
  -F "min_chunk_chars=400" -F "max_chunk_chars=600" `
  http://127.0.0.1:8000/api/v1/synthesis/files
```

Innerhalb jedes Absatzes wird am letzten erkannten Satzende im Bereich
getrennt; fehlt dort ein Satzende, am ersten danach. Absatzenden können einen
kürzeren Chunk ergeben. Das Maximum ist keine harte Grenze: Lange Sätze können
es überschreiten und Laufzeit, Speicherbedarf oder Modellgrenzen beeinflussen.
Das Modell kann bei sehr langen Chunks unvollständiges Audio erzeugen; dessen
Vollständigkeit wird nicht automatisch geprüft. Die Satzgrenzenerkennung kann
mehrdeutige Abkürzungen nicht immer richtig einordnen.
Beide Synthese-Endpunkte akzeptieren optional die Formularfelder `temperature`
(endliche Zahl größer als `0`) und `top_p` (endliche Zahl von `0` bis `1`,
einschließlich). Dezimalzahlen verwenden einen Punkt. Fehlende oder leere Felder
überlassen den jeweiligen Wert dem Modell; ungültige Werte liefern HTTP 422 mit
einem feldbezogenen Fehlercode. Beispiel:

```powershell
curl.exe -F "text=Ein kurzer Beispieltext." -F "name=Kapitel Zwei" `
  -F "voice=meine_stimme" -F "temperature=0.8" -F "top_p=0.9" `
  -F "min_chunk_chars=400" -F "max_chunk_chars=600" `
  http://127.0.0.1:8000/api/v1/synthesis/text
```

Diese Parameter beeinflussen das Sampling, garantieren aber keine bestimmte
Stimmkonsistenz. Die Standardwerte können vom verwendeten Modell abhängen.
Chunks werden sequenziell synthetisiert, mit EBU-R128-Lautheitsnormalisierung
auf -20 LUFS (True Peak -2 dBTP) und getesteten Pausen zusammengefuegt und erst
nach Validierung atomar in `data/output/` veroeffentlicht.

## Hörbuchbestand

Unten im Tab **Sprachsynthese** zeigt **Erstellte Hörbücher** alle regulaeren
WAV-/MP3-Dateien direkt aus `data/output/`, einschliesslich vorhandener und
extern hinzugefuegter Dateien. Grossschreibung, Leerzeichen und Umlaute werden
unterstützt. Unterverzeichnisse, versteckte Zwischendateien und symbolische
Links werden nicht angezeigt oder über die Output-API bereitgestellt.

Die neueste Ausgabe steht oben. Ein atomar geschriebener Katalog unter
`data/config/output-catalog.json` speichert die Veroeffentlichungsreihenfolge.
Beim ersten Einlesen vorhandener Dateien gilt deren Erstellungszeit, soweit
das Dateisystem sie bereitstellt, sonst einmalig deren Aenderungszeit als
Naeherung. Linux-`ctime` wird nicht als Erstellungszeit verwendet. Spaetere
Aenderungen und Neustarts aendern diese uebernommene Reihenfolge nicht.
Den Katalog zusammen mit den Ausgaben sichern; unlesbare Kataloge werden
ausdrücklich als Fehler gemeldet und nicht still ersetzt.

Jede Zeile hat einen Audioplayer, **Herunterladen** und **Löschen**.
Die Player laden Medien erst bei Bedarf direkt über die Output-API, ohne
zusaetzliche Gradio-Audiokopie. Der vorhandene Zwei-Sekunden-Timer gleicht
den Bestand ab; neue Bulk-Teilergebnisse erscheinen bereits waehrend eines
laufenden Auftrags. Unveraenderte Player bleiben beim Einfuegen oder Entfernen
anderer Zeilen erhalten. Wiedergabe, Download und Löschen belegen keinen
Inferenz-Auftragsslot.

**Löschen ist unwiderruflich.** Der Pflichtdialog nennt genau eine Datei;
erst **Endgültig löschen** entfernt sie tatsaechlich aus Output.
**Abbrechen** oder Escape schliesst den Dialog ohne Loeschung.
Es gibt keine Mehrfachauswahl oder Sammelloeschung. Eine zwischenzeitlich
ersetzte Datei muss neu ausgewaehlt und bestaetigt werden. Nach erfolgreicher
Loeschung wird sofort aktualisiert, in anderen Sitzungen beim naechsten
Abgleich. Bereits heruntergeladene oder im Browser gepufferte Bytes koennen
nicht zurueckgerufen werden.

Output-API:

- `GET /api/v1/output` liefert `{"files": [...]}` mit `name`, `format`,
  `created_at` (UTC), `version` und lokaler `url`, neueste zuerst.
- `GET /api/v1/output/{name}` unterstützt Download und HTTP-Range für
  Wiedergabe/Seeking; Dateinamen URL-kodieren. Die gelistete URL enthaelt
  zusaetzlich die Version, damit sie nach einem Dateiaustausch nicht
  unbemerkt auf ein anderes Hörbuch zeigt. Medienantworten sind `no-store`.
- `DELETE /api/v1/output/{name}` erfordert `If-Match: "<version>"`.
  Erfolg: HTTP 204; fehlende Version: 428; geaenderte Version: 412;
  fehlende/unerlaubte Datei: 404 (`output_not_found`).
- Dateisystem-/Katalogfehler liefern 5xx mit Fehlercode und Meldung; die
  Ursache steht im Log. Falls nach der Dateientfernung nur das Schreiben des
  Katalogs scheitert, wird dies ausdrücklich gemeldet; der naechste
  erfolgreiche Abgleich bereinigt den verwaisten Katalogeintrag.

Veroeffentlichung, Versionspruefung und Loeschung sind innerhalb des einen
App-Prozesses gemeinsam gesperrt. Externe Programme und mehrere unabhaengige
App-Prozesse auf demselben Datenverzeichnis werden dadurch nicht gesperrt.
Externe Dateien werden anhand ihrer Dateisystemkennung erkannt. Wird eine
Kennung zwischen zwei Abgleichen wiederverwendet, ist eine Neuerstellung
nicht zuverlaessig von einer Aenderung der alten Datei unterscheidbar.

## Modulaufteilung

Der ASGI-Einstieg bleibt `hoerbuchgenerator.main:app`; `create_app` bleibt
ebenfalls aus `main` importierbar. Die Implementierung ist nach
Verantwortlichkeiten aufgeteilt:

- [app_factory.py](src/hoerbuchgenerator/app_factory.py) verdrahtet API, UI und
  Auftragsdienste; [app_lifecycle.py](src/hoerbuchgenerator/app_lifecycle.py)
  verwaltet Offline-Umgebung, Verzeichnisse und Worker-Lebenszyklus.
- [voice_jobs.py](src/hoerbuchgenerator/voice_jobs.py) und
  [synthesis_jobs.py](src/hoerbuchgenerator/synthesis_jobs.py) nehmen Auftraege
  entgegen und steuern deren Ausfuehrung über denselben `JobManager`.
- [document_extraction.py](src/hoerbuchgenerator/document_extraction.py)
  extrahiert UTF-8-Text aus TXT, PDFs und EPUBs; PDF nutzt `pdfplumber`
  ohne OCR, EPUB wird mit Python-ZIP/XML-Unterstuetzung gelesen.
- [worker.py](src/hoerbuchgenerator/worker.py) steuert den Prozess;
  [worker_runtime.py](src/hoerbuchgenerator/worker_runtime.py) laedt im
  Kindprozess die Modelle und verarbeitet Befehle.
  [worker_synthesizer.py](src/hoerbuchgenerator/worker_synthesizer.py) verbindet
  die synchrone Synthesepipeline mit der asynchronen Worker-Schnittstelle.
- [audio_types.py](src/hoerbuchgenerator/audio_types.py) enthaelt gemeinsame
  Typen und Konstanten, [audio_reference.py](src/hoerbuchgenerator/audio_reference.py)
  die Referenzfensterwahl und [audio_ffmpeg.py](src/hoerbuchgenerator/audio_ffmpeg.py)
  die Audioverarbeitung. Bisherige oeffentliche Imports aus `audio` bleiben
  verfügbar.
- [ui.py](src/hoerbuchgenerator/ui.py) baut Layout und Event-Verbindungen auf;
  [ui_callbacks.py](src/hoerbuchgenerator/ui_callbacks.py) nimmt Eingaben an und
  [ui_status.py](src/hoerbuchgenerator/ui_status.py) projiziert Status,
  Stimmenauswahl und Vorschau. `create_ui_callbacks` bleibt aus `ui`
  importierbar.
- [output_catalog.py](src/hoerbuchgenerator/output_catalog.py) verwaltet
  Bestand, Zeitpunkte, Dateiversionen und koordinierte Veroeffentlichung/
  Loeschung; [output_api.py](src/hoerbuchgenerator/output_api.py) stellt die
  gemeinsamen REST-Routen bereit.
- [ui_outputs.py](src/hoerbuchgenerator/ui_outputs.py) bindet das
  Bestandslayout ein; [output_library.js](src/hoerbuchgenerator/static/output_library.js)
  erhaelt unveraenderte Player und steuert den einzelnen Pflichtdialog.

Die Abhaengigkeiten zeigen von der App-Komposition zu UI/API und
Auftragsdiensten, weiter zu Worker bzw. Fachmodulen; die unteren Module
importieren weder `main` noch die App-Factory. Gemeinsam genutzte Audio-Typen
haengen nicht von Audioverarbeitung oder Modellen ab.

## Tests

Empfohlen ist die dokumentierte, isolierte Docker-Testumgebung unter
[Testumgbung/Testumgebung.md](Testumgbung/Testumgebung.md). Das Repository wird dort
als Volume unter `/workspace` eingebunden:

```powershell
docker compose -f Testumgbung/compose.test.yaml build
docker compose -f Testumgbung/compose.test.yaml run --rm test
```

Alternativ lokal mit Python:

```powershell
python -m pip install -e ".[dev]"
python -m pytest
```

Der Stimmenablauf wurde mit lokalen Qwen-0.6B-Base- und
faster-whisper-base-Gewichten auf einer GPU geprüft. API und Gradio nutzen
denselben Jobslot; UI-Status, Abbruch und Beispielaudio werden aus dem
gemeinsamen Auftrag aktualisiert. Modellgewichte sind nicht versioniert, und
die Anwendung ist noch nicht für den Offline-Abnahmebetrieb abgenommen. Den
Umsetzungsstand und offene Pruefungen enthaelt
[Zukunft/Fortschritt.md](Zukunft/Fortschritt.md).

Die faster-whisper- und Qwen-Adapter sind optionale Extras und laden nur
ausgewählte, vollstaendige Modellverzeichnisse aus lokalen Pfaden. Die
Abhaengigkeiten koennen für Adapterentwicklung mit
`python -m pip install -e ".[whisper,qwen]"` installiert werden.
Qwen-Prompts werden als NPZ-Datei ohne Pickle gespeichert. Die technische
Pruefung mit Qwen 1.7B und weiteren Whisper-Modellen sowie der Abbruch und
Neustart des Workers waehrend eines echten GPU-Auftrags sind erfolgt. WAV- und
MP3-Hoerbuchsynthese wurde ebenfalls mit lokalen Modellen geprüft. Tests mit
menschlichen Referenzaufnahmen und Abnahme der Hoerbuchqualitaet stehen noch aus.
