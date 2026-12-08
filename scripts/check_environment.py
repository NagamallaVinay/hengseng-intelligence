"""Check project setup without running actors, searches, or model generation."""

import argparse
import http.client
import os
import re
from importlib import import_module
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEPENDENCIES = {
    "apify-client": "apify_client",
    "exa-py": "exa_py",
    "yfinance": "yfinance",
    "exchange-calendars": "exchange_calendars",
    "google-genai": "google.genai",
    "pydantic": "pydantic",
    "python-dotenv": "dotenv",
    "pandas": "pandas",
    "numpy": "numpy",
    "scikit-learn": "sklearn",
    "joblib": "joblib",
    "streamlit": "streamlit",
    "plotly": "plotly",
    "pytest": "pytest",
}
API_KEYS = ("APIFY_TOKEN", "EXA_API_KEY", "GEMINI_API_KEY")
ACTOR_IDS = (
    "APIFY_HKEX_SOURCE_1_ACTOR_ID",
    "APIFY_HKEX_SOURCE_2_ACTOR_ID",
    "APIFY_KRX_SOURCE_1_ACTOR_ID",
    "APIFY_KRX_SOURCE_2_ACTOR_ID",
)
PROVIDER_HOSTS = {
    "Apify": "api.apify.com",
    "Exa": "api.exa.ai",
    "Gemini": "generativelanguage.googleapis.com",
}


def check_imports():
    compatible = True
    for package, module in DEPENDENCIES.items():
        try:
            import_module(module)
        except Exception:
            print(f"FAIL import {package}")
            compatible = False
        else:
            print(f"OK import {package}")
    return compatible


def http_status(host, method, path, headers=None):
    """Return only the status. Keep provider bodies and auth headers out of logs."""
    connection = http.client.HTTPSConnection(host, timeout=10)
    try:
        connection.request(method, path, headers=headers or {})
        with connection.getresponse() as response:
            return response.status
    except (OSError, http.client.HTTPException, ValueError):
        return None
    finally:
        connection.close()


def check_reachability():
    reachable = True
    for provider, host in PROVIDER_HOSTS.items():
        status = http_status(host, "HEAD", "/")
        if status is None:
            print(f"FAIL {provider} HTTPS probe could not complete")
            reachable = False
        elif status >= 500:
            print(f"FAIL {provider} HTTPS probe returned HTTP {status}")
            reachable = False
        else:
            print(f"OK {provider} HTTPS host responded (HTTP {status})")
    return reachable


def check_metadata(provider, path, headers):
    status = http_status(PROVIDER_HOSTS[provider], "GET", path, headers)
    if status is None:
        print(f"FAIL {provider} metadata request could not complete")
        return False
    if status != 200:
        print(f"FAIL {provider} metadata request returned HTTP {status}")
        return False
    print(f"OK {provider} authenticated metadata request")
    return True


def verify_credentials(settings, gemini_model):
    authenticated = True
    if settings["APIFY_TOKEN"]:
        authenticated = check_metadata(
            "Apify", "/v2/users/me", {"Authorization": f"Bearer {settings['APIFY_TOKEN']}"}
        )
    else:
        print("SKIP Apify authentication (missing APIFY_TOKEN)")

    if settings["GEMINI_API_KEY"] and gemini_model:
        gemini_ok = check_metadata(
            "Gemini", f"/v1beta/models/{gemini_model}",
            {"x-goog-api-key": settings["GEMINI_API_KEY"]},
        )
        authenticated = authenticated and gemini_ok
    else:
        print("SKIP Gemini metadata (missing key or invalid model setting)")

    print("SKIP Exa key validation (Search is metered; HTTPS reachability checked separately)")
    return authenticated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=PROJECT_ROOT / ".env")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--online", action="store_true", help="Probe provider HTTPS hosts without keys.")
    mode.add_argument(
        "--verify-credentials", action="store_true",
        help="Probe hosts and check Apify account and Gemini model metadata.",
    )
    args = parser.parse_args()

    imports_ok = check_imports()
    file_values = {}
    config_ok = True
    if args.env_file.is_file():
        try:
            from dotenv import dotenv_values

            file_values = dotenv_values(args.env_file, encoding="utf-8-sig", interpolate=False)
        except (ImportError, OSError, UnicodeError):
            print("FAIL could not read environment file")
            config_ok = False
    else:
        print("INFO environment file absent; checking process environment")

    settings = {
        key: (os.environ.get(key, file_values.get(key)) or "").strip()
        for key in (*API_KEYS, *ACTOR_IDS, "GEMINI_MODEL")
    }
    for key in API_KEYS:
        print(f"{key}: {'present' if settings[key] else 'missing'}")
    for key in ACTOR_IDS:
        print(f"{key}: {'configured' if settings[key] else 'unset (optional for Phase 2)'}")

    gemini_model = settings["GEMINI_MODEL"] or DEFAULT_GEMINI_MODEL
    if not re.fullmatch(r"gemini-[a-z0-9][a-z0-9.-]*", gemini_model):
        print("FAIL GEMINI_MODEL must be a Gemini model ID")
        gemini_model = None
        config_ok = False
    else:
        print("GEMINI_MODEL: configured" if settings["GEMINI_MODEL"] else "GEMINI_MODEL: using default")

    online_ok = True
    auth_ok = True
    if args.online or args.verify_credentials:
        online_ok = check_reachability()
    else:
        print("SKIP network probes (use --online for unauthenticated HTTPS checks)")
    if args.verify_credentials:
        auth_ok = verify_credentials(settings, gemini_model)

    keys_present = all(settings[key] for key in API_KEYS)
    return 0 if imports_ok and config_ok and keys_present and online_ok and auth_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
