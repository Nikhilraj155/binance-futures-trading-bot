# Simplified Trading Bot — Binance Futures Testnet (USDT-M)

A small Python CLI application that places MARKET and LIMIT orders on
Binance Futures Testnet, with input validation, structured logging, and a
clean separation between the API layer and the CLI layer.

## Project Structure

```
trading_bot/
├── .env.example          # API credentials template (safe to commit)
├── .gitignore            # Ignores logs, cache, venv, .env
├── README.md             # This file
├── requirements.txt      # python-binance, requests
├── cli.py                # CLI entry point (argparse)
└── bot/                  # Application package
    ├── __init__.py       # Package exports
    ├── client.py         # Binance Futures Testnet API wrapper
    ├── orders.py         # Order placement logic (validation -> client -> result)
    ├── validators.py     # Input validation rules
    └── logging_config.py # Logging setup (file + console handlers)
```

At runtime a `logs/` folder is created automatically to hold
`trading_bot.log`.

**How the pieces connect:**
- `cli.py` parses arguments, then calls `submit_order()` in `bot/orders.py`
- `orders.py` validates input via `bot/validators.py`, then calls `bot/client.py`
- `client.py` is the only file that talks to the Binance SDK/network
- `logging_config.py` sets up one shared logger (`trading_bot`) used by all
  the other files

## Setup

### 1. Create a Binance Futures Testnet account

1. Go to https://testnet.binancefuture.com
2. Log in with a GitHub account (this is how the testnet authenticates).
3. Generate an API key + secret from the testnet dashboard.

### 2. Install dependencies

```bash
python3 -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Requires Python 3.9+.

### 3. Set credentials

Copy the `.env.example` template and fill in your testnet API key and secret:

```bash
cp .env.example .env    # Windows: copy .env.example .env
```

Or set them as environment variables directly:

```bash
export BINANCE_TESTNET_API_KEY="your_testnet_api_key"
export BINANCE_TESTNET_API_SECRET="your_testnet_api_secret"
```

On Windows (PowerShell):
```powershell
$env:BINANCE_TESTNET_API_KEY="your_testnet_api_key"
$env:BINANCE_TESTNET_API_SECRET="your_testnet_api_secret"
```

## How to Run

### Interactive menu (recommended)

Run without any arguments to launch the number-based menu:

```bash
python cli.py
```

The menu guides you through selecting a symbol, side, order type, quantity, and price step by step.

### One-shot CLI (for scripting)

Pass all arguments directly:

### Market order (BUY)

```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01
```

### Limit order (SELL)

```bash
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 65000
```

### Full argument list

| Flag           | Required          | Description                                  |
|----------------|-------------------|-----------------------------------------------|
| `--symbol`     | Yes               | Trading pair, e.g. `BTCUSDT`                  |
| `--side`       | Yes               | `BUY` or `SELL`                               |
| `--type`       | Yes               | `MARKET` or `LIMIT`                           |
| `--quantity`   | Yes               | Order quantity (float, must be > 0)           |
| `--price`      | Only for LIMIT    | Limit price (float, must be > 0)              |
| `--log-level`  | No (default INFO) | Console verbosity: DEBUG/INFO/WARNING/ERROR   |

### Example output

```
--- Order Request Summary ---
  Symbol:   BTCUSDT
  Side:     BUY
  Type:     MARKET
  Quantity: 0.01

--- Order Response ---
  Order ID:      123456789
  Status:        FILLED
  Executed Qty:  0.01
  Avg Price:     65000.10

[SUCCESS] Order placed successfully.
```

On failure (bad input, rejected order, or network issue), the app prints a
`[FAILURE]` block with the reason instead of a raw traceback.

## Exchange Limits & Valid Ranges

Binance Futures enforces filters per symbol. Orders outside these ranges are rejected.

### Common symbols (testnet mirrors mainnet)

| Symbol   | Approx price | Min qty | Step size | Min notional (~$10 USDT) |
|----------|-------------|---------|-----------|--------------------------|
| BTCUSDT  | ~$60k-$70k  | 0.001   | 0.001     | 0.001 BTC ≈ $60          |
| ETHUSDT  | ~$3k-$3.5k  | 0.01    | 0.01      | 0.01 ETH ≈ $30           |
| BNBUSDT  | ~$500-$600  | 0.1     | 0.1       | 0.1 BNB ≈ $50            |

### Common failure reasons

| Scenario | Why Binance rejects it |
|----------|------------------------|
| Price far from market (e.g. limit $10 on ETH) | `PRICE_FILTER` / `PERCENT_PRICE` — price must be within a % of mark price |
| Quantity below minimum (e.g. BTC 0.0001) | `LOT_SIZE` minQty filter |
| Wrong precision (e.g. BTC 0.12345) | `LOT_SIZE` stepSize — BTCUSDT step is 0.001 |
| Notional too small (e.g. 0.001 BTC @ $1) | `MIN_NOTIONAL` — order value must be ≥ ~10 USDT |

### Working examples (will succeed)

| Symbol   | Side | Type   | Quantity | Price | Approx value |
|----------|------|--------|----------|-------|-------------|
| BTCUSDT  | BUY  | MARKET | 0.002    | —     | ~$130       |
| BTCUSDT  | SELL | LIMIT  | 0.001    | 65000 | ~$65        |
| ETHUSDT  | BUY  | MARKET | 0.1      | —     | ~$350       |
| ETHUSDT  | SELL | LIMIT  | 0.05     | 3300  | ~$165       |
| BNBUSDT  | BUY  | MARKET | 0.5      | —     | ~$300       |
| BNBUSDT  | SELL | LIMIT  | 0.2      | 550   | ~$110       |

## Logging

Every run appends to `logs/trading_bot.log`:
- Every outgoing order request (symbol, side, type, quantity, price)
- Every raw API response
- Every error (validation failure, API rejection, or network failure), with
  full tracebacks for unexpected exceptions

The log file rotates at 2MB (keeps 5 backups). Console output is quieter
(INFO by default); pass `--log-level DEBUG` for more detail.

## Error Handling

- **Input validation** (`validators.py`) catches bad symbols, invalid
  sides/types, non-positive quantities, and missing/extra prices *before*
  any network call is made.
- **API errors** (`BinanceAPIException`, `BinanceOrderException`) are caught
  and re-raised as a single `TradingBotClientError` with a readable message.
- **Network errors** (timeouts, connection failures) are caught separately
  so they're distinguishable from order rejections in the logs.
- The CLI never crashes with a raw traceback for expected failure modes —
  it always prints a clear success/failure message.

## Assumptions

- Only **USDT-M Futures** (not Coin-M, not Spot) is in scope, per the task.
- LIMIT orders use `GTC` (Good-Til-Canceled) as the time-in-force, since the
  task didn't specify one and GTC is the most common default.
- Credentials are read from environment variables rather than a config file
  or CLI flags, to avoid secrets ending up in shell history, logs, or
  version control.
- This submission includes the bonus "enhanced CLI UX" (interactive number-based menu).

## Sample Logs

Sample log files are included in `logs/trading_bot.log`, showing one MARKET
and one LIMIT order with their API responses.
