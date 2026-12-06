import argparse
import json
from html import unescape
from urllib.request import urlopen


def main() -> None:
    parser = argparse.ArgumentParser(description="Check live ParkVision services")
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--web", default="http://127.0.0.1:3000")
    args = parser.parse_args()

    with urlopen(f"{args.api.rstrip('/')}/health", timeout=5) as response:
        health = json.load(response)
    version = health.get("version")
    if (
        health.get("status") != "ok"
        or health.get("service") != "parkvision-api"
        or not isinstance(version, str)
        or not version
    ):
        raise SystemExit(f"Unexpected API response: {health}")

    with urlopen(args.web, timeout=10) as response:
        html = response.read().decode("utf-8")
    if 'data-backend-status="connected"' not in html:
        raise SystemExit("Homepage did not report a successful API connection")
    title = "ParkVision — Real-Time Parking Occupancy Detection & Analytics"
    if f"<title>{title}</title>" not in unescape(html):
        raise SystemExit("Homepage did not render the official ParkVision title")

    print(f"ParkVision title, API {version}, and web-to-API connection verified")


if __name__ == "__main__":
    main()
