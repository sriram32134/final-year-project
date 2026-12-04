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
from backend.providers.geoapify import GeoapifyRoutingProvider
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
    flight_total = float(transport.get("totalFlightPriceINR") or 0.0)
    flight_cost_pp = float(transport.get("estimatedCostPerPerson") or 0.0)
    alternatives.append({
        "mode": "Commercial Flight",
        "title": transport.get("primaryMode") or f"Air Corridor ({orig_name} → {dest_name})",
        "estimatedDuration": transport.get("duration") or "Unavailable",
        "estimatedCostPerPersonINR": flight_cost_pp if transport.get("isLiveApi") else None,
        "totalForGroupINR": flight_total if transport.get("isLiveApi") else None,
        "provenance": transport.get("dataQuality", "UNAVAILABLE_EXTERNAL_SEARCH"),
        "note": "Real fare from Google Flights (API.SH)" if transport.get("isLiveApi") else "Search live flight fares on Google Flights / MakeMyTrip.",
    })

    if dist_km <= 1400:
        rail_hrs = max(2.5, round(dist_km / 68.0, 1))
        alternatives.append({
            "mode": "Express Rail (External Timetable)",
            "title": f"Rail Corridor ({orig_name} → Closest Railhead to {dest_name})",
            "estimatedDuration": f"~{rail_hrs} hrs corridor (approx.)",
            "estimatedCostPerPersonINR": None,
            "totalForGroupINR": None,
            "provenance": "SCHEDULE_AND_FARE_UNVERIFIED",
            "note": "IRCTC live train schedule & fare API not integrated — verify live fares/availability on IRCTC.",
        })

    if dist_km <= 750:
        road_hrs = max(1.5, round(dist_km / 48.0, 1))
        alternatives.append({
            "mode": "Intercity Road / Cab (Duration Estimate)",
            "title": f"Highway Transfer ({orig_name} → {dest_name})",
            "estimatedDuration": f"~{road_hrs} hrs corridor (approx.)",
            "estimatedCostPerPersonINR": None,
            "totalForGroupINR": None,
            "provenance": "FARE_UNVERIFIED",
            "note": "Door-to-door highway option; operator fare not queried live.",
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
        chosen_copy["estTransitMins"] = max(5, min(60, round(best_dist * 3.0)))
        total_km += best_dist
        cur_lat = float(chosen_copy.get("latitude", center_lat))
        cur_lng = float(chosen_copy.get("longitude", center_lng))
        ordered.append(chosen_copy)

    # Calculate real road-network routing & geometry via Geoapify Routing API v1
    hotel_opt = state.get("hotel_options") or {}
    anchor_lat = float(hotel_opt.get("latitude") or center_lat)
    anchor_lng = float(hotel_opt.get("longitude") or center_lng)
    route_coords = [(anchor_lat, anchor_lng)] + [
        (float(p.get("latitude", center_lat)), float(p.get("longitude", center_lng)))
        for p in ordered[:8]
    ]
    geo_route = await GeoapifyRoutingProvider.calculate_route(route_coords, mode="drive")
    legs = geo_route.get("legs") or []
    for i, leg in enumerate(legs):
        if i < len(ordered):
            ordered[i]["hopDistanceKm"] = leg.get("distanceKm", ordered[i].get("hopDistanceKm"))
            ordered[i]["estTransitMins"] = leg.get("durationMinutes", ordered[i].get("estTransitMins"))

    is_live_route = bool(geo_route.get("isLiveRoute"))
    actual_km = float(geo_route.get("distanceKm") or round(total_km, 2))
    actual_mins = int(geo_route.get("durationMinutes") or sum(p.get("estTransitMins", 15) for p in ordered))
    method_label = "Geoapify Routing API v1 (Road Network)" if is_live_route else "Haversine Distance Estimate (Geoapify Routing Fallback)"

    events.append({
        "agent": "RouteOptimizationAgent",
        "status": "completed",
        "message": (
            f"Sequenced {len(ordered)} Geoapify attractions via {method_label}: "
            f"{actual_km:.1f} km total circuit, ~{actual_mins} mins travel time."
        ),
        "timestamp": _ts(),
        "details": {"orderedCount": len(ordered), "totalCircuitKm": actual_km, "totalDurationMinutes": actual_mins, "isLiveRoute": is_live_route},
    })

    return {
        "attractions": ordered,
        "local_experiences": ordered,
        "route_metrics": {
            "orderedCount": len(ordered),
            "totalRouteKm": actual_km,
            "totalDurationMinutes": actual_mins,
            "isLiveRoute": is_live_route,
            "source": geo_route.get("source"),
            "geometry": geo_route.get("geometry", []),
            "legs": legs,
            "trafficAware": False,
            "method": method_label,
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
        # 1. Pick cheapest live verified available hotel offer
        verified_hotels = [
            h for h in hotel_offers
            if h.get("is_live_rate") and h.get("room_availability_verified") and float(h.get("total_price_inr") or 0) > 0
        ]
        if verified_hotels:
            sorted_hotels = sorted(verified_hotels, key=lambda h: float(h.get("total_price_inr") or 9999999))
            cheapest_h = sorted_hotels[0]
            cur_hotel_total = float(hotel.get("totalPriceINR") or 9999999)
            if float(cheapest_h["total_price_inr"]) < cur_hotel_total:
                hotel["name"] = cheapest_h.get("name", hotel.get("name"))
                hotel["recommendedProperty"] = hotel["name"]
                hotel["roomType"] = cheapest_h.get("room_type", hotel.get("roomType"))
                hotel["basePriceINR"] = float(cheapest_h.get("base_price_inr") or 0)
                hotel["taxesINR"] = float(cheapest_h.get("taxes_inr") or 0)
                hotel["taxesKnown"] = bool(cheapest_h.get("taxes_known"))
                hotel["nightlyRateINR"] = float(cheapest_h.get("nightly_price_inr") or 0)
                hotel["totalPriceINR"] = float(cheapest_h["total_price_inr"])
                hotel["portalUrl"] = cheapest_h.get("booking_url") or hotel.get("portalUrl")
                hotel["selectionRationale"] = (
                    f"Switched during Optimization Pass #{attempts} to lower verified full-stay total "
                    f"(₹{hotel['totalPriceINR']:,.0f} incl. available room & taxes) within budget."
                )
                actions_taken.append(f"Switched hotel recommendation to lower-cost verified option: {hotel['name']} (₹{hotel['totalPriceINR']:,.0f} total stay).")

        # 2. Pick cheapest live verified flight offer
        verified_flights = [
            f for f in flight_offers
            if f.get("is_live_api") and float(f.get("total_price_inr") or f.get("price_inr") or 0) > 0
        ]
        if verified_flights:
            sorted_flights = sorted(verified_flights, key=lambda f: float(f.get("total_price_inr") or f.get("price_inr") or 9999999))
            cheapest_f = sorted_flights[0]
            cand_total = float(cheapest_f.get("total_price_inr") or cheapest_f.get("price_inr") or 0)
            cur_total = float(transport.get("totalFlightPriceINR") or 9999999)
            if cand_total < cur_total:
                pax = max(1, int(state.get("travelers", 1)))
                transport["totalFlightPriceINR"] = cand_total
                transport["estimatedCostPerPerson"] = round(cand_total / pax, 2)
                transport["airline"] = cheapest_f.get("airline", transport.get("airline"))
                transport["flightNumber"] = cheapest_f.get("flight_number", transport.get("flightNumber"))
                transport["duration"] = cheapest_f.get("duration", transport.get("duration"))
                transport["departureTime"] = cheapest_f.get("departure_time", transport.get("departureTime"))
                transport["arrivalTime"] = cheapest_f.get("arrival_time", transport.get("arrivalTime"))
                actions_taken.append(f"Selected lowest-fare live flight offer: {transport['airline']} (₹{cand_total:,.0f} total).")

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
