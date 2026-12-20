"""Compatibility exports. Edit the implementation in _semantic_guard_shared."""

from _semantic_guard_shared import decision_frame_scales as _impl

__all__ = list(_impl.__all__)

NUMERIC_PROJECTION_SPECS = _impl.NUMERIC_PROJECTION_SPECS
SCALE_SPECS = _impl.SCALE_SPECS
DirectionalScaleSpec = _impl.DirectionalScaleSpec
NumericProjectionSpec = _impl.NumericProjectionSpec
OrderAxisSpec = _impl.OrderAxisSpec
ScaleSpec = _impl.ScaleSpec
all_comparison_terms = _impl.all_comparison_terms
all_measure_terms = _impl.all_measure_terms
axis_for_measure = _impl.axis_for_measure
match_directional_axis = _impl.match_directional_axis
match_scale = _impl.match_scale
normalize_unit = _impl.normalize_unit
numeric_projection_for_scale = _impl.numeric_projection_for_scale
numeric_unit_pattern = _impl.numeric_unit_pattern
scale_by_id = _impl.scale_by_id

# Keep direct imports of the original type aliases working.
WitnessPolicy = _impl.WitnessPolicy
NumericOrder = _impl.NumericOrder
ScalePole = _impl.ScalePole
