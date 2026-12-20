"""Compatibility exports. Edit the implementation in _semantic_guard_shared."""

from _semantic_guard_shared import strict_schema as _impl

__all__ = list(_impl.__all__)

StrictDraft202012Validator = _impl.StrictDraft202012Validator
matches_pattern = _impl.matches_pattern
strict_format_checker = _impl.strict_format_checker
strict_pattern_text = _impl.strict_pattern_text
