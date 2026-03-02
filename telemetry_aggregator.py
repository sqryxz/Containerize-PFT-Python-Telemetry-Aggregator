#!/usr/bin/env python3
"""
Python Telemetry Aggregator for Superstructure

A script that queries multiple validator telemetry endpoints concurrently,
handles timeouts and offline nodes gracefully, and compiles a unified
JSON report of the network's health and block heights.
"""

import asyncio
import json
import os
from datetime import datetime, timezone
from typing import Optional

import aiohttp


# Get endpoints from environment variable or use defaults
ENDPOINTS_STR = os.environ.get("VALIDATOR_ENDPOINTS", "")
if ENDPOINTS_STR:
    VALIDATOR_ENDPOINTS = [ep.strip() for ep in ENDPOINTS_STR.split(",") if ep.strip()]
else:
    VALIDATOR_ENDPOINTS = [
        "http://localhost:5005",      # Local PostFiat validator
        "http://localhost:26657",     # Tendermint (mock)
        "http://example-validator:5005",  # Mock external validator
    ]

TIMEOUT_SECONDS = 10


async def fetch_validator_status(session: aiohttp.ClientSession, url: str) -> dict:
    """
    Fetch validator status from a single endpoint concurrently.
    Handles timeouts and errors gracefully.
    """
    node_data = {
        "url": url,
        "status": "offline",
        "block_height": 0,
        "catching_up": None,
        "validator_pubkey": None,
        "error": None,
    }

    try:
        async with session.get(
            f"{url}/status",
            timeout=aiohttp.ClientTimeout(total=TIMEOUT_SECONDS)
        ) as response:
            if response.status == 200:
                data = await response.json()
                result = data.get("result", {})

                # Handle Tendermint format
                sync_info = result.get("sync_info", {})
                node_data["block_height"] = int(sync_info.get("latest_block_height", 0))
                node_data["catching_up"] = bool(sync_info.get("catching_up", False))

                # Get validator pubkey
                validator_info = result.get("validator_info", {})
                pub_key = validator_info.get("pub_key", {})
                if isinstance(pub_key, dict):
                    node_data["validator_pubkey"] = pub_key.get("value", "")
                else:
                    node_data["validator_pubkey"] = str(pub_key)

                node_data["status"] = "online"
            else:
                node_data["error"] = f"HTTP {response.status}"
    except asyncio.TimeoutError:
        node_data["error"] = "Timeout"
    except aiohttp.ClientError as e:
        node_data["error"] = str(e)
    except Exception as e:
        node_data["error"] = f"Unexpected error: {e}"

    return node_data


async def fetch_postfiat_status(session: aiohttp.ClientSession, url: str) -> dict:
    """
    Fetch validator status using PostFiat JSON-RPC format.
    """
    node_data = {
        "url": url,
        "status": "offline",
        "block_height": 0,
        "catching_up": None,
        "validator_pubkey": None,
        "server_state": None,
        "error": None,
    }

    try:
        async with session.post(
            url,
            json={"jsonrpc": "2.0", "id": 1, "method": "server_info"},
            headers={"Content-Type": "application/json"},
            timeout=aiohttp.ClientTimeout(total=TIMEOUT_SECONDS)
        ) as response:
            if response.status == 200:
                data = await response.json()
                result = data.get("result", {})
                info = result.get("info", {})

                validated_ledger = info.get("validated_ledger", {})
                if isinstance(validated_ledger, dict):
                    node_data["block_height"] = int(validated_ledger.get("seq", 0))
                else:
                    node_data["block_height"] = 0

                server_state = info.get("server_state", "unknown")
                node_data["server_state"] = server_state
                node_data["catching_up"] = server_state in ("syncing", "tracking")
                node_data["validator_pubkey"] = info.get("pubkey_validator", "") or info.get("pubkey_node", "")

                node_data["status"] = "online"
            else:
                node_data["error"] = f"HTTP {response.status}"
    except asyncio.TimeoutError:
        node_data["error"] = "Timeout"
    except aiohttp.ClientError as e:
        node_data["error"] = str(e)
    except Exception as e:
        node_data["error"] = f"Unexpected error: {e}"

    return node_data


async def aggregate_telemetry() -> dict:
    """
    Query all validator endpoints concurrently and compile unified report.
    """
    async with aiohttp.ClientSession() as session:
        # Create tasks for both Tendermint and PostFiat formats
        tasks = []
        for url in VALIDATOR_ENDPOINTS:
            # Try both formats concurrently for each endpoint
            tasks.append(fetch_validator_status(session, url))
            tasks.append(fetch_postfiat_status(session, url))

        results = await asyncio.gather(*tasks, return_exceptions=True)

    # Process results - take the first successful response for each URL
    node_map = {}
    for result in results:
        if isinstance(result, Exception):
            continue

        url = result["url"]
        if url not in node_map:
            node_map[url] = result
        elif result["status"] == "online" and node_map[url]["status"] == "offline":
            # Prefer online status
            node_map[url] = result

    # Compile final node list
    nodes = []
    for url in VALIDATOR_ENDPOINTS:
        if url in node_map:
            nodes.append(node_map[url])
        else:
            # Add placeholder for URLs we couldn't reach at all
            nodes.append({
                "url": url,
                "status": "offline",
                "block_height": 0,
                "catching_up": None,
                "validator_pubkey": None,
                "error": "No response",
            })

    # Calculate aggregates
    total_nodes = len(VALIDATOR_ENDPOINTS)
    active_nodes = sum(1 for n in nodes if n["status"] == "online")
    highest_block = max((n["block_height"] for n in nodes if n["status"] == "online"), default=0)

    # Determine network health
    if active_nodes == 0:
        network_health = "offline"
    elif active_nodes < total_nodes:
        network_health = "degraded"
    else:
        network_health = "healthy"

    # Check if any node is catching up
    catching_up_nodes = [n for n in nodes if n.get("catching_up") is True]
    if catching_up_nodes:
        network_health = "syncing"

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_nodes": total_nodes,
        "active_nodes": active_nodes,
        "network_health": network_health,
        "highest_block_height": highest_block,
        "nodes": nodes,
    }


def main():
    """Main entry point."""
    print("Querying validator endpoints concurrently...")
    result = asyncio.run(aggregate_telemetry())

    # Output the JSON report
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
