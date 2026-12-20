"""Compatibility exports. Edit the implementation in _semantic_guard_shared."""

from _semantic_guard_shared import request_decision_frame as _impl

__all__ = list(_impl.__all__)

DECISION_FRAME_SCHEMA_VERSION = _impl.DECISION_FRAME_SCHEMA_VERSION
PRECONDITION_ORDER_DIRECTION_RULE_ID = _impl.PRECONDITION_ORDER_DIRECTION_RULE_ID
PRECONDITION_OUTCOME_RULE_ID = _impl.PRECONDITION_OUTCOME_RULE_ID
audit_precondition_sufficiency = _impl.audit_precondition_sufficiency

# Used by the direction audit, outside the public wildcard exports.
_candidate_is_nonbinding = _impl._candidate_is_nonbinding
_clause_span = _impl._clause_span
_fenced_code_ranges = _impl._fenced_code_ranges
_position_in_ranges = _impl._position_in_ranges
_previous_non_ignorable = _impl._previous_non_ignorable
_reference_before = _impl._reference_before
_selection_tail = _impl._selection_tail
_space_token = _impl._space_token
_token_surface = _impl._token_surface
