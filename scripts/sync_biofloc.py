"""Render Cron entry point for the secured Biofloc read-only sync."""
from __future__ import annotations

import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def main() -> int:
    base_url = os.environ.get("AQUACONTA_API_URL", "").rstrip("/")
    token = os.environ.get("BIOFLOC_SYNC_SCHEDULER_TOKEN", "")
    if not base_url or len(token) < 32:
        print("Missing scheduler configuration", file=sys.stderr)
        return 2

    request = Request(
        f"{base_url}/api/v1/internal/integrations/biofloc/sync",
        data=b"",
        headers={"X-Scheduler-Token": token, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=180) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        # Do not print response bodies; they may contain integration diagnostics.
        print(f"Biofloc sync failed with HTTP {exc.code}", file=sys.stderr)
        return 1
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"Biofloc sync request failed: {type(exc).__name__}", file=sys.stderr)
        return 1

    if payload.get("status") != "SUCCEEDED":
        print("Biofloc sync returned an unexpected status", file=sys.stderr)
        return 1

    print(
        "Biofloc sync completed: "
        f"{payload.get('records_read', 0)} records read, "
        f"{payload.get('records_written', 0)} records written"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
