"""Reject service credentials echoed inside JSON responses."""

from __future__ import annotations

from pydantic import TypeAdapter, ValidationError

type JsonValue = (
    str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None
)

JSON_VALUE = TypeAdapter(JsonValue)
SENSITIVE_FIELDS = (
    "password",
    "token",
    "secret",
    "credential",
    "authorization",
    "apikey",
    "passwd",
)


def contains_credential(value: JsonValue, credential: str) -> bool:
    """Inspect JSON keys and values recursively before a response reaches the UI."""
    if isinstance(value, str):
        if credential in value or not value.lstrip().startswith(("{", "[", '"')):
            return credential in value
        try:
            nested = JSON_VALUE.validate_json(value)
        except ValidationError:
            return False
        return contains_credential(nested, credential)
    if isinstance(value, list):
        return any(contains_credential(item, credential) for item in value)
    if isinstance(value, dict):
        return any(
            credential in key or contains_credential(item, credential)
            for key, item in value.items()
        )
    return False


def _sensitive(value: str) -> bool:
    normalized = "".join(
        character for character in value.lower() if character.isalnum()
    )
    return any(field in normalized for field in SENSITIVE_FIELDS)


def sanitize_json(value: JsonValue) -> JsonValue:
    """Redact secret-bearing fields in assistant responses and nested evidence."""
    if isinstance(value, list):
        return [sanitize_json(item) for item in value]
    if isinstance(value, dict):
        return {
            key: "[REDACTADO]"
            if _sensitive(key)
            or (
                key in ("observationPreview", "toolInput")
                and isinstance(item, str)
                and _sensitive(item)
            )
            else sanitize_json(item)
            for key, item in value.items()
        }
    return value
