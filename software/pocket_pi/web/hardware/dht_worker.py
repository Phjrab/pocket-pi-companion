"""DHT11 PulseIn reader. Run in a separate process so a blocked read can be stopped."""
import json
import sys
import time


def main(pin):
    import adafruit_dht
    import board

    sensor = adafruit_dht.DHT11(getattr(board, f"D{pin}"), use_pulseio=True)
    failures = 0
    try:
        while failures < 3:
            try:
                temperature, humidity = sensor.temperature, sensor.humidity
                if temperature is None or humidity is None:
                    raise RuntimeError("empty DHT11 sample")
                print(json.dumps([time.monotonic(), temperature, humidity], allow_nan=False), flush=True)
                failures = 0
            except RuntimeError:
                failures += 1
            time.sleep(3)
    finally:
        sensor.exit()


if __name__ == "__main__":
    main(int(sys.argv[1]))
