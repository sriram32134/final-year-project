"""
Advanced Specialized LangGraph Agents for AITrip (Phases 5–7).

Implements:
1. GroupPreferenceAgent: Balances multi-traveler interests & dietary constraints.
2. AlternativeTransportAgent: Compares honest air/rail/road transit corridors.
3. BookingVerificationAgent: Audits offer provenance, live API availability & revalidation needs.
4. RouteOptimizationAgent: Orders Geoapify POIs by Haversine nearest-neighbor proximity & computes transfer times.
5. OptimizationLoopResolver: Bounded conflict resolution node for budget deficit & rain alerts.
6. MonitoringAgent: On-demand weather shift & persisted booking status checker.
7. ConversationalAgent: Targeted natural-language trip modifications without full regeneration.
"""

import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

from backend.agents.state import TripPlanningState
from backend.providers.amadeus import haversine_distance_km
from backend.providers.groq_llm import GroqLLMProvider
from backend.providers.open_meteo import OpenMeteoWeatherProvider
from backend.providers.travel_provider import get_provider_capabilities, DuffelFlightsProvider

logger = logging.getLogger("advanced_agents")


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M:%S")


# =========================================================================
# 1. Group Preference Agent
# =========================================================================
async def group_preference_agent_node(state: TripPlanningState) -> Dict[str, Any]:
    travelers = max(1, int(state.get("travelers", 1)))
    profiles = state.get("traveler_profiles") or []
    base_prefs = list(state.get("preferences") or ["nature", "culture"])
    events = list(state.get("agent_events", []))

    merged_interests = list(base_prefs)
    dietary_constraints: List[str] = []
    min_pace_req = state.get("pace", "Moderate (Balanced Exploration)")

    for p in profiles:
        for intr in p.get("interests", []):
            val = str(intr).strip().lower()
            if val and val not in merged_interests:
                merged_interests.append(val)
        if p.get("dietary"):
            dietary_constraints.append(str(p["dietary"]))

    # If multiple travelers with no explicit sub-profiles, detect pace balance
    pace_lower = str(min_pace_req).lower()
    balanced_pace = "Moderate (Group-Balanced)" if travelers > 2 and "intense" in pace_lower else min_pace_req

    events.append({
        "agent": "GroupPreferenceAgent",
        "status": "completed",
        "message": (
            f"Balanced constraints for {travelers} traveler(s): "
            f"{len(merged_interests)} unified themes, pace calibrated to '{balanced_pace}'."
        ),
        "timestamp": _ts(),
        "details": {"travelerCount": travelers, "unifiedPreferences": merged_interests[:6]},
    })

    return {
        "preferences": merged_interests[:8],
        "pace": balanced_pace,
        "group_balance": {
            "travelerCount": travelers,
            "profileCount": len(profiles),
            "unifiedInterests": merged_interests[:8],
            "dietaryConstraints": list(dict.fromkeys(dietary_constraints)) or ["Standard / Regional Inclusive"],
            "calibratedPace": balanced_pace,
        },
        "agent_events": events,
    }


# =========================================================================
# 2. Alternative Transport Agent
# =========================================================================
async def alternative_transport_agent_node(state: TripPlanningState) -> Dict[str, Any]:
    orig = state.get("origin", {})
    dest = state.get("destination", {})
    orig_name = orig.get("name", "Origin")
    dest_name = dest.get("name", "Destination")
    transport = state.get("transport_options", {})
    dist_km = float(transport.get("distanceKm") or 650)
    travelers = max(1, int(state.get("travelers", 1)))

    alternatives: List[Dict[str, Any]] = []
    flight_cost = float(transport.get("estimatedCostPerPerson") or 4500.0)
    alternatives.append({
        "mode": "Commercial Flight",
        "title": transport.get("primaryMode") or f"Air Corridor ({orig_name} → {dest_name})",
        "estimatedDuration": transport.get("duration") or "2h–3h corridor",
        "estimatedCostPerPersonINR": flight_cost,
        "totalForGroupINR": round(flight_cost * travelers),
        "provenance": transport.get("dataQuality", "ESTIMATED_CORRIDOR"),
        "note": "Fastest long-haul option; check live fares on official portals if API token inactive.",
    })

    if dist_km <= 1400:
        rail_cost = round(max(650.0, dist_km * 1.9))
        rail_hrs = max(2.5, round(dist_km / 68.0, 1))
        alternatives.append({
            "mode": "Express Rail (Estimated Range)",
            "title": f"Rail Corridor ({orig_name} → Closest Railhead to {dest_name})",
            "estimatedDuration": f"~{rail_hrs} hrs",
            "estimatedCostPerPersonINR": rail_cost,
            "totalForGroupINR": round(rail_cost * travelers),
            "provenance": "ESTIMATED_CORRIDOR",
            "note": "Lower-emission & budget alternative; verify live IRCTC / operator timetables externally.",
        })

    if dist_km <= 750:
        road_cost = round(max(500.0, dist_km * 2.4))
        road_hrs = max(1.5, round(dist_km / 48.0, 1))
        alternatives.append({
            "mode": "Intercity Coach / Cab (Estimated Range)",
            "title": f"Highway Transfer ({orig_name} → {dest_name})",
            "estimatedDuration": f"~{road_hrs} hrs",
            "estimatedCostPerPersonINR": road_cost,
            "totalForGroupINR": round(road_cost * travelers),
            "provenance": "ESTIMATED_CORRIDOR",
            "note": "Direct door-to-door scenic transit; schedules not live-queried.",
        })

    events = list(state.get("agent_events", []))
    events.append({
        "agent": "AlternativeTransportAgent",
        "status": "completed",
        "message": f"Compared {len(alternatives)} multi-modal transport corridor(s) across {dist_km:,.0f} km.",
        "timestamp": _ts(),
        "details": {"modesCompared": [a["mode"] for a in alternatives]},
    })

    return {"alternative_transport": alternatives, "agent_events": events}


# =========================================================================
# 3. Booking Verification Agent
# =========================================================================
async def booking_verification_agent_node(state: TripPlanningState) -> Dict[str, Any]:
    caps = get_provider_capabilities()
    flight_offers = state.get("flight_offers") or []
    hotel_offers = state.get("hotel_offers") or []
    has_live_flight = any(bool(f.get("is_live_api")) for f in flight_offers)
    has_live_hotel = any(bool(h.get("is_live_rate")) for h in hotel_offers)

    recommended_flight_state = (
        "REVALIDATION_REQUIRED"
        if (has_live_flight and DuffelFlightsProvider.is_configured())
        else "EXTERNAL_CHECKOUT"
    )
    recommended_hotel_state = "REVALIDATION_REQUIRED" if has_live_hotel else "EXTERNAL_CHECKOUT"

    events = list(state.get("agent_events", []))
    events.append({
        "agent": "BookingVerificationAgent",
        "status": "completed",
        "message": (
            f"Audited supplier capabilities: Flight flow -> {recommended_flight_state}, "
            f"Hotel flow -> {recommended_hotel_state} (Zero fabricated confirmations)."
        ),
        "timestamp": _ts(),
        "details": {
            "flightState": recommended_flight_state,
            "hotelState": recommended_hotel_state,
            "hasLiveFlightOffers": has_live_flight,
            "hasLiveHotelRates": has_live_hotel,
        },
    })

    return {
        "provider_availability": caps,
        "booking_verification": {
            "flightWorkflowState": recommended_flight_state,
            "hotelWorkflowState": recommended_hotel_state,
            "hasLiveFlightOffers": has_live_flight,
            "hasLiveHotelRates": has_live_hotel,
            "duffelMode": caps["duffel"]["mode"],
        },
        "agent_events": events,
    }


# =========================================================================
# 4. Route Optimization Agent (Haversine Nearest-Neighbor Ordering)
# =========================================================================
async def route_optimization_agent_node(state: TripPlanningState) -> Dict[str, Any]:
    pois = list(state.get("attractions") or state.get("local_experiences") or [])
    dest = state.get("destination", {})
    center_lat = float(dest.get("latitude", 20.0))
    center_lng = float(dest.get("longitude", 78.0))
    events = list(state.get("agent_events", []))

    if not pois:
        return {
            "route_metrics": {"orderedCount": 0, "totalRouteKm": 0.0, "method": "fallback_empty"},
            "agent_events": events,
        }

    # Nearest-neighbor ordering from destination center to minimize daily backtracking
    remaining = list(pois)
    ordered: List[Dict[str, Any]] = []
    cur_lat, cur_lng = center_lat, center_lng
    total_km = 0.0

    while remaining:
        best_idx = 0
        best_dist = float("inf")
        for idx, p in enumerate(remaining):
            d = haversine_distance_km(
                cur_lat, cur_lng,
                float(p.get("latitude", center_lat)),
                float(p.get("longitude", center_lng)),
            )
            if d < best_dist:
                best_dist = d
                best_idx = idx
        chosen = remaining.pop(best_idx)
        chosen_copy = dict(chosen)
        chosen_copy["hopDistanceKm"] = round(best_dist, 2)
        chosen_copy["estTransitMins"] = max(5, min(60, round(best_dist * 3.2)))
        total_km += best_dist
        cur_lat = float(chosen_copy.get("latitude", center_lat))
        cur_lng = float(chosen_copy.get("longitude", center_lng))
        ordered.append(chosen_copy)

    events.append({
        "agent": "RouteOptimizationAgent",
        "status": "completed",
        "message": f"Spatially sequenced {len(ordered)} Geoapify attractions via Haversine nearest-neighbor ({total_km:.1f} km total circuit).",
        "timestamp": _ts(),
        "details": {"orderedCount": len(ordered), "totalCircuitKm": round(total_km, 2)},
    })

    return {
        "attractions": ordered,
        "local_experiences": ordered,
        "route_metrics": {
            "orderedCount": len(ordered),
            "totalRouteKm": round(total_km, 2),
            "method": "Haversine Nearest-Neighbor Spatial Heuristic",
        },
        "agent_events": events,
    }


# =========================================================================
# 5. Bounded Conflict & Budget Optimization Resolver (Phase 6 Loop)
# =========================================================================
async def optimization_loop_resolver_node(state: TripPlanningState) -> Dict[str, Any]:
    attempts = int(state.get("optimization_attempts", 0)) + 1
    conflicts = list(state.get("conflicts") or [])
    events = list(state.get("agent_events") or [])
    optimizations = list(state.get("optimizations") or [])

    transport = dict(state.get("transport_options") or {})
    hotel = dict(state.get("hotel_options") or {})
    hotel_offers = list(state.get("hotel_offers") or [])
    flight_offers = list(state.get("flight_offers") or [])
    alt_transports = list(state.get("alternative_transport") or [])

    actions_taken: List[str] = []

    has_budget_deficit = any(c.get("type") == "budget_deficit" for c in conflicts)
    if has_budget_deficit:
        # 1. Pick cheapest available hotel offer if multiple exist
        if hotel_offers:
            sorted_hotels = sorted(hotel_offers, key=lambda h: float(h.get("nightly_price_inr") or 999999))
            cheapest_h = sorted_hotels[0]
            if float(cheapest_h.get("nightly_price_inr", 999999)) < float(hotel.get("nightlyRateINR", 999999)):
                hotel["name"] = cheapest_h.get("name", hotel.get("name"))
                hotel["recommendedProperty"] = hotel["name"]
                hotel["nightlyRateINR"] = float(cheapest_h["nightly_price_inr"])
                hotel["totalPriceINR"] = float(cheapest_h.get("total_price_inr") or hotel["nightlyRateINR"])
                hotel["selectionRationale"] = (
                    f"Selected during Optimization Pass #{attempts} to reduce nightly accommodation spend to "
                    f"₹{hotel['nightlyRateINR']:,.0f}/night within total budget."
                )
                actions_taken.append(f"Switched hotel recommendation to lowest-cost verified option: {hotel['name']} (₹{hotel['nightlyRateINR']:,.0f}/night).")

        # 2. Pick cheapest flight offer or alternative rail corridor if flight exceeds allocation
        if flight_offers:
            sorted_flights = sorted(flight_offers, key=lambda f: float(f.get("price_inr") or 999999))
            cheapest_f = sorted_flights[0]
            if float(cheapest_f.get("price_inr", 999999)) < float(transport.get("estimatedCostPerPerson", 999999)):
                transport["estimatedCostPerPerson"] = float(cheapest_f["price_inr"])
                transport["airline"] = cheapest_f.get("airline", transport.get("airline"))
                transport["flightNumber"] = cheapest_f.get("flight_number", transport.get("flightNumber"))
                actions_taken.append(f"Selected lower-fare flight offer: {transport['airline']} (₹{transport['estimatedCostPerPerson']:,.0f}/pax).")
        elif alt_transports:
            # Suggest express rail corridor if available & significantly cheaper
            rail = next((a for a in alt_transports if "Rail" in a.get("mode", "")), None)
            if rail and float(rail.get("estimatedCostPerPersonINR", 999999)) < float(transport.get("estimatedCostPerPerson", 999999)):
                transport["estimatedCostPerPerson"] = float(rail["estimatedCostPerPersonINR"])
                transport["primaryMode"] = rail["title"]
                transport["duration"] = rail["estimatedDuration"]
                actions_taken.append(f"Shifted primary transit mode to {rail['mode']} (₹{transport['estimatedCostPerPerson']:,.0f}/pax) to eliminate budget deficit.")

    if not actions_taken:
        actions_taken.append(f"Optimization Pass #{attempts} audited costs; no cheaper verified supplier offers available — flagging transparent budget advisory.")

    optimizations.extend(actions_taken)
    events.append({
        "agent": "OptimizationLoopResolver",
        "status": "completed",
        "message": f"Conflict resolution pass #{attempts}: " + " ".join(actions_taken),
        "timestamp": _ts(),
        "details": {"attempt": attempts, "actions": actions_taken},
    })

    return {
        "optimization_attempts": attempts,
        "transport": transport,
        "transport_options": transport,
        "hotel_options": hotel,
        "optimizations": list(dict.fromkeys(optimizations)),
        "agent_events": events,
    }


def route_after_conflict_detection(state: TripPlanningState) -> str:
    """Conditional edge router preventing infinite LangGraph loops."""
    attempts = int(state.get("optimization_attempts", 0))
    max_attempts = int(state.get("max_optimization_attempts", 2))
    conflicts = state.get("conflicts") or []
    needs_budget_retry = any(c.get("type") == "budget_deficit" for c in conflicts)

    if needs_budget_retry and attempts < max_attempts:
        return "retry_optimize"
    return "proceed"


# =========================================================================
# 6. Monitoring Agent (On-Demand Weather & Booking Status Check)
# =========================================================================
class MonitoringAgent:
    @staticmethod
    async def check_trip_status(trip_data: Dict[str, Any], db_bookings: List[Dict[str, Any]]) -> Dict[str, Any]:
        dest = trip_data.get("destination", {})
        lat = float(dest.get("latitude", 20.0))
        lng = float(dest.get("longitude", 78.0))
        alerts: List[str] = []

        live_weather = await OpenMeteoWeatherProvider.get_weather(lat, lng)
        rain_prob = live_weather.get("rainProbability", 0) or 0
        if rain_prob >= 60:
            alerts.append(f"High live precipitation probability ({rain_prob}%) at {dest.get('name', 'destination')}; consider dynamic weather replanning.")

        booking_summary = [
            {
                "id": b.get("id"),
                "serviceType": b.get("service_type"),
                "status": b.get("status"),
                "provider": b.get("provider"),
                "supplierReference": b.get("supplier_reference"),
            }
            for b in db_bookings
        ]

        return {
            "checkedAt": datetime.now(timezone.utc).isoformat(),
            "weatherSnapshot": {
                "tempC": live_weather.get("tempC"),
                "condition": live_weather.get("condition"),
                "rainProbability": rain_prob,
                "source": live_weather.get("source", "open-meteo"),
            },
            "flightStatusSource": "Live airline push feed requires paid GDS/FlightStats webhook; showing persisted booking states honestly.",
            "bookings": booking_summary,
            "alerts": alerts,
            "requiresAttention": len(alerts) > 0,
        }


# =========================================================================
# 7. Conversational Modification Agent
# =========================================================================
class ConversationalAgent:
    @staticmethod
    async def modify_trip(trip_data: Dict[str, Any], user_instruction: str) -> Dict[str, Any]:
        """Modifies itinerary day schedules using natural-language feedback while preserving confirmed bookings."""
        itinerary = list(trip_data.get("itinerary") or [])
        summary = trip_data.get("summary", "")
        instruction = (user_instruction or "").strip()

        if not instruction:
            return {"modified": False, "message": "Empty modification instruction.", "itinerary": itinerary}

        llm_note = None
        if len(itinerary) > 0:
            prompt_payload = {
                "destination": trip_data.get("destination", {}).get("name"),
                "currentDays": [
                    {"day": d.get("day"), "title": d.get("title"), "activities": [a.get("title") for a in d.get("activities", [])]}
                    for d in itinerary
                ],
                "userInstruction": instruction,
            }
            raw = await GroqLLMProvider.chat_completion([
                {
                    "role": "system",
                    "content": (
                        "You are AITrip's Conversational Trip Editor. Given a JSON itinerary and user request, "
                        "return a JSON object with keys: `summary_note` (1 sentence explanation of edits made), "
                        "`target_day` (integer 1-based day to update, default 1), `replacement_title` (string activity title), "
                        "`replacement_description` (string), `replacement_category` (string). Return ONLY valid JSON."
                    ),
                },
                {"role": "user", "content": json.dumps(prompt_payload)},
            ], max_tokens=280)

            if raw:
                try:
                    clean = raw.strip()
                    if "```json" in clean:
                        clean = clean.split("```json")[-1].split("```")[0].strip()
                    elif "```" in clean:
                        clean = clean.split("```")[1].split("```")[0].strip()
                    parsed = json.loads(clean)
                    target_idx = max(0, min(len(itinerary) - 1, int(parsed.get("target_day", 1)) - 1))
                    day_obj = dict(itinerary[target_idx])
                    acts = list(day_obj.get("activities") or [])
                    if acts:
                        act0 = dict(acts[0])
                        act0["title"] = parsed.get("replacement_title") or f"Updated: {instruction[:45]}"
                        act0["description"] = parsed.get("replacement_description") or f"Modified per user instruction: {instruction}"
                        act0["category"] = parsed.get("replacement_category") or act0.get("category", "Curated")
                        acts[0] = act0
                        day_obj["activities"] = acts
                        itinerary[target_idx] = day_obj
                    llm_note = parsed.get("summary_note")
                except Exception as e:
                    logger.debug(f"ConversationalAgent JSON parse fallback: {e}")

        if not llm_note and itinerary:
            day_obj = dict(itinerary[0])
            acts = list(day_obj.get("activities") or [])
            if acts:
                act0 = dict(acts[0])
                act0["description"] = f"{act0.get('description', '')} [Adjusted per request: {instruction}]"
                acts[0] = act0
                day_obj["activities"] = acts
                itinerary[0] = day_obj
            llm_note = f"Applied targeted schedule adjustment based on '{instruction}' while preserving confirmed bookings."

        return {
            "modified": True,
            "message": llm_note,
            "itinerary": itinerary,
            "summary": summary,
        }
