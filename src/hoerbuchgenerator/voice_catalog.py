"""Stimmprofile auflisten.

Der Katalog liest nur die Ordner und ihre Metadaten; er erfindet nichts. Ein Profil
gilt als vollständig, wenn Ordnername und `slug` in den Metadaten übereinstimmen - so
kann ein umbenannter Ordner nicht stillschweigend zu einem anderen Profil werden.

Fehlt die Hörprobe, wird das Profil trotzdem gezeigt, nur ohne Adresse für die Probe.
"""

import json
import logging
from pathlib import Path


logger = logging.getLogger(__name__)


class VoiceCatalogError(RuntimeError):
    """Ein Profil ist im Katalog unlesbar oder unvollständig."""


def list_voice_profiles(root: Path) -> list[dict[str, object]]:
    """Profiles auflisten, alphabetisch nach Ordnernamen.

    Bei einem unlesbaren Profil wird abgebrochen, statt eine teilweise Liste zu liefern:
    die Antwort soll entweder vollständig oder deutlich fehlerhaft sein.
    """
    voices_dir = root / "voices"
    if not voices_dir.is_dir():
        return []

    voices: list[dict[str, object]] = []
    for profile_dir in sorted(voices_dir.iterdir(), key=lambda path: path.name):
        # Temporarordner (Punkt am Anfang), Verlinkungen und Nichtordner sind keine Profile.
        if (
            profile_dir.name.startswith(".")
            or profile_dir.is_symlink()
            or not profile_dir.is_dir()
        ):
            continue

        metadata_path = profile_dir / "metadata.json"
        # Eine Verlinkung gilt nicht als Profil: sie könnte auf einen Ordner außerhalb zeigen.
        if not metadata_path.is_file() or metadata_path.is_symlink():
            logger.error(
                "Metadaten fuer Stimmenprofil %s fehlen oder sind ein symbolischer Link",
                profile_dir.name,
            )
            raise VoiceCatalogError(profile_dir.name)

        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            logger.exception(
                "Metadaten fuer Stimmenprofil %s konnten nicht gelesen werden",
                profile_dir.name,
            )
            raise VoiceCatalogError(profile_dir.name) from error

        if (
            not isinstance(metadata, dict)
            or not isinstance(metadata.get("name"), str)
            # Der Slug muss zum Ordner passen; sonst wäre die Liste eine Vermutung.
            or metadata.get("slug") != profile_dir.name
            or not isinstance(metadata.get("language"), str)
        ):
            logger.error(
                "Metadaten fuer Stimmenprofil %s haben ein ungueltiges Format",
                profile_dir.name,
            )
            raise VoiceCatalogError(profile_dir.name)

        example_path = profile_dir / "example.wav"
        voices.append(
            {
                "slug": profile_dir.name,
                "name": metadata["name"],
                "language": metadata["language"],
                "qwen_model": metadata.get("qwen_model"),
                "created_at": metadata.get("created_at"),
                # Ohne echte Audiodatei gibt es keine Probe; die übrigen Felder bleiben nutzbar.
                "example_audio_url": (
                    f"/api/v1/voices/{profile_dir.name}/example"
                    if example_path.is_file() and not example_path.is_symlink()
                    else None
                ),
            }
        )
    return voices
