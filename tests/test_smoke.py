"""Smoke tests: validates all scenarios end-to-end."""

from unittest.mock import MagicMock, patch

import pytest

from bot.client import BinanceFuturesTestnetClient, TradingBotClientError
from bot.orders import OrderResult, submit_order
from bot.validators import OrderRequest, ValidationError, validate_order_request


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _mock_response(**overrides) -> dict:
    """Build a realistic Binance futures order response."""
    resp = {
        "orderId": 12345678,
        "symbol": "BTCUSDT",
        "status": "FILLED",
        "executedQty": "0.010",
        "avgPrice": "65000.10",
        "cumQuote": "650.00",
        "origQty": "0.010",
        "type": "MARKET",
        "side": "BUY",
    }
    resp.update(overrides)
    return resp


# ===================================================================
# 1. Validation — all edge cases (no network)
# ===================================================================

class TestValidateOrderRequest:
    def test_valid_market_buy(self):
        req = validate_order_request("BTCUSDT", "BUY", "MARKET", 0.01)
        assert req.symbol == "BTCUSDT"
        assert req.side == "BUY"
        assert req.order_type == "MARKET"
        assert req.quantity == 0.01
        assert req.price is None

    def test_valid_market_sell(self):
        req = validate_order_request("ETHUSDT", "SELL", "market", 0.1)
        assert req.symbol == "ETHUSDT"
        assert req.side == "SELL"
        assert req.order_type == "MARKET"

    def test_valid_limit_buy(self):
        req = validate_order_request("BTCUSDT", "BUY", "LIMIT", 0.01, 60000)
        assert req.order_type == "LIMIT"
        assert req.price == 60000.0

    def test_valid_limit_sell(self):
        req = validate_order_request("BNBUSDT", "SELL", "limit", 0.5, 550.0)
        assert req.symbol == "BNBUSDT"
        assert req.side == "SELL"
        assert req.order_type == "LIMIT"
        assert req.price == 550.0

    def test_symbol_normalized_to_uppercase(self):
        req = validate_order_request("btcusdt", "BUY", "MARKET", 0.01)
        assert req.symbol == "BTCUSDT"

    def test_side_normalized_to_uppercase(self):
        req = validate_order_request("BTCUSDT", "buy", "MARKET", 0.01)
        assert req.side == "BUY"

    def test_long_symbol_accepted(self):
        req = validate_order_request("1000SHIBUSDT", "BUY", "MARKET", 1000)
        assert req.symbol == "1000SHIBUSDT"

    # --- Negative ---

    def test_empty_symbol(self):
        with pytest.raises(ValidationError, match="Symbol is required"):
            validate_order_request("", "BUY", "MARKET", 0.01)

    def test_invalid_symbol_special_chars(self):
        with pytest.raises(ValidationError, match="Invalid symbol format"):
            validate_order_request("BTC@USDT", "BUY", "MARKET", 0.01)

    def test_invalid_side(self):
        with pytest.raises(ValidationError, match="Side must be one of"):
            validate_order_request("BTCUSDT", "HOLD", "MARKET", 0.01)

    def test_invalid_order_type(self):
        with pytest.raises(ValidationError, match="Order type must be one of"):
            validate_order_request("BTCUSDT", "BUY", "STOP", 0.01)

    def test_quantity_zero(self):
        with pytest.raises(ValidationError, match="greater than 0"):
            validate_order_request("BTCUSDT", "BUY", "MARKET", 0)

    def test_quantity_negative(self):
        with pytest.raises(ValidationError, match="greater than 0"):
            validate_order_request("BTCUSDT", "BUY", "MARKET", -1)

    def test_quantity_non_numeric(self):
        with pytest.raises(ValidationError, match="Quantity must be numeric"):
            validate_order_request("BTCUSDT", "BUY", "MARKET", "abc")

    def test_limit_missing_price(self):
        with pytest.raises(ValidationError, match="Price is required for LIMIT"):
            validate_order_request("BTCUSDT", "BUY", "LIMIT", 0.01)

    def test_limit_price_zero(self):
        with pytest.raises(ValidationError, match="greater than 0"):
            validate_order_request("BTCUSDT", "BUY", "LIMIT", 0.01, 0)

    def test_market_with_price(self):
        with pytest.raises(ValidationError, match="Price should not be provided for MARKET"):
            validate_order_request("BTCUSDT", "BUY", "MARKET", 0.01, 60000)


# ===================================================================
# 2. OrderResult property rendering (no network)
# ===================================================================

class TestOrderResult:
    def test_order_id(self):
        r = OrderResult(success=True, request=MagicMock(), raw_response=_mock_response())
        assert r.order_id == 12345678

    def test_status_filled(self):
        r = OrderResult(success=True, request=MagicMock(), raw_response=_mock_response(status="FILLED"))
        assert r.status == "FILLED"

    def test_status_new(self):
        r = OrderResult(success=True, request=MagicMock(), raw_response=_mock_response(status="NEW"))
        assert r.status == "NEW"

    def test_executed_qty(self):
        r = OrderResult(success=True, request=MagicMock(), raw_response=_mock_response(executedQty="0.010"))
        assert r.executed_qty == "0.010"

    def test_avg_price_normal(self):
        r = OrderResult(success=True, request=MagicMock(), raw_response=_mock_response(avgPrice="65000.10"))
        assert r.avg_price == "65000.10"

    def test_avg_price_zero_shows_dash(self):
        """Fix #5: unfilled LIMIT order shows em dash, not the limit price."""
        r = OrderResult(success=True, request=MagicMock(), raw_response=_mock_response(avgPrice="0"))
        assert r.avg_price == "\u2014"

    def test_avg_price_none_when_no_response(self):
        r = OrderResult(success=True, request=MagicMock(), raw_response=None)
        assert r.avg_price is None

    def test_all_properties_none_without_response(self):
        r = OrderResult(success=False, request=MagicMock())
        assert r.order_id is None
        assert r.status is None
        assert r.executed_qty is None
        assert r.avg_price is None

    def test_no_error_on_success(self):
        r = OrderResult(success=True, request=MagicMock(), raw_response=_mock_response())
        assert r.error_message is None

    def test_error_message_on_failure(self):
        r = OrderResult(success=False, request=MagicMock(), error_message="API error")
        assert r.error_message == "API error"


# ===================================================================
# 3. submit_order end-to-end (mocked API)
# ===================================================================

class TestSubmitOrder:
    def test_market_order_success(self):
        client = MagicMock(spec=BinanceFuturesTestnetClient)
        client.place_order.return_value = _mock_response()

        result = submit_order(client, "BTCUSDT", "BUY", "MARKET", 0.01)

        assert result.success is True
        assert result.order_id == 12345678
        assert result.status == "FILLED"
        assert result.avg_price == "65000.10"
        client.place_order.assert_called_once()

    def test_limit_order_success(self):
        client = MagicMock(spec=BinanceFuturesTestnetClient)
        client.place_order.return_value = _mock_response(
            type="LIMIT", status="NEW", avgPrice="0"
        )

        result = submit_order(client, "BTCUSDT", "SELL", "LIMIT", 0.01, 65000)

        assert result.success is True
        assert result.status == "NEW"
        assert result.avg_price == "\u2014"
        client.place_order.assert_called_once()

    def test_validation_failure_returns_failure_result(self):
        client = MagicMock(spec=BinanceFuturesTestnetClient)

        result = submit_order(client, "", "BUY", "MARKET", 0.01)

        assert result.success is False
        assert "Symbol is required" in result.error_message
        client.place_order.assert_not_called()

    def test_api_error_returns_failure_result(self):
        client = MagicMock(spec=BinanceFuturesTestnetClient)
        client.place_order.side_effect = TradingBotClientError("Order rejected")

        result = submit_order(client, "BTCUSDT", "BUY", "MARKET", 0.01)

        assert result.success is False
        assert "Order rejected" in result.error_message

    def test_market_and_limit_both_work(self):
        """Smoke: two sequential orders (one MARKET, one LIMIT)."""
        client = MagicMock(spec=BinanceFuturesTestnetClient)
        client.place_order.side_effect = [
            _mock_response(status="FILLED", avgPrice="65000.00"),
            _mock_response(type="LIMIT", status="NEW", avgPrice="0", orderId=999999),
        ]

        market = submit_order(client, "BTCUSDT", "BUY", "MARKET", 0.01)
        limit = submit_order(client, "ETHUSDT", "SELL", "LIMIT", 0.1, 3000)

        assert market.success is True
        assert market.status == "FILLED"
        assert limit.success is True
        assert limit.status == "NEW"
        assert limit.avg_price == "\u2014"
        assert client.place_order.call_count == 2

    def test_all_sides_and_types_accept_valid_input(self):
        """Verify all four combos of BUY/SELL x MARKET/LIMIT pass validation."""
        client = MagicMock(spec=BinanceFuturesTestnetClient)
        client.place_order.return_value = _mock_response()

        for side, order_type, price in [
            ("BUY", "MARKET", None),
            ("SELL", "MARKET", None),
            ("BUY", "LIMIT", 60000),
            ("SELL", "LIMIT", 60000),
        ]:
            args = dict(client=client, symbol="BTCUSDT", side=side,
                        order_type=order_type, quantity=0.01)
            if price is not None:
                args["price"] = price
            result = submit_order(**args)
            assert result.success is True, f"Failed for {side} {order_type}"


# ===================================================================
# 4. Client initialization
# ===================================================================

class TestClientInit:
    def test_missing_api_key_raises_error(self):
        with pytest.raises(TradingBotClientError, match="API key and secret are required"):
            BinanceFuturesTestnetClient("", "secret123")

    def test_missing_api_secret_raises_error(self):
        with pytest.raises(TradingBotClientError, match="API key and secret are required"):
            BinanceFuturesTestnetClient("key123", "")

    @patch("bot.client.Client")
    def test_valid_credentials_initializes_client(self, mock_binance_client):
        client = BinanceFuturesTestnetClient("key123", "secret123")
        mock_binance_client.assert_called_once_with("key123", "secret123", testnet=True)
        assert client._client is not None

    @patch("bot.client.Client")
    def test_place_order_forwards_to_sdk(self, mock_binance_client):
        mock_instance = MagicMock()
        mock_instance.futures_create_order.return_value = {"orderId": 1}
        mock_binance_client.return_value = mock_instance

        client = BinanceFuturesTestnetClient("key", "secret")
        resp = client.place_order("BTCUSDT", "BUY", "MARKET", 0.01)

        assert resp == {"orderId": 1}
        mock_instance.futures_create_order.assert_called_once_with(
            symbol="BTCUSDT", side="BUY", type="MARKET", quantity=0.01
        )

    @patch("bot.client.Client")
    def test_place_limit_order_includes_time_in_force(self, mock_binance_client):
        mock_instance = MagicMock()
        mock_instance.futures_create_order.return_value = {"orderId": 2}
        mock_binance_client.return_value = mock_instance

        client = BinanceFuturesTestnetClient("key", "secret")
        client.place_order("BTCUSDT", "SELL", "LIMIT", 0.01, price=65000)

        mock_instance.futures_create_order.assert_called_once_with(
            symbol="BTCUSDT", side="SELL", type="LIMIT",
            quantity=0.01, price=65000, timeInForce="GTC"
        )


# ===================================================================
# 5. CLI argument parsing (no network)
# ===================================================================

class TestCLIArgumentParsing:
    def _parse(self, args: list):
        """Parse with build_parser and return the namespace."""
        from cli import build_parser
        return build_parser().parse_args(args)

    def test_no_args_provided(self):
        ns = self._parse([])
        assert ns.symbol is None
        assert ns.side is None
        assert ns.order_type is None
        assert ns.quantity is None
        assert ns.menu is False

    def test_menu_flag(self):
        ns = self._parse(["--menu"])
        assert ns.menu is True

    def test_all_market_args(self):
        ns = self._parse(["--symbol", "BTCUSDT", "--side", "BUY",
                          "--type", "MARKET", "--quantity", "0.01"])
        assert ns.symbol == "BTCUSDT"
        assert ns.side == "BUY"
        assert ns.order_type == "MARKET"
        assert ns.quantity == 0.01
        assert ns.price is None

    def test_all_limit_args(self):
        ns = self._parse(["--symbol", "ETHUSDT", "--side", "SELL",
                          "--type", "LIMIT", "--quantity", "0.1",
                          "--price", "3000"])
        assert ns.symbol == "ETHUSDT"
        assert ns.side == "SELL"
        assert ns.order_type == "LIMIT"
        assert ns.quantity == 0.1
        assert ns.price == 3000.0

    def test_default_log_level(self):
        ns = self._parse([])
        assert ns.log_level == "INFO"

    def test_custom_log_level(self):
        ns = self._parse(["--log-level", "DEBUG"])
        assert ns.log_level == "DEBUG"

    @patch("cli.BinanceFuturesTestnetClient")
    @patch("cli.setup_logging")
    @patch("cli.load_dotenv")
    def test_main_returns_0_on_success(self, mock_dotenv, mock_logging, mock_client_cls, monkeypatch):
        """Smoke: main() exit code is 0 on successful order."""
        import sys
        import cli
        monkeypatch.setattr(sys, "argv", ["cli.py", "--symbol", "BTCUSDT",
                                          "--side", "BUY", "--type", "MARKET",
                                          "--quantity", "0.01"])
        mock_client_cls.return_value.place_order.return_value = _mock_response()
        rc = cli.main()
        assert rc == 0

    @patch("cli.BinanceFuturesTestnetClient")
    @patch("cli.setup_logging")
    def test_main_starts_menu_when_no_args(self, mock_logging, mock_client_cls, monkeypatch):
        """Smoke: main() returns 0 when launching interactive menu."""
        import sys
        from unittest.mock import patch as _patch
        import cli
        monkeypatch.setattr(sys, "argv", ["cli.py"])
        with _patch("cli.interactive_menu"):
            rc = cli.main()
        assert rc == 0
