import os
import json
import re
from typing import Dict, Any, Optional, Tuple
from dotenv import load_dotenv
from google import genai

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
5. Identify if the user has made or should make a habit decision to solve their sleep problem (e.g. extending sleep on weekends, sleeping 15 minutes earlier to repay debt, or stabilizing wakeup times).
6. IF AND ONLY IF you recommend a practical habit update or the user agrees to a decision, write a structured JSON block at the very end of your response, enclosed inside a `<json_habit_update>` tag, mapping the changes to our profile JSON schema.
   Example:
   <json_habit_update>
   {{
     "user_constraints": {{
       "earliest_bedtime": "22:15"
     }},
     "active_habit_goals": {{
       "sleep_extension_strategy": "gradual"
     }}
   }}
   </json_habit_update>
   Only write fields that are changing. Do not repeat instructions. Address the user directly in a concise, authoritative yet encouraging tone.
"""
    return prompt


def query_advisor(
    results: Dict[str, Any],
    profile_path: str = "profile.json",
    papers_path: str = "research/papers.json"
) -> Dict[str, Any]:
    """Generates the grounded advice prompt, queries Gemini (with dry-run fallback), and handles profile updates."""
    profile = load_profile(profile_path)
    papers = load_research_excerpts(papers_path)
    excerpts = get_relevant_excerpts(results, papers)
    
    prompt = assemble_prompt(results, profile, excerpts)
    
    api_key = os.getenv("GEMINI_API_KEY")
    
    if not api_key:
        print("[WARNING] GEMINI_API_KEY not found in environment. Running in DRY-RUN mode.")
        os.makedirs("user_tests", exist_ok=True)
        dry_run_path = "user_tests/assembled_prompt.txt"
        with open(dry_run_path, "w", encoding="utf-8") as f:
            f.write(prompt)
        print(f"Assembled prompt exported to {dry_run_path} for review.")
        
        dummy_advice = (
            "Dry-run Mode: The prompt was assembled correctly. Add your GEMINI_API_KEY to the .env file to retrieve live advice."
        )
        return {
            "advice": dummy_advice,
            "updates_applied": False,
            "prompt": prompt
        }
        
    # Configure and run live query
    try:
        client = genai.Client(api_key=api_key)
        
        print(f"Sending prompt to Gemini ({MODEL_NAME})...")
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt
        )
        
        # Guard against blocked/empty generation
        if not response.candidates or not response.candidates[0].content.parts:
            logger_err_msg = "Gemini returned an empty response or it was blocked by safety settings."
            print(f"[ERROR] {logger_err_msg}")
            return {
                "advice": f"API Warning: {logger_err_msg} Please try again.",
                "updates_applied": False,
                "prompt": prompt
            }
            
        response_text = response.text
        
        # Check for habit updates in the response
        updates_applied = False
        match = re.search(r"<json_habit_update>(.*?)</json_habit_update>", response_text, re.DOTALL)
        if match:
            json_str = match.group(1).strip()
            # Strip out markdown code blocks (e.g. ```json ... ```) if present
            json_str = re.sub(r"```json\s*(.*?)\s*```", r"\1", json_str, flags=re.DOTALL).strip()
            json_str = re.sub(r"```\s*(.*?)\s*```", r"\1", json_str, flags=re.DOTALL).strip()
            try:
                updates = json.loads(json_str)
                # Apply updates to profile.json
                update_profile(profile_path, updates)
                updates_applied = True
                print("[SUCCESS] Found and successfully applied profile updates from the LLM.")
                # Clean up the output string by removing the XML/JSON tag for display
                response_text = re.sub(r"<json_habit_update>.*?</json_habit_update>", "", response_text, flags=re.DOTALL).strip()
            except Exception as parse_err:
                print(f"[WARNING] Failed to parse habit update JSON: {parse_err}")
                
        return {
            "advice": response_text,
            "updates_applied": updates_applied,
            "prompt": prompt
        }
        
    except Exception as api_err:
        print(f"[ERROR] Failed to query Gemini API: {api_err}")
        raise
