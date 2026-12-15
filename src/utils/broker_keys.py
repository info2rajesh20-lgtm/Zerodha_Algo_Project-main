# src/utils/broker_keys.py
"""Internal mapping for broker API credentials."""

import os


_PLACEHOLDER_VALUES = {
    "",
    "your_paytm_api_key_here",
    "your_paytm_api_secret_here",
    "changeme",
    "replace_me",
}


def _get_paytm_money_credentials():
    api_key = (os.environ.get("PAYTM_MONEY_API_KEY") or "").strip()
    api_secret = (os.environ.get("PAYTM_MONEY_API_SECRET") or "").strip()

    if api_key.lower() in _PLACEHOLDER_VALUES or api_secret.lower() in _PLACEHOLDER_VALUES:
        raise Exception(
            "Paytm Money API credentials are still set to placeholder values. "
            "Update PAYTM_MONEY_API_KEY and PAYTM_MONEY_API_SECRET in your encrypted env or .env file, then restart the server."
        )

    if not api_key or not api_secret:
        raise Exception(
            "Paytm Money API credentials not found. "
            "Set PAYTM_MONEY_API_KEY and PAYTM_MONEY_API_SECRET, then restart the server."
        )

    return {
        "api_key": api_key,
        "api_secret": api_secret,
    }


def get_broker_api_credentials(broker_id):
    if broker_id == "paytm_money":
        return _get_paytm_money_credentials()

    raise Exception(f"API credentials not found for broker: {broker_id}")
