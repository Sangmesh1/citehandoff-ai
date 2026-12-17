"""Local monthly list prices in whole currency units. No billing or exchange-rate service."""

from typing import Literal

Region = Literal["IN", "US", "GB", "EU"]
Plan = Literal["free", "starter", "pro"]
Currency = Literal["INR", "USD", "GBP", "EUR"]

PRICES = {
    "IN": ("INR", "₹", 1499, 4999),
    "US": ("USD", "$", 29, 99),
    "GB": ("GBP", "£", 24, 79),
    "EU": ("EUR", "€", 29, 89),
}


def pricing(region: Region = "IN") -> dict:
    currency, symbol, starter, pro = PRICES[region]
    return {
        "region": region,
        "currency": currency,
        "symbol": symbol,
        "plans": [
            {"id": "free", "name": "Free Pilot", "monthly_price": 0},
            {"id": "starter", "name": "Starter Growth", "monthly_price": starter},
            {"id": "pro", "name": "Pro Scale", "monthly_price": pro},
        ],
    }
