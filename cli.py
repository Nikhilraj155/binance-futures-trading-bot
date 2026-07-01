#!/usr/bin/env python3
"""
CLI entry point for the Simplified Trading Bot (Binance Futures Testnet).

Usage (argparse):
    python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01
    python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 60000

Usage (interactive menu):
    python cli.py --menu
    python cli.py          # (same thing, no args → menu)
"""

import argparse
import os
import sys

from dotenv import load_dotenv

from bot.client import BinanceFuturesTestnetClient, TradingBotClientError
from bot.logging_config import setup_logging
from bot.orders import submit_order


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading-bot",
        description="Place MARKET or LIMIT orders on Binance Futures Testnet (USDT-M).",
    )
    parser.add_argument("--symbol", help="Trading pair symbol, e.g. BTCUSDT")
    parser.add_argument(
        "--side", choices=["BUY", "SELL", "buy", "sell"], help="Order side"
    )
    parser.add_argument(
        "--type", dest="order_type",
        choices=["MARKET", "LIMIT", "market", "limit"],
        help="Order type"
    )
    parser.add_argument("--quantity", type=float, help="Order quantity")
    parser.add_argument("--price", type=float, default=None, help="Limit price (required for LIMIT)")
    parser.add_argument(
        "--menu", action="store_true", help="Launch interactive menu"
    )
    parser.add_argument(
        "--log-level", default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Console log verbosity",
    )
    return parser


def print_summary(result) -> None:
    req = result.request
    print("\n--- Order Request Summary ---")
    print(f"  Symbol:   {req.symbol}")
    print(f"  Side:     {req.side}")
    print(f"  Type:     {req.order_type}")
    print(f"  Quantity: {req.quantity}")
    if req.price is not None:
        print(f"  Price:    {req.price}")

    if result.success:
        print("\n--- Order Response ---")
        print(f"  Order ID:      {result.order_id}")
        print(f"  Status:        {result.status}")
        print(f"  Executed Qty:  {result.executed_qty}")
        print(f"  Avg Price:     {result.avg_price}")
        print("\n[SUCCESS] Order placed successfully.\n")
    else:
        print("\n[FAILURE] Order was not placed.")
        print(f"  Reason: {result.error_message}\n")


def interactive_menu(client, logger) -> None:
    print("=" * 50)
    print("   TRADING BOT - Binance Futures Testnet")
    print("=" * 50)

    while True:
        print("\n--- New Order ---")

        # Symbol
        print("\nSelect symbol:")
        print("  1. BTCUSDT")
        print("  2. ETHUSDT")
        print("  3. BNBUSDT")
        print("  4. Other (type manually)")
        sym_choice = input("Enter choice [1-4]: ").strip()
        if sym_choice == "1":
            symbol = "BTCUSDT"
        elif sym_choice == "2":
            symbol = "ETHUSDT"
        elif sym_choice == "3":
            symbol = "BNBUSDT"
        elif sym_choice == "4":
            symbol = input("Enter symbol (e.g. BTCUSDT): ").strip().upper()
        else:
            print("[ERROR] Invalid choice, defaulting to BTCUSDT")
            symbol = "BTCUSDT"

        # Side
        print("\nSelect side:")
        print("  1. BUY")
        print("  2. SELL")
        side_choice = input("Enter choice [1-2]: ").strip()
        side = "BUY" if side_choice == "1" else "SELL" if side_choice == "2" else None
        if side is None:
            print("[ERROR] Invalid choice, defaulting to BUY")
            side = "BUY"

        # Order type
        print("\nSelect order type:")
        print("  1. MARKET")
        print("  2. LIMIT")
        type_choice = input("Enter choice [1-2]: ").strip()
        order_type = "MARKET" if type_choice == "1" else "LIMIT" if type_choice == "2" else None
        if order_type is None:
            print("[ERROR] Invalid choice, defaulting to MARKET")
            order_type = "MARKET"

        # Quantity
        while True:
            qty_str = input("\nEnter quantity: ").strip()
            try:
                quantity = float(qty_str)
                if quantity <= 0:
                    print("[ERROR] Quantity must be greater than 0.")
                    continue
                break
            except ValueError:
                print("[ERROR] Invalid number. Try again.")

        # Price (LIMIT only)
        price = None
        if order_type == "LIMIT":
            while True:
                price_str = input("Enter limit price: ").strip()
                try:
                    price = float(price_str)
                    if price <= 0:
                        print("[ERROR] Price must be greater than 0.")
                        continue
                    break
                except ValueError:
                    print("[ERROR] Invalid number. Try again.")

        # Confirm
        print("\n" + "-" * 40)
        print("ORDER SUMMARY")
        print("-" * 40)
        print(f"  Symbol:   {symbol}")
        print(f"  Side:     {side}")
        print(f"  Type:     {order_type}")
        print(f"  Quantity: {quantity}")
        if price is not None:
            print(f"  Price:    {price}")
        print("-" * 40)
        confirm = input("Place this order? [Y/n]: ").strip().lower()
        if confirm == "n":
            print("[CANCELLED] Order cancelled.")
            again = input("\nPlace another order? [Y/n]: ").strip().lower()
            if again == "n":
                break
            continue

        # Submit
        result = submit_order(
            client=client, symbol=symbol, side=side,
            order_type=order_type, quantity=quantity, price=price,
        )
        print_summary(result)

        again = input("Place another order? [Y/n]: ").strip().lower()
        if again == "n":
            break

    print("\nGoodbye!\n")


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    logger = setup_logging(args.log_level)

    load_dotenv()
    api_key = os.environ.get("BINANCE_TESTNET_API_KEY", "")
    api_secret = os.environ.get("BINANCE_TESTNET_API_SECRET", "")

    try:
        client = BinanceFuturesTestnetClient(api_key, api_secret)
    except TradingBotClientError as exc:
        logger.error("Startup failed: %s", exc)
        print(f"[ERROR] Startup error: {exc}")
        return 1

    # Interactive menu mode: --menu flag OR no positional args provided
    cli_fields = [args.symbol, args.side, args.order_type, args.quantity]
    provided = [f for f in cli_fields if f is not None]
    if args.menu or not provided:
        if not args.menu:
            print("[INFO] No CLI arguments detected — launching interactive menu.\n")
        interactive_menu(client, logger)
        return 0
    if len(provided) < len(cli_fields):
        parser.error("Provide all of --symbol --side --type --quantity "
                     "(and --price for LIMIT), or pass no args for the menu.")

    result = submit_order(
        client=client,
        symbol=args.symbol,
        side=args.side.upper(),
        order_type=args.order_type.upper(),
        quantity=args.quantity,
        price=args.price,
    )

    print_summary(result)
    return 0 if result.success else 1


if __name__ == "__main__":
    sys.exit(main())
