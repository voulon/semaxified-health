import pytest
from fastapi.testclient import TestClient
from server import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "timestamp" in data

from unittest.mock import patch, MagicMock

def test_get_profile_endpoint():
    # Mock load_profile to return a clean profile object
    from profile_manager import UserProfile
    mock_profile = UserProfile()
    mock_profile.user_constraints.weekday_wakeup_time = "08:15"
    
    with patch("server.load_profile", return_value=mock_profile):
        response = client.get("/api/profile")
        assert response.status_code == 200
        data = response.json()
        assert data["user_constraints"]["weekday_wakeup_time"] == "08:15"


def test_post_profile_endpoint():
    from profile_manager import UserProfile
    mock_profile = UserProfile()
    mock_profile.user_constraints.earliest_bedtime = "22:15"
    
    with patch("server.update_profile", return_value=mock_profile):
        payload = {
            "updates": {
                "user_constraints": {
                    "earliest_bedtime": "22:15"
                }
            }
        }
        response = client.post("/api/profile", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["user_constraints"]["earliest_bedtime"] == "22:15"


@patch("server.get_credentials")
@patch("server.GoogleHealthClient")
@patch("server.process_sleep_advisor_metrics")
def test_get_metrics_endpoint(mock_process, mock_client_class, mock_creds):
    # Mock metrics pipeline outputs
    mock_client_instance = MagicMock()
    mock_client_class.return_value = mock_client_instance
    mock_client_instance.get_sleep_data.return_value = [{"sleep": {"interval": {"startTime": "2026-06-22T23:00:00Z", "endTime": "2026-06-23T07:00:00Z"}}}]
    mock_client_instance.get_active_minutes.return_value = []
    mock_client_instance.get_active_energy_burned.return_value = []
    
    mock_results = {"status": "success", "calculated_metrics": {}}
    mock_process.return_value = mock_results
    
    response = client.get("/api/metrics")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"


@patch("server.get_advisor_metrics")
@patch("server.query_advisor")
@patch("server.load_profile")
def test_post_advise_endpoint(mock_load, mock_query, mock_metrics):
    from profile_manager import UserProfile
    mock_load.return_value = UserProfile()
    mock_metrics.return_value = {"calculated_metrics": {}}
    
    mock_advice = {
        "response_type": "analysis",
        "text": "Good job sleeping",
        "analysis_points": [],
        "recommendations": []
    }
    mock_query.return_value = {"advice": mock_advice, "updates_applied": False}
    
    payload = {
        "baseline_sleep_target": 8.0,
        "session_id": "test-session"
    }
    response = client.post("/api/advise", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["advice"]["text"] == "Good job sleeping"
    assert data["advice"]["response_type"] == "analysis"
    assert data["updates_applied"] is False
    # Verify that get_advisor_metrics was called with overridden target
    mock_metrics.assert_called_with(baseline_target=8.0)


@patch("server.get_advisor_metrics")
@patch("server.query_advisor")
@patch("server.load_profile")
def test_post_chat_endpoint(mock_load, mock_query, mock_metrics):
    from profile_manager import UserProfile
    mock_load.return_value = UserProfile()
    mock_metrics.return_value = {"calculated_metrics": {}}
    
    mock_advice = {
        "response_type": "chat",
        "text": "Sure, sleeping early will help.",
        "habit_update": None
    }
    mock_query.return_value = {"advice": mock_advice, "updates_applied": False}
    
    payload = {
        "session_id": "test-session",
        "message": "Should I sleep earlier?",
        "baseline_sleep_target": 8.0
    }
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["advice"]["text"] == "Sure, sleeping early will help."
    assert data["advice"]["response_type"] == "chat"
    assert data["updates_applied"] is False
    # Verify query_advisor was called with correct parameters
    mock_query.assert_called_with(
        {"calculated_metrics": {}},
        profile_path="profile.json",
        papers_path="research/papers.json",
        session_id="test-session",
        user_message="Should I sleep earlier?"
    )


@patch("server.reset_session")
def test_post_chat_reset_endpoint(mock_reset_session):
    payload = {
        "session_id": "test-session"
    }
    response = client.post("/api/chat/reset", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    mock_reset_session.assert_called_with("test-session")

