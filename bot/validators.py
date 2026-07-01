"""
Input validation for order parameters.

Keeping validation separate from the CLI and the API client means the same
rules can be reused/tested independently, and the CLI layer stays thin.
"""

import re
from dataclasses import dataclass
from typing import Optional

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT"}
SYMBOL_PATTERN = re.compile(r"^[A-Z0-9]{5,20}$")


class ValidationError(Exception):
    """Raised when user-supplied order parameters fail validation."""


@dataclass
class OrderRequest:
    symbol: str
    side: str
    order_type: str
    quantity: float
    price: Optional[float] = None


def validate_order_request(
    symbol: str,
    side: str,
    order_type: str,
    quantity: float,
    price: Optional[float] = None,
) -> OrderRequest:
    """
    Validate raw CLI input and return a normalized OrderRequest.

    Raises:
        ValidationError: if any field is invalid.
    """
    if not symbol or not isinstance(symbol, str):
        raise ValidationError("Symbol is required (e.g. BTCUSDT).")
    symbol = symbol.strip().upper()
    if not SYMBOL_PATTERN.match(symbol):
        raise ValidationError(
            f"Invalid symbol format: '{symbol}'. Expected something like 'BTCUSDT'."
        )

    if not side or side.strip().upper() not in VALID_SIDES:
        raise ValidationError(f"Side must be one of {sorted(VALID_SIDES)}.")
    side = side.strip().upper()

    if not order_type or order_type.strip().upper() not in VALID_ORDER_TYPES:
        raise ValidationError(f"Order type must be one of {sorted(VALID_ORDER_TYPES)}.")
    order_type = order_type.strip().upper()

    try:
        quantity = float(quantity)
    except (TypeError, ValueError):
        raise ValidationError(f"Quantity must be numeric, got '{quantity}'.")
    if quantity <= 0:
        raise ValidationError("Quantity must be greater than 0.")

    normalized_price: Optional[float] = None
    if order_type == "LIMIT":
        if price is None:
            raise ValidationError("Price is required for LIMIT orders.")
        try:
            normalized_price = float(price)
        except (TypeError, ValueError):
            raise ValidationError(f"Price must be numeric, got '{price}'.")
        if normalized_price <= 0:
            raise ValidationError("Price must be greater than 0.")
    elif price is not None:
        # MARKET orders shouldn't be given a price; ignore/flag rather than fail silently
        raise ValidationError("Price should not be provided for MARKET orders.")

    return OrderRequest(
        symbol=symbol,
        side=side,
        order_type=order_type,
        quantity=quantity,
        price=normalized_price,
    )
