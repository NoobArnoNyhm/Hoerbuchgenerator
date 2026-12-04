"""Validierung der optionalen Qwen-Samplingparameter."""

import math

from fastapi import HTTPException


def _invalid_parameter(name: str) -> HTTPException:
    limit = "greater than 0" if name == "temperature" else "between 0 and 1 inclusive"
    return HTTPException(
        status_code=422,
        detail={
            "code": f"invalid_{name}",
            "message": f"{name} must be a finite number {limit}.",
        },
    )


def validate_sampling_parameters(
    temperature: str | float | None = None,
    top_p: str | float | None = None,
) -> dict[str, float]:
    parameters: dict[str, float] = {}
    for name, value in (("temperature", temperature), ("top_p", top_p)):
        if value is None or (isinstance(value, str) and not value.strip()):
            continue
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError) as error:
            raise _invalid_parameter(name) from error
        if not math.isfinite(number) or (
            number <= 0 if name == "temperature" else not 0 <= number <= 1
        ):
            raise _invalid_parameter(name)
        parameters[name] = number
    return parameters
