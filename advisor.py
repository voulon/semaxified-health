import os
import json
import re
from typing import Dict, Any, Optional, Tuple, List
from collections import OrderedDict
from datetime import datetime
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from profile_manager import load_profile, update_profile, format_profile_for_llm, UserProfile, ActiveDecision
from metrics import RuleConfig

# Load environment variables
load_dotenv()

# Set default model
MODEL_NAME = os.getenv("GEMINI_MODEL_NAME", "gemini-3.5-flash")


def load_research_excerpts(papers_json_path: str = "research/papers.json") -> Dict[str, Any]:
    """Loads the research papers database from research/papers.json."""
    if not os.path.exists(papers_json_path):
        return {}
    with open(papers_json_path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_relevant_excerpts(results: Dict[str, Any], papers: Dict[str, Any]) -> str:
    """Matches the user's computed data outcomes to specific research papers to ground the advice."""
    t_metrics = results["target_date_metrics"]
    stages = results["sleep_stages"]
    indicators = results["deterministic_indicators"]
    
    sri = t_metrics["sleep_regularity_index_proxy"]
    debt = indicators["accumulated_sleep_debt_hours"]
    active_mins = indicators["prior_day_active_minutes"]
    
    excerpts = []
    
    # 1. SRI / Sleep regularity
    if sri < 85.0 and "sleep_regularity" in papers:
        p = papers["sleep_regularity"]
        excerpts.append(f"RESEARCH TOPIC: Sleep Regularity & Consistency\nCitations:\n" + "\n".join(f" - {c}" for c in p["citations"]) + f"\nFindings: {p['findings']}")
        
    # 2. Sleep Debt
    if debt > 0.0 and "sleep_debt" in papers:
        p = papers["sleep_debt"]
        excerpts.append(f"RESEARCH TOPIC: Sleep Debt & Vigilance\nCitations:\n" + "\n".join(f" - {c}" for c in p["citations"]) + f"\nFindings: {p['findings']}")
        
    # 3. Exercise and Sleep Stages (Deep sleep shortfall or exercise logged)
    if (active_mins > 0.0 or stages["deep_sleep_delta"] < 0) and "exercise_fatigue" in papers:
        p = papers["exercise_fatigue"]
        excerpts.append(f"RESEARCH TOPIC: Exercise & Sleep Architecture\nCitations:\n" + "\n".join(f" - {c}" for c in p["citations"]) + f"\nFindings: {p['findings']}")
        
    # 4. Long-term average sleep metrics (Body comp / Immune / Testosterone)
    avg_sleep = indicators.get("rolling_average_sleep_hours", 7.5)
    # Trigger body comp & immune risks if the rolling average sleep is restricted (< 7.0h)
    if avg_sleep < 7.0:
        if "body_composition" in papers:
            p = papers["body_composition"]
            excerpts.append(f"RESEARCH TOPIC: Sleep Duration & Energy Partitioning (Fat/Muscle)\nCitations:\n" + "\n".join(f" - {c}" for c in p["citations"]) + f"\nFindings: {p['findings']}")
        if "immune_susceptibility" in papers:
            p = papers["immune_susceptibility"]
            excerpts.append(f"RESEARCH TOPIC: Sleep and Infection Resistance\nCitations:\n" + "\n".join(f" - {c}" for c in p["citations"]) + f"\nFindings: {p['findings']}")
            
    # 5. Testosterone (Chronic restriction check)
    endocrine_impact = results["calculated_research_statistics"]["leproult_2011_endocrine"]["testosterone_drop_prediction"]
    if "endocrine" in endocrine_impact.lower() and "testosterone" in papers:
        p = papers["testosterone"]
        excerpts.append(f"RESEARCH TOPIC: Chronic Restriction and Endocrine Decline\nCitations:\n" + "\n".join(f" - {c}" for c in p["citations"]) + f"\nFindings: {p['findings']}")

    # 6. Sleep Extension (Athletic recovery boost check)
    mah_impact = results["calculated_research_statistics"]["mah_2011_athletic"]["predicted_fine_motor_accuracy_boost_percent"]
    if mah_impact > 0.0 and "sleep_extension" in papers:
        p = papers["sleep_extension"]
        excerpts.append(f"RESEARCH TOPIC: Sleep Extension & Coordination\nCitations:\n" + "\n".join(f" - {c}" for c in p["citations"]) + f"\nFindings: {p['findings']}")
        
    return "\n\n".join(excerpts)


class UserConstraintsUpdate(BaseModel):
    weekday_wakeup_time: Optional[str] = Field(default=None, description="HH:MM format for weekday wakeup.")
    weekend_wakeup_time: Optional[str] = Field(default=None, description="HH:MM format or null.")
    earliest_bedtime: Optional[str] = Field(default=None, description="HH:MM format for earliest bedtime.")
    latest_bedtime: Optional[str] = Field(default=None, description="HH:MM format for latest bedtime.")

class HabitGoalsUpdate(BaseModel):
    target_sleep_regularity_index: Optional[float] = Field(default=None, description="SRI target from 0 to 100.")
    sleep_extension_strategy: Optional[str] = Field(default=None, description="Strategy to pay back debt: e.g. gradual, intensive.")
    weekend_catchup_allowed: Optional[bool] = Field(default=None, description="Allows target sleep extension on weekends.")

class HabitUpdate(BaseModel):
    user_constraints: Optional[UserConstraintsUpdate] = Field(default=None, description="Updates to the user profile constraints like bedtime window or wake up targets.")
    active_habit_goals: Optional[HabitGoalsUpdate] = Field(default=None, description="Updates to the active habit goals.")

class AnalysisPoint(BaseModel):
    metric: str = Field(description="Name of the metric (e.g. Sleep Regularity Index)")
    observation: str = Field(description="The user's specific result and target comparisons")
    impact: str = Field(description="Scientific impact grounded in research citations")

class Recommendation(BaseModel):
    action: str = Field(description="The practical action the user should take")
    rationale: str = Field(description="The scientific or data rationale for this action")

class AdvisorResponse(BaseModel):
    response_type: str = Field(description="Type of the response: 'analysis' for initial detailed metrics analysis, 'chat' for subsequent conversation turns.")
    text: str = Field(description="The plain text message or summary. MUST NOT contain any markdown formatting (no bold **, no italics *, no hashtags #, no asterisks or dashes for list items).")
    analysis_points: Optional[List[AnalysisPoint]] = Field(default=None, description="Detailed metrics observations and findings. Required if response_type is 'analysis'.")
    recommendations: Optional[List[Recommendation]] = Field(default=None, description="Actionable recommendations. Required if response_type is 'analysis'.")
    habit_update: Optional[HabitUpdate] = Field(default=None, description="Profile habit updates to apply, if any.")

chat_sessions = OrderedDict()
MAX_SESSIONS = 100

def get_session(session_id: str) -> Optional[dict]:
    """Retrieves session from memory cache, updating LRU access order."""
    if session_id in chat_sessions:
        session = chat_sessions.pop(session_id)
        session["last_accessed"] = datetime.now()
        chat_sessions[session_id] = session
        return session
    return None

def create_session(session_id: str, metrics: Dict[str, Any]) -> dict:
    """Creates a new session, evicting the oldest session if cache is full."""
    if len(chat_sessions) >= MAX_SESSIONS:
        chat_sessions.popitem(last_ordered=False)
    session = {
        "metrics": metrics,
        "history": [],
        "last_accessed": datetime.now()
    }
    chat_sessions[session_id] = session
    return session

def reset_session(session_id: str) -> None:
    """Resets/clears the in-memory chat session history."""
    if session_id in chat_sessions:
        del chat_sessions[session_id]

def assemble_prompt(results: Dict[str, Any], profile: UserProfile, excerpts: str) -> str:
    """Combines computed statistics, life constraints, and papers into a single LLM prompt instruction."""
    formatted_profile = format_profile_for_llm(profile)
    t_metrics = results["target_date_metrics"]
    stages = results["sleep_stages"]
    indicators = results["deterministic_indicators"]
    research_stats = results["calculated_research_statistics"]
    
    prompt = f"""You are a Sleep Quality Advisor. Your goal is to explain today's sleep quality advice to the user based on their data, lifestyle constraints, and current habit goals.

=========================================
1. USER LIFE CONSTRAINTS & HABIT PROFILE
=========================================
{formatted_profile}

=========================================
2. COMPUTED METRICS & STATS
=========================================
Date: {t_metrics["date"]}
Actual Asleep Time: {t_metrics["actual_asleep_hours"]} hours
Calculated Sleep Target for Tonight: {t_metrics["dynamic_target_hours"]} hours
Sleep Duration Delta: {t_metrics["duration_delta_hours"]} hours
Sleep Regularity Index (SRI): {t_metrics["sleep_regularity_index_proxy"]}/100

* Sleep Stage Architecture:
  - Deep Sleep: {stages["deep_sleep_ratio"] * 100:.1f}% (Target: {stages["deep_sleep_ratio_target"] * 100:.1f}%, Delta: {stages["deep_sleep_delta"] * 100:+.1f}%)
  - REM Sleep: {stages["rem_sleep_ratio"] * 100:.1f}% (Target: {stages["rem_sleep_ratio_target"] * 100:.1f}%, Delta: {stages["rem_sleep_delta"] * 100:+.1f}%)
  - Awake Ratio: {stages["awake_ratio"] * 100:.1f}% (Target: {stages["awake_ratio_target"] * 100:.1f}%, Delta: {stages["awake_ratio_delta"] * 100:+.1f}%)

* Physical Exertion:
  - Rolling 5-day Sleep Debt: {indicators["accumulated_sleep_debt_hours"]} hours
  - Exercise Fatigue Sleep Extension: {indicators["activity_fatigue_extension_hours"]} hours
  - Active Minutes: {indicators["prior_day_active_minutes"]} minutes
  - Active Calories Burned: {indicators["prior_day_calories_burned"]:.1f} kcal

=========================================
3. DYNAMICALLY CALCULATED RESEARCH STATS
=========================================
These statistics have been calculated directly by our rule engine using equations from sleep research papers. You MUST use these exact figures in your advice when discussing the "what-if" counterfactuals:

* Cognitive Performance (Van Dongen et al. 2003):
  - predicted lapses: {research_stats["van_dongen_2003_cognitive"]["predicted_pvt_lapses"]} lapses
  - increase in lapses: {research_stats["van_dongen_2003_cognitive"]["increase_in_lapses"]} lapses
  - equivalent to: {research_stats["van_dongen_2003_cognitive"]["tsd_equivalent_deprivation_days"]} days of total sleep deprivation (TSD)

* Mortality Risk (Windred et al. 2024):
  - all-cause mortality reduction: {research_stats["windred_2024_mortality"]["all_cause_mortality_reduction"]}
  - cardiometabolic mortality reduction: {research_stats["windred_2024_mortality"]["cardiometabolic_mortality_reduction"]}
  - counterfactual benefit: {research_stats["windred_2024_mortality"]["optimal_sri_comparison_benefit"]}

* Diet & Muscle Loss (Nedeltcheva et al. 2010):
  - fat loss efficiency: {research_stats["nedeltcheva_2010_body_composition"]["fat_loss_efficiency_percent"]}%
  - muscle loss penalty: {research_stats["nedeltcheva_2010_body_composition"]["muscle_loss_penalty_multiplier"]}x multiplier

* Immune Infection Risk (Prather et al. 2015):
  - viral susceptibility multiplier: {research_stats["prather_2015_immune"]["viral_susceptibility_multiplier"]}x
  - infection risk increase: {research_stats["prather_2015_immune"]["infection_risk_increase_percent"]}%

* Endocrine (Leproult 2011):
  - daytime testosterone drop: {research_stats["leproult_2011_endocrine"]["testosterone_drop_prediction"]}
  - aging equivalence: {research_stats["leproult_2011_endocrine"]["aging_equivalence"]}

* Athletic Performance (Mah 2011):
  - accuracy boost: {research_stats["mah_2011_athletic"]["predicted_fine_motor_accuracy_boost_percent"]}%
  - speed boost: {research_stats["mah_2011_athletic"]["predicted_sprint_speed_boost_percent"]}%

=========================================
4. RELEVANT SCIENTIFIC REFERENCE EXCERPTS
=========================================
Use these excerpts to support your explanations:
{excerpts}

=========================================
ADVISOR INSTRUCTIONS & RULES:
=========================================
1. Translate the cold numbers into a highly personalized, practical explanation.
2. Ground all explanations in the research reference excerpts provided above. 
3. DO NOT hallucinate any numbers or statistics. You must ONLY use the calculations from the "DYNAMICALLY CALCULATED RESEARCH STATS" section above when talking about risks or improvements.
4. Keep user constraints in mind. Do not suggest bedtimes or wakeups that violate the bedtime window or weekday wakeup targets.
5. NEVER use markdown formatting in your responses (no asterisks for bolding/italics, no hashtags for headers, no markdown list bullet symbols like '*' or '-'). If you want to list items, use plain numbers (e.g. '1. First item').
6. You can engage in a dynamic conversation. Adjust your response_type to 'chat' for conversation turns and 'analysis' for initial/detailed sleep reviews.
7. If you recommend a practical habit update or the user agrees to a decision, write the changes in the 'habit_update' field mapping to the profile JSON schema (do not write fields that are not changing).
"""
    return prompt


def get_explicit_updates(model: Optional[BaseModel]) -> Optional[dict]:
    """Recursively converts Pydantic model to dict including only explicitly set fields (even if None)."""
    if model is None:
        return None
    updates = {}
    for field_name in model.model_fields_set:
        val = getattr(model, field_name)
        if isinstance(val, BaseModel):
            nested = get_explicit_updates(val)
            if nested is not None:
                updates[field_name] = nested
        else:
            updates[field_name] = val
    return updates if updates else None

def remove_nones(d: Any) -> Any:
    """Recursively removes keys with None values from dicts/lists."""
    if isinstance(d, dict):
        return {k: remove_nones(v) for k, v in d.items() if v is not None}
    elif isinstance(d, list):
        return [remove_nones(v) for v in d if v is not None]
    else:
        return d

def query_advisor(
    results: Dict[str, Any],
    profile_path: str = "profile.json",
    papers_path: str = "research/papers.json",
    session_id: Optional[str] = None,
    user_message: Optional[str] = None
) -> Dict[str, Any]:
    """Generates structured advice/chat, queries Gemini (with dry-run fallback), and handles profile updates."""
    profile = load_profile(profile_path)
    papers = load_research_excerpts(papers_path)
    excerpts = get_relevant_excerpts(results, papers)
    
    # Generate dynamic system instruction (context injection)
    system_instruction = assemble_prompt(results, profile, excerpts)
    
    api_key = os.getenv("GEMINI_API_KEY")
    
    # Setup conversation history / contents
    contents = []
    
    if session_id:
        if user_message is None:
            # Reset history and cache metrics for the session
            session = create_session(session_id, results)
        else:
            session = get_session(session_id)
            if not session:
                session = create_session(session_id, results)
        
        # Build contents from history
        for msg in session["history"]:
            contents.append(types.Content(
                role=msg["role"],
                parts=[types.Part.from_text(text=msg["text"])]
            ))
            
        # Add the current turn to contents (but don't commit it to history yet)
        prompt_text = user_message if user_message else "Please analyze my sleep metrics for today and provide your initial analysis and recommendations."
        contents.append(types.Content(
            role="user",
            parts=[types.Part.from_text(text=prompt_text)]
        ))
    else:
        # Stateless / single-turn flow
        prompt_text = user_message if user_message else "Please analyze my sleep metrics for today and provide your initial analysis and recommendations."
        contents.append(types.Content(
            role="user",
            parts=[types.Part.from_text(text=prompt_text)]
        ))
        
    if not api_key:
        print("[WARNING] GEMINI_API_KEY not found in environment. Running in DRY-RUN mode.")
        os.makedirs("user_tests", exist_ok=True)
        dry_run_path = "user_tests/assembled_prompt.txt"
        with open(dry_run_path, "w", encoding="utf-8") as f:
            f.write(system_instruction + "\n\nContents: " + str(contents))
        print(f"Assembled instruction/prompt exported to {dry_run_path} for review.")
        
        # Mock structured response
        if user_message:
            parsed_response = {
                "response_type": "chat",
                "text": f"Dry-run Mode: Received message '{user_message}'. Set GEMINI_API_KEY to retrieve live responses.",
                "analysis_points": None,
                "recommendations": None,
                "habit_update": None
            }
        else:
            parsed_response = {
                "response_type": "analysis",
                "text": "Dry-run Mode: The prompt was assembled correctly. Add your GEMINI_API_KEY to the .env file to retrieve live advice.",
                "analysis_points": [
                    {
                        "metric": "Sleep Regularity Index",
                        "observation": "Your SRI is 75/100, which is below your target of 80.",
                        "impact": "Irregular sleep patterns delay circadian timing and are associated with a higher mortality risk (Windred et al. 2024)."
                    }
                ],
                "recommendations": [
                    {
                        "action": "Stabilize your wakeup times to within 30 minutes, even on weekends.",
                        "rationale": "Helps sync circadian rhythm and improves SRI."
                    }
                ],
                "habit_update": None
            }
            
        if session_id:
            session = get_session(session_id)
            if session:
                prompt_text = user_message if user_message else "Please analyze my sleep metrics for today and provide your initial analysis and recommendations."
                session["history"].append({
                    "role": "user",
                    "text": prompt_text
                })
                session["history"].append({
                    "role": "model",
                    "text": json.dumps(parsed_response)
                })
            
        return {
            "advice": parsed_response,
            "updates_applied": False,
            "prompt": system_instruction
        }
        
    try:
        client = genai.Client(api_key=api_key)
        print(f"Sending request to Gemini ({MODEL_NAME})...")
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                response_schema=AdvisorResponse
            )
        )
        
        if not response.candidates or not response.candidates[0].content.parts:
            logger_err_msg = "Gemini returned an empty response or it was blocked by safety settings."
            print(f"[ERROR] {logger_err_msg}")
            fallback_response = {
                "response_type": "chat" if user_message else "analysis",
                "text": f"API Warning: {logger_err_msg} Please try again.",
                "habit_update": None
            }
            return {
                "advice": fallback_response,
                "updates_applied": False,
                "prompt": system_instruction
            }
            
        response_text = response.text
        
        try:
            parsed_response = json.loads(response_text)
        except Exception as parse_err:
            print(f"[WARNING] Failed to parse JSON response: {parse_err}. Response text: {response_text}")
            parsed_response = {
                "response_type": "chat" if user_message else "analysis",
                "text": "Error: Received malformed structured response from LLM.",
                "habit_update": None
            }
            
        updates_applied = False
        try:
            validated_response = AdvisorResponse.model_validate(parsed_response)
            if validated_response.habit_update:
                cleaned_updates = get_explicit_updates(validated_response.habit_update)
                if cleaned_updates:
                    try:
                        update_profile(profile_path, cleaned_updates)
                        updates_applied = True
                        print("[SUCCESS] Found and successfully applied profile updates from the LLM.")
                    except Exception as update_err:
                        print(f"[WARNING] Failed to apply profile updates: {update_err}")
        except Exception as validation_err:
            print(f"[WARNING] Validation of AdvisorResponse schema failed: {validation_err}")
            # Fall back to remove_nones
            habit_update_data = parsed_response.get("habit_update")
            if habit_update_data:
                cleaned_updates = remove_nones(habit_update_data)
                if cleaned_updates:
                    try:
                        update_profile(profile_path, cleaned_updates)
                        updates_applied = True
                        print("[SUCCESS] Applied profile updates using fallback cleaner.")
                    except Exception as update_err:
                        print(f"[WARNING] Failed to apply fallback profile updates: {update_err}")
                        
        if session_id:
            session = get_session(session_id)
            if session:
                prompt_text = user_message if user_message else "Please analyze my sleep metrics for today and provide your initial analysis and recommendations."
                session["history"].append({
                    "role": "user",
                    "text": prompt_text
                })
                session["history"].append({
                    "role": "model",
                    "text": response_text
                })
            
        return {
            "advice": parsed_response,
            "updates_applied": updates_applied,
            "prompt": system_instruction
        }
    except Exception as api_err:
        print(f"[ERROR] Failed to query Gemini API: {api_err}")
        raise
