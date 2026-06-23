import math
from typing import List, Dict, Any, Optional
from datetime import datetime
from pydantic import BaseModel, Field

class RuleConfig(BaseModel):
    """Configuration class storing the scientific constants, thresholds, and goals."""
    # Target sleep duration parameters
    baseline_sleep_target_hours: float = Field(default=7.5, description="Initial baseline sleep target.")
    max_sleep_target_hours: float = Field(default=9.5, description="Max sleep target limit to prevent oversleeping.")
    
    # Sleep Debt parameters (Belenky et al. 2003, Van Dongen et al. 2003)
    sleep_debt_window_days: int = Field(default=5, description="Number of days to check rolling sleep debt.")
    sleep_debt_repayment_rate: float = Field(default=0.2, description="Percentage of sleep debt to pay back per night.")
    
    # Activity Fatigue parameters (Kredlow et al. 2015, Kovacevic et al. 2018)
    active_minutes_coefficient: float = Field(default=0.5, description="Minutes of extra sleep needed per active minute.")
    calories_coefficient: float = Field(default=10.0, description="Minutes of extra sleep needed per 100 active calories burned.")
    max_activity_extension_hours: float = Field(default=1.5, description="Maximum sleep extension added due to physical fatigue.")
    
    # Sleep Stage Targets (AASM guidelines, Kredlow et al. 2015)
    deep_sleep_ratio_target: float = Field(default=0.15, description="Optimal ratio of deep sleep to total sleep duration.")
    rem_sleep_ratio_target: float = Field(default=0.20, description="Optimal ratio of REM sleep to total sleep duration.")
    awake_ratio_target: float = Field(default=0.10, description="Max acceptable ratio of awake time during a sleep session.")


def parse_rfc3339_to_datetime(ts: str) -> datetime:
    """Helper to parse API ISO-8601/RFC-3339 timestamp strings to datetime objects."""
    if not ts:
        raise ValueError("Timestamp string cannot be empty")
    clean_ts = ts.replace("Z", "+00:00")
    return datetime.fromisoformat(clean_ts)


def calculate_sleep_durations(sleep_point: Dict[str, Any]) -> Dict[str, float]:
    """Calculates total sleep duration and stage breakdowns in hours from a Google Health sleep point."""
    sleep_data = sleep_point.get("sleep") or {}
    interval = sleep_data.get("interval") or {}
    
    start_ts = interval.get("startTime", "")
    end_ts = interval.get("endTime", "")
    if not start_ts or not end_ts:
        raise ValueError("Google Health sleep session interval has missing/empty startTime or endTime")
        
    start_time = parse_rfc3339_to_datetime(start_ts)
    end_time = parse_rfc3339_to_datetime(end_ts)
    
    # Session duration is total time in bed
    session_duration_hours = (end_time - start_time).total_seconds() / 3600.0
    
    stages = sleep_data.get("stages", [])
    
    deep_hours = 0.0
    rem_hours = 0.0
    light_hours = 0.0
    awake_hours = 0.0
    
    for stage_point in stages:
        s_start_ts = stage_point.get("startTime", "")
        s_end_ts = stage_point.get("endTime", "")
        if not s_start_ts or not s_end_ts:
            continue
        s_start = parse_rfc3339_to_datetime(s_start_ts)
        s_end = parse_rfc3339_to_datetime(s_end_ts)
        duration = (s_end - s_start).total_seconds() / 3600.0
        
        stage_name = (stage_point.get("stage") or stage_point.get("type", "")).upper()
        if stage_name == "DEEP":
            deep_hours += duration
        elif stage_name == "REM":
            rem_hours += duration
        elif stage_name == "LIGHT":
            light_hours += duration
        elif stage_name in ("AWAKE", "RESTLESS"):
            awake_hours += duration
            
    # If no stage breakdowns are present, fall back to intervals
    total_asleep_hours = deep_hours + rem_hours + light_hours
    if total_asleep_hours == 0.0:
        total_asleep_hours = max(0.0, session_duration_hours - awake_hours)
        
    return {
        "session_duration_hours": round(session_duration_hours, 2),
        "total_asleep_hours": round(total_asleep_hours, 2),
        "deep_sleep_hours": round(deep_hours, 2),
        "rem_sleep_hours": round(rem_hours, 2),
        "light_sleep_hours": round(light_hours, 2),
        "awake_hours": round(awake_hours, 2)
    }


def calculate_sri_proxy(sleep_history: List[Dict[str, Any]]) -> float:
    """Calculates a proxy Sleep Regularity Index (SRI) from 0 to 100 based on bedtime & wakeup variances.
    
    Uses circular statistics on the 1440-minute day to avoid boundary discontinuities (noon/midnight).
    """
    if len(sleep_history) < 2:
        return 80.0  # Default fallback for single data point
        
    bedtime_offsets = []
    wakeup_offsets = []
    
    for point in sleep_history:
        sleep_data = point.get("sleep") or {}
        interval = sleep_data.get("interval") or {}
        start_ts = interval.get("startTime", "")
        end_ts = interval.get("endTime", "")
        if not start_ts or not end_ts:
            continue
            
        start_time = parse_rfc3339_to_datetime(start_ts)
        end_time = parse_rfc3339_to_datetime(end_ts)
        
        # Represent bedtime and wakeup time as minutes since midnight
        bed_minutes = start_time.hour * 60 + start_time.minute
        wake_minutes = end_time.hour * 60 + end_time.minute
        
        bedtime_offsets.append(bed_minutes)
        wakeup_offsets.append(wake_minutes)
        
    if len(bedtime_offsets) < 2:
        return 80.0
        
    # Helper for circular mean
    def get_circular_mean(minutes_list: List[float]) -> float:
        sin_sum = 0.0
        cos_sum = 0.0
        for m in minutes_list:
            angle = (m / 1440.0) * 2.0 * math.pi
            sin_sum += math.sin(angle)
            cos_sum += math.cos(angle)
        avg_sin = sin_sum / len(minutes_list)
        avg_cos = cos_sum / len(minutes_list)
        avg_angle = math.atan2(avg_sin, avg_cos)
        # Convert back to minutes, ensuring positive offset [0, 1440)
        return (avg_angle / (2.0 * math.pi) * 1440.0) % 1440.0
        
    # Helper for circular deviation
    def get_circular_deviation(m: float, avg_m: float) -> float:
        diff = abs(m - avg_m) % 1440.0
        return min(diff, 1440.0 - diff)
        
    avg_bedtime = get_circular_mean(bedtime_offsets)
    avg_wakeup = get_circular_mean(wakeup_offsets)
    
    avg_bed_dev = sum(get_circular_deviation(x, avg_bedtime) for x in bedtime_offsets) / len(bedtime_offsets)
    avg_wake_dev = sum(get_circular_deviation(x, avg_wakeup) for x in wakeup_offsets) / len(wakeup_offsets)
    
    # SRI Proxy formula: Start at 100, penalize 0.25 points per minute of average bedtime/wakeup deviation
    sri = 100.0 - (0.25 * avg_bed_dev) - (0.25 * avg_wake_dev)
    return max(0.0, min(100.0, round(sri, 1)))


def calculate_rolling_debt(sleep_history: List[Dict[str, Any]], config: RuleConfig) -> float:
    """Calculates net accumulated sleep debt over the specified window (Belenky et al. 2003)."""
    net_debt = 0.0
    history_window = sleep_history[:config.sleep_debt_window_days]
    
    for point in history_window:
        metrics = calculate_sleep_durations(point)
        actual = metrics["total_asleep_hours"]
        target = config.baseline_sleep_target_hours
        net_debt += (target - actual)
        
    return round(max(0.0, net_debt), 2)


def calculate_activity_fatigue(active_minutes: float, calories_burned: float, config: RuleConfig) -> float:
    """Computes target sleep extension in hours based on exercise fatigue (Kredlow et al. 2015)."""
    extra_mins_from_active = active_minutes * config.active_minutes_coefficient
    extra_mins_from_calories = (calories_burned / 100.0) * config.calories_coefficient
    
    total_extension_hours = (extra_mins_from_active + extra_mins_from_calories) / 60.0
    return round(min(total_extension_hours, config.max_activity_extension_hours), 2)


# ====================================================
#          RESEARCH-GROUNDED CALCULATORS
# ====================================================

def calculate_cognitive_deficit(sleep_history: List[Dict[str, Any]], config: RuleConfig) -> Dict[str, Any]:
    """Calculates cognitive deficits based on Van Dongen et al. 2003 sleep restriction model."""
    pvt_lapses_baseline = 2.0
    cumulative_shortfall = 0.0
    
    # Calculate cumulative sleep shortfall over the history window
    for point in sleep_history[:config.sleep_debt_window_days]:
        metrics = calculate_sleep_durations(point)
        shortfall = max(0.0, config.baseline_sleep_target_hours - metrics["total_asleep_hours"])
        cumulative_shortfall += shortfall
        
    # Van Dongen model: ~0.65 lapses per hour shortfall accumulated
    predicted_lapses = pvt_lapses_baseline + (cumulative_shortfall * 0.65)
    tsd_equivalence_days = round(cumulative_shortfall / 8.0, 1) # 16h total wakefulness deficit = 1 day TSD
    
    return {
        "predicted_pvt_lapses": round(predicted_lapses, 1),
        "increase_in_lapses": round(predicted_lapses - pvt_lapses_baseline, 1),
        "tsd_equivalent_deprivation_days": tsd_equivalence_days
    }


def calculate_regularity_mortality_impact(sri_score: float) -> Dict[str, Any]:
    """Quantifies relative health and mortality risk based on Windred et al. 2024 SRI quintiles."""
    if sri_score >= 85:
        quintile = "Q5 (Most Regular)"
        risk_reduction = "23% - 48% lower all-cause mortality risk"
        cardio_reduction = "27% - 57% lower cardiometabolic mortality risk"
    elif 78 <= sri_score < 85:
        quintile = "Q4"
        risk_reduction = "20% - 35% lower all-cause mortality risk"
        cardio_reduction = "20% - 40% lower cardiometabolic mortality risk"
    elif 70 <= sri_score < 78:
        quintile = "Q3"
        risk_reduction = "10% - 20% lower all-cause mortality risk"
        cardio_reduction = "10% - 25% lower cardiometabolic mortality risk"
    else:
        quintile = "Q1-Q2 (Least Regular)"
        risk_reduction = "0% (Baseline comparison group; highest mortality risk)"
        cardio_reduction = "0% (Baseline comparison group; highest cardiometabolic risk)"
        
    return {
        "sri_score": sri_score,
        "sri_quintile": quintile,
        "all_cause_mortality_reduction": risk_reduction,
        "cardiometabolic_mortality_reduction": cardio_reduction,
        "optimal_sri_comparison_benefit": "23% - 48% reduction in mortality hazard" if sri_score < 85 else "Maintained optimal regularity"
    }


def calculate_body_comp_impact(average_sleep: float) -> Dict[str, Any]:
    """Calculates body composition weight loss efficiency under deficit based on Nedeltcheva et al. 2010."""
    shortfall = max(0.0, 8.5 - average_sleep)
    # Scale linearly between 8.5h (100% efficiency) and 5.5h (45% fat efficiency, 1.6x muscle loss)
    scaling = min(1.0, shortfall / 3.0)
    
    fat_loss_efficiency = 100.0 - (scaling * 55.0)
    muscle_loss_penalty = 1.0 + (scaling * 0.60)
    
    return {
        "fat_loss_efficiency_percent": round(fat_loss_efficiency, 1),
        "muscle_loss_penalty_multiplier": round(muscle_loss_penalty, 2),
        "optimal_benefit_statement": "Sleeping 8.5 hours would restore fat loss efficiency by +55% and reduce muscle loss rate by 37.5%."
    }


def calculate_endocrine_impact(consecutive_restricted_days: int, average_sleep: float) -> Dict[str, Any]:
    """Predicts daytime testosterone drop in men based on Leproult & Van Cauter 2011."""
    if average_sleep <= 5.5 and consecutive_restricted_days >= 5:
        testosterone_drop = "10% - 15% drop in daytime testosterone"
        aging_equivalence = "10 - 15 years of physiological aging"
    else:
        testosterone_drop = "Negligible endocrine impact"
        aging_equivalence = "0 years"
        
    return {
        "testosterone_drop_prediction": testosterone_drop,
        "aging_equivalence": aging_equivalence
    }


def calculate_immune_risk(average_sleep: float) -> Dict[str, Any]:
    """Determines rhinovirus susceptibility multiplier based on Prather et al. 2015."""
    if average_sleep < 5.0:
        multiplier = 4.5
    elif 5.0 <= average_sleep < 6.0:
        multiplier = 4.2
    elif 6.0 <= average_sleep < 7.0:
        multiplier = 1.7
    else:
        multiplier = 1.0
        
    return {
        "viral_susceptibility_multiplier": multiplier,
        "infection_risk_increase_percent": round((multiplier - 1.0) * 100.0, 1)
    }


def calculate_motor_coordination_potential(sleep_extension_days: int) -> Dict[str, Any]:
    """Calculates motor accuracy and speed boosts based on Mah et al. 2011 sleep extension."""
    scaling = min(1.0, sleep_extension_days / 7.0)
    coordination_boost = scaling * 9.0
    sprint_improvement = scaling * 5.0
    
    return {
        "predicted_fine_motor_accuracy_boost_percent": round(coordination_boost, 1),
        "predicted_sprint_speed_boost_percent": round(sprint_improvement, 1)
    }


# ====================================================
#              MAIN ENGINE ORCHESTRATOR
# ====================================================

def process_sleep_advisor_metrics(
    sleep_history: List[Dict[str, Any]],
    current_day_activity: Dict[str, float],
    config: Optional[RuleConfig] = None
) -> Dict[str, Any]:
    """Orchestrates all metrics, deltas, and research calculators into a single dict for the LLM."""
    if not config:
        config = RuleConfig()
        
    if not sleep_history:
        raise ValueError("Sleep history list cannot be empty.")
        
    # 1. Parse current night (first element in history represents target night)
    target_sleep_point = sleep_history[0]
    actual_metrics = calculate_sleep_durations(target_sleep_point)
    actual_asleep = actual_metrics["total_asleep_hours"]
    
    # 2. Calculate deterministic indicators
    sleep_debt = calculate_rolling_debt(sleep_history[1:], config)
    
    active_mins = current_day_activity.get("active_minutes", 0.0)
    calories = current_day_activity.get("calories_burned", 0.0)
    activity_fatigue = calculate_activity_fatigue(active_mins, calories, config)
    
    # 3. Dynamic target calculation
    dynamic_target = config.baseline_sleep_target_hours + (config.sleep_debt_repayment_rate * sleep_debt) + activity_fatigue
    dynamic_target = min(dynamic_target, config.max_sleep_target_hours)
    dynamic_target = round(dynamic_target, 2)
    
    # 4. Deltas
    duration_delta = round(actual_asleep - dynamic_target, 2)
    
    # Sleep stage ratios
    deep_ratio = actual_metrics["deep_sleep_hours"] / max(0.1, actual_asleep)
    rem_ratio = actual_metrics["rem_sleep_hours"] / max(0.1, actual_asleep)
    awake_ratio = actual_metrics["awake_hours"] / max(0.1, actual_metrics["session_duration_hours"])
    
    deep_delta = round(deep_ratio - config.deep_sleep_ratio_target, 3)
    rem_delta = round(rem_ratio - config.rem_sleep_ratio_target, 3)
    awake_delta = round(awake_ratio - config.awake_ratio_target, 3)
    
    sri_score = calculate_sri_proxy(sleep_history)
    
    # 5. Extract average sleep duration across history window for body comp / immune calcs
    history_slice = sleep_history[:config.sleep_debt_window_days]
    total_sleep_in_window = sum(calculate_sleep_durations(p)["total_asleep_hours"] for p in history_slice)
    avg_sleep_in_window = round(total_sleep_in_window / len(history_slice), 2)
    
    # Count consecutive restricted days (<6h)
    consecutive_restricted_days = 0
    for point in sleep_history:
        if calculate_sleep_durations(point)["total_asleep_hours"] < 6.0:
            consecutive_restricted_days += 1
        else:
            break
            
    # Count consecutive sleep extension days (>8.5h)
    consecutive_extension_days = 0
    for point in sleep_history:
        if calculate_sleep_durations(point)["total_asleep_hours"] >= 8.5:
            consecutive_extension_days += 1
        else:
            break

    # 6. Run research-grounded calculators
    cognitive = calculate_cognitive_deficit(sleep_history, config)
    regularity = calculate_regularity_mortality_impact(sri_score)
    body_comp = calculate_body_comp_impact(avg_sleep_in_window)
    endocrine = calculate_endocrine_impact(consecutive_restricted_days, avg_sleep_in_window)
    immune = calculate_immune_risk(avg_sleep_in_window)
    coordination = calculate_motor_coordination_potential(consecutive_extension_days)
    
    return {
        "target_date_metrics": {
            "date": target_sleep_point.get("sleep", {}).get("interval", {}).get("endTime", "").split("T")[0],
            "actual_asleep_hours": actual_asleep,
            "dynamic_target_hours": dynamic_target,
            "duration_delta_hours": duration_delta,
            "session_in_bed_hours": actual_metrics["session_duration_hours"],
            "awake_hours": actual_metrics["awake_hours"],
            "sleep_regularity_index_proxy": sri_score
        },
        "sleep_stages": {
            "deep_sleep_ratio": round(deep_ratio, 3),
            "deep_sleep_ratio_target": config.deep_sleep_ratio_target,
            "deep_sleep_delta": deep_delta,
            "rem_sleep_ratio": round(rem_ratio, 3),
            "rem_sleep_ratio_target": config.rem_sleep_ratio_target,
            "rem_sleep_delta": rem_delta,
            "awake_ratio": round(awake_ratio, 3),
            "awake_ratio_target": config.awake_ratio_target,
            "awake_ratio_delta": awake_delta
        },
        "deterministic_indicators": {
            "accumulated_sleep_debt_hours": sleep_debt,
            "activity_fatigue_extension_hours": activity_fatigue,
            "prior_day_active_minutes": active_mins,
            "prior_day_calories_burned": calories,
            "rolling_average_sleep_hours": avg_sleep_in_window
        },
        "calculated_research_statistics": {
            "van_dongen_2003_cognitive": cognitive,
            "windred_2024_mortality": regularity,
            "nedeltcheva_2010_body_composition": body_comp,
            "leproult_2011_endocrine": endocrine,
            "prather_2015_immune": immune,
            "mah_2011_athletic": coordination
        }
    }
