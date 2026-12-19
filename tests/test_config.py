"""Tests for parsimony.config."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from parsimony.config import load_pricing


class TestLoadPricing:
    def test_loads_bundled_pricing(self) -> None:
        pricing = load_pricing()
        assert "claude-sonnet-4-6" in pricing
        assert "claude-opus-4-6" in pricing
        assert "claude-haiku-4-5-20251001" in pricing

    def test_sonnet_rates(self) -> None:
        pricing = load_pricing()
        sonnet = pricing["claude-sonnet-4-6"]
        assert sonnet.input_per_million == Decimal("3.00")
        assert sonnet.output_per_million == Decimal("15.00")

    def test_explicit_path(self, tmp_path: Path) -> None:
        yaml_content = """
models:
  test-model:
    input_per_million: 1.00
    output_per_million: 2.00
    cache_write_per_million: 0.50
    cache_read_per_million: 0.10
"""
        pricing_file = tmp_path / "pricing.yaml"
        pricing_file.write_text(yaml_content)

        pricing = load_pricing(pricing_file)
        assert "test-model" in pricing
        assert pricing["test-model"].input_per_million == Decimal("1.00")

    def test_missing_file_uses_defaults(self, tmp_path: Path) -> None:
        missing = tmp_path / "nonexistent.yaml"
        pricing = load_pricing(missing)
        # Should fall back to bundled or defaults
        assert len(pricing) > 0

    def test_empty_yaml_uses_defaults(self, tmp_path: Path) -> None:
        empty_file = tmp_path / "empty.yaml"
        empty_file.write_text("")
        pricing = load_pricing(empty_file)
        assert len(pricing) > 0

    def test_bundled_yaml_matches_built_in_defaults(self) -> None:
        from parsimony.config import _bundled_pricing_path, _parse_pricing_yaml
        from parsimony.models.cost import DEFAULT_PRICING

        assert _parse_pricing_yaml(_bundled_pricing_path()) == DEFAULT_PRICING

    def test_bundled_has_claude_5_models(self) -> None:
        pricing = load_pricing()
        for model in (
            "claude-opus-5-5",
            "claude-sonnet-5-5",
            "claude-haiku-5-5",
            "claude-fable-5-2",
        ):
            assert model in pricing

    def test_optional_1h_and_long_context_fields(self, tmp_path: Path) -> None:
        yaml_content = """
models:
  tiered-model:
    input_per_million: 1.00
    output_per_million: 2.00
    cache_write_per_million: 1.25
    cache_write_1h_per_million: 2.00
    cache_read_per_million: 0.10
    long_context_threshold: 1000
    long_context:
      input_per_million: 5.00
      output_per_million: 10.00
      cache_write_per_million: 6.25
      cache_read_per_million: 0.50
  flat-model:
    input_per_million: 1.00
    output_per_million: 2.00
    cache_write_per_million: 1.25
    cache_read_per_million: 0.10
"""
        pricing_file = tmp_path / "pricing.yaml"
        pricing_file.write_text(yaml_content)
        pricing = load_pricing(pricing_file)

        tiered = pricing["tiered-model"]
        assert tiered.cache_write_1h_per_million == Decimal("2.00")
        assert tiered.long_context_threshold == 1000
        assert tiered.long_context is not None
        assert tiered.long_context.input_per_million == Decimal("5.00")
        assert tiered.long_context.cache_write_1h_per_million is None

        flat = pricing["flat-model"]
        assert flat.cache_write_1h_per_million is None
        assert flat.long_context is None
        assert flat.long_context_threshold is None

    def test_long_context_without_threshold_is_ignored(self, tmp_path: Path) -> None:
        yaml_content = """
models:
  m:
    input_per_million: 1.00
    output_per_million: 2.00
    cache_write_per_million: 1.25
    cache_read_per_million: 0.10
    long_context:
      input_per_million: 5.00
"""
        pricing_file = tmp_path / "pricing.yaml"
        pricing_file.write_text(yaml_content)
        m = load_pricing(pricing_file)["m"]
        assert m.long_context is None
        assert m.long_context_threshold is None
