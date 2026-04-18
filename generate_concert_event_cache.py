import os
import json
from datetime import datetime, timezone

from env_defaults import load_default_env
import requests

load_default_env()


DEFAULT_OUTPUT_PATH = "cache/concert_cache.json"


def fetch_concert_data(url: str, request_post=requests.post) -> list | dict:
    response = request_post(url)
    response.raise_for_status()
    return response.json()


def write_concert_cache(data: list | dict, output_path: str = DEFAULT_OUTPUT_PATH) -> None:
    with open(output_path, "w") as json_file:
        json.dump(data, json_file, indent=4)


def build_cache_timestamp(now: datetime | None = None) -> str:
    timestamp = now or datetime.now(timezone.utc)
    return timestamp.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z"
    )


def normalize_concert_event(event: dict) -> dict:
    normalized_event = dict(event)
    normalized_event["isSoldOut"] = (
        normalized_event.get("status") == "soldOut"
        or str(normalized_event.get("statusMsg", "")).strip().lower() == "sold out"
    )
    return normalized_event


def build_concert_cache_payload(
    data: list | dict,
    refreshed_at: str | None = None,
) -> dict:
    if isinstance(data, dict) and "events" in data:
        events = data.get("events", [])
        resolved_refreshed_at = data.get("refreshedAt") or refreshed_at or build_cache_timestamp()
    else:
        events = data
        resolved_refreshed_at = refreshed_at or build_cache_timestamp()

    if not isinstance(events, list):
        raise ValueError("Concert cache payload must contain a list of events")

    return {
        "refreshedAt": resolved_refreshed_at,
        "events": [normalize_concert_event(event) for event in events],
    }


def refresh_concert_cache(
    url: str | None = None,
    output_path: str = DEFAULT_OUTPUT_PATH,
    request_post=requests.post,
) -> list | dict:
    flow_url = url or os.environ.get("POWER_AUTOMATE_CONCERT_DATA_FLOW_URL")
    if not flow_url:
        raise ValueError("POWER_AUTOMATE_CONCERT_DATA_FLOW_URL is not configured")

    data = fetch_concert_data(flow_url, request_post=request_post)
    payload = build_concert_cache_payload(data)
    write_concert_cache(payload, output_path=output_path)
    return payload


def main() -> None:
    try:
        refresh_concert_cache()
        print(f"JSON data saved to {DEFAULT_OUTPUT_PATH}")
    except ValueError as exc:
        print(exc)
    except requests.exceptions.RequestException as exc:
        print(f"An error occurred: {exc}")


if __name__ == "__main__":
    main()
