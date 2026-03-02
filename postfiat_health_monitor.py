#!/usr/bin/env python3
"""
PostFiat Validator Health Monitor

A lightweight health monitor script for a locally running Post Fiat testnet validator.
Outputs a clean JSON payload with validator status information.
"""

import os
import sys
import json
import time
from datetime import datetime, timezone
from typing import Optional

import requests


# Configuration
DEFAULT_PORTS = [
    "http://127.0.0.1:5005",   # PostFiat RPC
    "http://localhost:5005",
    "http://127.0.0.1:26657",  # Common Tendermint
    "http://localhost:26657",
    "http://127.0.0.1:16657",
    "http://localhost:16657",
    "http://127.0.0.1:36657",
    "http://localhost:36657",
]
ENV_VARS = ["POSTFIAT_RPC_URL", "POSTFIATD_RPC_URL", "RPC_URL"]
TIMEOUT = 5
MAX_RETRIES = 3
RETRY_BACKOFF = 1  # seconds


def get_timestamp_utc() -> str:
    """Get current timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def detect_rpc_url() -> Optional[str]:
    """
    Detect the local RPC URL.
    First check environment variables, then try common endpoints.
    """
    # Try environment variables first (in order)
    for env_var in ENV_VARS:
        url = os.environ.get(env_var)
        if url:
            print(f"Using RPC URL from environment: {env_var}", file=sys.stderr)
            return url

    # Try common endpoints with proper RPC calls
    for url in DEFAULT_PORTS:
        try:
            # Try PostFiat JSON-RPC first
            response = requests.post(
                url,
                json={"method": "server_info", "params": [{}]},
                headers={"Content-Type": "application/json"},
                timeout=2
            )
            if response.status_code == 200:
                print(f"Auto-detected RPC URL: {url}", file=sys.stderr)
                return url
        except requests.RequestException:
            continue

    return None


def fetch_status(rpc_url: str) -> dict:
    """
    Fetch status from the RPC endpoint.
    Supports both Tendermint /status and PostFiat server_info endpoints.
    """
    # Try Tendermint /status first
    try:
        response = requests.get(f"{rpc_url}/status", timeout=TIMEOUT)
        if response.status_code == 200:
            return response.json()
    except requests.RequestException:
        pass

    # Try PostFiat JSON-RPC server_info
    try:
        response = requests.post(
            rpc_url,
            json={"method": "server_info", "params": [{}]},
            headers={"Content-Type": "application/json"},
            timeout=TIMEOUT
        )
        if response.status_code == 200:
            return response.json()
    except requests.RequestException as e:
        raise ConnectionError(f"Failed to connect to {rpc_url}: {e}")

    raise ConnectionError(f"Unable to get status from {rpc_url}")


def fetch_status_with_retries(rpc_url: str) -> dict:
    """Fetch status with retry logic."""
    last_error = None

    for attempt in range(MAX_RETRIES):
        try:
            return fetch_status(rpc_url)
        except Exception as e:
            last_error = e
            if attempt < MAX_RETRIES - 1:
                time.sleep(RETRY_BACKOFF * (attempt + 1))

    raise last_error


def parse_tendermint_status(data: dict) -> dict:
    """Parse Tendermint /status response."""
    result = data.get("result", {})

    sync_info = result.get("sync_info", {})
    latest_block_height = sync_info.get("latest_block_height", 0)
    catching_up = sync_info.get("catching_up", False)

    # Handle both pub_key formats
    validator_info = result.get("validator_info", {})
    pub_key = validator_info.get("pub_key", {})
    if isinstance(pub_key, dict):
        validator_pubkey = pub_key.get("value", "")
    else:
        validator_pubkey = str(pub_key)

    return {
        "latest_block_height": int(latest_block_height),
        "catching_up": bool(catching_up),
        "validator_pubkey": validator_pubkey,
    }


def parse_postfiat_status(data: dict) -> dict:
    """Parse PostFiat server_info response."""
    result = data.get("result", {})
    info = result.get("info", {})

    validated_ledger = info.get("validated_ledger", {})
    if isinstance(validated_ledger, dict):
        latest_block_height = validated_ledger.get("seq", 0)
    else:
        latest_block_height = 0

    # Determine catching_up based on server_state
    server_state = info.get("server_state", "unknown")
    catching_up = server_state in ("syncing", "tracking")

    # Get validator key - try multiple sources
    validator_pubkey = info.get("pubkey_validator", "")
    if not validator_pubkey:
        validator_pubkey = info.get("pubkey_node", "")

    return {
        "latest_block_height": int(latest_block_height),
        "catching_up": bool(catching_up),
        "validator_pubkey": validator_pubkey,
    }


def build_payload(data: dict, rpc_url: str) -> dict:
    """Build the final JSON payload."""
    # Try PostFiat first (more likely for this use case), then Tendermint
    parsed = None

    # Try PostFiat
    try:
        parsed = parse_postfiat_status(data)
        # Validate we got meaningful data
        if parsed.get("latest_block_height", 0) > 0:
            pass  # Use this result
        else:
            parsed = None
    except (KeyError, TypeError, ValueError):
        parsed = None

    # If PostFiat didn't work, try Tendermint
    if parsed is None:
        try:
            parsed = parse_tendermint_status(data)
            # Validate we got meaningful data
            if parsed.get("latest_block_height", 0) <= 0:
                raise ValueError("No valid data from either parser")
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError(f"Unable to parse response: {e}")

    return {
        "latest_block_height": parsed["latest_block_height"],
        "catching_up": parsed["catching_up"],
        "validator_pubkey": parsed["validator_pubkey"],
        "rpc_url": rpc_url,
        "timestamp_utc": get_timestamp_utc(),
    }


def print_error(error: str, details: str = "", rpc_url: Optional[str] = None):
    """Print error JSON to stderr and exit with code 1."""
    error_payload = {
        "error": error,
        "details": details,
        "timestamp_utc": get_timestamp_utc(),
    }
    if rpc_url:
        error_payload["rpc_url_attempted"] = rpc_url

    print(json.dumps(error_payload), file=sys.stderr)
    sys.exit(1)


def main():
    """Main entry point."""
    # Detect RPC URL
    rpc_url = detect_rpc_url()

    if not rpc_url:
        print_error(
            "Unable to detect RPC URL",
            "Could not find a valid RPC endpoint. Ensure the validator is running.",
            None
        )

    # Fetch status with retries
    try:
        data = fetch_status_with_retries(rpc_url)
    except Exception as e:
        print_error(
            "Failed to fetch validator status",
            str(e),
            rpc_url
        )

    # Build and print payload
    try:
        payload = build_payload(data, rpc_url)
        print(json.dumps(payload))
    except Exception as e:
        print_error(
            "Failed to parse validator response",
            str(e),
            rpc_url
        )


if __name__ == "__main__":
    main()
