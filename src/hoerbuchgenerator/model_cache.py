"""Prüft, ob ein Modellcache vollständig und benutzbar ist.

Beim Start läuft die Anwendung im Offline-Modus; deshalb muss der Cache vorab
über das Initialisierungsskript gefüllt werden. Diese Hilfe meldet fehlende,
leere oder nicht lesbare Dateien zurück, statt sie zu laden.
"""

from collections.abc import Sequence
from pathlib import Path


def incomplete_model_files(model_dir: Path, required_files: Sequence[str]) -> list[str]:
    """Liste der benötigten Dateien, die im Cache fehlen oder leer sind.

    Leer ist eine Datei typischerweise dann, wenn ein Download abgebrochen oder
    nur als Platzhalter angelegt wurde. Eine leere Datei wird als unvollständig
    gezählt, weil die Anwendung sie im Offline-Modus nicht rekonstruieren kann.
    """
    incomplete = []
    for filename in required_files:
        path = model_dir / filename
        try:
            # Fehlend, leer oder nicht lesbar werden als eigenständige Gründe vermerkt.
            if not path.is_file():
                incomplete.append(f"{filename} (missing)")
            elif path.stat().st_size == 0:
                incomplete.append(f"{filename} (empty)")
        except OSError:
            incomplete.append(f"{filename} (unreadable)")
    return incomplete
