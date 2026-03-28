"""
Order placement logic for Binance Futures Testnet.

This layer sits between the CLI and the raw API client.
It:
  - Constructs the correct parameter payloads per order type.
  - Delegates HTTP calls to BinanceClient.
  - Formats and logs the human-readable order summary.
  - Propagates exceptions so the CLI can present them cleanly.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Optional

from .client import BinanceClient, BinanceAPIError
from .logging_config import get_logger

logger = get_logger("orders")


def _format_order_request(params: Dict[str, Any]) -> str:
    """Return a tidy one-line summary of the order parameters."""
    parts = [f"{k}={v}" for k, v in params.items()]
    return " | ".join(parts)


def _format_order_response(response: Dict[str, Any]) -> str:
    """Extract and format the key fields from an order response."""
    fields = {
        "orderId": response.get("orderId"),
        "symbol": response.get("symbol"),
        "side": response.get("side"),
        "type": response.get("type"),
        "status": response.get("status"),
        "origQty": response.get("origQty"),
        "executedQty": response.get("executedQty"),
        "avgPrice": response.get("avgPrice"),
        "price": response.get("price"),
        "stopPrice": response.get("stopPrice"),
        "timeInForce": response.get("timeInForce"),
        "updateTime": response.get("updateTime"),
    }
    # Drop fields that are absent or empty
    parts = [f"{k}={v}" for k, v in fields.items() if v not in (None, "", "0", 0)]
    return " | ".join(parts)


def place_market_order(
    client: BinanceClient,
    symbol: str,
    side: str,
    quantity: Decimal,
) -> Dict[str, Any]:
    """
    Place a MARKET order on Binance Futures.

    Args:
        client:   Authenticated BinanceClient instance.
        symbol:   Trading pair symbol (e.g. 'BTCUSDT').
        side:     'BUY' or 'SELL'.
        quantity: Order quantity (base asset).

    Returns:
        Raw API response dict.

    Raises:
        BinanceAPIError: On API-level failures.
    """
    params = {
        "symbol": symbol,
        "side": side,
        "type": "MARKET",
        "quantity": str(quantity),
    }

    logger.info("Placing MARKET order → %s", _format_order_request(params))
    print(f"\n{'─'*60}")
    print("  ORDER REQUEST SUMMARY")
    print(f"{'─'*60}")
    for k, v in params.items():
        print(f"  {k:<20} {v}")
    print(f"{'─'*60}\n")

    response = client.place_order(**params)

    logger.info("MARKET order placed → %s", _format_order_response(response))
    return response


def place_limit_order(
    client: BinanceClient,
    symbol: str,
    side: str,
    quantity: Decimal,
    price: Decimal,
    time_in_force: str = "GTC",
) -> Dict[str, Any]:
    """
    Place a LIMIT order on Binance Futures.

    Args:
        client:        Authenticated BinanceClient instance.
        symbol:        Trading pair symbol (e.g. 'BTCUSDT').
        side:          'BUY' or 'SELL'.
        quantity:      Order quantity (base asset).
        price:         Limit price.
        time_in_force: 'GTC' (default), 'IOC', or 'FOK'.

    Returns:
        Raw API response dict.

    Raises:
        BinanceAPIError: On API-level failures.
    """
    params = {
        "symbol": symbol,
        "side": side,
        "type": "LIMIT",
        "quantity": str(quantity),
        "price": str(price),
        "timeInForce": time_in_force,
    }

    logger.info("Placing LIMIT order → %s", _format_order_request(params))
    print(f"\n{'─'*60}")
    print("  ORDER REQUEST SUMMARY")
    print(f"{'─'*60}")
    for k, v in params.items():
        print(f"  {k:<20} {v}")
    print(f"{'─'*60}\n")

    response = client.place_order(**params)

    logger.info("LIMIT order placed → %s", _format_order_response(response))
    return response


def place_stop_market_order(
    client: BinanceClient,
    symbol: str,
    side: str,
    quantity: Decimal,
    stop_price: Decimal,
) -> Dict[str, Any]:
    """
    Place a STOP_MARKET order on Binance Futures (Bonus order type).

    A stop-market order becomes a market order once the stop price is reached.

    Args:
        client:     Authenticated BinanceClient instance.
        symbol:     Trading pair symbol (e.g. 'BTCUSDT').
        side:       'BUY' or 'SELL'.
        quantity:   Order quantity (base asset).
        stop_price: Price at which the market order is triggered.

    Returns:
        Raw API response dict.

    Raises:
        BinanceAPIError: On API-level failures.
    """
    params = {
        "symbol": symbol,
        "side": side,
        "type": "STOP_MARKET",
        "quantity": str(quantity),
        "stopPrice": str(stop_price),
    }

    logger.info("Placing STOP_MARKET order → %s", _format_order_request(params))
    print(f"\n{'─'*60}")
    print("  ORDER REQUEST SUMMARY")
    print(f"{'─'*60}")
    for k, v in params.items():
        print(f"  {k:<20} {v}")
    print(f"{'─'*60}\n")

    response = client.place_order(**params)

    logger.info("STOP_MARKET order placed → %s", _format_order_response(response))
    return response


def print_order_response(response: Dict[str, Any]) -> None:
    """Pretty-print the key fields of an order API response."""
    print(f"\n{'─'*60}")
    print("  ORDER RESPONSE DETAILS")
    print(f"{'─'*60}")

    display_fields = [
        ("orderId",      "Order ID"),
        ("symbol",       "Symbol"),
        ("side",         "Side"),
        ("type",         "Type"),
        ("status",       "Status"),
        ("origQty",      "Orig Quantity"),
        ("executedQty",  "Executed Qty"),
        ("avgPrice",     "Avg Price"),
        ("price",        "Limit Price"),
        ("stopPrice",    "Stop Price"),
        ("timeInForce",  "Time in Force"),
    ]

    for key, label in display_fields:
        value = response.get(key)
        if value not in (None, "", "0", 0):
            print(f"  {label:<20} {value}")

    print(f"{'─'*60}\n")


def dispatch_order(
    client: BinanceClient,
    symbol: str,
    side: str,
    order_type: str,
    quantity: Decimal,
    price: Optional[Decimal] = None,
    stop_price: Optional[Decimal] = None,
) -> Dict[str, Any]:
    """
    Route an order request to the correct placement function.

    Args:
        client:     Authenticated BinanceClient instance.
        symbol:     Trading pair symbol.
        side:       'BUY' or 'SELL'.
        order_type: 'MARKET', 'LIMIT', or 'STOP_MARKET'.
        quantity:   Order quantity.
        price:      Limit price (required for LIMIT).
        stop_price: Stop price (required for STOP_MARKET).

    Returns:
        Raw API response dict.
    """
    if order_type == "MARKET":
        return place_market_order(client, symbol, side, quantity)
    elif order_type == "LIMIT":
        return place_limit_order(client, symbol, side, quantity, price)  # type: ignore[arg-type]
    elif order_type == "STOP_MARKET":
        return place_stop_market_order(client, symbol, side, quantity, stop_price)  # type: ignore[arg-type]
    else:
        raise ValueError(f"Unsupported order type: {order_type}")
