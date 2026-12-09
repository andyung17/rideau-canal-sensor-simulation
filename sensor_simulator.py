"""Rideau Canal sensor simulator.

Simulates three IoT sensors (Dow's Lake, Fifth Avenue, NAC). Every 10 seconds each
sensor sends one JSON reading to its own device in Azure IoT Hub:

    ice thickness (cm), surface temperature (C), snow accumulation (cm), external temperature (C)

Run `python sensor_simulator.py --dry-run` to print readings without connecting to Azure.
"""

import argparse
import json
import os
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

CONFIG_PATH = Path(__file__).parent / "config" / "sensor_config.json"

# The four values every reading contains (also the keys used in config/sensor_config.json).
METRICS = ("iceThickness", "surfaceTemperature", "snowAccumulation", "externalTemperature")

# Ice and snow can't be negative; temperatures can.
FLOOR = {"iceThickness": 0.0, "snowAccumulation": 0.0}


class Sensor:
    """One simulated device: a location, a baseline, and a connection to IoT Hub."""

    def __init__(self, cfg, noise, reversion):
        self.device_id = cfg["deviceId"]
        self.location = cfg["location"]
        self.env_var = cfg["connectionStringEnv"]  # name of the .env variable holding the connection string
        self.baseline = cfg["baseline"]
        self.noise = noise
        self.reversion = reversion
        self.state = dict(self.baseline)  # current value of each metric
        self.client = None

    def next_reading(self):
        """Move each metric a small random step, pulled gently back toward its baseline.

        This is a mean-reverting random walk: values wander like real sensors but stay
        near the location's baseline, so each location keeps its own safety status.
        """
        for metric in METRICS:
            pull = (self.baseline[metric] - self.state[metric]) * self.reversion
            self.state[metric] += pull + random.gauss(0, self.noise[metric])
            if metric in FLOOR:
                self.state[metric] = max(FLOOR[metric], self.state[metric])

        return {
            "deviceId": self.device_id,
            "location": self.location,
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            **{metric: round(self.state[metric], 2) for metric in METRICS},
        }


def connect(sensor):
    """Open this sensor's own connection to IoT Hub, using the connection string from .env."""
    # Imported here so --dry-run works even if the Azure SDK isn't installed yet.
    from azure.iot.device import IoTHubDeviceClient

    connection_string = os.getenv(sensor.env_var)
    if not connection_string:
        sys.exit(f"Missing {sensor.env_var}. Copy .env.example to .env and fill it in.")
    client = IoTHubDeviceClient.create_from_connection_string(connection_string)
    client.connect()
    return client


def send(client, reading):
    """Send one reading as a JSON message. Content type lets Stream Analytics parse it as JSON."""
    from azure.iot.device import Message

    message = Message(json.dumps(reading))
    message.content_type = "application/json"
    message.content_encoding = "utf-8"
    client.send_message(message)


def describe(reading):
    return (
        f"[{reading['timestamp']}] {reading['location']:<13} "
        f"ice={reading['iceThickness']:>5} cm  surface={reading['surfaceTemperature']:>5} C  "
        f"snow={reading['snowAccumulation']:>4} cm  air={reading['externalTemperature']:>5} C"
    )


def main():
    parser = argparse.ArgumentParser(description="Simulate Rideau Canal IoT sensors.")
    parser.add_argument("--dry-run", action="store_true", help="print readings instead of sending them")
    parser.add_argument("--interval", type=float, help="seconds between readings (default: from config)")
    args = parser.parse_args()

    load_dotenv()
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    interval = args.interval or config["sendIntervalSeconds"]
    sensors = [Sensor(s, config["noise"], config["reversion"]) for s in config["sensors"]]

    if not args.dry_run:
        for sensor in sensors:
            sensor.client = connect(sensor)
            print(f"Connected {sensor.location} as device '{sensor.device_id}'")

    print(f"Sending a reading from each of {len(sensors)} sensors every {interval:g}s. Press Ctrl+C to stop.")
    sent = 0
    try:
        while True:
            started = time.monotonic()
            for sensor in sensors:
                reading = sensor.next_reading()
                try:
                    if not args.dry_run:
                        send(sensor.client, reading)
                    sent += 1
                    print(describe(reading))
                except Exception as error:  # one failed send must not stop the other sensors
                    print(f"{sensor.location}: send failed ({error})", file=sys.stderr)
            time.sleep(max(0.0, interval - (time.monotonic() - started)))
    except KeyboardInterrupt:
        print(f"\nStopped. {sent} messages sent.")
    finally:
        for sensor in sensors:
            if sensor.client:
                sensor.client.shutdown()


if __name__ == "__main__":
    main()
