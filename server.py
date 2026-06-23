import os
import sys
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Ensure project root is in sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from auth import get_credentials
from client import GoogleHealthClient
from metrics import process_sleep_advisor_metrics, RuleConfig, parse_rfc3339_to_datetime
from profile_manager import load_profile, update_profile, format_profile_for_llm
from advisor import query_advisor, reset_session

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("SleepAdvisorServer")

app = FastAPI(
    title="Sleep Quality Advisor API",
    description="Backend API exposing sleep metrics, user profile configurations, and LLM advice.",
    version="1.0.0"
)

# Enable CORS so frontend models can host their designs on different ports
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ProfileUpdatePayload(BaseModel):
    updates: Dict[str, Any]


class AdviseRequestPayload(BaseModel):
    # Optional parameters to override defaults
    baseline_sleep_target: Optional[float] = None
    session_id: Optional[str] = None


class ChatRequestPayload(BaseModel):
    session_id: str
    message: str
    baseline_sleep_target: Optional[float] = None
def format_timestamp(dt: datetime) -> str:
    from datetime import timezone
    utc_dt = dt.astimezone(timezone.utc)
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")


@app.get("/api/health")
def health_check():
    """Simple health check endpoint."""
    from datetime import timezone
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/api/metrics")
def get_advisor_metrics(days: int = 7, baseline_target: Optional[float] = None):
    """Fetches live Google Health data, processes it, and returns computed metrics."""
    try:
        creds = get_credentials()
        client = GoogleHealthClient(creds)
        
        # Calculate window
        now = datetime.now(timezone_utc := datetime.now().astimezone().tzinfo or datetime.utcnow().tzinfo)
        start_date = now - timedelta(days=days)
        start_time_str = format_timestamp(start_date)
        
        # Pull sleep and activity
        sleep_data = client.get_sleep_data(start_time_str)
        active_points = client.get_active_minutes(start_time_str)
        calorie_points = client.get_active_energy_burned(start_time_str)
        
        if not sleep_data:
            raise HTTPException(status_code=404, detail="No sleep data found in the last 7 days.")
            
        # Parse prior day activity relative to the target sleep night
        target_sleep = sleep_data[0]
        sleep_start_time = parse_rfc3339_to_datetime(target_sleep.get("sleep", {}).get("interval", {}).get("startTime", ""))
        activity_start_limit = sleep_start_time - timedelta(hours=24)
        
        # Calculate active minutes in 24h prior window
        active_mins = 0.0
        if active_points:
            for p in active_points:
                p_start_str = p.get("activeMinutes", {}).get("interval", {}).get("startTime") or p.get("interval", {}).get("startTime", "")
                if p_start_str:
                    p_start = parse_rfc3339_to_datetime(p_start_str)
                    if activity_start_limit <= p_start <= sleep_start_time:
                        levels = p.get("activeMinutes", {}).get("activeMinutesByActivityLevel", []) or p.get("activeMinutesByActivityLevel", [])
                        for lvl in levels:
                            active_mins += float(lvl.get("activeMinutes") or lvl.get("duration", "0"))
                            
        # Calculate calories in 24h prior window
        calories = 0.0
        if calorie_points:
            for p in calorie_points:
                p_start_str = p.get("activeEnergyBurned", {}).get("interval", {}).get("startTime") or p.get("interval", {}).get("startTime", "")
                if p_start_str:
                    p_start = parse_rfc3339_to_datetime(p_start_str)
                    if activity_start_limit <= p_start <= sleep_start_time:
                        val = p.get("activeEnergyBurned", {}).get("kcal")
                        if val is None:
                            val = p.get("active_energy_burned", {}).get("kcal") or p.get("kcal")
                        if val is None:
                            val = p.get("activeEnergyBurned", {}).get("calories") or p.get("calories", 0.0)
                        calories += float(val)
                        
        activity_data = {
            "active_minutes": active_mins,
            "calories_burned": calories
        }
        
        # Load baseline settings from profile
        config = RuleConfig()
        if baseline_target is not None:
            config.baseline_sleep_target_hours = baseline_target
        else:
            # Read baseline from environment config or default
            config.baseline_sleep_target_hours = float(os.getenv("BASE_SLEEP_TARGET_HOURS", 7.5))
        
        results = process_sleep_advisor_metrics(sleep_data, activity_data, config)
        return results
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in /api/metrics: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/profile")
def get_profile():
    """Loads and returns the user habit and preference profile."""
    try:
        profile = load_profile("profile.json")
        return profile.model_dump()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in /api/profile: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/profile")
def post_profile(payload: ProfileUpdatePayload):
    """Updates the user habit and preference profile configurations."""
    try:
        updated = update_profile("profile.json", payload.updates)
        return updated.model_dump()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in updating /api/profile: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/advise")
def get_advisor_advice(payload: Optional[AdviseRequestPayload] = None):
    """Computes sleep metrics and queries the LLM to get personalized grounding advice."""
    try:
        baseline_target = None
        session_id = None
        if payload:
            baseline_target = payload.baseline_sleep_target
            session_id = payload.session_id
            
        # 1. Fetch metrics (pass baseline target if overridden)
        metrics_results = get_advisor_metrics(baseline_target=baseline_target)
        
        # 2. Run advisor LLM synthesis
        advisor_results = query_advisor(
            metrics_results,
            profile_path="profile.json",
            papers_path="research/papers.json",
            session_id=session_id
        )
        
        # 3. Reload profile to include any habit updates applied by the LLM
        profile = load_profile("profile.json")
        
        return {
            "metrics": metrics_results,
            "advice": advisor_results["advice"],
            "updates_applied": advisor_results["updates_applied"],
            "current_profile": profile.model_dump()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in /api/advise: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/chat")
def chat_with_advisor(payload: ChatRequestPayload):
    """Continues a dynamic, context-injected conversation with the advisor."""
    try:
        # 1. Retrieve cached metrics from session if available to avoid redundant Google Health API fetches
        from advisor import get_session
        session = get_session(payload.session_id)
        if session:
            metrics_results = session["metrics"]
        else:
            metrics_results = get_advisor_metrics(baseline_target=payload.baseline_sleep_target)
        
        # 2. Run advisor LLM synthesis with message and history
        advisor_results = query_advisor(
            metrics_results,
            profile_path="profile.json",
            papers_path="research/papers.json",
            session_id=payload.session_id,
            user_message=payload.message
        )
        
        # 3. Reload profile to include any habit updates applied by the LLM
        profile = load_profile("profile.json")
        
        return {
            "advice": advisor_results["advice"],
            "updates_applied": advisor_results["updates_applied"],
            "current_profile": profile.model_dump()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in /api/chat: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/chat/reset")
def reset_advisor_chat_session(payload: Dict[str, str]):
    """Clears the chat history for a session from memory."""
    session_id = payload.get("session_id")
    if not session_id:
        raise HTTPException(status_code=400, detail="session_id is required")
    reset_session(session_id)
    logger.info(f"Reset chat session: {session_id}")
    return {"status": "success", "message": f"Session {session_id} reset successfully."}
