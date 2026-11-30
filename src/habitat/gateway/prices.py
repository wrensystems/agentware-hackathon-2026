"""Model prices. Unknown models have no price and are refused: a price is never guessed."""
from __future__ import annotations

from habitat.contracts import ModelPrice, Usage

_PER = 1_000_000

_DEFAULT_SOURCE = "OpenAI official API pricing page (https://openai.com/api/pricing), as read on 2026-11-29"

# US dollars per 1M tokens: input, cached input, output.
_DEFAULT: dict[str, tuple[float, float, float]] = {
    "gpt-6.2-astra": (8.00, 0.40, 40.00),
    "gpt-6.2-sol": (2.00, 0.10, 10.00),
    "gpt-6.1-terra": (1.00, 0.05, 5.00),
    "gpt-6-luna": (0.10, 0.01, 0.50),
    "gpt-5.6-sol": (4.00, 0.40, 20.00),
    "gpt-5.6-terra": (2.00, 0.20, 12.00),
    "gpt-5.6-luna": (0.20, 0.02, 1.20),
    "gpt-5.4-mini": (0.75, 0.075, 4.50),
    "gpt-5-mini": (0.25, 0.025, 2.00),
}


class StaticPriceTable:
    """``PriceTable`` over a fixed mapping of model id to ``ModelPrice``."""

    def __init__(self, prices: dict[str, ModelPrice], *, source: str):
        self._prices = dict(prices)
        self.source = source

    def has(self, model: str) -> bool:
        return model in self._prices

    def price(self, model: str) -> ModelPrice:
        return self._prices[model]          # KeyError for unknown models, by design

    def cost(self, model: str, usage: Usage) -> float:
        p = self._prices[model]
        cached = max(0, min(usage.cached_input_tokens, usage.input_tokens))
        uncached = max(0, usage.input_tokens - cached)
        return (uncached * p.input + cached * p.cached_input + max(0, usage.output_tokens) * p.output) / _PER

    def worst_case(self, model: str, *, request_bytes: int, max_output_tokens: int) -> float:
        p = self._prices[model]
        return (max(0, request_bytes) * p.input + max(0, max_output_tokens) * p.output) / _PER


def default_prices() -> StaticPriceTable:
    return StaticPriceTable(
        {m: ModelPrice(input=i, cached_input=c, output=o) for m, (i, c, o) in _DEFAULT.items()},
        source=_DEFAULT_SOURCE,
    )
