"""
Order placement logic: ties validated input to the API client and formats
results for display. Kept separate from the CLI so it can be reused (tests,
other front-ends) without argparse in the way.
"""

import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

from bot.client import BinanceFuturesTestnetClient, TradingBotClientError
from bot.validators import OrderRequest, ValidationError, validate_order_request

logger = logging.getLogger("trading_bot")


@dataclass
class OrderResult:
    success: bool
    request: OrderRequest
    raw_response: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None

    @property
    def order_id(self) -> Optional[Any]:
        return self.raw_response.get("orderId") if self.raw_response else None

    @property
    def status(self) -> Optional[str]:
        return self.raw_response.get("status") if self.raw_response else None

    @property
    def executed_qty(self) -> Optional[str]:
        return self.raw_response.get("executedQty") if self.raw_response else None

    @property
    def avg_price(self) -> Optional[str]:
        if not self.raw_response:
            return None
        avg = self.raw_response.get("avgPrice")
        return avg if (avg and avg != "0") else "\u2014"


def submit_order(
    client: BinanceFuturesTestnetClient,
    symbol: str,
    side: str,
    order_type: str,
    quantity: float,
    price: Optional[float] = None,
) -> OrderResult:
    """
    Validate input, submit the order, and return a structured OrderResult.
    Never raises: failures are captured in OrderResult.success/error_message
    so the CLI layer has one consistent shape to render.
    """
    try:
        order_req = validate_order_request(symbol, side, order_type, quantity, price)
    except ValidationError as exc:
        logger.warning("Validation failed: %s", exc)
        # Build a best-effort request object for display purposes even on failure
        fallback_req = OrderRequest(
            symbol=str(symbol).upper() if symbol else "",
            side=str(side).upper() if side else "",
            order_type=str(order_type).upper() if order_type else "",
            quantity=quantity if isinstance(quantity, (int, float)) else 0.0,
            price=price if isinstance(price, (int, float)) else None,
        )
        return OrderResult(success=False, request=fallback_req, error_message=str(exc))

    logger.info(
        "Placing %s %s order: %s %s @ %s",
        order_req.side,
        order_req.order_type,
        order_req.quantity,
        order_req.symbol,
        order_req.price if order_req.price else "MARKET",
    )

    try:
        response = client.place_order(
            symbol=order_req.symbol,
            side=order_req.side,
            order_type=order_req.order_type,
            quantity=order_req.quantity,
            price=order_req.price,
        )
        return OrderResult(success=True, request=order_req, raw_response=response)

    except TradingBotClientError as exc:
        logger.error("Order submission failed: %s", exc)
        return OrderResult(success=False, request=order_req, error_message=str(exc))
