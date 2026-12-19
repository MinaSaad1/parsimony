"""Tests for parsimony.models.cost."""

from __future__ import annotations

import logging
from decimal import Decimal
from pathlib import Path

import pytest

from parsimony.models.cost import (
    DEFAULT_PRICING,
    CostBreakdown,
    ModelPricing,
    _get_pricing,
    calculate_cost,
    calculate_session_cost,
)
from parsimony.parser.events import TokenUsage
from parsimony.parser.reader import read_events
from parsimony.parser.session_builder import build_session

FIXTURES = Path(__file__).parent.parent / "fixtures"


class TestCostBreakdown:
    def test_total(self) -> None:
        cb = CostBreakdown(
            input_cost=Decimal("1.00"),
            output_cost=Decimal("2.00"),
            cache_write_cost=Decimal("0.50"),
            cache_read_cost=Decimal("0.25"),
        )
        assert cb.total == Decimal("3.75")


class TestCalculateCost:
    def test_sonnet_pricing(self) -> None:
        usage = TokenUsage(
            input_tokens=1_000_000,
            output_tokens=1_000_000,
            cache_creation_input_tokens=1_000_000,
            cache_read_input_tokens=1_000_000,
        )
        pricing = DEFAULT_PRICING["claude-sonnet-4-6"]
        cost = calculate_cost(usage, pricing)

        assert cost.input_cost == Decimal("3.00")
        assert cost.output_cost == Decimal("15.00")
        assert cost.cache_write_cost == Decimal("3.75")
        assert cost.cache_read_cost == Decimal("0.30")
        assert cost.total == Decimal("22.05")

    def test_zero_tokens(self) -> None:
        usage = TokenUsage()
        pricing = DEFAULT_PRICING["claude-sonnet-4-6"]
        cost = calculate_cost(usage, pricing)

        assert cost.total == Decimal("0")

    def test_opus_more_expensive(self) -> None:
        usage = TokenUsage(input_tokens=1000, output_tokens=1000)
        sonnet_cost = calculate_cost(usage, DEFAULT_PRICING["claude-sonnet-4-6"])
        opus_cost = calculate_cost(usage, DEFAULT_PRICING["claude-opus-4-6"])

        assert opus_cost.total > sonnet_cost.total

    def test_decimal_precision(self) -> None:
        """Ensure small token counts don't lose precision."""
        usage = TokenUsage(input_tokens=1, output_tokens=1)
        pricing = DEFAULT_PRICING["claude-sonnet-4-6"]
        cost = calculate_cost(usage, pricing)

        # input: 1/1M * 3.00 = 0.000003
        # output: 1/1M * 15.00 = 0.000015
        assert cost.input_cost == Decimal("1") * Decimal("3.00") / Decimal("1000000")
        assert cost.total > Decimal("0")


class TestCalculateSessionCost:
    def test_simple_session(self) -> None:
        events = list(read_events(FIXTURES / "simple_session.jsonl"))
        data = build_session("test", events)
        cost = calculate_session_cost(data)

        assert cost.total > Decimal("0")
        assert "claude-sonnet-4-6" in cost.per_model_costs

    def test_multi_model_session(self) -> None:
        events = list(read_events(FIXTURES / "multi_model_session.jsonl"))
        data = build_session("test", events)
        cost = calculate_session_cost(data)

        assert "claude-sonnet-4-6" in cost.per_model_costs
        assert "claude-opus-4-6" in cost.per_model_costs
        assert "claude-haiku-4-5-20251001" in cost.per_model_costs
        assert cost.total > Decimal("0")

    def test_subagent_cost_included(self) -> None:
        events = list(read_events(FIXTURES / "subagent_session.jsonl"))
        data = build_session("test", events)
        cost = calculate_session_cost(data)

        assert cost.subagent_cost > Decimal("0")
        assert cost.total > cost.subagent_cost  # session also has direct costs

    def test_empty_session(self) -> None:
        data = build_session("empty", [])
        cost = calculate_session_cost(data)

        assert cost.total == Decimal("0")
        assert cost.subagent_cost == Decimal("0")


# ---------------------------------------------------------------------------
# Claude 5 generation pricing
# Source: https://platform.claude.com/docs/en/about-claude/pricing (2026-12-19)
# ---------------------------------------------------------------------------

# model id -> (input, output, 5m cache write, 1h cache write, cache read)
_EXPECTED: dict[str, tuple[str, str, str, str, str]] = {
    "claude-fable-5-2": ("8", "40", "10", "16", "0.20"),
    "claude-fable-5-1": ("10", "50", "12.50", "20", "0.25"),
    "claude-fable-5": ("10", "50", "12.50", "20", "1"),
    "claude-opus-5-5": ("4", "20", "5", "8", "0.20"),
    "claude-opus-5": ("5", "25", "6.25", "10", "0.50"),
    "claude-opus-4-8": ("5", "25", "6.25", "10", "0.50"),
    "claude-opus-4-7": ("5", "25", "6.25", "10", "0.50"),
    "claude-opus-4-6": ("5", "25", "6.25", "10", "0.50"),
    "claude-opus-4-5-20251101": ("5", "25", "6.25", "10", "0.50"),
    "claude-sonnet-5-5": ("2", "10", "2.50", "4", "0.10"),
    "claude-sonnet-5": ("2", "10", "2.50", "4", "0.20"),
    "claude-sonnet-4-6": ("3", "15", "3.75", "6", "0.30"),
    "claude-haiku-5-5": ("0.10", "0.50", "0.125", "0.20", "0.01"),
    "claude-haiku-4-5-20251001": ("1", "5", "1.25", "2", "0.10"),
}


class TestDefaultPricingTable:
    @pytest.mark.parametrize("model", sorted(_EXPECTED))
    def test_rates_match_published_prices(self, model: str) -> None:
        i, o, w5, w1, r = (Decimal(v) for v in _EXPECTED[model])
        p = DEFAULT_PRICING[model]
        assert p.input_per_million == i
        assert p.output_per_million == o
        assert p.cache_write_per_million == w5
        assert p.cache_write_1h_per_million == w1
        assert p.cache_read_per_million == r

    def test_table_has_exactly_expected_models(self) -> None:
        assert set(DEFAULT_PRICING) == set(_EXPECTED)

    def test_opus_5_5_one_million_each(self) -> None:
        usage = TokenUsage(
            input_tokens=1_000_000,
            output_tokens=1_000_000,
            cache_creation_input_tokens=1_000_000,
            cache_read_input_tokens=1_000_000,
        )
        cost = calculate_cost(usage, DEFAULT_PRICING["claude-opus-5-5"])
        assert cost.total == Decimal("29.20")  # 4 + 20 + 5 + 0.20


class TestModelMatching:
    @pytest.mark.parametrize(
        "model",
        ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2"],
    )
    def test_current_ids_match_exactly(self, model: str) -> None:
        assert _get_pricing(model, DEFAULT_PRICING) is DEFAULT_PRICING[model]

    def test_alias_without_date_finds_dated_entry(self) -> None:
        assert (
            _get_pricing("claude-haiku-4-5", DEFAULT_PRICING)
            is DEFAULT_PRICING["claude-haiku-4-5-20251001"]
        )
        assert (
            _get_pricing("claude-opus-4-5", DEFAULT_PRICING)
            is DEFAULT_PRICING["claude-opus-4-5-20251101"]
        )

    def test_dated_id_finds_dateless_entry(self) -> None:
        table = {"claude-opus-5-5": DEFAULT_PRICING["claude-opus-5-5"]}
        assert _get_pricing("claude-opus-5-5-20270101", table) is table["claude-opus-5-5"]

    def test_google_style_date_suffix(self) -> None:
        assert (
            _get_pricing("claude-haiku-4-5@20251001", DEFAULT_PRICING)
            is DEFAULT_PRICING["claude-haiku-4-5-20251001"]
        )

    def test_no_prefix_match_between_generations(self) -> None:
        # Opus 5 and Opus 5.5 have different prices and must not cross-match.
        assert _get_pricing("claude-opus-5", DEFAULT_PRICING) is DEFAULT_PRICING["claude-opus-5"]
        assert (
            _get_pricing("claude-opus-5-5", DEFAULT_PRICING)
            is DEFAULT_PRICING["claude-opus-5-5"]
        )

    def test_5x_id_never_falls_into_4x_entry(self, caplog: pytest.LogCaptureFixture) -> None:
        table = {
            "claude-opus-4-6": DEFAULT_PRICING["claude-opus-4-6"],
            "claude-sonnet-4-6": DEFAULT_PRICING["claude-sonnet-4-6"],
        }
        with caplog.at_level(logging.WARNING):
            got = _get_pricing("claude-opus-5-5", table)
        # Unknown in this table, so it uses the Sonnet fallback, not Opus 4.6.
        assert got is table["claude-sonnet-4-6"]
        assert "Unknown model" in caplog.text

    def test_unknown_model_still_falls_back(self) -> None:
        assert (
            _get_pricing("claude-unknown-9", DEFAULT_PRICING)
            is DEFAULT_PRICING["claude-sonnet-4-6"]
        )


class TestOneHourCacheWrites:
    def test_one_hour_tokens_billed_at_1h_rate(self) -> None:
        usage = TokenUsage(
            cache_creation_input_tokens=1_000_000,
            ephemeral_5m_input_tokens=400_000,
            ephemeral_1h_input_tokens=600_000,
        )
        cost = calculate_cost(usage, DEFAULT_PRICING["claude-opus-5-5"])
        # 0.4M * $5 + 0.6M * $8
        assert cost.cache_write_cost == Decimal("6.8")

    def test_without_1h_rate_uses_5m_rate(self) -> None:
        pricing = ModelPricing(
            input_per_million=Decimal("1"),
            output_per_million=Decimal("1"),
            cache_write_per_million=Decimal("2"),
            cache_read_per_million=Decimal("1"),
        )
        usage = TokenUsage(
            cache_creation_input_tokens=1_000_000,
            ephemeral_1h_input_tokens=1_000_000,
        )
        assert calculate_cost(usage, pricing).cache_write_cost == Decimal("2")

    def test_1h_tokens_capped_at_total_cache_writes(self) -> None:
        usage = TokenUsage(
            cache_creation_input_tokens=1_000_000,
            ephemeral_1h_input_tokens=5_000_000,
        )
        cost = calculate_cost(usage, DEFAULT_PRICING["claude-sonnet-5-5"])
        assert cost.cache_write_cost == Decimal("4")


class TestHaiku55LongContext:
    def test_short_prompt_uses_base_rates(self) -> None:
        usage = TokenUsage(input_tokens=100_000, output_tokens=1_000_000)
        cost = calculate_cost(usage, DEFAULT_PRICING["claude-haiku-5-5"])
        assert cost.input_cost == Decimal("0.01")
        assert cost.output_cost == Decimal("0.5")

    def test_long_prompt_uses_higher_rates(self) -> None:
        # Cache reads count toward prompt length.
        usage = TokenUsage(
            input_tokens=50_000,
            cache_read_input_tokens=50_001,
            output_tokens=1_000_000,
        )
        cost = calculate_cost(usage, DEFAULT_PRICING["claude-haiku-5-5"])
        assert cost.input_cost == Decimal("0.025")  # 50k * $0.50
        assert cost.cache_read_cost == Decimal("0.00250005")  # 50,001 * $0.05
        assert cost.output_cost == Decimal("2.5")
