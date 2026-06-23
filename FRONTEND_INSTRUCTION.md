# Frontend Integration & Design Instructions

This document provides supporting documentation for the Python backend. It is designed to guide you (or an AI model) in building custom frontend implementations for the **Sleep Quality Advisor Proof of Concept**.

Because the backend enables Cross-Origin Resource Sharing (CORS) for all origins, you can build your frontend using any library or framework (e.g., React, Next.js, Vue, Svelte, or vanilla HTML/CSS) and host it locally on any port.

---

## 1. How to Run the Backend API Server

Ensure your virtual environment is active and run the server using `uvicorn`:

```powershell
# In Windows PowerShell:
& .venv/Scripts/Activate.ps1
uvicorn server:app --reload --port 8080
```

Once running, the backend API is hosted at: `http://127.0.0.1:8080`
You can access the interactive OpenAPI/Swagger documentation at: `http://127.0.0.1:8080/docs`

---

## 2. API Endpoints Specification

### Endpoint 1: Health Check
*   **Path:** `GET /api/health`
*   **Description:** Returns API health status.
*   **Response Payload:**
    ```json
    {
      "status": "ok",
      "timestamp": "2026-06-23T10:30:00.123456"
    }
    ```

---

### Endpoint 2: Get Sleep & Activity Metrics
*   **Path:** `GET /api/metrics`
*   **Query Parameters:**
    *   `days` (integer, optional, default = 7): Number of days of history to fetch.
*   **Description:** Pulls sleep session, stage, and activity data from the Google Health API, processes it through the rule engine, and returns calculated results and deltas.
*   **Response Payload Schema:**
    ```json
    {
      "target_date_metrics": {
        "date": "YYYY-MM-DD",
        "actual_asleep_hours": 6.67,
        "dynamic_target_hours": 9.0,
        "duration_delta_hours": -2.33,
        "session_in_bed_hours": 7.0,
        "awake_hours": 0.08,
        "sleep_regularity_index_proxy": 76.6
      },
      "sleep_stages": {
        "deep_sleep_ratio": 0.12,
        "deep_sleep_ratio_target": 0.15,
        "deep_sleep_delta": -0.03,
        "rem_sleep_ratio": 0.19,
        "rem_sleep_ratio_target": 0.20,
        "rem_sleep_delta": -0.01,
        "awake_ratio": 0.012,
        "awake_ratio_target": 0.10,
        "awake_ratio_delta": -0.088
      },
      "deterministic_indicators": {
        "accumulated_sleep_debt_hours": 0.0,
        "activity_fatigue_extension_hours": 1.5,
        "prior_day_active_minutes": 307.0,
        "prior_day_calories_burned": 1786.1,
        "rolling_average_sleep_hours": 7.92
      },
      "calculated_research_statistics": {
        "van_dongen_2003_cognitive": {
          "predicted_pvt_lapses": 3.5,
          "increase_in_lapses": 1.5,
          "tsd_equivalent_deprivation_days": 0.3
        },
        "windred_2024_mortality": {
          "sri_score": 76.6,
          "sri_quintile": "Q3",
          "all_cause_mortality_reduction": "10% - 20% lower all-cause mortality risk",
          "cardiometabolic_mortality_reduction": "10% - 25% lower cardiometabolic mortality risk",
          "optimal_sri_comparison_benefit": "23% - 48% reduction in mortality hazard"
        },
        "nedeltcheva_2010_body_composition": {
          "fat_loss_efficiency_percent": 89.5,
          "muscle_loss_penalty_multiplier": 1.11,
          "optimal_benefit_statement": "Sleeping 8.5 hours would restore fat loss efficiency by +55% and reduce muscle loss rate by 37.5%."
        },
        "leproult_2011_endocrine": {
          "testosterone_drop_prediction": "Negligible endocrine impact",
          "aging_equivalence": "0 years"
        },
        "prather_2015_immune": {
          "viral_susceptibility_multiplier": 1.0,
          "infection_risk_increase_percent": 0.0
        },
        "mah_2011_athletic": {
          "predicted_fine_motor_accuracy_boost_percent": 0.0,
          "predicted_sprint_speed_boost_percent": 0.0
        }
      }
    }
    ```

---

### Endpoint 3: Fetch User Habit Profile
*   **Path:** `GET /api/profile`
*   **Description:** Retrieves the user constraints, habit goals, preferences, and logged choices.
*   **Response Payload Schema:**
    ```json
    {
      "user_constraints": {
        "weekday_wakeup_time": "07:30",
        "weekend_wakeup_time": "09:00",
        "earliest_bedtime": "22:00",
        "latest_bedtime": "01:00"
      },
      "active_habit_goals": {
        "target_sleep_regularity_index": 80.0,
        "sleep_extension_strategy": "gradual",
        "weekend_catchup_allowed": true
      },
      "user_preferences": [
        "Prefers not to have sleep recommendations exceeding 8.5 hours unless extreme activity fatigue is recorded.",
        "Has family commitments on Friday evenings making bedtime before 23:30 difficult."
      ],
      "active_decisions": []
    }
    ```

---

### Endpoint 4: Update User Habit Profile
*   **Path:** `POST /api/profile`
*   **HTTP Headers:** `Content-Type: application/json`
*   **Request Payload Schema:**
    ```json
    {
      "updates": {
        "user_constraints": {
          "earliest_bedtime": "22:15"
        },
        "active_habit_goals": {
          "sleep_extension_strategy": "intensive"
        }
      }
    }
    ```
    *Note: You only need to send fields that are changing; the backend performs a deep merge update.*
*   **Response:** Returns the fully updated, validated `UserProfile` object.

---

### Endpoint 5: Get LLM Advice
*   **Path:** `POST /api/advise`
*   **HTTP Headers:** `Content-Type: application/json`
*   **Request Payload Schema (Optional):**
    ```json
    {
      "baseline_sleep_target": 7.5
    }
    ```
*   **Description:** Triggers the Google Gemini 3.5 Flash engine, compiles the prompt including user profile metrics and research excerpts, queries the model, and automatically applies any habit updates suggested in the conversation back to `profile.json`.
*   **Response Payload Schema:**
    ```json
    {
      "metrics": { /* Same structure as GET /api/metrics */ },
      "advice": "Narrative text written by the LLM explaining today's sleep quality and action plan...",
      "updates_applied": true,
      "current_profile": { /* Same structure as GET /api/profile */ }
    }
    ```

---

## 3. UI/UX Implementation Guidelines for AI Models

I want this frontend to be halla sexy. MUST: dark mode, elements that respond to mouse hovers (always sexy). SHOULD: look modern, nice curves, graphs. Be creative in your visualisation. Impress me with your AI super capabilities. You are the artist!

