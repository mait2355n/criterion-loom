"""Compatibility exports. Edit the implementation in _semantic_guard_shared."""

from _semantic_guard_shared import direction_spaces as _impl

__all__ = list(_impl.__all__)

DIRECTION_SPACE_SPECS = _impl.DIRECTION_SPACE_SPECS
DirectionOptionSpec = _impl.DirectionOptionSpec
DirectionSpaceSpec = _impl.DirectionSpaceSpec
direction_axis_ids = _impl.direction_axis_ids
direction_option_ids = _impl.direction_option_ids
