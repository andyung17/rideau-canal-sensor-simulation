# Rideau Canal Sensor Simulation

This repository simulates IoT sensors for the Rideau Canal monitoring system. There are Three simulated devices located in Dow's Lake, Fifth Avenue, NAC that send a JSON reading to Azure IoT Hub every 10 seconds. This uses MQTT to communicate with the IoT Hub to send data about the Canal for the NCC to know if the Canal is safe to skate.

## 1. Overview

### What the simulator does

- Runs three simulated sensors 
- Every 10 seconds, each sensor sends readings that contain ice thickness, surface temperature, snow accumulation and external temperature
- Each sensor connects to IoT Hub as its own device each with their unique connection string in IoT Hub. This allows IoT Hub to show three devices sending data.
- Values differ by a small margin that uses `random.gauss` to ensure changes are not spardic and are show meaningful real-world changes that may be observed

The table below outlines some results the sensors may indicate
| Location | Typical result | Why |
|---|---|---|
| Dow's Lake | Safe | ice about 34 cm with surface temperature about -4.5 °C |
| Fifth Avenue | Caution, sometimes Unsafe | ice about 27 cm with surface temperature close to 0 °C |
| NAC | Safe, sometimes Caution | ice about 31.5 cm with surface temperature about -3 °C |

### Technologies used

- Python
- https://pypi.org/project/azure-iot-device/

## 2. Prerequisites

- Python 3.9
- Azure IoT Hub with three registered devices
- The device connection strings (should have three seperate ones)

### Register the devices

Create one device per location in your IoT Hub. Can be done in the portal or using the Azure CLI 

| Location | Device ID |
|---|---|
| Dow's Lake | `dows-lake` |
| Fifth Avenue | `fifth-avenue` |
| NAC | `nac` |

With the Azure CLI:

```bash
az iot hub device-identity create --hub-name <your-hub> --device-id dows-lake
az iot hub device-identity create --hub-name <your-hub> --device-id fifth-avenue
az iot hub device-identity create --hub-name <your-hub> --device-id nac
```

## 3. Installation

```bash
git clone https://github.com/andyung17/rideau-canal-sensor-simulation
cd rideau-canal-sensor-simulation

python -m venv .venv
```

Activate the virtual environment:

```bash
.venv\Scripts\activate.bat
```

Then install the dependencies:

```bash
pip install -r requirements.txt
```

## 4. Configuration

### Connection strings (`.env`)

Copy the example environment into a `.env` file

```bash
cp .env.example .env
```

Open `.env` and paste each device's connection string

| Variable | Device |
|---|---|
| `DOWS_LAKE_CONNECTION_STRING` | `dows-lake` |
| `FIFTH_AVENUE_CONNECTION_STRING` | `fifth-avenue` |
| `NAC_CONNECTION_STRING` | `nac` |

### Sensor behaviour (`config/sensor_config.json`)

| Key | Meaning |
|---|---|
| `sendIntervalSeconds` | Seconds between readings (10 seconds) |
| `reversion` | How strongly values are pulled back to the baseline. This keeps each step close to resemble real variations in values |
| `noise` | Size of the random step for each of the four metrics |
| `sensors[].deviceId` | Must match the device ID registered in IoT Hub |
| `sensors[].location` | Location name written into every message |
| `sensors[].connectionStringEnv` | Name of the `.env` variable that holds this device's connection string |
| `sensors[].baseline` | Starting and average value for each metric |

## 5. Usage

To try it without azure, `dry run` can be used 

```bash
python sensor_simulator.py --dry-run
```

Then to send real data to IoT Hub with the proper connection strings:

```bash
python sensor_simulator.py
```

Example output:

```
Connected Dow's Lake as device 'dows-lake'
Connected Fifth Avenue as device 'fifth-avenue'
Connected NAC as device 'nac'
Sending a reading from each of 3 sensors every 10s. Press Ctrl+C to stop.
[2026-01-10T15:30:00Z] Dow's Lake    ice= 33.9 cm  surface=-4.58 C  snow= 5.9 cm  air=-7.15 C
[2026-01-10T15:30:00Z] Fifth Avenue  ice=27.09 cm  surface=-1.47 C  snow= 8.9 cm  air=-4.34 C
[2026-01-10T15:30:00Z] NAC           ice=31.26 cm  surface=-3.28 C  snow= 4.7 cm  air= -6.1 C
```

Press **Ctrl+C** to stop. It prints messages that were sent to IoT Hub.

Note: leave it running for at least 30 minutes so Stream Analytics has several 5-minute windows to aggregate and the
dashboard has data for its visualizations and charts.

## 6. Code structure

Everything is in `sensor_simulator.py`:

| Part | What it does |
|---|---|
| `Sensor` class | Holds one device's location, baseline and current values, and its IoT Hub client |
| `Sensor.next_reading()` | Takes one step of the random walk and returns the JSON-ready reading |
| `connect(sensor)` | Opens the sensor's own IoT Hub connection from its `.env` connection string |
| `send(client, reading)` | Sends the reading as a JSON message with `application/json` content type |
| `describe(reading)` | Formats one console line |
| `main()` | Reads the config, connects the devices, then loops every 10 seconds until Ctrl+C |

How a reading is made: each metric moves by `pull + noise`, where `pull = (baseline - current) * reversion` and `noise` is a random
number from a normal distribution. Ice and snow never go below 0. If one send fails, the error is printed and the other sensors keep going.

## 7. Sensor data format

Each message is one JSON object:

| Field | Type | Unit | Description |
|---|---|---|---|
| `deviceId` | string | | IoT Hub device ID, e.g. `dows-lake` |
| `location` | string | | `Dow's Lake`, `Fifth Avenue` or `NAC` |
| `timestamp` | string | UTC | ISO 8601, e.g. `2026-01-10T15:30:00Z`. Stream Analytics uses it for event time (`TIMESTAMP BY timestamp`) |
| `iceThickness` | number | cm | Ice thickness |
| `surfaceTemperature` | number | °C | Ice surface temperature |
| `snowAccumulation` | number | cm | Snow on the ice |
| `externalTemperature` | number | °C | Air temperature |

JSON schema:

```json
{
  "type": "object",
  "required": ["deviceId", "location", "timestamp", "iceThickness", "surfaceTemperature", "snowAccumulation", "externalTemperature"],
  "properties": {
    "deviceId": { "type": "string" },
    "location": { "type": "string", "enum": ["Dow's Lake", "Fifth Avenue", "NAC"] },
    "timestamp": { "type": "string", "format": "date-time" },
    "iceThickness": { "type": "number", "minimum": 0 },
    "surfaceTemperature": { "type": "number" },
    "snowAccumulation": { "type": "number", "minimum": 0 },
    "externalTemperature": { "type": "number" }
  }
}
```

Example message:

```json
{
  "deviceId": "nac",
  "location": "NAC",
  "timestamp": "2026-01-10T15:30:10Z",
  "iceThickness": 31.62,
  "surfaceTemperature": -2.93,
  "snowAccumulation": 5.07,
  "externalTemperature": -6.0
}
```

The messages are sent with content type `application/json` and encoding `utf-8`, so the Stream Analytics input can use the
JSON serialization format.

## 8. Troubleshooting

| Problem | Likely cause and fix |
|---|---|
| `Missing DOWS_LAKE_CONNECTION_STRING...` | There is no `.env` file, or the variable is empty or misspelled. Copy `.env.example` to `.env` and paste the strings |
| `ModuleNotFoundError: No module named 'azure'` or `'dotenv'` | The dependencies aren't installed in the active environment. Activate the virtual environment, then run `pip install -r requirements.txt` |
| PowerShell says running scripts is disabled when activating the venv | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or use `.venv\Scripts\activate.bat` in Command Prompt |
| `error: externally-managed-environment` | Use a virtual environment (`python -m venv .venv`) rather than installing system-wide |
| `Unauthorized` or connection refused when connecting | The connection string is wrong or for a different device. Copy it again from the portal, and make sure it is the **device** string (it contains `DeviceId=`), not the hub's `iothubowner` string |
| `Device not found` | The device ID isn't registered in the hub. Create it, or change `deviceId` in `config/sensor_config.json` to match |
| Connects, but no messages appear in IoT Hub metrics | Metrics can lag by a few minutes. Check you are looking at the right hub and the time range includes now |
| Messages arrive but Stream Analytics shows no output | The query must read `location` and `timestamp` exactly as spelled above, and the input must use JSON format with UTF-8 encoding |
| `send failed (...)` printed repeatedly | The network dropped. The SDK retries on its own; if it continues, stop with Ctrl+C and start again |
| Every value looks identical | You may be running an old copy. Run with `--dry-run` and check that values change a little each time |

## References

- https://learn.microsoft.com/azure/iot-hub/quickstart-send-telemetry-python
- https://pypi.org/project/azure-iot-device/
