#!/usr/bin/env python3
"""Boot dockerized Apache Jena Fuseki, run the integration suite, tear down.

Wraps the three steps the Fuseki integration tests need into one command
with guaranteed cleanup (the container is always stopped, even if the tests
fail or the run is interrupted):

    docker compose -f docker-compose.fuseki.yml up -d --wait
    HOLONIC_FUSEKI_REQUIRED=1 pytest --integration -m integration src/holonic/test
    docker compose -f docker-compose.fuseki.yml down --volumes

The container log is printed when the container or a test fails.

``HOLONIC_FUSEKI_REQUIRED=1`` makes the integration tests fail rather than
skip when the server or its dataset does not answer, so a run of this script
cannot pass without having tested against Fuseki.

Usage (pixi)::

    pixi run test-integration

Requires Docker (with the Compose plugin) on PATH. Exits non-zero if the
container fails to start or any integration test fails.
"""

from __future__ import annotations

import os
import subprocess
import sys

COMPOSE = ["docker", "compose", "-f", "docker-compose.fuseki.yml"]
PYTEST = ["pytest", "--integration", "-m", "integration", "src/holonic/test"]


def main() -> int:
    """Start Fuseki, run the integration suite, tear down; return its exit code."""
    try:
        up = subprocess.run([*COMPOSE, "up", "-d", "--wait"], check=False)
    except FileNotFoundError:
        print(
            "docker (with the compose plugin) is required for test-integration",
            file=sys.stderr,
        )
        return 127
    if up.returncode != 0:
        print("Fuseki container failed to become healthy", file=sys.stderr)
        subprocess.run([*COMPOSE, "logs"], check=False)
        subprocess.run([*COMPOSE, "down", "--volumes"], check=False)
        return up.returncode

    returncode = 1
    try:
        env = {**os.environ, "HOLONIC_FUSEKI_REQUIRED": "1"}
        returncode = subprocess.run(PYTEST, check=False, env=env).returncode
    finally:
        if returncode != 0:
            subprocess.run([*COMPOSE, "logs", "--tail", "200"], check=False)
        subprocess.run([*COMPOSE, "down", "--volumes"], check=False)
    return returncode


if __name__ == "__main__":
    sys.exit(main())
