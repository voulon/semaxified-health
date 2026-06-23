import os
import json
import re
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field, field_validator


class UserConstraints(BaseModel):
    weekday_wakeup_time: str = Field(default="07:30", description="HH:MM format for weekday wakeup.")
    weekend_wakeup_time: Optional[str] = Field(default="09:00", description="HH:MM format or null.")
    earliest_bedtime: str = Field(default="22:00", description="HH:MM format for earliest acceptable bedtime.")
    latest_bedtime: str = Field(default="01:00", description="HH:MM format for latest acceptable bedtime.")

    @field_validator("weekday_wakeup_time", "weekend_wakeup_time", "earliest_bedtime", "latest_bedtime")
    @classmethod
    def validate_time_format(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        if not re.match(r"^(0[0-9]|1[0-9]|2[0-3]):[0-5][0-9]$", v):
            raise ValueError("Time must be in HH:MM 24-hour format")
        return v


class HabitGoals(BaseModel):
    target_sleep_regularity_index: float = Field(default=80.0, description="SRI score target from 0 to 100.")
    sleep_extension_strategy: str = Field(default="gradual", description="Strategy to pay back debt: e.g. gradual, intensive.")
    weekend_catchup_allowed: bool = Field(default=True, description="Allows target sleep extension on weekends.")

    @field_validator("target_sleep_regularity_index")
    @classmethod
    def validate_sri_range(cls, v: float) -> float:
        if not (0.0 <= v <= 100.0):
            raise ValueError("SRI target must be between 0.0 and 100.0")
        return v


class ActiveDecision(BaseModel):
    date: str = Field(description="ISO date string YYYY-MM-DD.")
    decision: str = Field(description="Description of decision made by the user.")
    adhered: Optional[bool] = Field(default=None, description="Whether the decision was adhered to.")


class UserProfile(BaseModel):
    user_constraints: UserConstraints = Field(default_factory=UserConstraints)
    active_habit_goals: HabitGoals = Field(default_factory=HabitGoals)
    user_preferences: List[str] = Field(default_factory=list)
    active_decisions: List[ActiveDecision] = Field(default_factory=list)


def load_profile(file_path: str) -> UserProfile:
    """Loads the user profile from a JSON file, validating its schema."""
    if not os.path.exists(file_path):
        # Return default profile if file doesn't exist
        return UserProfile()
    
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return UserProfile.model_validate(data)


def save_profile(file_path: str, profile: UserProfile) -> None:
    """Saves the validated user profile back to the JSON file."""
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(profile.model_dump(), f, indent=2)


def update_profile(file_path: str, updates: Dict[str, Any]) -> UserProfile:
    """Applies a patch dictionary to the user profile and saves it."""
    profile = load_profile(file_path)
    
    # Retrieve current values as dict to merge updates
    profile_dict = profile.model_dump()
    
    # Deep merge the updates
    for key, value in updates.items():
        if isinstance(value, dict) and key in profile_dict and isinstance(profile_dict[key], dict):
            profile_dict[key].update(value)
        else:
            profile_dict[key] = value
            
    # Validate and instantiate
    updated_profile = UserProfile.model_validate(profile_dict)
    save_profile(file_path, updated_profile)
    return updated_profile


def format_profile_for_llm(profile: UserProfile) -> str:
    """Formats the profile parameters into a clear, instruction-aligned context block for the LLM."""
    c = profile.user_constraints
    g = profile.active_habit_goals
    
    context = []
    context.append("### USER PROFILE & LIFE CONSTRAINTS")
    context.append(f"- Bedtime Window: Between {c.earliest_bedtime} and {c.latest_bedtime} local time.")
    context.append(f"- Weekday Wakeup Target: Must wakeup by {c.weekday_wakeup_time}.")
    if c.weekend_wakeup_time:
        context.append(f"- Weekend Wakeup Target: {c.weekend_wakeup_time}.")
    else:
        context.append("- Weekend Wakeup Target: Flexible (no constraint).")
        
    context.append("\n### ACTIVE HABIT GOALS")
    context.append(f"- Target Sleep Regularity Index (SRI): {g.target_sleep_regularity_index}/100.")
    context.append(f"- Sleep Debt Repayment Strategy: {g.sleep_extension_strategy.capitalize()}.")
    context.append(f"- Weekend Sleep Debt Catchup: {'Allowed' if g.weekend_catchup_allowed else 'Forbidden'}.")
    
    if profile.user_preferences:
        context.append("\n### OTHER USER PREFERENCES & PRESET DECISIONS")
        for pref in profile.user_preferences:
            context.append(f"- {pref}")
            
    if profile.active_decisions:
        context.append("\n### HISTORY OF ACTIVE DECISIONS")
        for dec in profile.active_decisions:
            dec_date = dec.date if hasattr(dec, "date") else dec.get("date", "")
            dec_desc = dec.decision if hasattr(dec, "decision") else dec.get("decision", "")
            dec_adhered = dec.adhered if hasattr(dec, "adhered") else dec.get("adhered", None)
            
            status = "Pending review" if dec_adhered is None else ("Adhered" if dec_adhered else "Not adhered")
            context.append(f"- On {dec_date}: User decided to: '{dec_desc}' (Status: {status})")
            
    return "\n".join(context)
