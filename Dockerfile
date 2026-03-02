FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy both scripts
COPY telemetry_aggregator.py .
COPY postfiat_health_monitor.py .

# Make scripts executable
RUN chmod +x telemetry_aggregator.py postfiat_health_monitor.py

# Default: run aggregator; can override via command
CMD ["python3", "telemetry_aggregator.py"]
