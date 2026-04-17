import os
import json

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


def refresh_concert_cache(
    url: str | None = None,
    output_path: str = DEFAULT_OUTPUT_PATH,
    request_post=requests.post,
) -> list | dict:
    flow_url = url or os.environ.get("POWER_AUTOMATE_CONCERT_DATA_FLOW_URL")
    if not flow_url:
        raise ValueError("POWER_AUTOMATE_CONCERT_DATA_FLOW_URL is not configured")

    data = fetch_concert_data(flow_url, request_post=request_post)
    write_concert_cache(data, output_path=output_path)
    return data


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
