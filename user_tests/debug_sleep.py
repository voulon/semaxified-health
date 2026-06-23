import os
import sys
import json
from datetime import datetime, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from auth import get_credentials
from client import GoogleHealthClient

def main():
    creds = get_credentials()
    client = GoogleHealthClient(creds)
    
    now = datetime.utcnow()
    start_date = now - timedelta(days=7)
    start_time_str = start_date.strftime("%Y-%m-%dT%H:%M:%SZ")
    
    print("Fetching sleep data...")
    sleep_data = client.get_sleep_data(start_time_str)
    if sleep_data:
        print(f"Total sleep data points: {len(sleep_data)}")
        print("First sleep data point structure:")
        print(json.dumps(sleep_data[0], indent=2))
    else:
        print("No sleep data found.")

if __name__ == "__main__":
    main()
