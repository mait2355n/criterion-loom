"""Compatibility exports. Edit the implementation in _semantic_guard_shared."""

from _semantic_guard_shared import direction_binding_core as _impl

__all__ = list(_impl.__all__)

DirectionBindingResolution = _impl.DirectionBindingResolution
resolve_direction_binding = _impl.resolve_direction_binding
