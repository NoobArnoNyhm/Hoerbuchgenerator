"""Gemeinsame Validierung der Chunkgrößen für Oberfläche und API."""

import re

from fastapi import HTTPException


def validate_chunk_sizes(
    min_chunk_chars: str | None,
    max_chunk_chars: str | None,
) -> tuple[int, int]:
    sizes = []
    for name, value in (
        ("min_chunk_chars", min_chunk_chars),
        ("max_chunk_chars", max_chunk_chars),
    ):
        if not isinstance(value, str) or re.fullmatch(r"[0-9]+", value.strip()) is None:
            raise HTTPException(
                status_code=422,
                detail={"code": f"invalid_{name}", "message": f"{name} must be a positive integer."},
            )
        try:
            size = int(value.strip())
        except ValueError as error:
            raise HTTPException(
                status_code=422,
                detail={"code": f"invalid_{name}", "message": f"{name} is too large to parse."},
            ) from error
        if size <= 0:
            raise HTTPException(
                status_code=422,
                detail={"code": f"invalid_{name}", "message": f"{name} must be a positive integer."},
            )
        sizes.append(size)
    if sizes[0] >= sizes[1]:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "invalid_chunk_range",
                "message": "min_chunk_chars must be less than max_chunk_chars.",
            },
        )
    return sizes[0], sizes[1]
