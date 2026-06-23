import os
import sys
import json
import webbrowser
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any

# Ensure project root is in sys.path to import local modules
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from auth import get_credentials
from client import GoogleHealthClient
from metrics import process_sleep_advisor_metrics, RuleConfig, parse_rfc3339_to_datetime
from advisor import query_advisor
from profile_manager import load_profile, format_profile_for_llm


def format_timestamp(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_mock_data() -> tuple:
    """Generates realistic mock data if the user's Fitbit account has no data for the last 7 days."""
    now = datetime.utcnow()
    sleep_history = []
    
    # Generate 5 nights of history
    for i in range(5):
        night_date = now - timedelta(days=i)
        # Night 0 (target night): 6.0 hours asleep (deficit)
        # Night 1: 5.5 hours asleep (deficit)
        # Night 2: 7.0 hours asleep (deficit)
        # Night 3: 8.5 hours asleep (surplus)
        # Night 4: 6.0 hours asleep (deficit)
        durations = [6.0, 5.5, 7.0, 8.5, 6.0]
        asleep = durations[i]
        awake = 0.5
        session = asleep + awake
        
        bedtime = night_date.replace(hour=23, minute=30, second=0, microsecond=0) + timedelta(minutes=i * 15)
        wakeup = bedtime + timedelta(hours=session)
        
        # Calculate stages
        deep = asleep * 0.12  # Low deep sleep ratio
        rem = asleep * 0.18   # Low REM sleep ratio
        light = asleep - deep - rem
        
        sleep_history.append({
            "sleep": {
                "interval": {
                    "startTime": format_timestamp(bedtime),
                    "endTime": format_timestamp(wakeup)
                },
                "stages": [
                    {"stage": "DEEP", "startTime": format_timestamp(bedtime + timedelta(hours=1)), "endTime": format_timestamp(bedtime + timedelta(hours=1 + deep))},
                    {"stage": "REM", "startTime": format_timestamp(bedtime + timedelta(hours=2.5)), "endTime": format_timestamp(bedtime + timedelta(hours=2.5 + rem))},
                    {"stage": "LIGHT", "startTime": format_timestamp(bedtime + timedelta(hours=4.5)), "endTime": format_timestamp(bedtime + timedelta(hours=4.5 + light))},
                    {"stage": "AWAKE", "startTime": format_timestamp(wakeup - timedelta(hours=awake)), "endTime": format_timestamp(wakeup)},
                ]
            }
        })
        
    activity = {
        "active_minutes": 75.0,
        "calories_burned": 450.0
    }
    
    return sleep_history, activity


def render_html_dashboard(results: Dict[str, Any], is_mock: bool, advice_text: str, profile_context: str, output_path: str):
    """Generates a styled, responsive HTML dashboard using Tailwind CSS to display the rule outcomes."""
    t_metrics = results["target_date_metrics"]
    stages = results["sleep_stages"]
    indicators = results["deterministic_indicators"]
    research = results["calculated_research_statistics"]
    
    # Determine color status for indicators
    sri = t_metrics["sleep_regularity_index_proxy"]
    sri_color = "text-emerald-400" if sri >= 80 else ("text-amber-400" if sri >= 70 else "text-rose-400")
    
    debt = indicators["accumulated_sleep_debt_hours"]
    debt_color = "text-emerald-400" if debt < 2.0 else ("text-amber-400" if debt < 4.0 else "text-rose-400")
    
    delta = t_metrics["duration_delta_hours"]
    delta_color = "text-emerald-400" if delta >= 0.0 else ("text-amber-400" if delta > -1.5 else "text-rose-400")

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Sleep Quality Advisor - Proof of Concept</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        body {{
            background-color: #0b0f19;
            color: #f3f4f6;
        }}
    </style>
</head>
<body class="font-sans antialiased min-h-screen py-10">
    <div class="max-w-6xl mx-auto px-4">
        <!-- Header -->
        <header class="flex justify-between items-center border-b border-gray-800 pb-6 mb-8">
            <div>
                <h1 class="text-3xl font-extrabold tracking-tight text-white flex items-center gap-2">
                    🌙 Sleep Quality Advisor <span class="text-sm font-semibold px-2.5 py-0.5 rounded bg-blue-900/60 text-blue-300 border border-blue-800">PoC</span>
                </h1>
                <p class="text-gray-400 mt-1">Grounded in sleep research & Fitbit data models</p>
            </div>
            <div class="text-right">
                <span class="text-sm px-3 py-1 rounded-full font-medium { 'bg-rose-950 text-rose-300 border border-rose-800' if is_mock else 'bg-emerald-950 text-emerald-300 border border-emerald-800' }">
                    { '⚠️ DEMO MODE (Mock Data)' if is_mock else '✅ LIVE DATA ACTIVE' }
                </span>
                <p class="text-xs text-gray-500 mt-2">Target Date: {t_metrics["date"]}</p>
            </div>
        </header>

        <!-- Top Metrics Row -->
        <section class="grid grid-cols-1 md:grid-cols-4 gap-6 mb-10">
            <!-- Sleep Regularity -->
            <div class="bg-gray-900/40 border border-gray-800 rounded-xl p-6">
                <h3 class="text-xs font-semibold text-gray-400 uppercase tracking-wider">Sleep Regularity Index</h3>
                <div class="flex items-baseline mt-4">
                    <span class="text-4xl font-extrabold tracking-tight {sri_color}">{sri}</span>
                    <span class="text-gray-500 ml-1 text-lg">/100</span>
                </div>
                <p class="text-sm text-gray-400 mt-2">Quintile: <span class="font-semibold text-white">{research["windred_2024_mortality"]["sri_quintile"]}</span></p>
            </div>

            <!-- Sleep Target Delta -->
            <div class="bg-gray-900/40 border border-gray-800 rounded-xl p-6">
                <h3 class="text-xs font-semibold text-gray-400 uppercase tracking-wider">Target vs. Actual</h3>
                <div class="flex items-baseline mt-4">
                    <span class="text-4xl font-extrabold tracking-tight {delta_color}">{ '+' if delta >= 0 else '' }{delta}h</span>
                </div>
                <p class="text-sm text-gray-400 mt-2">Goal: <span class="text-white font-semibold">{t_metrics["dynamic_target_hours"]}h</span> (Actual: {t_metrics["actual_asleep_hours"]}h)</p>
            </div>

            <!-- Rolling Sleep Debt -->
            <div class="bg-gray-900/40 border border-gray-800 rounded-xl p-6">
                <h3 class="text-xs font-semibold text-gray-400 uppercase tracking-wider">Rolling Sleep Debt</h3>
                <div class="flex items-baseline mt-4">
                    <span class="text-4xl font-extrabold tracking-tight {debt_color}">{debt}h</span>
                </div>
                <p class="text-sm text-gray-400 mt-2">Repayment Rate: <span class="text-white font-semibold">20% per night</span></p>
            </div>

            <!-- Exercise Fatigue -->
            <div class="bg-gray-900/40 border border-gray-800 rounded-xl p-6">
                <h3 class="text-xs font-semibold text-gray-400 uppercase tracking-wider">Activity Fatigue</h3>
                <div class="flex items-baseline mt-4">
                    <span class="text-4xl font-extrabold tracking-tight text-blue-400">+{indicators["activity_fatigue_extension_hours"]}h</span>
                </div>
                <p class="text-sm text-gray-400 mt-2">Activity: <span class="text-white font-semibold">{indicators["prior_day_active_minutes"]}m</span> ({indicators["prior_day_calories_burned"]} kcal)</p>
            </div>
        </section>

        <!-- Sleep Stage Quality Block -->
        <section class="bg-gray-900/20 border border-gray-800 rounded-2xl p-6 mb-10">
            <h2 class="text-xl font-bold text-white mb-6">Sleep Stage Architecture Analysis</h2>
            <div class="grid grid-cols-1 md:grid-cols-3 gap-6">
                <!-- Deep Sleep -->
                <div class="bg-gray-900/60 border border-gray-800/80 rounded-xl p-5">
                    <div class="flex justify-between items-center mb-2">
                        <span class="text-sm font-semibold text-gray-300">Deep Sleep Ratio</span>
                        <span class="text-xs px-2 py-0.5 rounded bg-blue-900/30 text-blue-300">Goal: &ge;15%</span>
                    </div>
                    <div class="text-2xl font-bold text-white mb-3">{(stages["deep_sleep_ratio"] * 100):.1f}%</div>
                    <div class="w-full bg-gray-800 rounded-full h-2">
                        <div class="bg-blue-500 h-2 rounded-full" style="width: {min(100, stages['deep_sleep_ratio'] / 0.15 * 100):.1f}%"></div>
                    </div>
                    <div class="text-xs mt-2 text-gray-400">Delta: <span class="{ 'text-emerald-400' if stages['deep_sleep_delta'] >= 0 else 'text-rose-400' }">{stages['deep_sleep_delta']*100:+.1f}%</span></div>
                </div>

                <!-- REM Sleep -->
                <div class="bg-gray-900/60 border border-gray-800/80 rounded-xl p-5">
                    <div class="flex justify-between items-center mb-2">
                        <span class="text-sm font-semibold text-gray-300">REM Sleep Ratio</span>
                        <span class="text-xs px-2 py-0.5 rounded bg-purple-900/30 text-purple-300">Goal: &ge;20%</span>
                    </div>
                    <div class="text-2xl font-bold text-white mb-3">{(stages["rem_sleep_ratio"] * 100):.1f}%</div>
                    <div class="w-full bg-gray-800 rounded-full h-2">
                        <div class="bg-purple-500 h-2 rounded-full" style="width: {min(100, stages['rem_sleep_ratio'] / 0.20 * 100):.1f}%"></div>
                    </div>
                    <div class="text-xs mt-2 text-gray-400">Delta: <span class="{ 'text-emerald-400' if stages['rem_sleep_delta'] >= 0 else 'text-rose-400' }">{stages['rem_sleep_delta']*100:+.1f}%</span></div>
                </div>

                <!-- Awake Time -->
                <div class="bg-gray-900/60 border border-gray-800/80 rounded-xl p-5">
                    <div class="flex justify-between items-center mb-2">
                        <span class="text-sm font-semibold text-gray-300">Awake time during Session</span>
                        <span class="text-xs px-2 py-0.5 rounded bg-red-900/30 text-red-300">Goal: &le;10%</span>
                    </div>
                    <div class="text-2xl font-bold text-white mb-3">{(stages["awake_ratio"] * 100):.1f}%</div>
                    <div class="w-full bg-gray-800 rounded-full h-2">
                        <!-- Red bar increases as awake ratio grows -->
                        <div class="bg-red-500 h-2 rounded-full" style="width: {min(100, stages['awake_ratio'] * 100):.1f}%"></div>
                    </div>
                    <div class="text-xs mt-2 text-gray-400">Delta: <span class="{ 'text-rose-400' if stages['awake_ratio_delta'] > 0 else 'text-emerald-400' }">{stages['awake_ratio_delta']*100:+.1f}%</span></div>
                </div>
            </div>
        </section>

        <!-- Calculated Research Rules & Counterfactuals -->
        <section class="mb-10">
            <h2 class="text-2xl font-bold text-white mb-6">Research-Grounded Counterfactuals</h2>
            <div class="grid grid-cols-1 gap-6">
                
                <!-- Sleep Consistency Card (Windred 2024) -->
                <div class="bg-gray-900/40 border border-gray-800 rounded-xl p-6 flex flex-col md:flex-row justify-between gap-6">
                    <div class="md:w-2/3">
                        <span class="text-xs font-semibold text-blue-400 uppercase tracking-widest">Cardiovascular & Mortality Risk</span>
                        <h3 class="text-lg font-bold text-white mt-1">Sleep Regularity Index Impact</h3>
                        <p class="text-sm text-gray-400 mt-2">Grounded in <strong class="text-gray-300">Windred et al. 2024 (SLEEP)</strong>. Higher day-to-day bedtime/waketime regularity correlates with significantly increased longevity and reduced cardiometabolic strain.</p>
                        <p class="text-xs text-gray-500 mt-3">Calculated using sleep regularity proxy derived from bedtime/waketime variance.</p>
                    </div>
                    <div class="md:w-1/3 bg-gray-950/60 border border-gray-800 rounded-lg p-4 flex flex-col justify-center">
                        <span class="text-xs text-gray-500 uppercase">Calculated Statistics:</span>
                        <div class="text-sm font-semibold text-emerald-400 mt-2">{research["windred_2024_mortality"]["all_cause_mortality_reduction"]}</div>
                        <div class="text-xs text-gray-400 mt-1">{research["windred_2024_mortality"]["cardiometabolic_mortality_reduction"]}</div>
                        <div class="text-xs text-gray-500 mt-3 italic border-t border-gray-800 pt-2">Counterfactual: {research["windred_2024_mortality"]["optimal_sri_comparison_benefit"]}</div>
                    </div>
                </div>

                <!-- Cognitive Alertness Card (Van Dongen 2003) -->
                <div class="bg-gray-900/40 border border-gray-800 rounded-xl p-6 flex flex-col md:flex-row justify-between gap-6">
                    <div class="md:w-2/3">
                        <span class="text-xs font-semibold text-blue-400 uppercase tracking-widest">Cognitive Performance & Vigilance</span>
                        <h3 class="text-lg font-bold text-white mt-1">Behavioral Alertness & Attention Lapses</h3>
                        <p class="text-sm text-gray-400 mt-2">Grounded in <strong class="text-gray-300">Van Dongen et al. 2003 (SLEEP)</strong>. Cumulative sleep debt produces near-linear increases in Psychomotor Vigilance Task (PVT) attention lapses, leading to impairment equivalent to days of total sleep deprivation.</p>
                    </div>
                    <div class="md:w-1/3 bg-gray-950/60 border border-gray-800 rounded-lg p-4 flex flex-col justify-center">
                        <span class="text-xs text-gray-500 uppercase">Calculated Statistics:</span>
                        <div class="text-sm font-semibold text-rose-400 mt-2">+{research["van_dongen_2003_cognitive"]["increase_in_lapses"]} predicted PVT lapses</div>
                        <div class="text-xs text-gray-400 mt-1">Total Lapses: {research["van_dongen_2003_cognitive"]["predicted_pvt_lapses"]}</div>
                        <div class="text-xs text-gray-500 mt-3 italic border-t border-gray-800 pt-2">Equivalent to: {research["van_dongen_2003_cognitive"]["tsd_equivalent_deprivation_days"]} days of total sleep deprivation.</div>
                    </div>
                </div>

                <!-- Body Composition Card (Nedeltcheva 2010) -->
                <div class="bg-gray-900/40 border border-gray-800 rounded-xl p-6 flex flex-col md:flex-row justify-between gap-6">
                    <div class="md:w-2/3">
                        <span class="text-xs font-semibold text-blue-400 uppercase tracking-widest">Body Composition & Fat Loss</span>
                        <h3 class="text-lg font-bold text-white mt-1">Dietary Energy Partitioning Efficiency</h3>
                        <p class="text-sm text-gray-400 mt-2">Grounded in <strong class="text-gray-300">Nedeltcheva et al. 2010 (Annals of Internal Medicine)</strong>. Sleep restriction under calorie deficits redirects weight loss away from fat tissue and shifts the body to burning lean muscle tissue instead.</p>
                    </div>
                    <div class="md:w-1/3 bg-gray-950/60 border border-gray-800 rounded-lg p-4 flex flex-col justify-center">
                        <span class="text-xs text-gray-500 uppercase">Calculated Statistics:</span>
                        <div class="text-sm font-semibold text-white mt-2">Fat Loss Efficiency: {research["nedeltcheva_2010_body_composition"]["fat_loss_efficiency_percent"]}%</div>
                        <div class="text-xs text-rose-400 mt-1">Muscle Loss Rate: {research["nedeltcheva_2010_body_composition"]["muscle_loss_penalty_multiplier"]}x penalty</div>
                        <div class="text-xs text-gray-500 mt-3 italic border-t border-gray-800 pt-2">{research["nedeltcheva_2010_body_composition"]["optimal_benefit_statement"]}</div>
                    </div>
                </div>

                <!-- Immune Susceptibility Card (Prather 2015) -->
                <div class="bg-gray-900/40 border border-gray-800 rounded-xl p-6 flex flex-col md:flex-row justify-between gap-6">
                    <div class="md:w-2/3">
                        <span class="text-xs font-semibold text-blue-400 uppercase tracking-widest">Immune Resistance</span>
                        <h3 class="text-lg font-bold text-white mt-1">Rhinovirus / Common Cold Susceptibility</h3>
                        <p class="text-sm text-gray-400 mt-2">Grounded in <strong class="text-gray-300">Prather et al. 2015 (SLEEP)</strong>. Sleeping less than 6 hours dramatically increases susceptibility to viral infection compared to sleeping more than 7 hours.</p>
                    </div>
                    <div class="md:w-1/3 bg-gray-950/60 border border-gray-800 rounded-lg p-4 flex flex-col justify-center">
                        <span class="text-xs text-gray-500 uppercase">Calculated Statistics:</span>
                        <div class="text-sm font-semibold text-rose-400 mt-2">{research["prather_2015_immune"]["viral_susceptibility_multiplier"]}x susceptibility multiplier</div>
                        <div class="text-xs text-gray-400 mt-1">+{research["prather_2015_immune"]["infection_risk_increase_percent"]}% risk increase</div>
                    </div>
                </div>

                <!-- Endocrine Card (Leproult 2011) -->
                <div class="bg-gray-900/40 border border-gray-800 rounded-xl p-6 flex flex-col md:flex-row justify-between gap-6">
                    <div class="md:w-2/3">
                        <span class="text-xs font-semibold text-blue-400 uppercase tracking-widest">Hormonal Profile & Endocrine Balance</span>
                        <h3 class="text-lg font-bold text-white mt-1">Daytime Testosterone Reduction</h3>
                        <p class="text-sm text-gray-400 mt-2">Grounded in <strong class="text-gray-300">Leproult & Van Cauter 2011 (JAMA)</strong>. Restricting sleep to &le;5.5h for 5 consecutive days leads to significant drops in testosterone levels, mimicking rapid physiological aging.</p>
                    </div>
                    <div class="md:w-1/3 bg-gray-950/60 border border-gray-800 rounded-lg p-4 flex flex-col justify-center">
                        <span class="text-xs text-gray-500 uppercase">Calculated Statistics:</span>
                        <div class="text-sm font-semibold mt-2 text-gray-300">{research["leproult_2011_endocrine"]["testosterone_drop_prediction"]}</div>
                        <div class="text-xs text-gray-400 mt-1">Equivalent to: {research["leproult_2011_endocrine"]["aging_equivalence"]}</div>
                    </div>
                </div>
                
            </div>
        </section>

        <!-- Advisor Section -->
        <section class="bg-gray-900/40 border border-gray-800 rounded-2xl p-6 mb-10">
            <div class="flex justify-between items-center border-b border-gray-800 pb-4 mb-6">
                <h2 class="text-xl font-bold text-white flex items-center gap-2">
                    🤖 Advisor's Analysis & Action Plan
                </h2>
                <span class="text-xs px-2.5 py-0.5 rounded bg-blue-900/30 text-blue-300 border border-blue-800">
                    Live Gemini Synthesis
                </span>
            </div>
            <div class="text-gray-300 text-sm leading-relaxed whitespace-pre-line">
                {advice_text}
            </div>
        </section>

        <!-- Current User Profile Memory Card -->
        <section class="bg-gray-900/20 border border-gray-800 rounded-2xl p-6 mb-10">
            <h2 class="text-lg font-bold text-white mb-4">Current Habit Profile & Constraints (profile.json)</h2>
            <div class="text-gray-400 text-xs font-mono leading-relaxed whitespace-pre-line bg-black/40 border border-gray-800 p-4 rounded-xl">
                {profile_context}
            </div>
        </section>
    </div>
</body>
</html>
"""
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)


def main():
    print("====================================================")
    print("      Sleep Advisor Rule Visualizer Generator       ")
    print("====================================================\n")

    sleep_data = None
    activity_data = None
    is_mock = False

    # Try loading live data from API
    try:
        print("[Step 1] Attempting to authorize and pull live Google Health data...")
        creds = get_credentials()
        client = GoogleHealthClient(creds)
        
        now = datetime.now(timezone.utc)
        start_date = now - timedelta(days=7)
        start_time_str = format_timestamp(start_date)
        
        print(f"Querying Google Health API for last 7 days...")
        sleep_data = client.get_sleep_data(start_time_str)
        
        # Pull active minutes and calories burned
        active_points = client.get_active_minutes(start_time_str)
        calorie_points = client.get_active_energy_burned(start_time_str)
        
        # Get start time of the target sleep session to define the 24h prior activity window
        if sleep_data:
            target_sleep = sleep_data[0]
            sleep_start_time = parse_rfc3339_to_datetime(target_sleep.get("sleep", {}).get("interval", {}).get("startTime", ""))
            activity_start_limit = sleep_start_time - timedelta(hours=24)
            print(f"Filtering activity points to 24h window before sleep: {format_timestamp(activity_start_limit)} to {format_timestamp(sleep_start_time)}")
        else:
            activity_start_limit = now - timedelta(hours=24)
            sleep_start_time = now

        # Aggregate active minutes and calories from that 24h window
        active_mins = 0.0
        calories = 0.0
        if active_points:
            for p in active_points:
                p_start_str = p.get("activeMinutes", {}).get("interval", {}).get("startTime") or p.get("interval", {}).get("startTime", "")
                if not p_start_str:
                    continue
                p_start = parse_rfc3339_to_datetime(p_start_str)
                if activity_start_limit <= p_start <= sleep_start_time:
                    levels = p.get("activeMinutes", {}).get("activeMinutesByActivityLevel", [])
                    if not levels:
                        levels = p.get("activeMinutesByActivityLevel", [])
                    for lvl in levels:
                        val = lvl.get("activeMinutes") or lvl.get("duration", "0")
                        active_mins += float(val)
        if calorie_points:
            for p in calorie_points:
                p_start_str = p.get("activeEnergyBurned", {}).get("interval", {}).get("startTime") or p.get("interval", {}).get("startTime", "")
                if not p_start_str:
                    continue
                p_start = parse_rfc3339_to_datetime(p_start_str)
                if activity_start_limit <= p_start <= sleep_start_time:
                    val = p.get("activeEnergyBurned", {}).get("kcal")
                    if val is None:
                        val = p.get("active_energy_burned", {}).get("kcal")
                    if val is None:
                        val = p.get("kcal")
                    if val is None:
                        val = p.get("activeEnergyBurned", {}).get("calories")
                    if val is None:
                        val = p.get("calories", 0.0)
                    calories += float(val)
            
        activity_data = {
            "active_minutes": active_mins,
            "calories_burned": calories
        }
        
        if not sleep_data:
            print("[WARNING] No live sleep data was returned by the API.")
            print("To verify the calculations, falling back to mock data demonstration...")
            sleep_data, activity_data = generate_mock_data()
            is_mock = True
        else:
            print(f"[SUCCESS] Pulled {len(sleep_data)} sleep points and activity from Google Health.")
            
    except Exception as e:
        print(f"[WARNING] API query failed or credentials missing: {e}")
        print("To verify the calculations, falling back to mock data demonstration...")
        sleep_data, activity_data = generate_mock_data()
        is_mock = True

    # Run metrics engine
    print("[Step 2] Processing statistics through metrics engine...")
    config = RuleConfig()
    results = process_sleep_advisor_metrics(sleep_data, activity_data, config)
    
    # Query advisor
    print("[Step 3] Querying advisor engine for personalized recommendations...")
    advisor_results = query_advisor(results, profile_path="profile.json", papers_path="research/papers.json")
    advice_data = advisor_results["advice"]
    
    # Format structured JSON advice to clean plain text for visualizer rendering
    if isinstance(advice_data, dict):
        formatted_parts = []
        if advice_data.get("text"):
            formatted_parts.append(advice_data["text"])
        elif advice_data.get("summary"):
            formatted_parts.append(advice_data["summary"])
            
        if advice_data.get("analysis_points"):
            formatted_parts.append("\nANALYSIS POINTS:")
            for pt in advice_data["analysis_points"]:
                formatted_parts.append(f"• {pt.get('metric')}: {pt.get('observation')}\n  Impact: {pt.get('impact')}")
                
        if advice_data.get("recommendations"):
            formatted_parts.append("\nRECOMMENDATIONS:")
            for rec in advice_data["recommendations"]:
                formatted_parts.append(f"• {rec.get('action')}\n  Rationale: {rec.get('rationale')}")
                
        advice_text = "\n".join(formatted_parts)
    else:
        advice_text = str(advice_data)
    # Format user profile for display
    profile = load_profile("profile.json")
    profile_context = format_profile_for_llm(profile)
    
    # Generate webpage
    output_path = os.path.abspath("dashboard.html")
    print(f"[Step 4] Rendering visual HTML dashboard to {output_path}...")
    render_html_dashboard(results, is_mock, advice_text, profile_context, output_path)
    
    # Open dashboard in browser
    print("[Step 5] Opening dashboard in your default browser...")
    webbrowser.open(f"file://{output_path}")
    print("\n[SUCCESS] Generator complete. Check your web browser!")


if __name__ == "__main__":
    main()
