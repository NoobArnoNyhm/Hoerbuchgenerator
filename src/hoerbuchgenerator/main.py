"""Einstiegspunkt fuer den Uvicorn-Start (`main:app`).

Die App wird hier beim Import einmalig gebaut, damit Uvicorn das Ergebnis
direkt als ASGI-Objekt verwenden kann. Die eigentliche Zusammensetzung der
Router, Jobs und Worker liegt in `app_factory.create_app`.
"""

from hoerbuchgenerator.app_factory import create_app as create_app

# Name bewusst `app`: Uvicorn erwartet das ASGI-Objekt unter diesem Namen.
app = create_app()
