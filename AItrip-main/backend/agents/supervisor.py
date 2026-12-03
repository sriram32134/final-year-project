"""
AITrip LangGraph Supervisor & Multi-Agent StateGraph Orchestrator.

Orchestrates 16 specialized agents across planning, provider discovery,
route sequencing, bounded budget/weather conflict resolution loops,
and dynamic disruption replanning.
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, List
from langgraph.graph import StateGraph, START, END

from backend.agents.state import TripPlanningState
from backend.agents.specialized import (
    memory_agent_node,
    planner_agent_node,
    research_agent_node,
    weather_agent_node,
    transport_agent_node,
    hotel_agent_node,
    experiences_agent_node,
    safety_agent_node,
    budget_agent_node,
    conflict_detector_node,
    packing_agent_node,
    optimizer_node,
    replanning_node,
)
from backend.agents.advanced_agents import (
    group_preference_agent_node,
    alternative_transport_agent_node,
    booking_verification_agent_node,
    route_optimization_agent_node,
    optimization_loop_resolver_node,
    route_after_conflict_detection,
    MonitoringAgent,
    ConversationalAgent,
)
from backend.models.location import (
    TripPlanRequest,
    TripPlanResponse,
    TripReplanRequest,
    TripReplanResponse,
    DayItinerary,
    ItineraryWaypoint,
    AgentTelemetryEvent,
)

# 1. Main Trip Planning StateGraph with Bounded Conditional Optimization Loop
workflow = StateGraph(TripPlanningState)
workflow.add_node("memory", memory_agent_node)
workflow.add_node("planner", planner_agent_node)
workflow.add_node("group_preference", group_preference_agent_node)
workflow.add_node("research", research_agent_node)
workflow.add_node("weather", weather_agent_node)
workflow.add_node("transport", transport_agent_node)
workflow.add_node("alt_transport", alternative_transport_agent_node)
workflow.add_node("hotel", hotel_agent_node)
workflow.add_node("experiences", experiences_agent_node)
workflow.add_node("route_optimizer", route_optimization_agent_node)
workflow.add_node("safety", safety_agent_node)
workflow.add_node("booking_verifier", booking_verification_agent_node)
workflow.add_node("budget", budget_agent_node)
workflow.add_node("conflict_detector", conflict_detector_node)
workflow.add_node("optimization_resolver", optimization_loop_resolver_node)
workflow.add_node("packing", packing_agent_node)
workflow.add_node("optimizer", optimizer_node)

workflow.add_edge(START, "memory")
workflow.add_edge("memory", "planner")
workflow.add_edge("planner", "group_preference")
workflow.add_edge("group_preference", "research")
workflow.add_edge("research", "weather")
workflow.add_edge("weather", "transport")
workflow.add_edge("transport", "alt_transport")
workflow.add_edge("alt_transport", "hotel")
workflow.add_edge("hotel", "experiences")
workflow.add_edge("experiences", "route_optimizer")
workflow.add_edge("route_optimizer", "safety")
workflow.add_edge("safety", "booking_verifier")
workflow.add_edge("booking_verifier", "budget")
workflow.add_edge("budget", "conflict_detector")

# Conditional loop edge: re-run budget/hotel/transit adjustment up to max_optimization_attempts
workflow.add_conditional_edges(
    "conflict_detector",
    route_after_conflict_detection,
    {
        "retry_optimize": "optimization_resolver",
        "proceed": "packing",
    },
)
workflow.add_edge("optimization_resolver", "budget")
workflow.add_edge("packing", "optimizer")
workflow.add_edge("optimizer", END)

plan_graph = workflow.compile()

# 2. Dynamic Replanning StateGraph
replan_workflow = StateGraph(TripPlanningState)
replan_workflow.add_node("conflict_detector", conflict_detector_node)
replan_workflow.add_node("replan", replanning_node)

replan_workflow.add_edge(START, "conflict_detector")
replan_workflow.add_edge("conflict_detector", "replan")
replan_workflow.add_edge("replan", END)

replan_graph = replan_workflow.compile()


def get_default_travel_dates(days_ahead: int = 14, duration_days: int = 4):
    now = datetime.now(timezone.utc)
    dep = (now + timedelta(days=days_ahead)).strftime("%Y-%m-%d")
    ret = (now + timedelta(days=days_ahead + max(1, duration_days) - 1)).strftime("%Y-%m-%d")
    return dep, ret


class SupervisorAgent:
    @staticmethod
    async def orchestrate_plan(req: TripPlanRequest) -> TripPlanResponse:
        trip_id = f"trip-{uuid.uuid4().hex[:8]}"
        def_start, def_end = get_default_travel_dates(14, req.durationDays or 4)
        start_date = req.startDate or def_start
        end_date = req.endDate or def_end

        initial_state: TripPlanningState = {
            "trip_id": trip_id,
            "tripId": trip_id,
            "origin": req.origin.model_dump(),
            "destination": req.destination.model_dump(),
            "startDate": start_date,
            "endDate": end_date,
            "departureDate": start_date,
            "date": start_date,
            "duration_days": req.durationDays,
            "travelers": req.travelers,
            "budget": req.budget,
            "budget_tier": req.budgetTier or "Comfort (Curated Boutique)",
            "travel_style": req.travelStyle or "Bespoke Cultural & Scenic Discovery",
            "pace": req.pace or "Moderate (Balanced Exploration)",
            "preferences": req.preferences or ["nature", "culture", "culinary"],
            "traveler_profiles": req.travelerProfiles or [],
            "user_prompt": req.userPrompt,
            "optimization_attempts": 0,
            "max_optimization_attempts": 2,
            "agent_events": [
                {
                    "agent": "SupervisorAgent",
                    "status": "initiated",
                    "message": (
                        f"Initiated LangGraph StateGraph (16 specialized nodes + bounded optimization loop) "
                        f"for {req.origin.name} -> {req.destination.name} ({req.durationDays} Days, {req.travelers} Travelers, Budget ₹{req.budget:,.0f})."
                    ),
                    "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
                }
            ],
        }

        final_state = await plan_graph.ainvoke(initial_state)

        itinerary_days: List[DayItinerary] = []
        for d in final_state.get("itinerary", []):
            waypoints = []
            for act in d.get("activities", []):
                waypoints.append(
                    ItineraryWaypoint(
                        id=act["id"],
                        time=act["time"],
                        title=act["title"],
                        description=act["description"],
                        location=act["location"],
                        lat=act["lat"],
                        lng=act["lng"],
                        category=act["category"],
                        cost=act.get("cost", 0.0),
                        duration=act.get("duration", "2 hours"),
                        transitTime=act.get("transitTime", "15 mins transit"),
                        icon=act.get("icon", "Compass"),
                    )
                )

            itinerary_days.append(
                DayItinerary(
                    day=d["day"],
                    date=d.get("date"),
                    title=d["title"],
                    theme=d.get("theme"),
                    morning=d.get("morning"),
                    afternoon=d.get("afternoon"),
                    evening=d.get("evening"),
                    diningRecommendation=d.get("diningRecommendation"),
                    activities=waypoints,
                )
            )

        telemetry: List[AgentTelemetryEvent] = [
            AgentTelemetryEvent(
                agent=ev.get("agent", "Agent"),
                status=ev.get("status", "completed"),
                message=ev.get("message", ""),
                timestamp=ev.get("timestamp", ""),
                details=ev.get("details"),
            )
            for ev in final_state.get("agent_events", [])
        ]

        trans_rec = dict(final_state.get("transport_options", {}))
        hotel_rec = dict(final_state.get("hotel_options", {}))
        wx = dict(final_state.get("weather_data", {}))
        mon_status = {
            "checkedAt": datetime.now(timezone.utc).isoformat(),
            "weatherSnapshot": {
                "tempC": wx.get("tempC"),
                "condition": wx.get("condition"),
                "rainProbability": wx.get("rainProbability", 0),
                "source": wx.get("source", "open-meteo"),
            },
            "alerts": [c.get("message") for c in final_state.get("conflicts", []) if c.get("type") == "weather_alert"],
            "requiresAttention": False,
        }

        return TripPlanResponse(
            tripId=trip_id,
            status="completed",
            origin=req.origin,
            destination=req.destination,
            startDate=start_date,
            endDate=end_date,
            summary=final_state.get("summary", f"Custom tailored itinerary for {req.destination.name}"),
            durationDays=req.durationDays,
            travelers=req.travelers,
            estimatedBudget=final_state.get("budget_analysis", {}),
            weatherOverview=wx,
            transportRecommendation=trans_rec,
            flightOffers=final_state.get("flight_offers", []),
            alternativeTransport=final_state.get("alternative_transport", []),
            hotelRecommendation=hotel_rec,
            hotelOffers=final_state.get("hotel_offers", []),
            safetyAdvisories=final_state.get("safety_information", {}),
            packingChecklist=final_state.get("packing_list", []),
            itinerary=itinerary_days,
            agentEvents=telemetry,
            conflictsDetected=final_state.get("conflicts", []),
            optimizationsApplied=final_state.get("optimizations", []),
            routeMetrics=final_state.get("route_metrics"),
            monitoringStatus=mon_status,
            groupBalance=final_state.get("group_balance"),
            providerAvailability=final_state.get("provider_availability"),
        )

    @staticmethod
    async def replan_trip(req: TripReplanRequest, preserved_bookings: List[Dict[str, Any]] = None) -> TripReplanResponse:
        current = req.currentTrip
        dest = current.get("destination", {})
        if isinstance(dest, str):
            dest = {"name": dest, "latitude": 20.0, "longitude": 78.0}

        replan_state: TripPlanningState = {
            "destination": dest,
            "condition_change": req.conditionChange,
            "disruption_type": req.disruptionType,
            "itinerary": current.get("itinerary", current.get("days", [])),
            "weather_data": current.get("weatherOverview", current.get("weather", {})),
            "budget_analysis": current.get("estimatedBudget", current.get("budget", {})),
            "preserved_bookings": preserved_bookings or [],
            "agent_events": [
                {
                    "agent": "SupervisorAgent",
                    "status": "initiated",
                    "message": f"Supervisor triggered dynamic replanning: {req.conditionChange} (Severity: {req.severity}).",
                    "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
                }
            ],
        }

        replan_output = await replan_graph.ainvoke(replan_state)

        updated_days: List[DayItinerary] = []
        for d in replan_output.get("updated_itinerary", []):
            waypoints = []
            for act in d.get("activities", []):
                waypoints.append(
                    ItineraryWaypoint(
                        id=act.get("id", str(uuid.uuid4())[:8]),
                        time=act.get("time", "10:00"),
                        title=act.get("title", ""),
                        description=act.get("description", ""),
                        location=act.get("location", ""),
                        lat=act.get("lat", 0.0),
                        lng=act.get("lng", 0.0),
                        category=act.get("category", "Activity"),
                        cost=act.get("cost", 0.0),
                        duration=act.get("duration", "2 hours"),
                        transitTime=act.get("transitTime", "15 mins"),
                        icon=act.get("icon", "Compass"),
                    )
                )

            updated_days.append(
                DayItinerary(
                    day=d.get("day", d.get("dayNumber", 1)),
                    date=d.get("date"),
                    title=d.get("title", f"Day {d.get('day', 1)}"),
                    theme=d.get("theme"),
                    morning=d.get("morning"),
                    afternoon=d.get("afternoon"),
                    evening=d.get("evening"),
                    diningRecommendation=d.get("diningRecommendation"),
                    activities=waypoints,
                )
            )

        telemetry: List[AgentTelemetryEvent] = [
            AgentTelemetryEvent(
                agent=ev.get("agent", "ReplanningAgent"),
                status=ev.get("status", "replanned"),
                message=ev.get("message", ""),
                timestamp=ev.get("timestamp", ""),
                details=ev.get("details"),
            )
            for ev in replan_output.get("agent_events", [])
        ]

        return TripReplanResponse(
            tripId=req.tripId,
            status="replanned",
            conditionChange=req.conditionChange,
            replanSummary=replan_output.get("replan_summary", "Schedule adapted cleanly."),
            conflictsIdentified=replan_output.get("conflicts", []),
            adaptationsApplied=replan_output.get("adaptations_applied", []),
            updatedItinerary=updated_days,
            updatedBudget=replan_output.get("budget_analysis"),
            agentEvents=telemetry,
        )
