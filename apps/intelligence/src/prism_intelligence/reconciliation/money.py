"""Currency-safe decimal helpers."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

CURRENCY_SCALE = {
    "USD": 2,
    "EUR": 2,
    "GBP": 2,
    "JPY": 0,
}


def quantize_money(amount: Decimal | str | float, currency: str = "USD") -> Decimal:
    dec = amount if isinstance(amount, Decimal) else Decimal(str(amount))
    places = CURRENCY_SCALE.get(currency.upper(), 2)
    return dec.quantize(Decimal(10) ** -places, rounding=ROUND_HALF_UP)


def money_delta(a: Decimal, b: Decimal, currency: str = "USD") -> Decimal:
    return quantize_money(a - b, currency)