import os
import json
import pytest
from unittest.mock import patch, MagicMock
from advisor import (
    load_research_excerpts,
    get_relevant_excerpts,
    assemble_prompt,
    query_advisor
)
from profile_manager import load_profile, UserProfile, ActiveDecision
from metrics import RuleConfig

@pytest.fixture
def mock_papers_path(tmp_path):
    """Fixture providing a temporary research papers file path."""
    papers_data = {
        "sleep_regularity": {
            "citations": ["Paper 1 Citation"],
            "findings": "Finding about sleep regularity index."
        },
        "sleep_debt": {
            "citations": ["Paper 2 Citation"],
            "findings": "Finding about sleep debt accumulation."
        },
        "exercise_fatigue": {
            "citations": ["Paper 3 Citation"],
            "findings": "Finding about exercise fatigue SWS."
        }
    }
    path = os.path.join(tmp_path, "mock_papers.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(papers_data, f)
    return path


@pytest.fixture
def mock_profile_path(tmp_path):
    """Fixture providing a temporary user profile file path."""
    path = os.path.join(tmp_path, "mock_profile.json")
    profile = UserProfile()
    profile.user_constraints.weekday_wakeup_time = "08:00"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(profile.model_dump(), f)
    return path


@pytest.fixture
def mock_metrics_results():
    """Provides a baseline structured output dictionary from the rule engine."""
    return {
        "target_date_metrics": {
            "date": "2026-06-23",
            "actual_asleep_hours": 6.0,
            "dynamic_target_hours": 8.0,
            "duration_delta_hours": -2.0,
            "session_in_bed_hours": 7.0,
            "awake_hours": 1.0,
            "sleep_regularity_index_proxy": 75.0
        },
        "sleep_stages": {
            "deep_sleep_ratio": 0.12,
            "deep_sleep_ratio_target": 0.15,
            "deep_sleep_delta": -0.03,
            "rem_sleep_ratio": 0.18,
            "rem_sleep_ratio_target": 0.20,
            "rem_sleep_delta": -0.02,
            "awake_ratio": 0.14,
            "awake_ratio_target": 0.10,
            "awake_ratio_delta": 0.04
        },
        "deterministic_indicators": {
            "accumulated_sleep_debt_hours": 1.5,
            "activity_fatigue_extension_hours": 0.5,
            "prior_day_active_minutes": 60.0,
            "prior_day_calories_burned": 300.0
        },
        "calculated_research_statistics": {
            "van_dongen_2003_cognitive": {"predicted_pvt_lapses": 3.0, "increase_in_lapses": 1.0, "tsd_equivalent_deprivation_days": 0.2},
            "windred_2024_mortality": {"sri_quintile": "Q3", "all_cause_mortality_reduction": "10%-20%", "cardiometabolic_mortality_reduction": "10%-25%", "optimal_sri_comparison_benefit": "23%-48% reduction"},
            "nedeltcheva_2010_body_composition": {"fat_loss_efficiency_percent": 89.5, "muscle_loss_penalty_multiplier": 1.11, "optimal_benefit_statement": "Sleeping 8.5 hours would restore fat loss efficiency..."},
            "leproult_2011_endocrine": {"testosterone_drop_prediction": "Negligible endocrine impact", "aging_equivalence": "0 years"},
            "prather_2015_immune": {"viral_susceptibility_multiplier": 1.7, "infection_risk_increase_percent": 70.0},
            "mah_2011_athletic": {"predicted_fine_motor_accuracy_boost_percent": 0.0, "predicted_sprint_speed_boost_percent": 0.0}
        }
    }


def test_get_relevant_excerpts(mock_metrics_results, mock_papers_path):
    papers = load_research_excerpts(mock_papers_path)
    
    # SRI is 75 (debt is 1.5, active_mins is 60), so regularity, debt, and exercise should be matched
    excerpts = get_relevant_excerpts(mock_metrics_results, papers)
    
    assert "Sleep Regularity" in excerpts
    assert "Finding about sleep regularity index." in excerpts
    assert "Sleep Debt" in excerpts
    assert "Finding about sleep debt accumulation." in excerpts
    assert "Exercise & Sleep Architecture" in excerpts


def test_assemble_prompt(mock_metrics_results, mock_profile_path, mock_papers_path):
    profile = load_profile(mock_profile_path)
    papers = load_research_excerpts(mock_papers_path)
    excerpts = get_relevant_excerpts(mock_metrics_results, papers)
    
    prompt = assemble_prompt(mock_metrics_results, profile, excerpts)
    
    # Check sections presence
    assert "USER PROFILE & LIFE CONSTRAINTS" in prompt
    assert "COMPUTED METRICS & STATS" in prompt
    assert "DYNAMICALLY CALCULATED RESEARCH STATS" in prompt
    assert "RELEVANT SCIENTIFIC REFERENCE EXCERPTS" in prompt
    
    # Verify values are correctly formatted
    assert "Actual Asleep Time: 6.0 hours" in prompt
    assert "Sleep Regularity Index (SRI): 75.0/100" in prompt
    assert "predicted lapses: 3.0 lapses" in prompt


@patch.dict(os.environ, {}, clear=True)  # Ensure GEMINI_API_KEY is not in env
def test_query_advisor_dry_run(mock_metrics_results, mock_profile_path, mock_papers_path, tmp_path):
    # Setup paths under tmp_path to avoid writing to project root during test
    local_profile_path = os.path.join(tmp_path, "profile.json")
    local_papers_path = os.path.join(tmp_path, "papers.json")
    
    # Copy template files to test location
    profile = load_profile(mock_profile_path)
    with open(local_profile_path, "w", encoding="utf-8") as f:
        json.dump(profile.model_dump(), f)
        
    papers = load_research_excerpts(mock_papers_path)
    with open(local_papers_path, "w", encoding="utf-8") as f:
        json.dump(papers, f)
        
    res = query_advisor(mock_metrics_results, local_profile_path, local_papers_path)
    assert "Dry-run Mode" in res["advice"]["text"]
    assert res["updates_applied"] is False


@patch.dict(os.environ, {"GEMINI_API_KEY": "fake_test_key"})
@patch("google.genai.Client")
def test_query_advisor_live_with_habit_update(mock_genai_client_class, mock_metrics_results, mock_profile_path, mock_papers_path):
    # Mock the LLM client
    mock_client_instance = MagicMock()
    mock_genai_client_class.return_value = mock_client_instance
    # Generate LLM response containing the XML/JSON habit update block
    mock_response = MagicMock()
    mock_response.text = json.dumps({
        "response_type": "analysis",
        "text": "Here is your advice. You should try going to bed earlier.",
        "analysis_points": [],
        "recommendations": [],
        "habit_update": {
            "user_constraints": {
                "earliest_bedtime": "22:15"
            }
        }
    })
    mock_client_instance.models.generate_content.return_value = mock_response
    
    res = query_advisor(mock_metrics_results, mock_profile_path, mock_papers_path)
    
    assert "Here is your advice." in res["advice"]["text"]
    assert res["updates_applied"] is True
    
    # Verify profile was updated
    updated_profile = load_profile(mock_profile_path)
    assert updated_profile.user_constraints.earliest_bedtime == "22:15"


@patch.dict(os.environ, {"GEMINI_API_KEY": "fake_test_key"})
@patch("google.genai.Client")
def test_query_advisor_interactive_chat(mock_genai_client_class, mock_metrics_results, mock_profile_path, mock_papers_path):
    from advisor import reset_session, chat_sessions
    
    # Mock LLM response
    mock_client_instance = MagicMock()
    mock_genai_client_class.return_value = mock_client_instance
    mock_response = MagicMock()
    mock_response.text = json.dumps({
        "response_type": "chat",
        "text": "Yes, sleeping earlier will help repay your sleep debt.",
        "analysis_points": None,
        "recommendations": None,
        "habit_update": None
    })
    mock_client_instance.models.generate_content.return_value = mock_response
    
    session_id = "test-session-123"
    reset_session(session_id)
    
    # 1. First query: Initial analysis
    res1 = query_advisor(mock_metrics_results, mock_profile_path, mock_papers_path, session_id=session_id)
    assert session_id in chat_sessions
    assert len(chat_sessions[session_id]["history"]) == 2 # user prompt + model response
    
    # 2. Second query: Chat message
    res2 = query_advisor(
        mock_metrics_results,
        mock_profile_path,
        mock_papers_path,
        session_id=session_id,
        user_message="Should I sleep earlier tonight?"
    )
    assert len(chat_sessions[session_id]["history"]) == 4 # prev (2) + user (1) + model (1)
    assert res2["advice"]["response_type"] == "chat"
    assert "sleeping earlier" in res2["advice"]["text"]
    
    # Clean up
    reset_session(session_id)
    assert session_id not in chat_sessions

