# AITrip — Multi-Agent LangGraph Workflow (`docs/AGENT_WORKFLOW.md`)

## 1. Orchestration Topology (`backend/agents/supervisor.py`)

### Main Planning Graph (`plan_graph`)
Uses LangGraph `StateGraph(TripPlanningState)` with **16 specialized nodes** and a **bounded conditional conflict-resolution loop** (`max_optimization_attempts = 2`):

```
START
  -> MemoryAgent (reads SQLAlchemy `user_preferences`)
  -> PlannerAgent (Groq LLM natural-language constraint extraction)
  -> GroupPreferenceAgent (balances multi-traveler interests & dietary constraints)
  -> ResearchAgent (Tavily Search API destination highlights)
  -> WeatherAgent (Open-Meteo current observations & daily forecasts)
  -> TransportAgent (Duffel / Amadeus / honest Estimated Corridor search)
  -> AlternativeTransportAgent (air vs rail vs highway comparison)
  -> HotelAgent (Geoapify GIS property discovery & tier selection rationale)
  -> ExperiencesAgent (Geoapify POIs & cultural attractions)
  -> RouteOptimizationAgent (Haversine nearest-neighbor spatial ordering)
  -> SafetyAgent (weather risk flags, consular & emergency numbers)
  -> BookingVerificationAgent (audits supplier API readiness & required workflow mode)
  -> BudgetAgent (flights + accommodation + food + local transit + activities + 8% contingency)
  -> ConflictDetector (audits `budget_deficit` and `weather_alert`)
      |-- [budget_deficit AND attempts < 2] --> OptimizationLoopResolver --> BudgetAgent
      |-- [feasible OR attempts >= 2] --------> PackingAgent -> OptimizerAgent -> END
```

### Dynamic Replanning Graph (`replan_graph`)
Triggered via `/api/trips/{trip_id}/replan`:
- `START -> ConflictDetector -> ReplanningAgent -> END`
- Adapts schedule for `weather_alert`, clearly labeled simulated `flight_delay`, `budget_cut`, `attraction_closure`, or `custom` requests.
- Stores `before_snapshot_json`, `after_snapshot_json`, and `preserved_bookings_json` in `trip_revisions` while preserving confirmed/sandbox bookings.

### On-Demand Agents (Trip Operations APIs)
- **`MonitoringAgent` (`GET /api/trips/{trip_id}/monitor`)**: Performs on-demand Open-Meteo precipitation checks and queries live persisted `BookingRecord` states.
- **`ConversationalAgent` (`POST /api/trips/{trip_id}/modify`)**: Applies natural-language user tweaks directly to existing itineraries via Groq LLM without regenerating confirmed bookings.
