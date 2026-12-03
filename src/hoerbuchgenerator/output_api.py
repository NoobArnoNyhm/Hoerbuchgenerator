"""HTTPRoutes für den Hörbuchbestand.

Die Routes sind dünn: sie rufen den Katalog auf und übersetzen dessen Fehler in HTTP-
Antworten. Antworten werden ausdrücklich nicht zwischengespeichert, weil der Katalog
sich mit jeder Dateiänderung ändert.
"""

import logging
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse

from hoerbuchgenerator.output_catalog import OutputCatalog, OutputEntry, OutputError


logger = logging.getLogger(__name__)


def register_output_routes(app: FastAPI, catalog: OutputCatalog) -> None:
    """Routes für Auflisten, Herunterladen und Löschen registrieren."""
    @app.exception_handler(OutputError)
    async def output_error_handler(_request: Request, error: OutputError) -> JSONResponse:
        """Katalogfehler in eine JSON Antwort mit passendem Status übersetzen."""
        return JSONResponse(
            status_code=error.status,
            content={"detail": {"code": error.code, "message": str(error)}},
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/v1/output", tags=["output"])
    def list_outputs(response: Response) -> dict[str, list[OutputEntry]]:
        response.headers["Cache-Control"] = "no-store"
        return {"files": catalog.list()}

    @app.get("/api/v1/output/{name}", tags=["output"])
    def download_output(name: str, version: str | None = None) -> FileResponse:
        """Datei senden, wobei die Version den aktuellen Stand bestätigt.

        Der Katalog prüft die Version, bevor die Kopfzeilen gesendet werden. Wäre die
        Datei erst beim Lesen weg, stünde ein 200 mit abgebrochener Antwort da.
        """
        path, current = catalog.get(name, version)
        try:
            # Lesen früh prüfen, damit ein Fehler vor dem Erfolg-Header sichtbar wird.
            with open(path, "rb"):
                pass
        except FileNotFoundError as error:
            raise OutputError("output_not_found", "Hoerbuch nicht gefunden.", 404) from error
        except OSError as error:
            logger.exception("Hoerbuch konnte nicht gelesen werden")
            raise OutputError(
                "output_io_failed", "Das Hoerbuch konnte nicht gelesen werden.",
            ) from error
        # Die Version steht als ETag in der Antwort, damit ein Client denselben Stand
        # wiederfindet oder eine Änderung bemerkt.
        media_type = "audio/wav" if path.suffix.lower() == ".wav" else "audio/mpeg"
        return FileResponse(
            path,
            media_type=media_type,
            filename=name,
            headers={"Cache-Control": "no-store", "ETag": f'"{current}"'},
        )

    @app.delete("/api/v1/output/{name}", status_code=204, tags=["output"])
    def delete_output(name: str, if_match: str | None = Header(default=None)) -> Response:
        """Löschen nur bei passender Version; ohne Version wäre der Stand unklar."""
        catalog.delete(name, if_match)
        return Response(status_code=204)

    @app.get("/assets/output-library.js", include_in_schema=False)
    def output_library_script() -> FileResponse:
        """Das JavaScript für die Bestandsseite aus dem Paketordner liefern."""
        path = Path(__file__).parent / "static" / "output_library.js"
        if not path.is_file():
            raise HTTPException(500, "Die Hoerbuchansicht konnte nicht geladen werden.")
        return FileResponse(path, media_type="text/javascript")
