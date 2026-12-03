"""Katalog der fertigen Hörbücher.

Der Katalog besteht aus dem Output-Ordner und einer JSON-Datei, die jedem Eintrag eine
Erstellungszeit und eine Version zuordnet. Die Version ist ein Hash aus Gerät, Inode,
Größe und Änderungszeit; sie ändert sich, sobald die Datei selbst geändert wird, auch
wenn der Name gleich bleibt. Dadurch können Client und Server denselben Stand prüfen.

Alle Zugriffe laufen über einen Lock, weil der Katalog aus mehreren HTTP-Threads benutzt wird.
"""

from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import stat
from threading import RLock
import time
from typing import NoReturn, TypedDict
from urllib.parse import quote
from uuid import uuid4


logger = logging.getLogger(__name__)


class OutputError(RuntimeError):
    """Fachlicher Katalogfehler mit HTTP-Status.

    Der Status gehört zum Fehler, damit die API den passenden Code senden kann, ohne
    ihn hier zu erraten; die Botschaft bleibt allgemein und nennt keine Dateipfade.
    """

    def __init__(self, code: str, message: str, status: int = 500):
        super().__init__(message)
        self.code = code
        self.status = status


class OutputEntry(TypedDict):
    """Eintrag, so wie er in der API Antwort steht."""

    name: str
    format: str
    created_at: str
    version: str
    url: str


class _Record(TypedDict):
    """Katalogeintrag für eine Datei: Erstellungszeit, Identität und Versionsschlüssel.

    `generation` bleibt auch dann gleich, wenn eine Datei ersetzt wird; die Version
    besteht zusätzlich aus Größe und Änderungszeit, deshalb ändert sie sich bei Inhalt.
    """

    created_ns: int
    identity: str
    generation: str


def _allowed_name(name: str) -> bool:
    """Namen akzeptieren, die als Datei im Output-Ordner sicher sind.

    Der Name darf nicht mit einem Punkt beginnen (keine Verstecke), keine Pfadteile
    enthalten (kein `..`, kein absolutes Ziel) und keine Steuerzeichen haben. Erlaubt
    sind nur die Endungen .wav und .mp3.
    """
    return (
        bool(name)
        and not name.startswith(".")
        and not any(character in name for character in '/\\:\x00')
        and not any(ord(character) < 32 for character in name)
        and Path(name).suffix.lower() in {".wav", ".mp3"}
    )


def _identity(info: os.stat_result) -> str:
    """Identität einer Datei: Gerät plus Inode. Eine umbenannte Datei bleibt dieselbe Datei."""
    return f"{info.st_dev}:{info.st_ino}"


def _version(info: os.stat_result, record: _Record) -> str:
    """Version einer Datei: Hash aus Generation, Identität, Größe und Änderungszeit."""
    value = f"{record['generation']}:{_identity(info)}:{info.st_size}:{info.st_mtime_ns}"
    return hashlib.sha256(value.encode()).hexdigest()


class OutputCatalog:
    """Liest, prüft und schreibt den Katalog.

    Die JSON-Datei ist kein Selbstzweck: sie erhält Erstellungszeit und Version, die
    ein einfacher Directory-Scan nicht liefern kann. Fehlt ein Eintrag, wird er beim
    nächsten Scan ergänzt.
    """

    def __init__(self, root: Path):
        self.directory = root / "output"
        self._index = root / "config" / "output-catalog.json"
        self._lock = RLock()
        self._last_publication_ns = 0

    def _check_directory(self) -> None:
        """Symbolische Links im Output-Ordner sind ausgeschlossen."""
        if self.directory.is_symlink():
            raise OutputError("output_unavailable", "Output darf kein symbolischer Link sein.")

    def _path(self, name: str) -> Path:
        """Dateiweg für einen Namen; unbekannte Namen führen zu 404, nicht zu einem Pfad außerhalb."""
        if not _allowed_name(name):
            raise OutputError("output_not_found", "Hoerbuch nicht gefunden.", 404)
        self._check_directory()
        return self.directory / name

    def _stat(self, name: str) -> os.stat_result:
        """Dateiinfos lesen; eine Verlinkung wird nicht als reguläre Datei akzeptiert."""
        try:
            info = self._path(name).lstat()
        except FileNotFoundError as error:
            raise OutputError("output_not_found", "Hoerbuch nicht gefunden.", 404) from error
        if not stat.S_ISREG(info.st_mode):
            raise OutputError("output_not_found", "Hoerbuch nicht gefunden.", 404)
        return info

    def _read(self) -> dict[str, _Record]:
        """Katalogdatei lesen und jeden Eintrag auf Plausibilität prüfen.

        Die Prüfung ist streng, weil die Datei von außen verändert werden kann: Zahlen
        müssen ganze Zahlen im 64-Bit-Bereich sein, Namen müssen die Regeln erfüllen.
        Eine fehlende Datei ist kein Fehler, sie ist ein leerer Katalog.
        """
        if self._index.is_symlink() or self._index.parent.is_symlink():
            raise OutputError("output_catalog_invalid", "Der Output-Katalog ist ungueltig.")
        try:
            value = json.loads(self._index.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (ValueError, UnicodeError) as error:
            raise OutputError("output_catalog_invalid", "Der Output-Katalog ist unlesbar.") from error
        if not isinstance(value, dict) or value.get("version") != 1 or not isinstance(value.get("files"), dict):
            raise OutputError("output_catalog_invalid", "Der Output-Katalog ist ungueltig.")
        last_publication_ns = value.get("last_publication_ns", 0)
        if type(last_publication_ns) is not int or not 0 <= last_publication_ns < 2**63:
            raise OutputError("output_catalog_invalid", "Der Output-Katalog ist ungueltig.")
        self._last_publication_ns = max(self._last_publication_ns, last_publication_ns)
        records: dict[str, _Record] = {}
        for name, record in value["files"].items():
            if (
                not _allowed_name(name)
                or not isinstance(record, dict)
                or type(record.get("created_ns")) is not int
                or not 0 <= record["created_ns"] < 2**63
                or not isinstance(record.get("identity"), str)
                or not isinstance(record.get("generation"), str)
            ):
                raise OutputError("output_catalog_invalid", "Der Output-Katalog ist ungueltig.")
            records[name] = {
                "created_ns": record["created_ns"],
                "identity": record["identity"],
                "generation": record["generation"],
            }
        return records

    def _write(self, records: dict[str, _Record]) -> None:
        """Katalogdatei atomar schreiben.

        Datei exklusiv anlegen, schreiben, fsync, dann umbenennen. Ein Leser sieht entweder
        die alte oder die neue Datei, nie eine halb geschriebene. Das Absichern ist nötig,
        weil die Datei für die Version die Änderungszeit trägt.
        """
        self._index.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._index.with_name(f".output-catalog-{uuid4().hex}.tmp")
        try:
            with temporary.open("x", encoding="utf-8") as target:
                json.dump({
                    "version": 1,
                    "last_publication_ns": self._last_publication_ns,
                    "files": records,
                }, target, ensure_ascii=True)
                target.flush()
                # Daten und Datei-Existenz müssen auf dem Medium ankommen, bevor umbenannt wird.
                os.fsync(target.fileno())
            temporary.replace(self._index)
        finally:
            temporary.unlink(missing_ok=True)

    def _sync(self) -> tuple[dict[str, _Record], dict[str, os.stat_result]]:
        """Ordner scannen und den Katalog abgleichen.

            Dateien ohne Katalogeintrag bekommen Erstellungszeit und Version.
            Der Katalog wird nur geschrieben, wenn sich etwas geändert hat; ein bloßes
            Auflisten schreibt also nichts.
        """
        self._check_directory()
        previous = self._read()
        records: dict[str, _Record] = {}
        infos: dict[str, os.stat_result] = {}
        if self.directory.exists():
            for path in self.directory.iterdir():
                if not _allowed_name(path.name):
                    continue
                try:
                    info = path.lstat()
                except FileNotFoundError:
                    continue
                if not stat.S_ISREG(info.st_mode):
                    continue
                record = previous.get(path.name)
                if record is None or record["identity"] != _identity(info):
                    # Erstellungszeit ist nicht auf jedem System verfügbar; ohne sie wird die
                    # Änderungszeit benutzt.
                    created_ns = getattr(info, "st_birthtime_ns", None)
                    if created_ns is None:
                        birthtime = getattr(info, "st_birthtime", None)
                        created_ns = (
                            int(birthtime * 1_000_000_000)
                            if birthtime is not None else info.st_mtime_ns
                        )
                    record = {
                        "created_ns": max(0, created_ns),
                        "identity": _identity(info),
                        "generation": uuid4().hex,
                    }
                records[path.name] = record
                infos[path.name] = info
        if records != previous:
            self._write(records)
        return records, infos

    def list(self) -> list[OutputEntry]:
        """Katalog auflisten, neueste Datei zuerst."""
        try:
            with self._lock:
                records, infos = self._sync()
                entries: list[OutputEntry] = []
                for name in sorted(records, key=lambda name: (-records[name]["created_ns"], name)):
                    record = records[name]
                    version = _version(infos[name], record)
                    seconds, nanos = divmod(record["created_ns"], 1_000_000_000)
                    created = datetime.fromtimestamp(seconds, timezone.utc)
                    entries.append({
                        "name": name,
                        "format": Path(name).suffix[1:].lower(),
                        "created_at": f"{created:%Y-%m-%dT%H:%M:%S}.{nanos:09d}+00:00",
                        "version": version,
                        "url": f"/api/v1/output/{quote(name, safe='')}?version={version}",
                    })
                return entries
        except (OSError, OutputError) as error:
            self._raise_error(error)

    def get(self, name: str, version: str | None = None) -> tuple[Path, str]:
        """Einzelne Datei prüfen, optional gegen die mitgeschickte Version.

        Die Datei wird zweimal geprüft: vor und nach dem Abgleich. Der zweite Blick ist
        nötig, weil zwischen Scan und Antwort eine Datei ersetzt worden sein kann.
        """
        try:
            with self._lock:
                self._stat(name)
                records, _ = self._sync()
                info = self._stat(name)
                if name not in records:
                    raise OutputError("output_changed", "Das Hoerbuch wurde geaendert. Bitte aktualisieren.", 412)
                current = _version(info, records[name])
                if version is not None and version != current:
                    raise OutputError("output_changed", "Das Hoerbuch wurde geaendert. Bitte aktualisieren.", 412)
                return self._path(name), current
        except (OSError, OutputError) as error:
            self._raise_error(error)

    def delete(self, name: str, if_match: str | None) -> None:
        """Datei nur löschen, wenn die übermittelte Version noch aktuell ist.

        Die Version ist Pflicht: ohne sie könnte ein veralteter Client die Datei löschen,
        die gerade neu geschrieben wurde.
        """
        try:
            with self._lock:
                self._stat(name)
                if if_match is None:
                    raise OutputError("output_version_required", "Die Dateiversion fehlt.", 428)
                path, current = self.get(name)
                if if_match != f'"{current}"':
                    raise OutputError("output_changed", "Das Hoerbuch wurde geaendert. Bitte erneut auswaehlen.", 412)
                path.unlink()
                # Ein Absturz an dieser Stelle hinterlässt höchstens einen veralteten
                # Katalogeintrag, der beim nächsten Scan entfernt wird.
                records = self._read()
                records.pop(name, None)
                try:
                    self._write(records)
                except OSError as error:
                    raise OutputError(
                        "output_catalog_write_failed",
                        "Datei entfernt, aber der Output-Katalog konnte nicht aktualisiert werden.",
                    ) from error
        except (OSError, OutputError) as error:
            self._raise_error(error)

    def publish(self, source: Path, destination: Path) -> None:
        """Fertige Datei in den Katalog aufnehmen.

        Die Absicht wird vor dem Hardlink in die Katalogdatei geschrieben. Fällt der
        Link, wird die Katalogdatei zurückgesetzt. So bleibt der Katalog mit dem Ordner
        im Einklang, selbst wenn zwischen den beiden Schritten etwas schiefläuft.
        """
        try:
            with self._lock:
                self.directory.mkdir(parents=True, exist_ok=True)
                self._path(destination.name)
                # Das Ziel muss im Output-Ordner liegen; ein anderer Zielordner wäre ein Pfadtrick.
                if destination.parent.resolve() != self.directory.resolve():
                    raise OutputError("output_invalid_target", "Ungueltiges Output-Ziel.")
                if destination.exists() or destination.is_symlink():
                    raise FileExistsError(destination)
                records, _ = self._sync()
                previous = dict(records)
                info = source.stat()
                # Erstellungszeit immer streng größer als die vorherige: zwei Dateien können
                # sonst dieselbe Erstellungszeit haben und die Sortierung wäre nicht eindeutig.
                self._last_publication_ns = max(
                    time.time_ns(),
                    self._last_publication_ns + 1,
                    max((record["created_ns"] for record in records.values()), default=0) + 1,
                )
                records[destination.name] = {
                    "created_ns": self._last_publication_ns,
                    "identity": _identity(info),
                    "generation": uuid4().hex,
                }
                # Absicht vor dem Hörbuch: der Katalog kennt die Datei, bevor sie sichtbar ist.
                self._write(records)
                try:
                    os.link(source, destination)
                except OSError:
                    self._write(previous)
                    raise
        except FileExistsError:
            raise
        except (OSError, OutputError) as error:
            self._raise_error(error)

    @staticmethod
    def _raise_error(error: OSError | OutputError) -> NoReturn:
        """Fehler in eine stabile API Antwort übersetzen.

        Dateisystemfehler werden protokolliert, aber ihre Einzelheiten (Pfade, Rechte)
        erscheinen nicht in der Antwort; es gibt einen allgemeinen Text.
        """
        if isinstance(error, OutputError):
            if error.status >= 500:
                logger.exception("Output-Katalog fehlgeschlagen: %s", error.code)
            raise error
        logger.exception("Dateisystemzugriff auf Output fehlgeschlagen")
        raise OutputError(
            "output_io_failed", "Der Hoerbuchbestand konnte nicht verarbeitet werden.",
        ) from error
