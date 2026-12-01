"""Translate ready web input samples into measured facts for local dialogue."""

from ...device_facts import SensorObservation
from ...sensor_input import number
from .light_advice import calibrated_percent


# Input snapshot ID, sample type, device, quantity, field, and observed unit.
_CHANNELS = (
    ("light_relative", "light_relative", "mcp3008", "light_relative", "raw", "%"),
    ("climate", "climate", "dht11", "temperature", "temperature_c", "°C"),
    ("climate", "climate", "dht11", "humidity", "humidity_percent", "%"),
    ("bh1750", "light", "bh1750", "light", "lux", "lx"),
    ("adxl345", "tilt", "adxl345", "tilt", "degrees", "°"),
)


def hardware_observations(current, calibration) -> dict[str, SensorObservation]:
    """Project a current Inputs.snapshot, which has already expired old samples."""
    observations = {}
    for sensor, sample_type, device, kind, field, unit in _CHANNELS:
        record = current.get(sensor, {})
        source, status = record.get("source"), record.get("state")
        if source != "hardware" or status != "ready" or record.get("type") != sample_type:
            continue
        value = record.get("data", {}).get(field)
        if kind == "light_relative":
            if not calibration or type(value) is not int or not 0 <= value <= 1023:
                continue
            value = calibrated_percent(value, **calibration)
        try:
            value = number(value)
            captured = number(record.get("sample_at"))
        except (ValueError, OverflowError):
            continue
        observations[kind] = SensorObservation(device, kind, value, unit, captured, source, status)
    return observations
