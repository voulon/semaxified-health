import os
import sys
from datetime import datetime, timedelta
from auth import get_credentials
from client import GoogleHealthClient

def format_timestamp(dt: datetime) -> str:
    """Formats a datetime object as an RFC-3339 string (UTC)."""
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

def main():
    print("====================================================")
    print("       Google Health API Connectivity Verifier      ")
    print("====================================================\n")

    try:
        # Step 1: Authenticate and get credentials
        print("[Step 1] Requesting Google Account credentials...")
        creds = get_credentials()
        print("[SUCCESS] Credentials loaded successfully.\n")

        # Step 2: Initialize client
        print("[Step 2] Initializing Google Health API client...")
        client = GoogleHealthClient(creds)
        print("[SUCCESS] Client initialized.\n")

        # Step 3: Define query window (last 7 days)
        now = datetime.utcnow()
        start_date = now - timedelta(days=7)
        start_time_str = format_timestamp(start_date)
        print(f"[Step 3] Querying data from the last 7 days (since {start_time_str})...\n")

        # Step 4: Fetch and summarize data
        data_types = [
            ("sleep", client.get_sleep_data),
            ("active-minutes", client.get_active_minutes),
            ("active-energy-burned", client.get_active_energy_burned),
            ("daily-heart-rate-variability", client.get_daily_heart_rate_variability),
            ("heart-rate", client.get_heart_rate)
        ]

        for label, fetch_func in data_types:
            print(f"--- Fetching {label} ---")
            try:
                data = fetch_func(start_time_str)
                print(f"[SUCCESS] Retrieved {len(data)} data points for {label}.")
                if data:
                    print("Sample Data Point:")
                    # Print the first sample formatted nicely
                    import json
                    print(json.dumps(data[0], indent=2))
                else:
                    print("No data points found in this period.")
            except Exception as e:
                print(f"[ERROR] Failed to fetch {label}: {e}", file=sys.stderr)
            print()

        print("====================================================")
        print("[COMPLETE] Verification script finished.")
        print("If you saw [SUCCESS] for the data types, your API works!")
        print("====================================================")

    except Exception as err:
        print(f"\n[CRITICAL FAILURE] Verification failed: {err}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
