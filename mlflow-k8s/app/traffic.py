"""Generate a small, repeatable load through the same Service as clients."""

import time
from http.client import HTTPException

from app.probe import SERVICE, request


def main():
    # A two-minute cycle includes small files and large jobs at varying concurrency.
    start = time.monotonic()
    index = 0
    while True:
        phase = int((time.monotonic() - start) // 30) % 4
        payload = {
            "input_mb": (512, 2048, 4096, 1024)[phase] + (index * 71) % 512,
            "workers": 2 + index % 8,
            "queue_depth": 4 * phase + index % 6,
        }
        try:
            request(SERVICE, "/predict", 200, payload)
        except (OSError, HTTPException, RuntimeError) as error:
            print(f"Traffic sample failed: {error}", flush=True)
        index += 1
        time.sleep((0.5, 0.25, 0.33, 1.0)[phase])


if __name__ == "__main__":
    main()
