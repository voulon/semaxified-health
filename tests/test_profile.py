import os
import json
import pytest
from pydantic import ValidationError
from profile_manager import (
    load_profile,
    save_profile,
    update_profile,
    format_profile_for_llm,
    UserProfile,
    UserConstraints,
    HabitGoals
)

@pytest.fixture
def temp_profile_path(tmp_path):
    """Fixture providing a temporary file path for profile tests."""
    return os.path.join(tmp_path, "test_profile.json")


def test_default_profile():
    # Verify instantiating UserProfile yields expected defaults
    profile = UserProfile()
    assert profile.user_constraints.weekday_wakeup_time == "07:30"
    assert profile.user_constraints.weekend_wakeup_time == "09:00"
    assert profile.active_habit_goals.target_sleep_regularity_index == 80.0
    assert profile.user_preferences == []
    assert profile.active_decisions == []


def test_time_validation():
    # Valid times
    UserConstraints(weekday_wakeup_time="08:30")
    UserConstraints(weekend_wakeup_time=None)
    
    # Invalid hour format
    with pytest.raises(ValidationError):
        UserConstraints(weekday_wakeup_time="25:00")
        
    # Invalid minute format
    with pytest.raises(ValidationError):
        UserConstraints(weekday_wakeup_time="08:61")
        
    # Missing leading zero
    with pytest.raises(ValidationError):
        UserConstraints(weekday_wakeup_time="8:30")


def test_sri_validation():
    # Valid SRI targets
    HabitGoals(target_sleep_regularity_index=90.0)
    
    # Invalid SRI targets (>100 or <0)
    with pytest.raises(ValidationError):
        HabitGoals(target_sleep_regularity_index=105.0)
    with pytest.raises(ValidationError):
        HabitGoals(target_sleep_regularity_index=-5.0)


def test_load_save_update_profile(temp_profile_path):
    # Load profile from non-existent file (should return defaults)
    profile = load_profile(temp_profile_path)
    assert profile.user_constraints.weekday_wakeup_time == "07:30"
    
    # Save a modified profile
    profile.user_constraints.weekday_wakeup_time = "06:45"
    profile.user_preferences.append("Test preference")
    save_profile(temp_profile_path, profile)
    
    # Reload and verify
    loaded = load_profile(temp_profile_path)
    assert loaded.user_constraints.weekday_wakeup_time == "06:45"
    assert "Test preference" in loaded.user_preferences
    
    # Perform a partial patch update
    updates = {
        "user_constraints": {
            "latest_bedtime": "02:00"
        },
        "active_habit_goals": {
            "target_sleep_regularity_index": 85.0
        }
    }
    updated = update_profile(temp_profile_path, updates)
    
    # Reload and check that changes merged correctly and persisted
    reloaded = load_profile(temp_profile_path)
    assert reloaded.user_constraints.weekday_wakeup_time == "06:45" # Unchanged by update
    assert reloaded.user_constraints.latest_bedtime == "02:00"      # Updated
    assert reloaded.active_habit_goals.target_sleep_regularity_index == 85.0


def test_format_profile_for_llm(temp_profile_path):
    profile = load_profile(temp_profile_path)
    profile.user_constraints.weekday_wakeup_time = "08:15"
    profile.user_preferences = ["Prefer dark room"]
    
    # Add a mock active decision
    from profile_manager import ActiveDecision
    profile.active_decisions.append(ActiveDecision(
        date="2026-06-23",
        decision="Sleep 30 mins earlier on gym days"
    ))
    
    context = format_profile_for_llm(profile)
    
    assert "USER PROFILE & LIFE CONSTRAINTS" in context
    assert "Weekday Wakeup Target: Must wakeup by 08:15" in context
    assert "Prefer dark room" in context
    assert "Sleep 30 mins earlier on gym days" in context
