"""Strict JSON parsing, ECMA-262 regex validation, and canonical hashing."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterator, Mapping
from datetime import datetime
from functools import lru_cache
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker, ValidationError, validators

DEFAULT_MAX_JSON_BYTES = 4_194_304
DEFAULT_MAX_JSON_DEPTH = 64
DEFAULT_MAX_JSON_NODES = 50_000


class StrictSchemaError(ValueError):
    """Raised when strict JSON decoding or schema validation fails."""


@lru_cache(maxsize=4096)
def strict_pattern_text(pattern: str) -> str:
    """Return ``pattern`` with each unescaped ``$`` outside a class read as end of string."""
    out: list[str] = []
    index = 0
    in_class = False
    while index < len(pattern):
        char = pattern[index]
        if char == "\\":
            out.append(pattern[index : index + 2])
            index += 2
            continue
        if in_class:
            if char == "]":
                in_class = False
            out.append(char)
        elif char == "[":
            in_class = True
            out.append(char)
            # A leading "]" or "^]" is a literal member of the class.
            if pattern[index + 1 : index + 2] == "^":
                out.append("^")
                index += 1
            if pattern[index + 1 : index + 2] == "]":
                out.append("]")
                index += 1
        elif char == "$":
            out.append(r"\Z")
        else:
            out.append(char)
        index += 1
    return "".join(out)


def matches_pattern(pattern: str, instance: str) -> bool:
    """Whether ``instance`` satisfies ``pattern`` with ECMA-262 end-of-input semantics."""
    return re.search(strict_pattern_text(pattern), instance) is not None


def _pattern(validator: Any, pattern: str, instance: Any, schema: Any) -> Iterator[ValidationError]:
    if validator.is_type(instance, "string") and not matches_pattern(pattern, instance):
        yield ValidationError(f"{instance!r} does not match {pattern!r}")


StrictDraft202012Validator = validators.extend(Draft202012Validator, {"pattern": _pattern})

_standard_evolve = StrictDraft202012Validator.evolve
_DRAFT_2020_12 = frozenset(
    {
        Draft202012Validator.META_SCHEMA["$id"],
        Draft202012Validator.META_SCHEMA["$id"] + "#",
    }
)


def _strict_evolve(self: Any, **changes: Any) -> Any:
    """Keep our pattern checker when a referenced schema declares draft 2020-12."""
    evolved = _standard_evolve(self, **changes)
    schema = evolved.schema
    if (
        type(evolved) is Draft202012Validator
        and isinstance(schema, Mapping)
        and schema.get("$schema") in _DRAFT_2020_12
    ):
        return self.__class__(
            schema=schema,
            resolver=evolved._ref_resolver,
            format_checker=evolved.format_checker,
            registry=evolved._registry,
            _resolver=evolved._resolver,
        )
    return evolved


StrictDraft202012Validator.evolve = _strict_evolve

_DATE_TIME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:[Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def _is_date_time(instance: Any) -> bool:
    """RFC 3339 date-time that also parses; trailing newline or month 13 is rejected."""
    if not isinstance(instance, str):
        return True
    if _DATE_TIME.fullmatch(instance) is None:
        raise ValueError(f"{instance!r} is not an RFC 3339 date-time")
    datetime.fromisoformat(instance[:-1] + "+00:00" if instance.endswith(("Z", "z")) else instance)
    return True


def strict_format_checker() -> FormatChecker:
    """A format checker that strictly validates RFC 3339 ``date-time`` values."""
    checker = FormatChecker()
    checker.checks("date-time", raises=ValueError)(_is_date_time)
    return checker


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise StrictSchemaError(f"Duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_nonstandard_constant(token: str) -> Any:
    raise StrictSchemaError(f"Non-standard JSON constant rejected: {token}")


def _enforce_bounds(value: Any, *, max_depth: int, max_nodes: int) -> None:
    """Validate finite numeric values, nesting depth, and total node count iteratively."""
    stack: list[tuple[Any, int]] = [(value, 0)]
    nodes = 0
    while stack:
        current, depth = stack.pop()
        nodes += 1
        if nodes > max_nodes:
            raise StrictSchemaError(f"JSON exceeds maximum node count ({max_nodes})")
        if isinstance(current, float) and not math.isfinite(current):
            raise StrictSchemaError("Non-finite float value is not allowed in JSON")
        if isinstance(current, dict):
            if depth + 1 > max_depth:
                raise StrictSchemaError(f"JSON exceeds maximum nesting depth ({max_depth})")
            for child in current.values():
                stack.append((child, depth + 1))
        elif isinstance(current, list):
            if depth + 1 > max_depth:
                raise StrictSchemaError(f"JSON exceeds maximum nesting depth ({max_depth})")
            for child in current:
                stack.append((child, depth + 1))


def strict_json_loads(
    raw: str | bytes,
    *,
    max_bytes: int = DEFAULT_MAX_JSON_BYTES,
    max_depth: int = DEFAULT_MAX_JSON_DEPTH,
    max_nodes: int = DEFAULT_MAX_JSON_NODES,
) -> Any:
    """Parse JSON strictly, rejecting duplicate keys, NaN/Infinity, and oversized payloads."""
    if isinstance(raw, bytes):
        raw_bytes = raw
        if len(raw_bytes) > max_bytes:
            raise StrictSchemaError(f"JSON payload exceeds maximum size ({max_bytes} bytes)")
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise StrictSchemaError("JSON payload must be valid UTF-8") from exc
    elif isinstance(raw, str):
        raw_bytes = raw.encode("utf-8")
        if len(raw_bytes) > max_bytes:
            raise StrictSchemaError(f"JSON payload exceeds maximum size ({max_bytes} bytes)")
        text = raw
    else:
        raise StrictSchemaError("JSON input must be str or bytes")

    try:
        parsed = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_nonstandard_constant,
        )
    except StrictSchemaError:
        raise
    except RecursionError as exc:
        raise StrictSchemaError(f"JSON exceeds maximum nesting depth ({max_depth})") from exc
    except json.JSONDecodeError as exc:
        raise StrictSchemaError(f"Invalid JSON syntax: {exc.msg}") from exc

    _enforce_bounds(parsed, max_depth=max_depth, max_nodes=max_nodes)
    return parsed


def canonical_json_bytes(value: Any) -> bytes:
    """Serialize ``value`` deterministically as compact UTF-8 JSON without NaN/Infinity."""
    try:
        text = json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    except (TypeError, ValueError) as exc:
        raise StrictSchemaError(f"Value cannot be canonically serialized to JSON: {exc}") from exc
    return text.encode("utf-8")


def sha256_canonical(value: Any) -> str:
    """Return the lowercase hex SHA-256 digest of ``canonical_json_bytes(value)``."""
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


__all__ = [
    "DEFAULT_MAX_JSON_BYTES",
    "DEFAULT_MAX_JSON_DEPTH",
    "DEFAULT_MAX_JSON_NODES",
    "StrictDraft202012Validator",
    "StrictSchemaError",
    "canonical_json_bytes",
    "matches_pattern",
    "sha256_canonical",
    "strict_format_checker",
    "strict_json_loads",
    "strict_pattern_text",
]
