"""Verify direct API, proxied API, dashboard, persistence and checkpoint readiness."""

import argparse
import json
import sys
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


MODES = {
    "application-only": "Application-Only",
    "quick-demo": "Quick Demo",
    "full-research": "Full Research",
}


def fetch(url: str, timeout: float) -> bytes:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ValueError("Service URLs must specify an HTTP host.")
    # Use the host the browser uses through the loopback port, even on the internal network.
    host = f"localhost:{parts.port}" if parts.port else "localhost"
    request = Request(url, headers={"Host": host})
    with urlopen(request, timeout=timeout) as response:
        return response.read(4 * 1024 * 1024)


def verify(api: str, frontend: str, timeout: float) -> dict:
    direct_health = json.loads(fetch(api + "/api/v1/health", timeout))
    if direct_health.get("status") != "ok" or direct_health.get("database_initialized") is not True:
        raise ValueError("API or SQLite readiness failed.")
    if b"CardioVision AI" not in fetch(frontend + "/", timeout):
        raise ValueError("The frontend did not serve the CardioVision application.")
    proxy_health = json.loads(fetch(frontend + "/api/v1/health", timeout))
    if proxy_health != direct_health:
        raise ValueError("The frontend API proxy did not reach the ready API.")
    status = json.loads(fetch(frontend + "/api/v1/system/status?verify_model=true", timeout))
    if status.get("database_initialized") is not True or status.get("mode") not in MODES:
        raise ValueError("System status is missing its database or deployment state.")
    model = status.get("model", {})
    if model.get("available") and model.get("load_status") != "loaded":
        raise ValueError("The selected checkpoint did not complete its inference load check.")
    if model.get("load_status") == "failed":
        print("Checkpoint load failed. Core services are ready with inference unavailable.", file=sys.stderr)
    return status


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frontend-url", default="http://frontend:8080")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--timeout", type=float, default=30)
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    deadline = time.monotonic() + args.timeout
    remaining = args.timeout
    problem = "No health response"
    while remaining > 0:
        try:
            status = verify(args.api_url.rstrip("/"), args.frontend_url.rstrip("/"), min(10, remaining))
        except (OSError, ValueError) as error:
            problem = str(error)
            time.sleep(min(1, max(0, deadline - time.monotonic())))
            remaining = deadline - time.monotonic()
            continue
        print(f"Frontend, API proxy, and SQLite are ready. Mode: {MODES[status['mode']]}.")
        model = status["model"]
        if model.get("available"):
            print(f"Inference: {model['experiment_id']} loaded on {status['device']}.")
        else:
            print("Inference: unavailable. Upload-based vascular analysis and other available tools still work.")
        print("Dataset: verified." if status.get("dataset", {}).get("passed") else "Dataset: research audit unavailable.")
        return 0
    print(f"Service readiness failed: {problem}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
