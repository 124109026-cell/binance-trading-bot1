"""
Low-level Binance Futures Testnet REST API client.

Responsibilities:
  - Sign requests with HMAC-SHA256.
  - Attach API key header.
  - Handle HTTP-level errors and surface them as BinanceAPIError.
  - Log every outgoing request and incoming response at DEBUG level.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import requests

from .logging_config import get_logger

logger = get_logger("client")

TESTNET_BASE_URL = "https://testnet.binancefuture.com"


class BinanceAPIError(Exception):
    """Raised when the Binance API returns an error response."""

    def __init__(self, code: int, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"Binance API error {code}: {message}")


class BinanceClient:
    """
    Minimal authenticated wrapper around the Binance Futures Testnet REST API.

    Args:
        api_key:    Your Binance Futures Testnet API key.
        api_secret: Your Binance Futures Testnet secret key.
        base_url:   Base URL (defaults to the official testnet endpoint).
        timeout:    HTTP request timeout in seconds.
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        base_url: str = TESTNET_BASE_URL,
        timeout: int = 10,
    ) -> None:
        if not api_key or not api_secret:
            raise ValueError("API key and secret must not be empty.")
        self._api_key = api_key
        self._api_secret = api_secret
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._session = requests.Session()
        self._session.headers.update(
            {
                "X-MBX-APIKEY": self._api_key,
                "Content-Type": "application/x-www-form-urlencoded",
            }
        )
        logger.info("BinanceClient initialised (base_url=%s)", self._base_url)

    # ── Signing helpers ───────────────────────────────────────────────────────

    def _timestamp(self) -> int:
        """Return current UTC timestamp in milliseconds."""
        return int(time.time() * 1000)

    def _sign(self, params: Dict[str, Any]) -> str:
        """Return HMAC-SHA256 signature for the given parameter dict."""
        query_string = urlencode(params)
        signature = hmac.new(
            self._api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return signature

    # ── HTTP primitives ───────────────────────────────────────────────────────

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        signed: bool = False,
    ) -> Any:
        """
        Execute an HTTP request against the Binance REST API.

        Args:
            method: HTTP verb ('GET', 'POST', 'DELETE').
            path:   API path, e.g. '/fapi/v1/order'.
            params: Query / body parameters.
            signed: If True, adds timestamp + signature to params.

        Returns:
            Parsed JSON response body.

        Raises:
            BinanceAPIError:      On non-2xx API responses.
            requests.Timeout:     On request timeout.
            requests.ConnectionError: On network failures.
        """
        params = params or {}

        if signed:
            params["timestamp"] = self._timestamp()
            params["signature"] = self._sign(params)

        url = f"{self._base_url}{path}"

        logger.debug(
            "REQUEST  %s %s | params=%s",
            method,
            path,
            {k: v for k, v in params.items() if k != "signature"},
        )

        try:
            if method == "GET":
                response = self._session.get(
                    url, params=params, timeout=self._timeout
                )
            elif method == "POST":
                response = self._session.post(
                    url, data=params, timeout=self._timeout
                )
            elif method == "DELETE":
                response = self._session.delete(
                    url, params=params, timeout=self._timeout
                )
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")
        except requests.Timeout:
            logger.error("Request timed out: %s %s", method, url)
            raise
        except requests.ConnectionError as exc:
            logger.error("Network error: %s", exc)
            raise

        logger.debug(
            "RESPONSE %s %s | status=%s | body=%s",
            method,
            path,
            response.status_code,
            response.text[:500],  # truncate very large payloads in logs
        )

        data = response.json()

        # Binance surfaces errors inside a 2xx body (code < 0) as well as via
        # non-2xx status codes.
        if not response.ok or (isinstance(data, dict) and data.get("code", 0) < 0):
            code = data.get("code", response.status_code) if isinstance(data, dict) else response.status_code
            msg = data.get("msg", response.text) if isinstance(data, dict) else response.text
            logger.error("API error %s: %s", code, msg)
            raise BinanceAPIError(code=code, message=msg)

        return data

    # ── Public API methods ────────────────────────────────────────────────────

    def get_exchange_info(self) -> Dict[str, Any]:
        """Fetch exchange info (symbol filters, precision, etc.)."""
        return self._request("GET", "/fapi/v1/exchangeInfo")

    def get_account(self) -> Dict[str, Any]:
        """Fetch current account balances and positions."""
        return self._request("GET", "/fapi/v2/account", signed=True)

    def place_order(self, **kwargs: Any) -> Dict[str, Any]:
        """
        Place a new futures order.

        Keyword args are forwarded verbatim to POST /fapi/v1/order.
        See Binance docs for the full parameter list.
        """
        return self._request("POST", "/fapi/v1/order", params=kwargs, signed=True)

    def get_order(self, symbol: str, order_id: int) -> Dict[str, Any]:
        """Query the status of an existing order."""
        return self._request(
            "GET",
            "/fapi/v1/order",
            params={"symbol": symbol, "orderId": order_id},
            signed=True,
        )

    def cancel_order(self, symbol: str, order_id: int) -> Dict[str, Any]:
        """Cancel an open order."""
        return self._request(
            "DELETE",
            "/fapi/v1/order",
            params={"symbol": symbol, "orderId": order_id},
            signed=True,
        )
