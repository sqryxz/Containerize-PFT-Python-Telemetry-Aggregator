# Python Telemetry Aggregator for Superstructure

A Docker container for network monitoring of validator endpoints. Provides both a telemetry aggregator and health monitor for Superstructure network operators.

## Features

- **Telemetry Aggregator**: Queries multiple validator endpoints concurrently and compiles a unified JSON report
- **Health Monitor**: Lightweight health check for individual validators
- **Environment configurable**: Customize endpoints via environment variables
- **Lightweight**: Built on Python 3.11-slim (~150MB)

## Quick Start

```bash
# Build the image
docker build -t telemetry-aggregator:latest .

# Run the aggregator (default)
docker run --network=host telemetry-aggregator:latest

# Run with custom endpoints
docker run --network=host \
  -e VALIDATOR_ENDPOINTS=http://validator1:5005,http://validator2:5005 \
  telemetry-aggregator:latest

# Run the health monitor
docker run --network=host telemetry-aggregator:latest python3 postfiat_health_monitor.py
```

## Environment Variables

### Telemetry Aggregator
| Variable | Description | Default |
|----------|-------------|---------|
| `VALIDATOR_ENDPOINTS` | Comma-separated list of validator URLs | See script defaults |

### Health Monitor
| Variable | Description |
|----------|-------------|
| `POSTFIAT_RPC_URL` | Validator RPC URL |
| `POSTFIATD_RPC_URL` | Validator RPC URL (alt) |
| `RPC_URL` | Validator RPC URL (alt) |

## Output Examples

### Aggregator Output
```json
{
  "timestamp": "2026-03-02T11:30:22.224095+00:00",
  "total_nodes": 1,
  "active_nodes": 1,
  "network_health": "healthy",
  "highest_block_height": 686160,
  "nodes": [
    {
      "url": "http://localhost:5005",
      "status": "online",
      "block_height": 686160,
      "catching_up": false,
      "validator_pubkey": "n9MHGqi...",
      "server_state": "full"
    }
  ]
}
```

### Health Monitor Output
```json
{
  "latest_block_height": 686159,
  "catching_up": false,
  "validator_pubkey": "n9MHGqi...",
  "rpc_url": "http://127.0.0.1:5005",
  "timestamp_utc": "2026-03-02T11:30:19.000879+00:00"
}
```

## Network Health States

- **healthy**: All nodes online and in sync
- **degraded**: Some nodes offline
- **syncing**: Nodes catching up
- **offline**: All nodes offline

## License

MIT
