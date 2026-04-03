"""Meta/Instagram token management.

Handles exchanging short-lived tokens for long-lived ones (~60 days),
persisting tokens to disk, and auto-refreshing before expiration.

Flow:
1. User gets a short-lived token from Graph API Explorer
2. `exchange_token()` converts it to a long-lived token (~60 days)
3. Token is saved to data/meta_token.json with expiry info
4. `get_access_token()` auto-refreshes when token is near expiry
"""
from __future__ import annotations

import json
import time

import httpx

from rusvel.config import (
    DATA_DIR,
    INSTAGRAM_ACCESS_TOKEN,
    META_APP_ID,
    META_APP_SECRET,
    META_TOKEN_FILE,
)

IG_API_BASE = "https://graph.facebook.com/v21.0"

# Refresh when less than 7 days remain
REFRESH_BUFFER_SECONDS = 7 * 24 * 3600


def _save_token(token_data: dict) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    token_data["saved_at"] = time.time()
    META_TOKEN_FILE.write_text(json.dumps(token_data, indent=2))


def _load_token() -> dict | None:
    if not META_TOKEN_FILE.exists():
        return None
    try:
        return json.loads(META_TOKEN_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return None


def _is_token_valid(token_data: dict) -> bool:
    """Check if token is still valid (with 7-day buffer)."""
    expires_in = token_data.get("expires_in", 0)
    if expires_in == 0:
        # Token doesn't expire (permanent long-lived token)
        return True
    saved_at = token_data.get("saved_at", 0)
    return time.time() < (saved_at + expires_in - REFRESH_BUFFER_SECONDS)


def _days_remaining(token_data: dict) -> float | None:
    expires_in = token_data.get("expires_in", 0)
    if expires_in == 0:
        return None  # Never expires
    saved_at = token_data.get("saved_at", 0)
    remaining = (saved_at + expires_in) - time.time()
    return max(0, remaining / 86400)


def exchange_token(short_lived_token: str | None = None) -> dict:
    """Exchange a short-lived token for a long-lived one (~60 days).

    Args:
        short_lived_token: The short-lived token. If None, uses INSTAGRAM_ACCESS_TOKEN from .env.

    Returns:
        Token data dict with access_token, token_type, expires_in
    """
    token = short_lived_token or INSTAGRAM_ACCESS_TOKEN
    if not token:
        raise RuntimeError("No token provided and INSTAGRAM_ACCESS_TOKEN not set in .env")
    if not META_APP_ID or not META_APP_SECRET:
        raise RuntimeError("META_APP_ID and META_APP_SECRET must be set in .env")

    resp = httpx.get(
        f"{IG_API_BASE}/oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": META_APP_ID,
            "client_secret": META_APP_SECRET,
            "fb_exchange_token": token,
        },
        timeout=15,
    )
    resp.raise_for_status()
    token_data = resp.json()

    _save_token(token_data)
    return token_data


def refresh_token(current_token: str | None = None) -> dict:
    """Refresh a long-lived token to get a new one.

    Long-lived tokens can be refreshed once per day, as long as they haven't expired.
    The new token will have a fresh ~60-day expiry.

    Args:
        current_token: The current long-lived token. If None, loads from file.

    Returns:
        New token data dict
    """
    if not current_token:
        token_data = _load_token()
        if not token_data:
            raise RuntimeError("No saved token found. Run 'rusvel ig token exchange' first.")
        current_token = token_data["access_token"]

    if not META_APP_ID or not META_APP_SECRET:
        raise RuntimeError("META_APP_ID and META_APP_SECRET must be set in .env")

    resp = httpx.get(
        f"{IG_API_BASE}/oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": META_APP_ID,
            "client_secret": META_APP_SECRET,
            "fb_exchange_token": current_token,
        },
        timeout=15,
    )
    resp.raise_for_status()
    token_data = resp.json()

    _save_token(token_data)
    return token_data


def get_access_token() -> str:
    """Get a valid access token, auto-refreshing if needed.

    Priority:
    1. Saved long-lived token (if valid)
    2. Try to refresh saved token (if near expiry)
    3. Fall back to INSTAGRAM_ACCESS_TOKEN from .env

    Returns:
        A valid access token string
    """
    token_data = _load_token()

    if token_data:
        if _is_token_valid(token_data):
            return token_data["access_token"]

        # Try to refresh
        try:
            new_data = refresh_token(token_data["access_token"])
            return new_data["access_token"]
        except Exception:
            pass

    # Fall back to .env token
    if INSTAGRAM_ACCESS_TOKEN:
        return INSTAGRAM_ACCESS_TOKEN

    raise RuntimeError(
        "No valid Meta token. Run 'rusvel ig token exchange' to set up a long-lived token."
    )


def token_status() -> dict:
    """Get current token status info."""
    token_data = _load_token()
    if not token_data:
        if INSTAGRAM_ACCESS_TOKEN:
            return {
                "source": ".env (short-lived)",
                "valid": "unknown",
                "days_remaining": "unknown",
                "hint": "Run 'rusvel ig token exchange' to get a long-lived token",
            }
        return {"source": "none", "valid": False}

    days = _days_remaining(token_data)
    if days is None:
        return {
            "source": "data/meta_token.json (long-lived)",
            "valid": True,
            "expires": "never",
            "hint": "Token is permanent, no refresh needed",
        }
    return {
        "source": "data/meta_token.json (long-lived)",
        "valid": _is_token_valid(token_data),
        "days_remaining": round(days, 1),
        "hint": "Token will auto-refresh when < 7 days remain" if days > 7 else "Token will be refreshed on next API call",
    }
