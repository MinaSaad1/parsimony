# Changelog

## Unreleased

### Added

- **Claude 5 pricing.** Built-in prices for Claude Fable 5.2, Fable 5.1, Fable 5, Opus 5.5, Opus 5, Opus 4.8, Opus 4.7, Opus 4.5, Sonnet 5.5, Sonnet 5 and Haiku 5.5, alongside the existing Opus 4.6, Sonnet 4.6 and Haiku 4.5. Source: https://platform.claude.com/docs/en/about-claude/pricing (fetched 2026-12-19).
- **1-hour cache write rate** (`cache_write_1h_per_million`), used when the log splits out 1-hour cache writes.
- **Long-context tier** (`long_context_threshold`, `long_context`) for Claude Haiku 5.5, which charges more for prompts over 100,000 tokens.

### Fixed

- `--show-cost` no longer prices Claude 5 models at Sonnet 4.6 rates.
- Model lookup ignores a trailing snapshot date, so `claude-haiku-4-5` and `claude-haiku-4-5-20251001` share one entry. Matching is never by prefix.

## 0.3.2 (2026-03-26)

### Removed

- **Built-in tier presets** (`--tier pro|max5|max20`) removed. Anthropic's limits are compute-weighted, not raw token counts, so hardcoded presets were inaccurate. Set your own limits in `~/.parsimony/config.yaml` based on your actual usage page.

### Changed

- **Demo and dashboard SVGs** updated to show token-first output with generic project names and correct model share percentages

## 0.3.0 (2026-03-26)

Usage-first reframing. All output now leads with token usage; cost is opt-in via `--show-cost`.

### Features

- **Token-first presentation** across all tables, charts, dashboard, and diffs
- **`--show-cost` flag** to include API cost estimate columns (hidden by default)
- **Token budgets** with custom session and weekly limits in `~/.parsimony/config.yaml`
- **Usage gauges** showing progress bars against session peak and weekly token limits
- **Token-based filtering** with `--min-tokens` and `--max-tokens` flags
- **Token trend analysis** with `moving_average_tokens()` and `trend_direction_tokens()`
- **`DisplayConfig`** dataclass flows through all render functions to control cost visibility
- **`SessionRollup`** gains 7 new token aggregate fields (input/output/cache breakdown, averages, peak)
- **Dashboard gauge widgets** (`UsageGauge`, `SessionPeakGauge`) for live token limit tracking

### Breaking Changes

- Default output no longer shows cost columns (use `--show-cost` to restore)
- `CostHeader` widget renamed to `UsageHeader`
- CSS id `#cost-header` renamed to `#usage-header`

## 0.2.0 (2026-03-25)

### Features

- **Filtering** by model, tool, and cost ranges (`--model`, `--tool`, `--min-cost`, `--max-cost`)
- **Budget alerts** with daily, weekly, and monthly cost thresholds
- **Cost trends** with daily bars, 7-day moving averages, and direction detection
- **Session diff** for side-by-side comparison of two sessions
- **Live terminal dashboard** with auto-refreshing Textual TUI
- **MCP tool breakdown** showing per-server tool call counts

## 0.1.0 (2026-03-25)

Initial release.

### Features

- **Daily reports** with total cost, session count, and API call metrics
- **Per-model breakdown** showing tokens, cost, and share percentage
- **Tool usage tracking** with call counts and MCP vs built-in classification
- **Cache efficiency gauge** showing hit rate with visual progress bar
- **Session list** with time, duration, project, and model info
- **Session drill-down** with model segments, per-call token counts, and subagent details
- **Time range filtering**: today, yesterday, week, month, or custom month
- **Rankings**: top sessions, models, tools, and projects
- **Period comparison**: side-by-side weekly, monthly, or daily comparisons
- **Project filtering** with `--project` flag
- **Export** to JSON or CSV
- **SQLite caching** to avoid re-parsing unchanged session files
- **Custom pricing** via `~/.parsimony/pricing.yaml`
- Built-in pricing for Claude Opus 4.6, Sonnet 4.6, and Haiku 4.5
