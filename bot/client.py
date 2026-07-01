"""
Thin wrapper around the Binance Futures Testnet API.

Isolating all direct API/network calls here keeps the CLI and order-logic
layers free of any Binance-specific details, and makes this layer the single
place that needs to change if the underlying SDK or endpoint ever changes.
"""

import logging
from typing import Any, Dict, Optional

from binance import Client
from binance.exceptions import BinanceAPIException, BinanceOrderException
from requests.exceptions import RequestException

logger = logging.getLogger("trading_bot")


class TradingBotClientError(Exception):
    """Raised for any client-level failure (network, auth, or API error)."""


class BinanceFuturesTestnetClient:
    """
    Wraps python-binance's Client, pinned to the Futures Testnet endpoint,
    and exposes a small, purpose-built surface for this bot.
    """

    def __init__(self, api_key: str, api_secret: str):
        if not api_key or not api_secret:
            raise TradingBotClientError(
                "API key and secret are required. Set BINANCE_TESTNET_API_KEY "
                "and BINANCE_TESTNET_API_SECRET environment variables."
            )
        try:
            self._client = Client(api_key, api_secret, testnet=True)
        except Exception as exc:  # SDK init failures (rare, but be defensive)
            logger.error("Failed to initialize Binance client: %s", exc)
            raise TradingBotClientError(f"Failed to initialize client: {exc}") from exc

    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Place a MARKET or LIMIT order on Binance Futures Testnet.

        Returns:
            Raw order response dict from Binance.

        Raises:
            TradingBotClientError: on API errors or network failures.
        """
        params: Dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "quantity": quantity,
        }
        if order_type == "LIMIT":
            params["price"] = price
            params["timeInForce"] = "GTC"  # Good-Til-Canceled, standard default

        logger.info("Submitting order request: %s", params)

        try:
            response = self._client.futures_create_order(**params)
            logger.info("Order response: %s", response)
            return response

        except BinanceOrderException as exc:
            logger.error("Order rejected by Binance: %s", exc)
            raise TradingBotClientError(f"Order rejected: {exc}") from exc

        except BinanceAPIException as exc:
            logger.error("Binance API error: %s", exc)
            raise TradingBotClientError(f"API error ({exc.status_code}): {exc.message}") from exc

        except RequestException as exc:
            logger.error("Network error while contacting Binance: %s", exc)
            raise TradingBotClientError(f"Network error: {exc}") from exc

        except Exception as exc:  # catch-all so the CLI never sees a raw traceback
            logger.exception("Unexpected error placing order")
            raise TradingBotClientError(f"Unexpected error: {exc}") from exc


