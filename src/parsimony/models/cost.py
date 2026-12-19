"""Cost calculation engine using Decimal precision.

Computes token costs per model using configurable pricing tables. All
monetary values use ``decimal.Decimal`` to avoid floating-point rounding
errors in financial calculations.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from decimal import Decimal

from parsimony.parser.events import TokenUsage

logger = logging.getLogger("parsimony.models.cost")

_MILLION = Decimal("1000000")


@dataclass(frozen=True)
class ModelPricing:
    """Per-model token pricing rates (USD per million tokens).

    ``cache_write_per_million`` is the 5-minute cache write rate. When
    ``cache_write_1h_per_million`` is set, tokens the API reports as 1-hour
    cache writes are billed at that rate instead.

    Some models charge more for long prompts. When ``long_context_threshold``
    and ``long_context`` are both set, a call whose prompt (input tokens plus
    cache writes plus cache reads) is over the threshold is billed entirely at
    the ``long_context`` rates.
    """

    input_per_million: Decimal
    output_per_million: Decimal
    cache_write_per_million: Decimal
    cache_read_per_million: Decimal
    cache_write_1h_per_million: Decimal | None = None
    long_context_threshold: int | None = None
    long_context: ModelPricing | None = None


@dataclass(frozen=True)
class CostBreakdown:
    """Itemized cost for a single usage block."""

    input_cost: Decimal
    output_cost: Decimal
    cache_write_cost: Decimal
    cache_read_cost: Decimal

    @property
    def total(self) -> Decimal:
        return (
            self.input_cost
            + self.output_cost
            + self.cache_write_cost
            + self.cache_read_cost
        )


@dataclass(frozen=True)
class SessionCost:
    """Aggregated cost for an entire session, broken down by model."""

    per_model_costs: dict[str, CostBreakdown]
    subagent_cost: Decimal

    @property
    def total(self) -> Decimal:
        model_total = sum(
            (cb.total for cb in self.per_model_costs.values()),
            Decimal("0"),
        )
        return model_total + self.subagent_cost


# ---------------------------------------------------------------------------
# Default pricing (can be overridden via pricing.yaml)
# ---------------------------------------------------------------------------

# Source: https://platform.claude.com/docs/en/about-claude/pricing
# (model pricing table, fetched 2026-12-19). Model IDs from
# https://platform.claude.com/docs/en/models/overview and the per-model pages.
# Long-context tier for Claude Haiku 5.5 (prompts over 100,000 tokens).
_HAIKU_5_5_LONG_CONTEXT = ModelPricing(
    input_per_million=Decimal("0.50"),
    output_per_million=Decimal("2.50"),
    cache_write_per_million=Decimal("0.625"),
    cache_read_per_million=Decimal("0.05"),
    cache_write_1h_per_million=Decimal("1.00"),
)

DEFAULT_PRICING: dict[str, ModelPricing] = {
    # Claude Fable 5.2
    "claude-fable-5-2": ModelPricing(
        input_per_million=Decimal("8.00"),
        output_per_million=Decimal("40.00"),
        cache_write_per_million=Decimal("10.00"),
        cache_read_per_million=Decimal("0.20"),
        cache_write_1h_per_million=Decimal("16.00"),
    ),
    # Claude Fable 5.1
    "claude-fable-5-1": ModelPricing(
        input_per_million=Decimal("10.00"),
        output_per_million=Decimal("50.00"),
        cache_write_per_million=Decimal("12.50"),
        cache_read_per_million=Decimal("0.25"),
        cache_write_1h_per_million=Decimal("20.00"),
    ),
    # Claude Fable 5
    "claude-fable-5": ModelPricing(
        input_per_million=Decimal("10.00"),
        output_per_million=Decimal("50.00"),
        cache_write_per_million=Decimal("12.50"),
        cache_read_per_million=Decimal("1.00"),
        cache_write_1h_per_million=Decimal("20.00"),
    ),
    # Claude Opus 5.5
    "claude-opus-5-5": ModelPricing(
        input_per_million=Decimal("4.00"),
        output_per_million=Decimal("20.00"),
        cache_write_per_million=Decimal("5.00"),
        cache_read_per_million=Decimal("0.20"),
        cache_write_1h_per_million=Decimal("8.00"),
    ),
    # Claude Opus 5
    "claude-opus-5": ModelPricing(
        input_per_million=Decimal("5.00"),
        output_per_million=Decimal("25.00"),
        cache_write_per_million=Decimal("6.25"),
        cache_read_per_million=Decimal("0.50"),
        cache_write_1h_per_million=Decimal("10.00"),
    ),
    # Claude Opus 4.8
    "claude-opus-4-8": ModelPricing(
        input_per_million=Decimal("5.00"),
        output_per_million=Decimal("25.00"),
        cache_write_per_million=Decimal("6.25"),
        cache_read_per_million=Decimal("0.50"),
        cache_write_1h_per_million=Decimal("10.00"),
    ),
    # Claude Opus 4.7
    "claude-opus-4-7": ModelPricing(
        input_per_million=Decimal("5.00"),
        output_per_million=Decimal("25.00"),
        cache_write_per_million=Decimal("6.25"),
        cache_read_per_million=Decimal("0.50"),
        cache_write_1h_per_million=Decimal("10.00"),
    ),
    # Claude Opus 4.6
    "claude-opus-4-6": ModelPricing(
        input_per_million=Decimal("5.00"),
        output_per_million=Decimal("25.00"),
        cache_write_per_million=Decimal("6.25"),
        cache_read_per_million=Decimal("0.50"),
        cache_write_1h_per_million=Decimal("10.00"),
    ),
    # Claude Opus 4.5
    "claude-opus-4-5-20251101": ModelPricing(
        input_per_million=Decimal("5.00"),
        output_per_million=Decimal("25.00"),
        cache_write_per_million=Decimal("6.25"),
        cache_read_per_million=Decimal("0.50"),
        cache_write_1h_per_million=Decimal("10.00"),
    ),
    # Claude Sonnet 5.5
    "claude-sonnet-5-5": ModelPricing(
        input_per_million=Decimal("2.00"),
        output_per_million=Decimal("10.00"),
        cache_write_per_million=Decimal("2.50"),
        cache_read_per_million=Decimal("0.10"),
        cache_write_1h_per_million=Decimal("4.00"),
    ),
    # Claude Sonnet 5
    "claude-sonnet-5": ModelPricing(
        input_per_million=Decimal("2.00"),
        output_per_million=Decimal("10.00"),
        cache_write_per_million=Decimal("2.50"),
        cache_read_per_million=Decimal("0.20"),
        cache_write_1h_per_million=Decimal("4.00"),
    ),
    # Claude Sonnet 4.6
    "claude-sonnet-4-6": ModelPricing(
        input_per_million=Decimal("3.00"),
        output_per_million=Decimal("15.00"),
        cache_write_per_million=Decimal("3.75"),
        cache_read_per_million=Decimal("0.30"),
        cache_write_1h_per_million=Decimal("6.00"),
    ),
    # Claude Haiku 5.5
    "claude-haiku-5-5": ModelPricing(
        input_per_million=Decimal("0.10"),
        output_per_million=Decimal("0.50"),
        cache_write_per_million=Decimal("0.125"),
        cache_read_per_million=Decimal("0.01"),
        cache_write_1h_per_million=Decimal("0.20"),
        long_context_threshold=100_000,
        long_context=_HAIKU_5_5_LONG_CONTEXT,
    ),
    # Claude Haiku 4.5
    "claude-haiku-4-5-20251001": ModelPricing(
        input_per_million=Decimal("1.00"),
        output_per_million=Decimal("5.00"),
        cache_write_per_million=Decimal("1.25"),
        cache_read_per_million=Decimal("0.10"),
        cache_write_1h_per_million=Decimal("2.00"),
    ),
}

# Fallback for unknown models (uses Sonnet pricing as safe default)
_FALLBACK_MODEL = "claude-sonnet-4-6"


_DATE_SUFFIX = re.compile(r"[-@]\d{8}$")


def _strip_date_suffix(model: str) -> str:
    """Drop a trailing snapshot date (``-20251001`` or ``@20251001``)."""
    return _DATE_SUFFIX.sub("", model)


def _get_pricing(model: str, pricing_table: dict[str, ModelPricing]) -> ModelPricing:
    """Look up pricing for a model, falling back to Sonnet with a warning.

    Matching is exact first. If that fails, a trailing snapshot date is
    ignored on both sides, so ``claude-haiku-4-5`` finds the
    ``claude-haiku-4-5-20251001`` entry and vice versa. There is no prefix
    matching: ``claude-opus-5`` never matches ``claude-opus-5-5`` and a 5.x
    ID never matches a 4.x entry.
    """
    if model in pricing_table:
        return pricing_table[model]
    base = _strip_date_suffix(model)
    for key, rates in pricing_table.items():
        if _strip_date_suffix(key) == base:
            return rates
    logger.warning(
        "Unknown model '%s', using fallback pricing (%s)",
        model,
        _FALLBACK_MODEL,
    )
    return pricing_table.get(_FALLBACK_MODEL, DEFAULT_PRICING[_FALLBACK_MODEL])


def _cache_write_cost(usage: TokenUsage, pricing: ModelPricing) -> Decimal:
    """Cost of cache writes, splitting 1-hour writes out when priced."""
    total = usage.cache_creation_input_tokens
    if pricing.cache_write_1h_per_million is None or usage.ephemeral_1h_input_tokens <= 0:
        return Decimal(total) * pricing.cache_write_per_million / _MILLION
    one_hour = min(usage.ephemeral_1h_input_tokens, total)
    five_min = total - one_hour
    return (
        Decimal(five_min) * pricing.cache_write_per_million
        + Decimal(one_hour) * pricing.cache_write_1h_per_million
    ) / _MILLION


def calculate_cost(usage: TokenUsage, pricing: ModelPricing) -> CostBreakdown:
    """Calculate the cost breakdown for a single usage block.

    Args:
        usage: Token counts from an API call.
        pricing: Per-million-token rates for the model used.

    Returns:
        An itemized CostBreakdown with Decimal precision.
    """
    if pricing.long_context is not None and pricing.long_context_threshold is not None:
        prompt_tokens = (
            usage.input_tokens
            + usage.cache_creation_input_tokens
            + usage.cache_read_input_tokens
        )
        if prompt_tokens > pricing.long_context_threshold:
            pricing = pricing.long_context
    return CostBreakdown(
        input_cost=Decimal(usage.input_tokens) * pricing.input_per_million / _MILLION,
        output_cost=Decimal(usage.output_tokens) * pricing.output_per_million / _MILLION,
        cache_write_cost=_cache_write_cost(usage, pricing),
        cache_read_cost=(
            Decimal(usage.cache_read_input_tokens)
            * pricing.cache_read_per_million
            / _MILLION
        ),
    )


def calculate_session_cost(
    session: object,
    pricing_table: dict[str, ModelPricing] | None = None,
) -> SessionCost:
    """Calculate the total cost of a session across all model segments.

    Args:
        session: A Session or SessionData object with ``segments`` and
            ``subagent_results`` attributes.
        pricing_table: Model-to-pricing mapping. Defaults to DEFAULT_PRICING.

    Returns:
        A SessionCost with per-model breakdowns and subagent costs.
    """
    if pricing_table is None:
        pricing_table = DEFAULT_PRICING

    per_model: dict[str, CostBreakdown] = {}

    for segment in session.segments:  # type: ignore[attr-defined]
        pricing = _get_pricing(segment.model, pricing_table)
        segment_costs: list[CostBreakdown] = []
        for call in segment.calls:
            segment_costs.append(calculate_cost(call.usage, pricing))

        # Merge costs for same model across multiple segments
        merged = CostBreakdown(
            input_cost=sum((c.input_cost for c in segment_costs), Decimal("0")),
            output_cost=sum((c.output_cost for c in segment_costs), Decimal("0")),
            cache_write_cost=sum(
                (c.cache_write_cost for c in segment_costs), Decimal("0")
            ),
            cache_read_cost=sum(
                (c.cache_read_cost for c in segment_costs), Decimal("0")
            ),
        )

        if segment.model in per_model:
            existing = per_model[segment.model]
            per_model[segment.model] = CostBreakdown(
                input_cost=existing.input_cost + merged.input_cost,
                output_cost=existing.output_cost + merged.output_cost,
                cache_write_cost=existing.cache_write_cost + merged.cache_write_cost,
                cache_read_cost=existing.cache_read_cost + merged.cache_read_cost,
            )
        else:
            per_model[segment.model] = merged

    # Calculate subagent costs (use Sonnet pricing as approximation)
    subagent_total = Decimal("0")
    for sub in session.subagent_results:  # type: ignore[attr-defined]
        sub_pricing = _get_pricing(_FALLBACK_MODEL, pricing_table)
        sub_cost = calculate_cost(sub.usage, sub_pricing)
        subagent_total += sub_cost.total

    return SessionCost(per_model_costs=per_model, subagent_cost=subagent_total)
