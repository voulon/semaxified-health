import pytest
from datetime import datetime
from metrics import (
    RuleConfig,
    parse_rfc3339_to_datetime,
    calculate_sleep_durations,
    calculate_sri_proxy,
    calculate_rolling_debt,
    calculate_activity_fatigue,
    calculate_cognitive_deficit,
    calculate_regularity_mortality_impact,
    calculate_body_comp_impact,
    calculate_endocrine_impact,
    calculate_immune_risk,
    calculate_motor_coordination_potential,
    process_sleep_advisor_metrics
)

# Helper mock sleep session generator
def make_mock_sleep_point(start_time: str, end_time: str, stages: list) -> dict:
    """Helper to quickly scaffold a mock Google Health sleep data point."""
    stage_points = []
    for stage, s_start, s_end in stages:
        stage_points.append({
            "stage": stage,
            "startTime": s_start,
            "endTime": s_end
        })
    return {
        "name": "users/me/dataTypes/sleep/dataPoints/test_point",
        "sleep": {
            "interval": {
                "startTime": start_time,
                "endTime": end_time
            },
            "stages": stage_points
        }
    }


def test_parse_rfc3339_to_datetime():
    # Test simple Zulu
    dt = parse_rfc3339_to_datetime("2026-06-22T08:00:00Z")
    assert dt.year == 2026
    assert dt.month == 6
    assert dt.day == 22
    assert dt.hour == 8
    
    # Test timezone offset string
    dt2 = parse_rfc3339_to_datetime("2026-06-22T08:00:00+02:00")
    assert dt2.hour == 8
    
    # Test fractional seconds fallback
    dt3 = parse_rfc3339_to_datetime("2026-06-22T08:00:00.123456Z")
    assert dt3.second == 0


def test_calculate_sleep_durations():
    # 8-hour sleep session
    mock_point = make_mock_sleep_point(
        "2026-06-22T00:00:00Z",
        "2026-06-22T08:00:00Z",
        [
            ("DEEP", "2026-06-22T01:00:00Z", "2026-06-22T02:30:00Z"),  # 1.5 hours deep
            ("REM", "2026-06-22T02:30:00Z", "2026-06-22T04:30:00Z"),   # 2.0 hours REM
            ("LIGHT", "2026-06-22T04:30:00Z", "2026-06-22T07:30:00Z"), # 3.0 hours light
            ("AWAKE", "2026-06-22T07:30:00Z", "2026-06-22T08:00:00Z"), # 0.5 hours awake
        ]
    )
    res = calculate_sleep_durations(mock_point)
    assert res["session_duration_hours"] == 8.0
    assert res["total_asleep_hours"] == 6.5
    assert res["deep_sleep_hours"] == 1.5
    assert res["rem_sleep_hours"] == 2.0
    assert res["light_sleep_hours"] == 3.0
    assert res["awake_hours"] == 0.5


def test_calculate_sri_proxy():
    # 3 nights with highly consistent bedtimes and wake times
    s1 = make_mock_sleep_point("2026-06-20T23:00:00Z", "2026-06-21T07:00:00Z", [])
    s2 = make_mock_sleep_point("2026-06-21T23:00:00Z", "2026-06-22T07:00:00Z", [])
    s3 = make_mock_sleep_point("2026-06-22T23:00:00Z", "2026-06-23T07:00:00Z", [])
    
    sri_perfect = calculate_sri_proxy([s1, s2, s3])
    assert sri_perfect == 100.0  # Zero deviation

    # Bedtime shifted by 1 hour on night 2, wake time shifted by 1 hour on night 3
    s2_shifted = make_mock_sleep_point("2026-06-21T00:00:00Z", "2026-06-22T08:00:00Z", [])  # Bedtime +60 min
    sri_deviated = calculate_sri_proxy([s1, s2_shifted, s3])
    assert sri_deviated < 100.0

    # Test circular wrap-around at midnight (23:50 vs 00:10)
    s4 = make_mock_sleep_point("2026-06-20T23:50:00Z", "2026-06-21T07:00:00Z", [])
    s5 = make_mock_sleep_point("2026-06-21T00:10:00Z", "2026-06-22T07:00:00Z", [])
    sri_wrap = calculate_sri_proxy([s4, s5])
    assert sri_wrap == 97.5


def test_calculate_rolling_debt():
    config = RuleConfig(baseline_sleep_target_hours=8.0)
    # 2 nights of short sleep: 6.5 hours asleep each (1.5 hours debt each)
    s1 = make_mock_sleep_point("2026-06-20T00:00:00Z", "2026-06-20T06:30:00Z", [])
    s2 = make_mock_sleep_point("2026-06-21T00:00:00Z", "2026-06-21T06:30:00Z", [])
    
    debt = calculate_rolling_debt([s1, s2], config)
    assert debt == 3.0

    # 1 restricted night (6.0h -> 2h debt) followed by 1 oversleeping night (9.5h -> -1.5h debt)
    s3 = make_mock_sleep_point("2026-06-22T00:00:00Z", "2026-06-22T06:00:00Z", [])
    s4 = make_mock_sleep_point("2026-06-23T00:00:00Z", "2026-06-23T09:30:00Z", [])
    debt_recovered = calculate_rolling_debt([s3, s4], config)
    assert debt_recovered == 0.5  # 2.0 - 1.5 = 0.5

    # 1 oversleeping night only (no debt, should clamp to 0.0)
    debt_clamped = calculate_rolling_debt([s4], config)
    assert debt_clamped == 0.0


def test_calculate_activity_fatigue():
    config = RuleConfig(
        active_minutes_coefficient=0.5,
        calories_coefficient=10.0,
        max_activity_extension_hours=1.5
    )
    
    # 60 active minutes (adds 30 mins) + 300 calories burned (adds 30 mins) = 1.0 hour extension
    fatigue = calculate_activity_fatigue(60, 300, config)
    assert fatigue == 1.0
    
    # Extreme exertion (should cap at 1.5 hours)
    fatigue_capped = calculate_activity_fatigue(300, 2000, config)
    assert fatigue_capped == 1.5


def test_research_calculators():
    config = RuleConfig(baseline_sleep_target_hours=8.0)
    
    # 1. Van Dongen Lapses
    s1 = make_mock_sleep_point("2026-06-20T00:00:00Z", "2026-06-20T06:00:00Z", []) # 2 hours debt
    cog = calculate_cognitive_deficit([s1], config)
    # 2.0 baseline + (2 * 0.65) = 3.3 predicted lapses
    assert cog["predicted_pvt_lapses"] == 3.3
    
    # 2. Windred Mortality Risk
    mort_low = calculate_regularity_mortality_impact(65.0) # Lowest SRI
    assert "Q1-Q2" in mort_low["sri_quintile"]
    
    mort_high = calculate_regularity_mortality_impact(92.0) # Highest SRI
    assert "Q5" in mort_high["sri_quintile"]
    assert "23% - 48%" in mort_high["all_cause_mortality_reduction"]

    # 3. Nedeltcheva Body Comp
    comp_short = calculate_body_comp_impact(5.5) # Restricted
    assert comp_short["fat_loss_efficiency_percent"] == 45.0
    assert comp_short["muscle_loss_penalty_multiplier"] == 1.6
    
    comp_long = calculate_body_comp_impact(8.5) # Optimal
    assert comp_long["fat_loss_efficiency_percent"] == 100.0
    assert comp_long["muscle_loss_penalty_multiplier"] == 1.0

    # 4. Leproult Endocrine (Testosterone)
    endo_ok = calculate_endocrine_impact(1, 5.0) # Single restricted night
    assert "Negligible" in endo_ok["testosterone_drop_prediction"]
    
    endo_bad = calculate_endocrine_impact(5, 5.0) # 5 consecutive restricted nights
    assert "10% - 15% drop" in endo_bad["testosterone_drop_prediction"]

    # 5. Prather Immune Risk
    immune_short = calculate_immune_risk(5.5)
    assert immune_short["viral_susceptibility_multiplier"] == 4.2
    
    # 6. Mah Athletic Extension
    motor = calculate_motor_coordination_potential(7) # 7 days of extension
    assert motor["predicted_fine_motor_accuracy_boost_percent"] == 9.0
    assert motor["predicted_sprint_speed_boost_percent"] == 5.0


def test_process_sleep_advisor_metrics_orchestrator():
    config = RuleConfig(baseline_sleep_target_hours=8.0)
    
    # Current target night (Night 0)
    current_night = make_mock_sleep_point(
        "2026-06-22T00:00:00Z",
        "2026-06-22T07:00:00Z",
        [
            ("DEEP", "2026-06-22T01:00:00Z", "2026-06-22T02:00:00Z"),  # 1h deep
            ("REM", "2026-06-22T02:00:00Z", "2026-06-22T03:30:00Z"),   # 1.5h REM
            ("LIGHT", "2026-06-22T03:30:00Z", "2026-06-22T06:30:00Z"), # 3h light
            ("AWAKE", "2026-06-22T06:30:00Z", "2026-06-22T07:00:00Z"), # 0.5h awake
        ]
    )
    
    # History window for debt (Nights 1-3)
    history = [
        current_night,
        make_mock_sleep_point("2026-06-21T00:00:00Z", "2026-06-21T07:00:00Z", []), # 7h duration (1h debt)
        make_mock_sleep_point("2026-06-20T00:00:00Z", "2026-06-20T07:00:00Z", []), # 7h duration (1h debt)
    ]
    
    # Prior day activity (adds fatigue)
    # 60 active minutes * 0.5 = 30 min sleep target increase (0.5 hour)
    activity = {
        "active_minutes": 60.0,
        "calories_burned": 0.0
    }
    
    res = process_sleep_advisor_metrics(history, activity, config)
    
    # Check structure
    assert "target_date_metrics" in res
    assert "sleep_stages" in res
    assert "deterministic_indicators" in res
    assert "calculated_research_statistics" in res
    
    # Check target calculation:
    # baseline target: 8.0h
    # sleep debt of history (nights 1 and 2): 2.0h -> repayment: 2.0 * 0.2 = 0.4h
    # activity fatigue: 0.5h
    # dynamic target = 8.0 + 0.4 + 0.5 = 8.9h
    assert res["target_date_metrics"]["dynamic_target_hours"] == 8.9
    
    # Check deltas: actual asleep was 5.5h (1h deep + 1.5h REM + 3h light)
    # duration delta = 5.5 - 8.9 = -3.4h
    assert res["target_date_metrics"]["duration_delta_hours"] == -3.4
