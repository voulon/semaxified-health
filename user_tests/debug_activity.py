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
    start_date = now - timedelta(days=2) # last 2 days
    start_time_str = start_date.strftime("%Y-%m-%dT%H:%M:%SZ")
    
    print("Fetching active-minutes data...")
    active_data = client.get_active_minutes(start_time_str)
    if active_data:
        print(f"Total active-minutes points: {len(active_data)}")
        print("First active-minutes data point structure:")
        print(json.dumps(active_data[0], indent=2))
    else:
        print("No active-minutes data found.")
        
    print("\nFetching active-energy-burned data...")
    calorie_data = client.get_active_energy_burned(start_time_str)
    if calorie_data:
        print(f"Total active-energy-burned points: {len(calorie_data)}")
        print("First active-energy-burned data point structure:")
        print(json.dumps(calorie_data[0], indent=2))
    else:
        print("No active-energy-burned data found.")

if __name__ == "__main__":
    main()
