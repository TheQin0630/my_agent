import os
import socket
import time


def wait_for(host: str, port: int, name: str, timeout_seconds: int = 90) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=2):
                print(f"{name} is ready", flush=True)
                return
        except OSError:
            time.sleep(1)
    raise RuntimeError(f"Timed out waiting for {name} at {host}:{port}")


if __name__ == "__main__":
    wait_for(os.getenv("POSTGRES_HOST", "postgres"), 5432, "PostgreSQL")
    wait_for(os.getenv("QDRANT_HOST", "qdrant"), 6333, "Qdrant")
