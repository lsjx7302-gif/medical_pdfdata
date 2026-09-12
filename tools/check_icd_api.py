import json
import sys
import urllib.error
import urllib.request


BASE_URL = "http://localhost:8000"


def request_json(path):
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        headers={
            "Accept": "application/json",
            "Accept-Language": "zh",
            "API-Version": "v2",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as response:
        body = response.read().decode("utf-8")
    return json.loads(body)


def main():
    try:
        data = request_json("/icd/release/11/2026-01/mms")
    except urllib.error.URLError as exc:
        print(f"ICD-API is not reachable at {BASE_URL}: {exc}")
        return 1
    except Exception as exc:
        print(f"ICD-API responded, but health check failed: {exc}")
        return 1

    title = data.get("title") or data.get("@title") or {}
    if isinstance(title, dict):
        title = title.get("@value") or title.get("value") or title

    print("ICD-API local service is reachable.")
    print(f"Base URL: {BASE_URL}")
    print(f"Release endpoint title: {title}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
