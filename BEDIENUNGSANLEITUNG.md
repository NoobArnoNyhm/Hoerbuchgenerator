# Bedienungsanleitung

Diese Anleitung ist in `Deutsch` und richtet sich an Personen, die den Hoerbuchgenerator benutzen. Sie beschreibt
nur die Bedienung: was einzugeben ist, was die Anwendung tut, welche Meldungen erscheinen und
was zu tun ist, wenn etwas nicht klappt.

Andere Anleitungen: [USERMANUAL.md](USERMANUAL.md) (English), [MODE_EMPLOI.md](MODE_EMPLOI.md) (Français),
[INSTRUKCJA_OBSLUGI.md](INSTRUKCJA_OBSLUGI.md) (Polski).

## 1. Was die Anwendung tut

Die Anwendung arbeitet mit einer eigenen Stimme. Sie besteht aus drei Bereichen:

1. **Stimmklon** - aus einer Referenzaufnahme wird ein Stimmprofil erstellt.
2. **Sprachsynthese** - aus Text, TXT-, PDF- oder EPUB-Dateien wird ein Hörbuch erzeugt.
3. **Audio zu Text** - eine Audiodatei wird geschrieben und als Text ausgegeben.

Alle drei Bereiche benutzen denselben Auftragsslot. Es läuft immer nur ein Auftrag. Die
Aufträge werden im Hintergrund ausgeführt; die Oberfläche zeigt den Stand laufend.

## 2. Vorbereiten und Starten

Voraussetzungen:

- Die Modelle sind einmal initialisiert (Modellgewichte liegen im Modellordner unter `data/`).
- FFmpeg und FFprobe sind installiert und im Suchpfad erreichbar. Ohne sie kann keine Audiodatei
  gelesen werden.
- Die Anwendung läuft. Im Dockerbetrieb wird der Container über `initialize.sh` oder
  `initialize.ps1` gestartet.

Danach ist die Oberfläche im Browser unter `http://127.0.0.1:8000/ui` erreichbar. Die Anwendung
rechnet lokal; für den einmaligen Modellabruf ist eine Verbindung zu Hugging Face nötig, im
normalen Betrieb nicht.

Beim Öffnen steht oben: **Modelle und Auftragsstatus werden geladen ...**. Erst wenn dort
**Bereit** steht, können Aufträge gestartet werden. Solange die Modelle fehlen, bleibt die
Anwendung nutzbar, aber Aufträge werden abgelehnt.

## 3. Die Oberfläche im Überblick

- **Oben:** der Auftragsstand und die Buttons **Auftrag abbrechen**.
- **Mitte:** vier Reiter: Stimmen, Stimmklon, Sprachsynthese, Audio zu Text. Im Reiter
  Sprachsynthese steht außerdem der Hörbuchbestand mit Wiedergabe, Download und Löschen.
- **Unten:** die Gradio-Einstellungen mit der Sprachauswahl.

Der Stand wird alle zwei Sekunden erneuert. Neue Hörbücher erscheinen, während ein Auftrag noch
läuft.

## 4. Eine Stimme erstellen

1. Reiter **Stimmklon** öffnen.
2. **Stimmenname** eingeben, zum Beispiel `Meine Stimme`. Der Name wird in einen Ordnungsnamen
   umgewandelt; er darf höchstens 120 Zeichen haben.
3. Unter **Referenzaufnahme (WAV oder MP3)** eine Datei auswählen.
4. Den Hinweis zur Einwilligung lesen.
5. **Stimme erstellen** klicken.

Was die Anwendung macht:

- Die Datei wird gesichert und auf gleiche Lautheit gebracht.
- Ein Ausschnitt von etwa 30 Sekunden wird ausgewählt (möglich zwischen 20 und 40 Sekunden).
- Der Ausschnitt wird transkribiert und die Sprache erkannt.
- Aus Name, Transkript, Prompt und Beispielaudio wird das Stimmprofil erstellt.
- Das Profil erscheint erst, wenn alle Teile gelungen sind. Solange ist es nicht sichtbar.

Gute Referenzaufnahme:

- nur eine Person spricht, keine Musik, kein Rauschen, kein Hall
- deutlich gesprochene Sätze, mindestens eine halbe Minute
- am Anfang und am Ende eine kurze Pause von mindestens 0,2 Sekunden
- WAV ist besser als MP3; die Datei darf höchstens 100 MB groß und höchstens 4 Stunden lang sein

Der Ausschnitt wird an Wortgrenzen gesetzt. Wenn eine Wortgrenze außerhalb einer nachgewiesenen
Pause liegt, wird sie in die Pause gezogen. Gibt es keine zulässige Grenze, wird ein Ersatzfenster
aus den Wortgrenzen genommen. Das steht als Vermerk im Arbeitsordner.

Danach zeigt **Vorhandene Stimmen** das Profil; das **Beispielaudio** wird abgespielt.

## 5. Ein Hörbuch erzeugen

1. Reiter **Sprachsynthese** öffnen.
2. **Stimme** auswählen.
3. Text eingeben **oder** TXT-, PDF- oder EPUB-Dateien auswählen (höchstens 20 Dateien).
4. **Ausgabename** angeben, wenn der Text direkt eingegeben wurde.
5. **Sprache** wählen: `Automatisch aus Stimme` oder ein Sprachcode wie `de`, `en`, `es`, `fr`,
   `it`, `ja`, `ko`, `pt`, `ru`, `zh`.
6. **Ausgabeformat** wählen: `mp3` oder `wav`.
7. **Text synthetisieren** klicken.

Optional können **Temperatur (optional)** und **Top-p-Wert (optional)** gesetzt
werden. Die Temperatur muss eine endliche Zahl größer als 0 sein; Top-p muss
zwischen 0 und 1 einschließlich liegen. Dezimalzahlen mit Punkt eingeben, etwa
0.8. Leere Felder verwenden die Modellstandards. Die Werte beeinflussen die
Zufälligkeit, garantieren aber keine gleichbleibende Stimme.

Die **Minimale Chunkgröße (Zeichen)** und **Maximale Chunkgröße (Zeichen)**
sind mit 400 und 600 vorbelegt. Beide müssen positive ganze Zahlen sein, das
Minimum muss kleiner als das Maximum sein. Das Maximum ist ein Zielwert; lange
Sätze können ihn überschreiten und mehr Zeit und Speicher benötigen oder an
Modellgrenzen stoßen. Bei sehr langen Chunks kann das Audio unvollständig sein;
die Vollständigkeit wird nicht automatisch geprüft.

Was die Anwendung macht:

- Innerhalb eines Absatzes wird am letzten erkannten Satzende im gewählten
  Bereich getrennt, sonst am ersten danach. Ein Absatzende kann einen kürzeren
  Abschnitt ergeben.
  Gebräuchliche Abkürzungen und Datumsangaben werden bei der Satztrennung
  berücksichtigt; nicht jede Schreibweise kann automatisch erkannt werden.
- Zwischen Abschnitten wird eine kurze Pause gesetzt (0,3 Sekunden), zwischen Absätzen
  0,7 Sekunden.
- Die Lautheit wird auf -20 LUFS gebracht, der Spitzenwert auf -2 dBTP.
- Die Ausgabe wird erst nach der Prüfung abgelegt. Eine unvollständige Datei wird nicht gezeigt.

Lesbare Dateien:

- **TXT** wird als UTF-8 gelesen; ein BOM am Anfang wird ignoriert.
- **PDF** wird nur aus dem vorhandenen Textlayer gelesen. Ein gescanntes PDF ohne Textlayer wird
  nicht erkannt. Wiederkehrende Kopf- und Fußzeilen, Seitenzahlen und römische Seitenzahlen werden
  ausgelassen.
- **EPUB** wird in der Lesereihenfolge gelesen. Navigation, Kopf- und Fußzeilen, Inhaltsverzeichnis
  und verborgene Inhalte werden ausgelassen. Ein Verweis aus dem Archiv heraus wird abgelehnt.
- Bei mehreren Dateien wird jede Datei einzeln benannt. Gleiche Ausgabennamen führen zu einer
  Meldung.

Der Auftragsstand zeigt Fortschritt und Restzeit. Ist die Restzeit noch nicht bekannt, steht
`(Restzeit folgt)`.

## 6. Hörbuchbestand

Unter **Erstellte Hörbücher** stehen alle WAV- und MP3-Dateien im Ausgabeordner, auch Dateien,
die von Hand hinzugefügt wurden. Großschreibung, Leerzeichen und Umlaute sind erlaubt.
Unterordner, versteckte Zwischendateien und Verknüpfungen werden nicht gezeigt.

Die neueste Datei steht oben. Die Reihenfolge wird in einer Katalogdatei
(`data/config/output-catalog.json`) gespeichert und bleibt nach Neustarts gleich. Eine unlesbare
Katalogdatei wird als Fehler gemeldet und nicht still ersetzt.

Jede Zeile hat:

- einen Spieler, der die Datei erst bei Bedarf lädt,
- **Herunterladen**,
- **Löschen**.

**Löschen ist unwiderruflich.** Der Pflichtdialog nennt genau eine Datei. Erst
**Endgültig löschen** entfernt sie. **Abbrechen** oder Escape schließt den Dialog ohne Löschung.
Es gibt keine Mehrfachauswahl und keine Sammellöschung. Eine Datei, die zwischenzeitlich ersetzt
wurde, muss neu ausgewählt und bestätigt werden. Ein Download kann nicht rückgängig gemacht werden.

## 7. Audio zu Text

1. Reiter **Audio zu Text** öffnen.
2. Eine WAV- oder MP3-Datei auswählen.
3. **Transkribieren** klicken.

Die Datei wird vollständig transkribiert. Nach Abschluss erscheinen der Text und die erkannte
Sprache. Der Text wird nicht als Datei gespeichert. Ohne Text liefert die Anwendung eine Meldung.

Die Transkription teilt sich den Auftragsslot mit den anderen Aufträgen.

## 8. Auftragsstand und Abbrechen

Mögliche Zustände:

| Stand | Bedeutung |
|---|---|
| **Bereit** · Modelle | beide Modelle sind geladen |
| **Modelle werden geladen** | Modelle werden vorbereitet |
| Stimme wird vorbereitet ... / Transkription wird vorbereitet ... | Auftrag ist angenommen |
| Stimmerstellung läuft · Schritte | Auftrag arbeitet |
| Sprachsynthese · Chunks / Restzeit | Abschnitt wird gesprochen |
| Abbruch angefordert; Worker wird beendet und neu geladen | Abbruch wirkt, Modelle werden neu geladen |
| Stimme erstellt / Sprachsynthese abgeschlossen / Transkribiert | Auftrag ist fertig |
| abgebrochen | Auftrag wurde beendet |
| fehlgeschlagen | Auftrag ist mit einer Meldung beendet |

**Auftrag abbrechen** ist nur aktiv, wenn ein Auftrag läuft. Ein Abbruch beendet den
Modellprozess sofort. Die Modelle werden danach neu geladen; währenddessen bleibt der
Auftragsslot belegt. Unfertige Dateien des abgebrochenen Auftrags werden entfernt. Ein bereits
fertiges Stimmprofil bleibt erhalten.

## 9. Sprache der Oberfläche

Die Oberfläche startet auf Deutsch. Die Sprache wird in den Gradio-Einstellungen am unteren
Rand gewählt, nicht in einem zusätzlichen Dropdown. `Deutsch`, `English`, `Français` und
`Polski` sind übersetzt. Die Auswahl bleibt im Browser nach einem Neuladen erhalten und
ändert alle Anwendungstexte einschließlich Statusmeldungen und Hörbuchliste. Sie ändert
**nicht** die Sprache der Sprachsynthese und **nicht** die Sprache der Transkription.

## 10. Grenzen

| Was | Grenze |
|---|---|
| Audiodatei (Referenz und Transkription) | 100 MB, höchstens 4 Stunden |
| Format | WAV und MP3 |
| Eingabedateien für Synthese | TXT, PDF, EPUB, höchstens 20 Dateien |
| Textmenge | 10 MB |
| Abschnitt für die Stimme | 20 bis 40 Sekunden, Ziel 30 Sekunden |
| Aufträge gleichzeitig | einer |
| Standaktualisierung | alle 2 Sekunden |

## 11. Meldungen und was sie bedeuten

| Meldung | Ursache | Was zu tun ist |
|---|---|---|
| **Ein anderer Auftrag läuft bereits.** | nur ein Auftrag gleichzeitig | laufenden Auftrag beenden oder warten |
| **Der Sprachdienst ist noch nicht bereit.** | Modelle fehlen oder sind nicht geladen | Initialisierung prüfen, neu starten |
| **Die Audiodatei überschreitet das Uploadlimit.** | über 100 MB | kleinere Datei nehmen |
| **Die Audiodatei ist leer.** | leere Datei | Datei prüfen |
| **Erlaubt sind nur WAV- und MP3-Dateien.** | falsches Format | WAV oder MP3 wählen |
| **Die ausgewählte Stimme wurde nicht gefunden.** | Profil fehlt oder Name geändert | Stimme neu auswählen |
| **Aus dem Dokument konnte kein Text extrahiert werden.** | gescanntes PDF, leere Datei, unlesbares EPUB | Textlayer prüfen, andere Datei nehmen |
| **Mehrere Dateien haben denselben Ausgabenamen.** | gleiche Namen | Namen ändern |
| **Eine Ausgabedatei mit diesem Namen ist bereits vorhanden.** | Name vergeben | anderen Namen wählen oder Datei löschen |
| **Der Hörbuchkatalog ist ungültig oder unlesbar.** | Katalogdatei beschädigt | Katalogdatei sichern und herstellen |
| **Das Hörbuch wurde geändert. Bitte erneut auswählen.** | Datei wurde außerhalb ersetzt | Stand neu laden, Datei neu wählen |
| **Whisper-Transkription ist nicht verfügbar.** | Whisper nicht geladen | Modelle prüfen |

## 12. Ordner und Sicherung

Unter `data/` liegen:

- `data/voices/` - Stimmprofile mit Transkript, Prompt und Beispielaudio,
- `data/output/` - fertige Hörbücher,
- `data/config/` - Katalogdatei; die UI-Sprache bleibt im Browser,
- `data/models/` - Modellordner,
- `data/work/` - Arbeitsordner; beim Start werden verwaiste Arbeitsordner entfernt.

Sichern: `data/voices`, `data/output` und `data/config` zusammen. Der Katalog gehört zu den
Ausgaben; ohne Katalog ist die Reihenfolge nicht gesichert. Backups sind Sache des Betreibers.

## 13. Häufige Situationen

- **Oben steht nicht Bereit.** Modelle fehlen oder sind nicht vollständig. Initialisierung
  wiederholen; die Anwendung lädt während des Betriebs keine Modelle herunter.
- **Auftrag beginnt nicht.** Ein anderer Auftrag läuft noch.
- **Abbruch dauert.** Der Modellprozess wird beendet und beide Modelle werden neu geladen.
- **Audio spielt nicht.** Download und Löschen bleiben möglich; FFmpeg oder das Browserformat
  prüfen.
- **Hörbuch wird nicht angezeigt.** Datei liegt in einem Unterordner, ist versteckt oder eine
  Verknüpfung. Diese werden nicht gezeigt.
- **Zwei Browserfenster zeigen verschiedene Zustände.** Der Stand wird alle zwei Sekunden erneuert; das
  andere Fenster zeigt ihn beim nächsten Abgleich.
- **Längere Bücher brauchen Zeit.** Die Abschnitte werden nacheinander gesprochen. Der Stand zeigt
  Abschnitte und Restzeit.

## 14. Kurzübersicht

1. Anwendung starten, oben **Bereit** abwarten.
2. Stimme erstellen: Name, Referenzaufnahme (klare Sprache, etwa 30 Sekunden, Pause am Rand),
   **Stimme erstellen**.
3. Hörbuch: Stimme wählen, Text oder TXT/PDF/EPUB, Ausgabename, Sprache, Format,
   **Text synthetisieren**.
4. Im Hörbuchbestand anhören, herunterladen oder löschen. Löschen ist unwiderruflich.
5. Transkription: Audiodatei wählen, **Transkribieren**.
6. Wenn etwas nicht klappt: Meldung lesen, Auftrag beenden, Grenzen prüfen.
