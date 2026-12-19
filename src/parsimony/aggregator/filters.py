"""Session filtering by model, tool, and cost thresholds."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from parsimony.models.cost import ModelPricing, calculate_session_cost
from parsimony.models.session import Session


@dataclass(frozen=True)
class SessionFilter:
    """Immutable filter criteria for narrowing session results.

    All fields are optional.  When ``None``, that dimension is not filtered.
    """

    models: frozenset[str] | None = None
    tools: frozenset[str] | None = None
    min_tokens: int | None = None
    max_tokens: int | None = None
    min_cost: Decimal | None = None
    max_cost: Decimal | None = None

    @property
    def is_empty(self) -> bool:
        return (
            self.models is None
            and self.tools is None
            and self.min_tokens is None
            and self.max_tokens is None
            and self.min_cost is None
            and self.max_cost is None
        )


_MODEL_FAMILIES = frozenset({"opus", "sonnet", "haiku", "fable"})


def _model_matches(model_id: str, wanted: str) -> bool:
    """Return True if *model_id* satisfies the requested model *wanted*.

    A family shortcut (``"opus"``, ``"sonnet"``, ``"haiku"``, ``"fable"``,
    case-insensitive) matches every model id of that family, e.g. ``"opus"``
    matches ``claude-opus-4-6`` and ``claude-opus-5-5``.  Anything else must
    equal the model id exactly.
    """
    family = wanted.lower().strip()
    if family in _MODEL_FAMILIES:
        return model_id.startswith(f"claude-{family}-")
    return model_id == wanted


def _session_uses_tool(session: Session, tool_names: frozenset[str]) -> bool:
    """Return True if the session contains at least one call to any of the named tools."""
    lower_names = frozenset(t.lower() for t in tool_names)
    for segment in session.segments:
        for call in segment.calls:
            for tool_ref in call.tool_uses:
                if tool_ref.tool_name.lower() in lower_names:
                    return True
    return False


def apply_filters(
    sessions: list[Session],
    filt: SessionFilter,
    pricing: dict[str, ModelPricing] | None = None,
) -> list[Session]:
    """Return only sessions that match all criteria in *filt*.

    Filters are applied in cheapest-first order: model and tool checks
    (pure attribute lookups) run before cost checks (which require
    ``calculate_session_cost``).

    Args:
        sessions: Sessions to filter.
        filt: Filter criteria.
        pricing: Pricing table required when ``min_cost`` or ``max_cost``
            is set.  Ignored otherwise.

    Returns:
        A new list containing only matching sessions.
    """
    if filt.is_empty:
        return sessions

    result: list[Session] = []
    for session in sessions:
        # Model filter: session must use at least one of the requested models
        if filt.models is not None and not any(
            _model_matches(model_id, wanted)
            for model_id in session.models_used
            for wanted in filt.models
        ):
            continue

        # Tool filter: session must contain at least one matching tool call
        if filt.tools is not None and not _session_uses_tool(session, filt.tools):
            continue

        # Token filters use session.total_tokens directly
        if filt.min_tokens is not None and session.total_tokens < filt.min_tokens:
            continue
        if filt.max_tokens is not None and session.total_tokens > filt.max_tokens:
            continue

        # Cost filters require pricing
        if filt.min_cost is not None or filt.max_cost is not None:
            cost = calculate_session_cost(session, pricing)
            if filt.min_cost is not None and cost.total < filt.min_cost:
                continue
            if filt.max_cost is not None and cost.total > filt.max_cost:
                continue

        result.append(session)

    return result
