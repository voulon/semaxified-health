import os
import json
import sys
from typing import List
from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

# Load environment variables
load_dotenv()

# Define the precise Google Health API scopes required for sleep, activity, and cardiorespiratory metrics
SCOPES: List[str] = [
    "https://www.googleapis.com/auth/googlehealth.sleep.readonly",
    "https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly",
    "https://www.googleapis.com/auth/googlehealth.health_metrics_and_measurements.readonly"
]

CREDENTIALS_FILE = os.getenv("GOOGLE_CLIENT_SECRETS_FILE", "credentials.json")
TOKEN_FILE = os.getenv("GOOGLE_TOKEN_FILE", "token.json")


def check_credentials_file() -> None:
    """Verifies if the credentials.json file exists and prints instructions if missing."""
    if not os.path.exists(CREDENTIALS_FILE):
        print(f"\n[ERROR] '{CREDENTIALS_FILE}' was not found in the project root.", file=sys.stderr)
        print("To configure access to the Google Health API, please do the following:", file=sys.stderr)
        print("  1. Create a Google Cloud project at https://console.cloud.google.com/", file=sys.stderr)
        print("  2. Enable the 'Google Health API' in your project.", file=sys.stderr)
        print("  3. Configure the OAuth Consent Screen, set user status to 'Testing', and add your account to the Test Users list.", file=sys.stderr)
        print("  4. Go to Credentials -> Create Credentials -> OAuth client ID.", file=sys.stderr)
        print("  5. Set type to 'Web application' and add redirect URI: http://localhost:8080/", file=sys.stderr)
        print(f"  6. Download the client secrets JSON, rename it to '{CREDENTIALS_FILE}', and place it in this directory.", file=sys.stderr)
        print(file=sys.stderr)
        raise FileNotFoundError(f"Missing {CREDENTIALS_FILE}")


def get_credentials() -> Credentials:
    """Loads existing credentials from token.json or runs the OAuth 2.0 flow to acquire them."""
    creds = None

    # Load cached token if it exists
    if os.path.exists(TOKEN_FILE):
        try:
            creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
        except Exception as e:
            print(f"[WARNING] Failed to load cached token from {TOKEN_FILE}: {e}")

    # If credentials are not valid (missing, expired), request a fresh authentication
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                print("Refreshing expired Google Health API access token...")
                creds.refresh(Request())
            except Exception as e:
                print(f"[WARNING] Failed to refresh token: {e}. Re-authenticating...")
                creds = None

        if not creds:
            check_credentials_file()
            print("Starting Google OAuth 2.0 flow. Opening browser...")
            
            # Detect client type to determine port configuration
            client_type = "installed"
            try:
                with open(CREDENTIALS_FILE, "r") as f:
                    client_data = json.load(f)
                    if "web" in client_data:
                        client_type = "web"
            except Exception:
                pass

            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            if client_type == "web":
                print("Detected 'Web Application' client type. Using redirect port 8080...")
                creds = flow.run_local_server(port=8080)
            else:
                print("Detected 'Desktop Application' client type. Using dynamic port...")
                creds = flow.run_local_server()

        # Cache the valid credentials for subsequent runs
        try:
            with open(TOKEN_FILE, "w") as token:
                token.write(creds.to_json())
            print(f"Cached access token saved successfully to {TOKEN_FILE}.")
        except Exception as e:
            print(f"[ERROR] Failed to save token cache: {e}", file=sys.stderr)

    return creds


if __name__ == "__main__":
    try:
        get_credentials()
        print("\n[SUCCESS] Authentication flow finished. Credentials verified.")
    except Exception as err:
        print(f"\n[FAILURE] Authentication flow failed: {err}", file=sys.stderr)
        sys.exit(1)
