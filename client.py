import logging
from typing import List, Dict, Any, Optional
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.credentials import Credentials

# Set up logging
logger = logging.getLogger("GoogleHealthClient")
logging.basicConfig(level=logging.INFO)

BASE_URL = "https://health.googleapis.com/v4"


class GoogleHealthClient:
    """Client for interacting with the Google Health API (REST endpoints)."""

    def __init__(self, credentials: Credentials):
        """Initializes the client using authenticated google.oauth2 credentials."""
        self.session = AuthorizedSession(credentials)

    def _get_data_points(self, data_type: str, start_time_rfc3339: Optional[str] = None) -> List[Dict[str, Any]]:
        """Generic method to fetch data points for a specific data type from the API."""
        url = f"{BASE_URL}/users/me/dataTypes/{data_type}/dataPoints"
        params: Dict[str, Any] = {}
        if start_time_rfc3339:
            # Map kebab-case data type to snake_case for the AIP-160 filter parameter
            snake_data_type = data_type.replace("-", "_")
            if data_type == "sleep":
                filter_field = "sleep.interval.end_time"
                val = start_time_rfc3339
            elif data_type == "heart-rate":
                filter_field = "heart_rate.sample_time.physical_time"
                val = start_time_rfc3339
            elif data_type == "daily-heart-rate-variability":
                filter_field = "daily_heart_rate_variability.date"
                val = start_time_rfc3339.split("T")[0]
            else:
                filter_field = f"{snake_data_type}.interval.start_time"
                val = start_time_rfc3339

            params["filter"] = f'{filter_field} >= "{val}"'
        logger.info(f"Fetching {data_type} data from: {url} with filter: {params.get('filter', 'None')}")
        
        data_points = []
        next_page_token = None

        while True:
            if next_page_token:
                params["pageToken"] = next_page_token

            response = self.session.get(url, params=params)
            
            # Check for HTTP errors
            if response.status_code != 200:
                logger.error(f"Failed to fetch {data_type} data. Status code: {response.status_code}, Body: {response.text}")
                response.raise_for_status()

            payload = response.json()
            points = payload.get("dataPoints", [])
            data_points.extend(points)

            # Handle pagination
            next_page_token = payload.get("nextPageToken")
            if not next_page_token:
                break

        logger.info(f"Retrieved {len(data_points)} data points for {data_type}.")
        return data_points

    def get_sleep_data(self, start_time: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieves sleep session and sleep stage records."""
        return self._get_data_points("sleep", start_time)

    def get_active_minutes(self, start_time: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieves active minutes data."""
        return self._get_data_points("active-minutes", start_time)

    def get_active_energy_burned(self, start_time: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieves calories burned during activity (excluding BMR) in kcal."""
        return self._get_data_points("active-energy-burned", start_time)

    def get_daily_heart_rate_variability(self, start_time: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieves daily aggregated heart rate variability (HRV) metrics."""
        return self._get_data_points("daily-heart-rate-variability", start_time)

    def get_heart_rate(self, start_time: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieves fine-grained heart rate samples."""
        return self._get_data_points("heart-rate", start_time)
