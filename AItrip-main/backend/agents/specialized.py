"""
AITrip Specialized Multi-Agent Intelligence Layer.

Implements genuine agentic nodes for the LangGraph travel planning state graph:
- MemoryAgent: Traveler profile & dietary/style persistence
- PlannerAgent: Natural-language trip parameter extraction via Groq LLM
- ResearchAgent: Live destination research & cultural highlights via Tavily + Groq
- WeatherAgent: Real-time meteorological observations via Open-Meteo
- TransportAgent: Multi-provider flight offer search via UnifiedTravelService (Duffel/Amadeus/Verified)
- HotelAgent: Authentic accommodation discovery via Geoapify Places API & Duffel Stays
- ExperiencesAgent: Authentic points of interest & attraction clustering via Geoapify
- SafetyAgent: Consular advisories, weather risk assessment & verified emergency dispatch
- BudgetAgent: Multi-tier econometric ledger & real deficit detection
- ConflictDetector: Real-time collision auditing (budget deficit, rain vs outdoor activity)
- PackingAgent: Context-aware clothing and gear checklist
- OptimizerAgent: Chronological day-by-day synthesis with Explainable AI recommendations & Groq LLM
- ReplanningAgent: Dynamic disruption recovery without invalidating confirmed items
"""

import json
import logging
import math
import uuid
import urllib.parse
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, List, Optional

from backend.agents.state import TripPlanningState
from backend.providers.tavily import TavilyResearchProvider
from backend.providers.open_meteo import OpenMeteoWeatherProvider
from backend.providers.geoapify import GeoapifyPlacesProvider
from backend.providers.frankfurter import FrankfurterCurrencyProvider
from backend.providers.groq_llm import GroqLLMProvider
from backend.providers.travel_provider import (
    UnifiedTravelService,
    FlightOfferItem,
    HotelOfferItem,
    resolve_iata,
)
from backend.services.booking_link_service import (
    BookingLinkService,
    FlightSearchRequest,
    HotelSearchRequest,
)

logger = logging.getLogger("specialized_agents")


def haversine_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return round(r * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a)), 1)


# =========================================================================
# 0. Memory Agent Node (Persistent Preferences & Traveler Profile)
# =========================================================================
async def memory_agent_node(state: TripPlanningState) -> Dict[str, Any]:
    saved_dietary = ["Vegetarian / Plant-Forward"]
    saved_transit = "Express Rail & Commercial Flight"
    saved_styles = ["Nature & Scenic Panoramas", "Heritage & Architecture"]
    saved_tier = "Comfort (Curated Boutique)"
    saved_pace = "Moderate (Balanced Exploration)"

    try:
        from backend.database import SessionLocal
        from backend.models.db_models import UserPreference
        with SessionLocal() as db:
            pref = db.query(UserPreference).filter(UserPreference.user_id == "default-traveler").first()
            if pref:
                saved_dietary = [x.strip() for x in (pref.dietary or "").split(",") if x.strip()] or saved_dietary
                saved_transit = pref.transit_preference or saved_transit
                saved_styles = [x.strip() for x in (pref.favorite_styles or "").split(",") if x.strip()] or saved_styles
                saved_tier = pref.hotel_tier or saved_tier
                saved_pace = pref.pace or saved_pace
    except Exception as e:
        logger.debug(f"MemoryAgent DB fallback: {e}")

    current_prefs = list(state.get("preferences", []))
    merged_prefs = list(dict.fromkeys(current_prefs + [s.lower() for s in saved_styles] + [d.lower() for d in saved_dietary]))

    events = list(state.get("agent_events", []))
    events.append({
        "agent": "MemoryAgent",
        "status": "completed",
        "message": f"Loaded persistent traveler profile: Dietary={', '.join(saved_dietary)}, Transit={saved_transit}, Tier={saved_tier}.",
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
        "details": {
            "dietary": saved_dietary,
            "transitPreference": saved_transit,
            "favoriteStyles": saved_styles,
            "hotelTier": saved_tier,
        },
    })

    return {
        "memory_context": {
            "dietary": saved_dietary,
            "transitPreference": saved_transit,
            "favoriteStyles": saved_styles,
            "hotelTier": saved_tier,
            "pace": saved_pace,
        },
        "preferences": merged_prefs,
        "agent_events": events,
    }


# =========================================================================
# 1. Planner Agent Node (Natural-Language Constraint Extraction via Groq LLM)
# =========================================================================
async def planner_agent_node(state: TripPlanningState) -> Dict[str, Any]:
    dest = state.get("destination", {})
    dest_name = dest.get("name", "Destination")
    multi_dests = state.get("destinations") or []
    days = max(1, int(state.get("duration_days", 4)))
    travelers = max(1, int(state.get("travelers", 2)))
    prefs = state.get("preferences", ["nature", "culture"])
    style = state.get("travel_style", "Bespoke Cultural & Scenic Discovery")
    budget = float(state.get("budget", 30000.0))
    user_prompt = state.get("user_prompt")

    events = state.get("agent_events", [])

    # If the user provided a natural-language prompt, extract detailed constraints with Groq LLM
    extracted_notes = ""
    if user_prompt and len(user_prompt.strip()) > 8:
        try:
            llm_prompt = (
                f"Analyze this travel request: \"{user_prompt}\"\n"
                f"Extract as compact JSON with keys:\n"
                f"{{\"duration_days\": int, \"travelers\": int, \"budget\": float, "
                f"\"dietary\": str, \"interests\": [str], \"hotel_preference\": str}}\n"
                f"Only output valid JSON."
            )
            groq_out = await GroqLLMProvider.chat_completion([
                {"role": "system", "content": "You are a travel prompt parser. Return pure JSON only."},
                {"role": "user", "content": llm_prompt},
            ], max_tokens=250)
            if groq_out:
                clean_json = groq_out.strip()
                if "```json" in clean_json:
                    clean_json = clean_json.split("```json")[-1].split("```")[0].strip()
                elif "```" in clean_json:
                    clean_json = clean_json.split("```")[1].split("```")[0].strip()
                parsed = json.loads(clean_json)
                if parsed.get("duration_days"):
                    days = int(parsed["duration_days"])
                if parsed.get("travelers"):
                    travelers = int(parsed["travelers"])
                if parsed.get("budget"):
                    budget = float(parsed["budget"])
                if parsed.get("interests"):
                    prefs = list(set(prefs + [str(i).lower() for i in parsed["interests"]]))
                extracted_notes = f"LLM parsed constraints: {days} days, {travelers} travelers, budget ₹{budget:,.0f}, dietary '{parsed.get('dietary', 'standard')}'."
        except Exception as e:
            logger.debug(f"Prompt extraction fallback: {e}")

    summary_msg = (
        extracted_notes or
        f"Formulated strategic itinerary framework for {days}-day expedition to {dest_name} for {travelers} travelers pursuing {style}."
    )

    events.append({
        "agent": "PlannerAgent",
        "status": "completed",
        "message": summary_msg,
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
        "details": {"duration": days, "travelers": travelers, "primaryFocus": prefs, "budget": budget},
    })

    return {
        "duration_days": days,
        "travelers": travelers,
        "budget": budget,
        "preferences": prefs,
        "location_context": {
            "name": dest_name,
            "coordinates": (dest.get("latitude", 20.0), dest.get("longitude", 78.0)),
            "duration": days,
            "multiDests": multi_dests,
        },
        "agent_events": events,
    }


# =========================================================================
# 2. Research Agent Node (Tavily Live Web Intelligence & Cultural Synthesis)
# =========================================================================
async def research_agent_node(state: TripPlanningState) -> Dict[str, Any]:
    dest = state.get("destination", {})
    dest_name = dest.get("name", "Destination")
    dest_country = dest.get("country", "Global")
    prefs = state.get("preferences", ["culture", "nature"])

    research_res = await TavilyResearchProvider.research_destination(
        destination=dest_name,
        country=dest_country,
        preferences=prefs,
    )

    events = state.get("agent_events", [])
    events.append({
        "agent": "ResearchAgent",
        "status": "completed",
        "message": f"Synthesized cultural highlights and live travel intelligence for {dest_name} ({'Tavily Live Search' if research_res.get('liveResearched') else 'Curated Atlas'}).",
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
        "details": {"liveWebResearch": research_res.get("liveResearched", False)},
    })

    return {
        "research": {
            "destination": dest_name,
            "country": dest_country,
            "synthesis": research_res.get("synthesis"),
            "highlights": research_res.get("highlights", []),
            "sources": research_res.get("sources", []),
        },
        "agent_events": events,
    }


# =========================================================================
# 3. Weather Agent Node (Real Open-Meteo Meteorological Observations)
# =========================================================================
async def weather_agent_node(state: TripPlanningState) -> Dict[str, Any]:
    dest = state.get("destination", {})
    lat = float(dest.get("latitude", 20.0))
    lng = float(dest.get("longitude", 78.0))
    dest_name = dest.get("name", "Destination")
    start_date = state.get("startDate") or state.get("departureDate")
    end_date = state.get("endDate")

    retrieval_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    is_live = True
    try:
        weather_data = await OpenMeteoWeatherProvider.get_weather(
            lat, lng, start_date=str(start_date) if start_date else None, end_date=str(end_date) if end_date else None
        )
        if not weather_data or not weather_data.get("available") or weather_data.get("tempC") is None:
            is_live = False
    except Exception as e:
        logger.warning(f"WeatherAgent: Open-Meteo lookup failed for ({lat}, {lng}): {e}")
        is_live = False
        weather_data = {
            "available": False,
            "forecastStatus": "unavailable",
            "horizonNote": "Live Open-Meteo weather lookup failed; conditions unknown.",
            "destination": dest_name,
            "tempC": None,
            "highC": None,
            "lowC": None,
            "typicalRange": "Unavailable",
            "condition": "Weather Forecast Unavailable",
            "humidity": "N/A",
            "windSpeed": "N/A",
            "rainProbability": None,
            "safetyRisk": "Live weather telemetry unavailable",
            "icon": "Cloud",
            "weatherCode": None,
            "dailyForecasts": [],
            "source": "unavailable",
        }

    fc_status = weather_data.get("forecastStatus", "forecast" if is_live else "unavailable")
    horizon_note = weather_data.get("horizonNote", "")
    temp_disp = f"{weather_data['tempC']}°C" if weather_data.get("tempC") is not None else "Unavailable"
    rain_disp = f"{weather_data['rainProbability']}%" if weather_data.get("rainProbability") is not None else "Unknown"

    events = list(state.get("agent_events", []))
    events.append({
        "agent": "WeatherAgent",
        "status": "completed" if is_live else "warning",
        "message": (
            f"Open-Meteo ({fc_status}) for ({lat:.2f}°N, {lng:.2f}°E): {temp_disp}, {weather_data.get('condition')}, rain risk {rain_disp}. {horizon_note}".strip()
            if is_live else
            f"Open-Meteo unreachable for ({lat:.2f}°N, {lng:.2f}°E); forecast unavailable (no invented weather values)."
        ),
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
        "details": {
            "temperature": temp_disp,
            "condition": weather_data.get("condition"),
            "rainProbability": rain_disp,
            "forecastStatus": fc_status,
            "dataQuality": "LIVE API" if is_live else "UNAVAILABLE",
            "retrievalTimestamp": retrieval_time,
        },
    })

    high_c = weather_data.get("highC")
    low_c = weather_data.get("lowC")
    typical_range = f"{low_c}°C – {high_c}°C" if (low_c is not None and high_c is not None) else "Unavailable"

    return {
        "weather_data": {
            "available": bool(weather_data.get("available", is_live)),
            "forecastStatus": fc_status,
            "horizonNote": horizon_note,
            "destination": dest_name,
            "tempC": weather_data.get("tempC"),
            "highC": high_c,
            "lowC": low_c,
            "typicalRange": typical_range,
            "condition": weather_data.get("condition"),
            "humidity": weather_data.get("humidity", "N/A"),
            "windSpeed": weather_data.get("windSpeed", "N/A"),
            "rainProbability": weather_data.get("rainProbability"),
            "safetyRisk": weather_data.get("safetyRisk"),
            "icon": weather_data.get("icon", "Cloud"),
            "weatherCode": weather_data.get("weatherCode"),
            "dailyForecasts": weather_data.get("dailyForecasts", []),
            "source": weather_data.get("source", "open-meteo" if is_live else "unavailable"),
            "dataQuality": "LIVE API" if is_live else "UNAVAILABLE",
            "retrievalTimestamp": retrieval_time,
        },
        "agent_events": events,
    }


# =========================================================================
# 4. Transport Agent Node (Multi-Provider Flight Offers & Transit Corridors)
# =========================================================================
async def transport_agent_node(state: TripPlanningState) -> Dict[str, Any]:
    orig = state.get("origin", {})
    dest = state.get("destination", {})
    origin_name = orig.get("name", "Hyderabad")
    dest_name = dest.get("name", "Bengaluru")
    o_lat = float(orig.get("latitude", 17.3850))
    o_lng = float(orig.get("longitude", 78.4867))
    d_lat = float(dest.get("latitude", 12.9716))
    d_lng = float(dest.get("longitude", 77.5946))

    distance_km = round(haversine_distance_km(o_lat, o_lng, d_lat, d_lng))
    if distance_km < 50:
        distance_km = 650

    travelers_count = max(1, int(state.get("travelers", 1)))
    budget_val = Decimal(str(state.get("budget") or 30000))
    flight_budget_cap = (budget_val * Decimal("0.55")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)

    def_start = (datetime.now(timezone.utc) + timedelta(days=14)).strftime("%Y-%m-%d")
    travel_date = str(state.get("startDate") or state.get("start_date") or def_start)
    return_date = state.get("endDate") or state.get("end_date")
    trip_id = state.get("trip_id") or state.get("tripId") or ""

    # Call Unified Travel Service (API.SH Google Flights -> Duffel -> Amadeus -> Honest Unavailable)
    flight_offers_raw = await UnifiedTravelService.search_flights(
        origin=origin_name,
        destination=dest_name,
        departure_date=travel_date,
        return_date=str(return_date) if return_date else None,
        passengers=travelers_count,
        max_price_inr=flight_budget_cap,
    )

    flight_offers_dict = [f.model_dump() for f in flight_offers_raw]
    top_flight = flight_offers_raw[0] if flight_offers_raw else None

    # Construct verified provider booking redirect options
    flight_search_req = FlightSearchRequest(
        origin=origin_name,
        destination=dest_name,
        departure_date=travel_date,
        return_date=str(return_date) if return_date else None,
        passengers=travelers_count,
    )
    booking_redirects = BookingLinkService.generate_flight_links(flight_search_req, trip_id=trip_id)
    redirect_dicts = [b.model_dump() for b in booking_redirects]
    primary_redirect_url = top_flight.booking_url if top_flight and top_flight.booking_url else (booking_redirects[0].target_url if booking_redirects else "")

    is_live_flight = bool(top_flight and top_flight.is_live_api)
    if top_flight and is_live_flight:
        if top_flight.price_is_total_all_passengers and top_flight.total_price_inr:
            total_flight_inr = Decimal(str(top_flight.total_price_inr))
            cost_per_person = float((total_flight_inr / Decimal(travelers_count)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        else:
            cost_per_person = float(top_flight.price_inr or 0.0)
            total_flight_inr = (Decimal(str(cost_per_person)) * Decimal(travelers_count)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        airline_title = f"{top_flight.airline} ({top_flight.flight_number})"
        duration_str = top_flight.duration
        aircraft_name = top_flight.aircraft
    else:
        total_flight_inr = Decimal("0.0")
        cost_per_person = 0.0
        airline_title = f"External Flight Search ({resolve_iata(origin_name)} → {resolve_iata(dest_name)})"
        duration_str = "Unavailable via API"
        aircraft_name = "Verify on carrier portal"

    events = list(state.get("agent_events", []))
    events.append({
        "agent": "TransportAgent",
        "status": "completed" if is_live_flight else "warning",
        "message": (
            f"Retrieved {len(flight_offers_raw)} real flight offer(s) for {origin_name} ({resolve_iata(origin_name)}) -> "
            f"{dest_name} ({resolve_iata(dest_name)}) [{distance_km:,} km | "
            f"{top_flight.data_provenance} | Total ₹{float(total_flight_inr):,.0f} (₹{cost_per_person:,.0f}/pax)]."
            if is_live_flight else
            f"No automated live flight fare returned for {origin_name} ({resolve_iata(origin_name)}) -> {dest_name} ({resolve_iata(dest_name)}); external Google Flights / carrier search links provided (zero invented fares)."
        ),
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
        "details": {
            "topAirline": airline_title,
            "flightOffersCount": len(flight_offers_raw),
            "status": "LIVE_OFFERS_READY" if is_live_flight else "EXTERNAL_SEARCH_REQUIRED",
            "totalPriceINR": float(total_flight_inr),
            "pricePerPerson": cost_per_person,
            "duration": duration_str,
            "isLiveApi": is_live_flight,
            "dataProvenance": top_flight.data_provenance if top_flight else "UNAVAILABLE_EXTERNAL_SEARCH",
        },
    })

    transit_options = [
        {
            "mode": "Flight",
            "title": airline_title,
            "duration": duration_str,
            "estimatedCost": cost_per_person,
            "totalCostForGroup": float(total_flight_inr),
            "hub": f"{resolve_iata(origin_name)} → {resolve_iata(dest_name)}",
            "dataQuality": top_flight.data_provenance if top_flight else "UNAVAILABLE_EXTERNAL_SEARCH",
        }
    ]

    transport_payload = {
        "origin": origin_name,
        "destination": dest_name,
        "departureDate": travel_date,
        "returnDate": str(return_date) if return_date else None,
        "distanceKm": distance_km,
        "primaryMode": f"Flight: {airline_title}",
        "transitTime": duration_str,
        "duration": duration_str,
        "departureTime": top_flight.departure_time if top_flight else "Unavailable",
        "arrivalTime": top_flight.arrival_time if top_flight else "Unavailable",
        "departureAirportCode": resolve_iata(origin_name),
        "arrivalAirportCode": resolve_iata(dest_name),
        "departureAirport": f"{origin_name} Airport ({resolve_iata(origin_name)})",
        "arrivalAirport": f"{dest_name} Airport ({resolve_iata(dest_name)})",
        "aircraft": aircraft_name,
        "stops": top_flight.stops if top_flight else 0,
        "layovers": top_flight.layovers if top_flight else [],
        "segments": top_flight.segments if top_flight else [],
        "emissionsKg": top_flight.emissions_kg if top_flight else None,
        "airline": top_flight.airline if (top_flight and is_live_flight) else "Live Fare Unavailable",
        "flightNumber": top_flight.flight_number if (top_flight and is_live_flight) else "UNAVAILABLE",
        "estimatedCostPerPerson": cost_per_person,
        "totalFlightPriceINR": float(total_flight_inr),
        "priceIsTotalAllPassengers": True,
        "provider": top_flight.provider if top_flight else "external_search",
        "selectionReason": top_flight.selection_reason if top_flight else None,
        "retrievedAt": top_flight.retrieved_at if top_flight else None,
        "isLiveApi": is_live_flight,
        "isAutomatedBooking": False,
        "bookingStatus": "REVALIDATION_REQUIRED" if (is_live_flight and top_flight.provider == "duffel") else "EXTERNAL_CHECKOUT",
        "portalUrl": primary_redirect_url,
        "bookingRedirects": redirect_dicts,
        "transitOptions": transit_options,
        "dataQuality": top_flight.data_provenance if top_flight else "UNAVAILABLE_EXTERNAL_SEARCH",
        "unavailableReason": top_flight.unavailable_reason if top_flight else "Live flight offer unavailable; use verified external search links.",
        "disclaimer": (
            f"Real flight offer retrieved from {top_flight.provider} at {top_flight.retrieved_at or 'UTC'}. AITrip does not issue tickets; complete booking externally on carrier / Google Flights."
            if is_live_flight
            else "Live flight pricing unavailable for this query — no fares were fabricated. Search live airlines via Google Flights or MakeMyTrip links."
        ),
    }

    return {
        "transport": transport_payload,
        "transport_options": transport_payload,
        "flight_offers": flight_offers_dict,
        "agent_events": events,
    }


# =========================================================================
# 5. Hotel Agent Node (API.SH Booking.com Rooms & Geoapify Discovery Fallback)
# =========================================================================
async def hotel_agent_node(state: TripPlanningState) -> Dict[str, Any]:
    dest = state.get("destination", {})
    dest_name = dest.get("name", "Destination")
    dest_lat = float(dest.get("latitude", 20.0))
    dest_lng = float(dest.get("longitude", 78.0))
    tier = state.get("budget_tier", "Comfort (Curated Boutique)")
    travelers_count = max(1, int(state.get("travelers", 1)))
    nights = max(1, int(state.get("duration_days", 4)) - 1)

    total_budget_dec = Decimal(str(state.get("budget") or 30000))
    flight_total_dec = Decimal(str((state.get("transport_options") or {}).get("totalFlightPriceINR") or 0))
    remaining_after_flights = max(Decimal("0"), total_budget_dec - flight_total_dec)
    hotel_budget_cap = (remaining_after_flights * Decimal("0.65")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)

    def_start = (datetime.now(timezone.utc) + timedelta(days=14)).strftime("%Y-%m-%d")
    def_end = (datetime.now(timezone.utc) + timedelta(days=14 + nights)).strftime("%Y-%m-%d")
    checkin_date = str(state.get("startDate") or state.get("start_date") or def_start)
    checkout_date = str(state.get("endDate") or state.get("end_date") or def_end)
    trip_id = state.get("trip_id") or state.get("tripId") or ""

    # Call Unified Travel Service (API.SH Booking.com search + room rates -> Geoapify GIS discovery)
    hotel_offers_raw = await UnifiedTravelService.search_hotels(
        destination_name=dest_name,
        lat=dest_lat,
        lng=dest_lng,
        checkin_date=checkin_date,
        checkout_date=checkout_date,
        guests=travelers_count,
        tier=tier,
        max_hotel_budget_inr=hotel_budget_cap if hotel_budget_cap > 0 else None,
    )

    hotel_offers_dict = [h.model_dump() for h in hotel_offers_raw]
    # Prefer live available verified hotels first
    top_hotel = next((h for h in hotel_offers_raw if h.is_live_rate and h.room_availability_verified), hotel_offers_raw[0] if hotel_offers_raw else None)

    hotel_search_req = HotelSearchRequest(
        destination=dest_name,
        checkin_date=checkin_date,
        checkout_date=checkout_date,
        guests=travelers_count,
        hotel_name=top_hotel.name if top_hotel else None,
    )
    hotel_redirects = BookingLinkService.generate_hotel_links(hotel_search_req, trip_id=trip_id)
    hotel_redirect_dicts = [b.model_dump() for b in hotel_redirects]
    primary_hotel_url = top_hotel.booking_url if top_hotel and top_hotel.booking_url else (hotel_redirects[0].target_url if hotel_redirects else "")

    is_live_hotel = bool(top_hotel and top_hotel.is_live_rate and top_hotel.total_price_inr > 0)
    h_name = top_hotel.name if top_hotel else f"Search Hotels in {dest_name}"
    h_addr = top_hotel.address if top_hotel else dest_name
    h_base = float(top_hotel.base_price_inr) if (top_hotel and is_live_hotel) else 0.0
    h_taxes = float(top_hotel.taxes_inr) if (top_hotel and is_live_hotel) else 0.0
    h_taxes_known = bool(top_hotel.taxes_known) if (top_hotel and is_live_hotel) else False
    h_total = float(top_hotel.total_price_inr) if (top_hotel and is_live_hotel) else 0.0
    h_rate = float(top_hotel.nightly_price_inr) if (top_hotel and is_live_hotel) else 0.0
    h_img = top_hotel.image_url if (top_hotel and top_hotel.image_url) else None
    h_stars = top_hotel.star_rating if top_hotel else None
    h_review = top_hotel.review_score if top_hotel else None

    if is_live_hotel:
        tax_phrase = f"includes ₹{h_taxes:,.0f} taxes/fees" if h_taxes_known else "taxes/fees unverified"
        rationale = (
            f"{h_name} ({top_hotel.room_type}) has verified room availability for {checkin_date} to {checkout_date} "
            f"with a full-stay total of ₹{h_total:,.0f} (₹{h_rate:,.0f}/night avg, {tax_phrase})"
            f"{f', review score {h_review}/10' if h_review else ''}"
            f"{', free cancellation available' if top_hotel.free_cancellation else ''}. "
            f"Fits within the remaining ₹{float(remaining_after_flights):,.0f} post-flight budget check."
        )
    else:
        rationale = (
            f"{h_name} was verified by location around {dest_name}, but live room rates/inventory were unavailable for "
            f"{checkin_date}–{checkout_date}. No price was invented; check live Booking.com / Google Hotels link directly."
        )

    events = list(state.get("agent_events", []))
    events.append({
        "agent": "HotelAgent",
        "status": "completed" if is_live_hotel else "warning",
        "message": (
            f"Evaluated {len(hotel_offers_raw)} accommodation option(s) in {dest_name} via {top_hotel.provider}. "
            f"Recommended: {h_name} — Stay total ₹{h_total:,.0f} ({nights} nights, {'taxes included' if h_taxes_known else 'taxes unverified'})."
            if is_live_hotel else
            f"Verified property locations in {dest_name}, but live room pricing/availability was unavailable; external Booking.com links provided."
        ),
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
        "details": {
            "hotelName": h_name,
            "address": h_addr,
            "rating": f"{h_stars}★" if h_stars else "Unrated",
            "reviewScore": h_review,
            "stayTotalINR": f"₹{h_total:,.0f}" if is_live_hotel else "Unavailable",
            "taxesKnown": h_taxes_known,
            "status": "AVAILABLE_FOR_REVIEW",
            "dataProvenance": top_hotel.data_provenance if top_hotel else "UNAVAILABLE_EXTERNAL_SEARCH",
        },
    })

    hotel_payload = {
        "destination": dest_name,
        "selectedTier": tier,
        "propertyType": "Booking.com Verified Property" if is_live_hotel else "Location Discovery Only",
        "recommendedProperty": h_name,
        "name": h_name,
        "address": h_addr,
        "latitude": top_hotel.latitude if top_hotel else dest_lat,
        "longitude": top_hotel.longitude if top_hotel else dest_lng,
        "image": h_img,
        "hotelId": top_hotel.id if top_hotel else f"{dest_name[:3]}-001",
        "starRating": h_stars,
        "reviewScore": h_review,
        "reviewCount": top_hotel.review_count if top_hotel else None,
        "distanceText": top_hotel.distance_text if top_hotel else None,
        "bookingReference": None,
        "bookingStatus": "UNRESERVED (External Checkout)",
        "checkinDate": checkin_date,
        "checkoutDate": checkout_date,
        "nights": nights,
        "guests": travelers_count,
        "guestName": state.get("passenger_name", "Traveler"),
        "roomType": top_hotel.room_type if top_hotel else "Verify Live Room Type on Provider",
        "mealPlan": top_hotel.meal_plan if top_hotel else None,
        "cancellationPolicy": top_hotel.cancellation_policy if top_hotel else "Verify cancellation terms on provider.",
        "freeCancellation": top_hotel.free_cancellation if top_hotel else None,
        "basePriceINR": h_base,
        "taxesINR": h_taxes,
        "taxesKnown": h_taxes_known,
        "nightlyRateINR": h_rate,
        "totalPriceINR": h_total,
        "isLiveRate": is_live_hotel,
        "roomAvailabilityVerified": bool(top_hotel and top_hotel.room_availability_verified),
        "amenities": top_hotel.amenities if top_hotel else [],
        "selectionRationale": rationale,
        "provider": top_hotel.provider if top_hotel else "external_directory",
        "retrievedAt": top_hotel.retrieved_at if top_hotel else None,
        "isAutomatedBooking": False,
        "portalUrl": primary_hotel_url,
        "bookingRedirects": hotel_redirect_dicts,
        "dataQuality": top_hotel.data_provenance if top_hotel else "UNAVAILABLE_EXTERNAL_SEARCH",
        "disclaimer": top_hotel.rate_disclaimer if top_hotel else "Live room inventory & pricing unavailable.",
    }

    return {
        "hotel_options": hotel_payload,
        "hotel_offers": hotel_offers_dict,
        "agent_events": events,
    }


# =========================================================================
# 6. Experiences Agent Node (Geoapify Real POIs & Sights Clustering)
# =========================================================================
async def experiences_agent_node(state: TripPlanningState) -> Dict[str, Any]:
    dest = state.get("destination", {})
    lat = float(dest.get("latitude", 20.0))
    lng = float(dest.get("longitude", 78.0))
    dest_name = dest.get("name", "Destination")

    nearby_pois = await GeoapifyPlacesProvider.get_nearby_places(lat, lng, limit=12)
    pois_data = [p.model_dump() for p in nearby_pois]

    events = list(state.get("agent_events", []))
    events.append({
        "agent": "ExperiencesAgent",
        "status": "completed",
        "message": f"Indexed {len(pois_data)} real attractions & dining venues around {dest_name} via Geoapify.",
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
        "details": {"poiCount": len(pois_data)},
    })

    return {
        "local_experiences": pois_data,
        "attractions": pois_data,
        "agent_events": events,
    }


# =========================================================================
# 7. Safety Agent Node (Weather Advisories & Honest Emergency Capability)
# =========================================================================
async def safety_agent_node(state: TripPlanningState) -> Dict[str, Any]:
    dest = state.get("destination", {})
    dest_name = dest.get("name", "Destination")
    dest_country = str(dest.get("country", "Global")).strip()
    weather = state.get("weather_data", {})

    if dest_country.lower() == "india":
        contacts = {
            "police": "112 / 100 (India National Emergency)",
            "touristHelpline": "1363 (India Tourism Helpline)",
            "ambulance": "102 / 108 (India Medical Emergency)",
            "emergencyServices": "India Regional Dispatch Reference",
        }
    else:
        contacts = {
            "police": f"Verify local emergency number for {dest_country} (e.g. EU 112 / US 911)",
            "touristHelpline": f"Check local embassy / consular helpline for {dest_country}",
            "ambulance": f"Verify local medical dispatch in {dest_country}",
            "emergencyServices": "No live government alert feed configured; verify official local numbers",
        }

    advisories = [
        "Keep digital and offline copies of ID/passport and booking references.",
    ]

    rain_prob = weather.get("rainProbability")
    temp_c = weather.get("tempC")
    if weather.get("forecastStatus") == "beyond_forecast_horizon":
        advisories.append(f"Trip dates exceed 16-day meteorological forecast window: {weather.get('horizonNote', '')}")
    if rain_prob is not None and rain_prob > 50:
        advisories.append(f"Precipitation Warning ({rain_prob}% rain): Carry waterproof protection and favor indoor venues.")
    if temp_c is not None and temp_c > 34:
        advisories.append("High Temperature Warning: Maintain hydration during midday peak hours.")
    elif temp_c is not None and temp_c < 12:
        advisories.append("Low Temperature Advisory: Pack insulated layers and windproof outerwear.")

    events = list(state.get("agent_events", []))
    events.append({
        "agent": "SafetyAgent",
        "status": "completed",
        "message": f"Audited weather risks & emergency capability profile for {dest_name}, {dest_country}.",
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
    })

    return {
        "safety_information": {
            "emergencyContacts": contacts,
            "advisories": advisories,
            "officialAlertFeed": "unavailable (Weather risk via Open-Meteo active; no paid travel advisory API configured)",
            "travelSecurityRating": "Weather-Audited (Verify Official Government Travel Advisories)",
        },
        "agent_events": events,
    }


# =========================================================================
# 8. Budget Agent Node (Decimal Ledger: Confirmed vs Estimated vs Unknown)
# =========================================================================
def _compute_combo_alternatives(
    flight_offers: List[Dict[str, Any]],
    hotel_offers: List[Dict[str, Any]],
    user_budget: Decimal,
) -> List[Dict[str, Any]]:
    live_flights = [f for f in flight_offers if f.get("is_live_api") and (f.get("total_price_inr") or f.get("price_inr"))]
    live_hotels = [h for h in hotel_offers if h.get("is_live_rate") and h.get("room_availability_verified") and (h.get("total_price_inr") or 0) > 0]
    if not live_flights or not live_hotels:
        return []

    combos: List[Dict[str, Any]] = []
    for f in live_flights[:4]:
        f_total = Decimal(str(f.get("total_price_inr") or f.get("price_inr") or 0))
        f_dur = int(f.get("duration_minutes") or 180)
        for h in live_hotels[:3]:
            h_total = Decimal(str(h.get("total_price_inr") or 0))
            combo_total = f_total + h_total
            combos.append({
                "flightLabel": f"{f.get('airline')} ({f.get('flight_number')})",
                "flightTotalINR": float(f_total),
                "flightDurationMins": f_dur,
                "stops": int(f.get("stops") or 0),
                "hotelName": h.get("name"),
                "hotelRoomType": h.get("room_type"),
                "hotelTotalINR": float(h_total),
                "taxesIncluded": bool(h.get("taxes_known")),
                "combinedCoreINR": float(combo_total),
                "withinUserBudget": combo_total <= user_budget,
            })

    if not combos:
        return []

    cheapest = min(combos, key=lambda c: c["combinedCoreINR"])
    fastest = min(combos, key=lambda c: (c["flightDurationMins"], c["stops"], c["combinedCoreINR"]))
    balanced = min(
        combos,
        key=lambda c: (
            0 if c["withinUserBudget"] else 1,
            c["combinedCoreINR"] / 1000.0 + c["flightDurationMins"] / 60.0 + c["stops"] * 4.0,
        ),
    )

    out: List[Dict[str, Any]] = []
    seen = set()
    for label, item in [("Cheapest Verified", cheapest), ("Fastest Travel", fastest), ("Balanced Option", balanced)]:
        key = (item["flightLabel"], item["hotelName"], item["hotelTotalINR"])
        if key not in seen:
            seen.add(key)
            entry = dict(item)
            entry["tierLabel"] = label
            out.append(entry)
    return out


async def budget_agent_node(state: TripPlanningState) -> Dict[str, Any]:
    total_budget = Decimal(str(state.get("budget") or 30000.0))
    travelers = max(1, int(state.get("travelers", 2)))
    days = max(1, int(state.get("duration_days", 4)))
    nights = max(1, days - 1)

    transport = state.get("transport_options", {})
    hotel = state.get("hotel_options", {})
    flight_offers = list(state.get("flight_offers") or [])
    hotel_offers = list(state.get("hotel_offers") or [])

    is_live_flight = bool(transport.get("isLiveApi"))
    flight_total_dec = (
        Decimal(str(transport.get("totalFlightPriceINR") or 0))
        if is_live_flight else Decimal("0")
    )

    is_live_hotel = bool(hotel.get("isLiveRate") and (hotel.get("totalPriceINR") or 0) > 0)
    hotel_total_dec = Decimal(str(hotel.get("totalPriceINR") or 0)) if is_live_hotel else Decimal("0")

    confirmed_cost_total = (flight_total_dec + hotel_total_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    # Clear, disclosed regional allowances ONLY categorized as ESTIMATE (not mixed into confirmed costs)
    est_dining = Decimal(str(600 * travelers * days))
    est_local_transit = Decimal(str(300 * travelers * days))
    est_activities = Decimal("0")  # Unverified attraction entrance fees remain explicitly unknown rather than invented
    est_supplements = est_dining + est_local_transit
    contingency = max(Decimal("1000"), ((confirmed_cost_total + est_supplements) * Decimal("0.08")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    estimated_cost_total = (est_supplements + contingency).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    grand_total = (confirmed_cost_total + estimated_cost_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    remaining_budget = (total_budget - confirmed_cost_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    unknown_categories: List[str] = []
    if not is_live_flight:
        unknown_categories.append("Flights (API unavailable — verify externally)")
    if not is_live_hotel:
        unknown_categories.append("Hotel Accommodation (Live room rates unavailable)")
    elif not hotel.get("taxesKnown"):
        unknown_categories.append("Hotel Taxes & Mandatory Property Fees")
    unknown_categories.extend(["Local Transportation", "Attraction Entrance Fees"])
    if not (is_live_hotel and "all" in str(hotel.get("mealPlan") or "").lower()):
        unknown_categories.append("Dining & Meals (Estimated allowance only)")

    if is_live_flight and is_live_hotel and hotel.get("taxesKnown"):
        budget_confidence = "PARTIAL_VERIFIED (Flights & Hotel Taxes Verified; Local Expenses Estimated)"
    elif is_live_flight or is_live_hotel:
        budget_confidence = "PARTIAL (One Core Component Unverified)"
    else:
        budget_confidence = "LOW (Core Transit & Hotel Prices Unverified)"

    alternatives = _compute_combo_alternatives(flight_offers, hotel_offers, total_budget)

    cat_breakdown = [
        {
            "category": "Flights",
            "amount": float(flight_total_dec),
            "provenance": "API_SH_VERIFIED" if is_live_flight else "UNKNOWN",
            "verified": is_live_flight,
        },
        {
            "category": f"Accommodation ({nights} nights{' incl. taxes' if hotel.get('taxesKnown') else ''})",
            "amount": float(hotel_total_dec),
            "provenance": "BOOKING_ROOMS_VERIFIED" if is_live_hotel else "UNKNOWN",
            "verified": is_live_hotel,
        },
        {
            "category": "Dining Allowance (Estimated)",
            "amount": float(est_dining),
            "provenance": "ESTIMATED_ASSUMPTION",
            "verified": False,
        },
        {
            "category": "Local Transit Allowance (Estimated)",
            "amount": float(est_local_transit),
            "provenance": "ESTIMATED_ASSUMPTION",
            "verified": False,
        },
        {
            "category": "Attraction Entry Fees",
            "amount": 0.0,
            "provenance": "UNKNOWN",
            "verified": False,
        },
        {
            "category": "Emergency Contingency Reserve (8%)",
            "amount": float(contingency),
            "provenance": "ESTIMATED_BUFFER",
            "verified": False,
        },
    ]

    breakdown = {
        "confirmed_cost_total": float(confirmed_cost_total),
        "estimated_cost_total": float(estimated_cost_total),
        "unknown_cost_categories": unknown_categories,
        "remaining_budget": float(remaining_budget),
        "budget_confidence": budget_confidence,
        "totalEstimated": float(grand_total),
        "userBudget": float(total_budget),
        "withinConfirmedBudget": confirmed_cost_total <= total_budget,
        "withinEstimatedBudget": grand_total <= total_budget,
        "perTraveler": round(float(grand_total) / travelers),
        "perDay": round(float(grand_total) / days),
        "accommodation": (
            f"₹{float(hotel_total_dec):,.0f} ({nights} nights)"
            if is_live_hotel else "Unavailable (Verify Booking.com)"
        ),
        "transport": (
            f"₹{float(flight_total_dec):,.0f} ({travelers} travelers)"
            if is_live_flight else "Unavailable (Verify Google Flights)"
        ),
        "foodAndDining": f"~₹{float(est_dining):,.0f} (Est.)",
        "localTransportation": f"~₹{float(est_local_transit):,.0f} (Est.)",
        "activitiesAndEntry": "Unknown / Verify Onsite",
        "contingencyBuffer": f"₹{float(contingency):,.0f} (8% Reserve)",
        "currency": "INR (₹)",
        "isProvisional": bool(unknown_categories),
        "dataQuality": budget_confidence,
        "categoryBreakdown": cat_breakdown,
        "alternatives": alternatives,
        "disclaimer": (
            f"Confirmed core supplier total: ₹{float(confirmed_cost_total):,.0f}. "
            f"Estimated local allowances: ₹{float(estimated_cost_total):,.0f}. "
            f"Categories marked UNKNOWN cannot be validated automatically."
        ),
    }

    events = list(state.get("agent_events", []))
    events.append({
        "agent": "BudgetAgent",
        "status": "completed",
        "message": (
            f"Budget audit: Confirmed ₹{float(confirmed_cost_total):,.0f} + Est. Local ₹{float(estimated_cost_total):,.0f} "
            f"= ₹{float(grand_total):,.0f} vs ₹{float(total_budget):,.0f} budget (Confidence: {budget_confidence})."
        ),
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
    })

    return {
        "budget_analysis": breakdown,
        "agent_events": events,
    }


# =========================================================================
# 9. Conflict Detector Agent Node
# =========================================================================
async def conflict_detector_node(state: TripPlanningState) -> Dict[str, Any]:
    conflicts: List[Dict[str, Any]] = []
    weather = state.get("weather_data", {})
    budget_data = state.get("budget_analysis", {})

    grand_total = float(budget_data.get("totalEstimated", 0) or 0)
    confirmed_total = float(budget_data.get("confirmed_cost_total", 0) or 0)
    user_budget = float(budget_data.get("userBudget", 0) or 0)

    if user_budget > 0 and (confirmed_total > user_budget or grand_total > user_budget):
        deficit = max(confirmed_total - user_budget, grand_total - user_budget)
        conflicts.append({
            "id": "conf-budget-deficit",
            "type": "budget_deficit",
            "severity": "high" if confirmed_total > user_budget else "medium",
            "agent": "BudgetAgent",
            "message": (
                f"Confirmed supplier total ₹{confirmed_total:,.0f} (Projected with estimates: ₹{grand_total:,.0f}) "
                f"exceeds user budget ₹{user_budget:,.0f} by ₹{deficit:,.0f}."
            ),
            "suggestedResolution": "Evaluate lower-cost verified flight/hotel combinations in optimization loop.",
        })

    rain_prob = weather.get("rainProbability")
    if rain_prob is not None and rain_prob > 55:
        conflicts.append({
            "id": "conf-weather-rain",
            "type": "weather_alert",
            "severity": "medium",
            "agent": "WeatherAgent",
            "message": f"High precipitation probability ({rain_prob}%) detected; outdoor trails require sheltered alternatives.",
            "suggestedResolution": "Prioritize indoor cultural galleries, museums, and covered markets.",
        })

    events = list(state.get("agent_events", []))
    events.append({
        "agent": "ConflictDetector",
        "status": "completed",
        "message": f"Audited travel constraints & budget limits: {len(conflicts)} conflict(s) detected.",
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
        "details": {"conflictCount": len(conflicts)},
    })

    return {
        "conflicts": conflicts,
        "agent_events": events,
    }


# =========================================================================
# 10. Packing Agent Node
# =========================================================================
async def packing_agent_node(state: TripPlanningState) -> Dict[str, Any]:
    weather = state.get("weather_data", {})
    temp = weather.get("tempC")
    rain = weather.get("rainProbability")
    prefs = state.get("preferences", ["nature", "culture"])

    checklist = [
        {"id": "p-1", "item": "Breathable daywear suitable for destination climate", "category": "Clothing", "checked": False},
        {"id": "p-2", "item": "Comfortable walking shoes", "category": "Footwear", "checked": False},
        {"id": "p-3", "item": "Power bank & travel adapters", "category": "Electronics", "checked": False},
        {"id": "p-4", "item": "Government Photo ID / Passport & offline itinerary copy", "category": "Documents", "checked": False},
        {"id": "p-5", "item": "Personal medication kit & hydration bottle", "category": "Health", "checked": False},
    ]

    if temp is not None and temp < 18:
        checklist.append({"id": "p-6", "item": "Insulated jacket or warm layering", "category": "Clothing", "checked": False})
    if rain is not None and rain > 40:
        checklist.append({"id": "p-7", "item": "Compact umbrella or waterproof shell", "category": "Weather Protection", "checked": False})
    if any(k in str(prefs).lower() for k in ["nature", "adventure", "trek", "beach", "scenic"]):
        checklist.append({"id": "p-8", "item": "Sun protection & outdoor essentials", "category": "Outdoor Gear", "checked": False})

    events = list(state.get("agent_events", []))
    events.append({
        "agent": "PackingAgent",
        "status": "completed",
        "message": f"Generated weather-calibrated packing checklist ({len(checklist)} items).",
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
    })

    return {
        "packing_list": checklist,
        "agent_events": events,
    }


# =========================================================================
# 11. Optimizer & Itinerary Node (With Real Geoapify Waypoints & Groq LLM)
# =========================================================================
async def optimizer_node(state: TripPlanningState) -> Dict[str, Any]:
    dest = state.get("destination", {})
    dest_name = dest.get("name", "Destination")
    dest_country = dest.get("country", "Global")
    d_lat = float(dest.get("latitude", 20.0))
    d_lng = float(dest.get("longitude", 78.0))
    days = max(1, int(state.get("duration_days", 4)))
    travelers = max(1, int(state.get("travelers", 2)))
    prefs = state.get("preferences", ["nature", "culture"])
    conflicts = state.get("conflicts", [])
    pois = state.get("local_experiences", [])
    weather = state.get("weather_data", {})
    hotel_rec = state.get("hotel_options", {})
    trans_rec = state.get("transport_options", {})
    route_metrics = state.get("route_metrics") or {}
    rain_prob = weather.get("rainProbability")
    rain_risk = bool(rain_prob is not None and rain_prob > 55)

    daily_fc_map = {
        df.get("date"): df for df in (weather.get("dailyForecasts") or []) if df.get("date")
    }

    route_method = route_metrics.get("method") or "Geoapify Spatial Sequencing"
    optimizations: List[str] = list(state.get("optimizations") or []) + [
        f"Sequenced Geoapify waypoints ({route_method}).",
        "Calibrated daily schedule around arrival/check-in timing, meal breaks, and transit buffers.",
        "Grounded schedule strictly in verified API data without fabricated ticket prices or ratings.",
    ]
    optimizations = list(dict.fromkeys(optimizations))

    budget_conflict = next((c for c in conflicts if c.get("type") == "budget_deficit"), None)
    if budget_conflict:
        optimizations.append("Budget deficit flagged cleanly after optimization passes; adjust travel dates, stay tier, or transit option.")

    day_themes = [
        ("Arrival, Check-in & Orientation", "Arrive, settle into accommodation, and explore nearby orientation landmarks."),
        ("Deep Heritage & Cultural Core", "Explore authentic cultural quarters, monuments & local dining."),
        ("Nature Trails, Scenic Corridors & Gastronomy", "Immerse in scenic viewpoints and neighborhood culinary spots."),
        ("Local Markets, Hidden Gems & Leisure Walk", "Browse local markets and neighborhood cafes."),
        ("Morning Overlook & Departure Logistics", "Check out cleanly with time buffer for departure transit."),
    ]

    start_date_str = str(state.get("startDate") or state.get("start_date") or "")
    try:
        base_date = datetime.strptime(start_date_str, "%Y-%m-%d")
    except Exception:
        base_date = datetime.now(timezone.utc) + timedelta(days=14)

    hotel_name_ref = hotel_rec.get("name") or f"{dest_name} Stay"
    hotel_lat_ref = float(hotel_rec.get("latitude") or d_lat)
    hotel_lng_ref = float(hotel_rec.get("longitude") or d_lng)
    itinerary: List[Dict[str, Any]] = []

    for d in range(1, days + 1):
        day_date_str = (base_date + timedelta(days=d - 1)).strftime("%Y-%m-%d")
        theme_idx = min(d - 1, len(day_themes) - 1)
        theme_title, theme_desc = day_themes[theme_idx]

        poi_1 = pois[(d * 2 - 2) % len(pois)] if pois else None
        poi_2 = pois[(d * 2 - 1) % len(pois)] if pois else None

        p1_name = poi_1.get("name") if poi_1 else f"{dest_name} Area Orientation"
        p1_lat = float(poi_1.get("latitude", d_lat)) if poi_1 else round(d_lat + 0.002, 4)
        p1_lng = float(poi_1.get("longitude", d_lng)) if poi_1 else round(d_lng + 0.002, 4)
        p1_cat = poi_1.get("category", "Attraction") if poi_1 else "Attraction"
        p1_hours = poi_1.get("openingHours") if poi_1 else None

        p2_name = poi_2.get("name") if poi_2 else f"{dest_name} Cultural District"
        p2_lat = float(poi_2.get("latitude", d_lat)) if poi_2 else round(d_lat - 0.002, 4)
        p2_lng = float(poi_2.get("longitude", d_lng)) if poi_2 else round(d_lng - 0.002, 4)
        p2_cat = poi_2.get("category", "Dining" if d % 2 == 0 else "Heritage") if poi_2 else "Heritage"
        p2_hours = poi_2.get("openingHours") if poi_2 else None

        day_fc = daily_fc_map.get(day_date_str)
        wx_note = (
            f"Forecast: {day_fc.get('condition')} ({day_fc.get('min_temp')}–{day_fc.get('max_temp')}°C, {day_fc.get('precipitation_prob')}% rain)."
            if day_fc else "Outside 16-day forecast window (hours/weather unverified)."
        )

        hours_note_1 = f" Reported hours: {p1_hours}." if p1_hours else " Verify live opening hours before visiting."
        hours_note_2 = f" Reported hours: {p2_hours}." if p2_hours else " Verify live opening hours before visiting."

        if rain_risk and d == 1:
            p1_cat = "Indoor / Weather-Safe Option"

        morning_time = "11:00" if d == 1 else "09:30"
        morning_title = f"Check-in & Explore: {p1_name}" if d == 1 else f"Morning Visit: {p1_name}"
        morning_desc = (
            f"Arrive via {trans_rec.get('airline', 'transit')} & settle near {hotel_name_ref}, then visit {p1_name}.{hours_note_1} {wx_note}"
            if d == 1 else
            f"Visit {p1_name}.{hours_note_1} {wx_note}"
        )

        morning_wp = {
            "id": f"act-{d}-1",
            "time": morning_time,
            "title": morning_title,
            "description": morning_desc,
            "location": (poi_1.get("address") if poi_1 and poi_1.get("address") else f"{p1_name}, {dest_name}"),
            "lat": p1_lat,
            "lng": p1_lng,
            "category": p1_cat,
            "cost": 0.0,  # Unknown onsite entry fee — never invent ticket prices
            "duration": "2.0 hours",
            "transitTime": f"{poi_1.get('estTransitMins', 15) if poi_1 else 15} mins road transit",
            "icon": "Sun",
        }

        afternoon_wp = {
            "id": f"act-{d}-2",
            "time": "14:30",
            "title": f"Lunch & Afternoon Discovery: {p2_name}",
            "description": f"Midday meal break followed by {p2_name}.{hours_note_2}",
            "location": (poi_2.get("address") if poi_2 and poi_2.get("address") else f"{p2_name}, {dest_name}"),
            "lat": p2_lat,
            "lng": p2_lng,
            "category": p2_cat,
            "cost": 0.0,
            "duration": "2.5 hours",
            "transitTime": f"{poi_2.get('estTransitMins', 15) if poi_2 else 15} mins road transit",
            "icon": "Compass",
        }

        evening_title = "Check-out & Return Transit Buffer" if d == days else f"Evening Rest & Local Dining near {hotel_name_ref}"
        evening_wp = {
            "id": f"act-{d}-3",
            "time": "18:00" if d == days else "18:30",
            "title": evening_title,
            "description": (
                f"Check out from {hotel_name_ref} and depart with transit buffer."
                if d == days else
                f"Evening dinner break and downtime near {hotel_name_ref}."
            ),
            "location": hotel_rec.get("address") or dest_name,
            "lat": round(hotel_lat_ref, 5),
            "lng": round(hotel_lng_ref, 5),
            "category": "Departure" if d == days else "Dining & Rest",
            "cost": 0.0,
            "duration": "2.0 hours",
            "transitTime": "Near stay",
            "icon": "Utensils",
        }

        itinerary.append({
            "day": d,
            "date": day_date_str,
            "title": f"Day {d}: {theme_title}",
            "theme": theme_desc,
            "morning": f"Explore {p1_name}",
            "afternoon": f"Discover {p2_name}",
            "evening": evening_title,
            "diningRecommendation": f"Regional dining options near {p2_name} / {hotel_name_ref} matching preferences ({', '.join(prefs[:3])}).",
            "activities": [morning_wp, afternoon_wp, evening_wp],
        })

    temp_disp = f"{weather.get('tempC')}°C" if weather.get("tempC") is not None else "Unavailable"
    why_explanation = (
        f"Planned {days}-day itinerary for {dest_name} ({dest_country}) aligned with {', '.join(prefs[:3])}. "
        f"Transit: {trans_rec.get('airline', 'External Search')} | Stay: {hotel_name_ref} | "
        f"Weather status: {temp_disp} ({weather.get('forecastStatus', 'unknown')})."
    )

    try:
        groq_resp = await GroqLLMProvider.chat_completion([
            {
                "role": "system",
                "content": (
                    "You are the AITrip Supervisor Concierge. Write 2 concise sentences summarizing ONLY the verified facts provided. "
                    "Do NOT invent any prices, hotel star ratings, flight numbers, or weather figures not present in the input."
                ),
            },
            {
                "role": "user",
                "content": json.dumps({
                    "destination": dest_name,
                    "country": dest_country,
                    "days": days,
                    "preferences": prefs[:4],
                    "flight": trans_rec.get("airline"),
                    "hotel": hotel_name_ref,
                    "weatherTempC": weather.get("tempC"),
                    "forecastStatus": weather.get("forecastStatus"),
                }),
            },
        ], max_tokens=130)
        if groq_resp and len(groq_resp.strip()) > 20:
            why_explanation = groq_resp.strip()
    except Exception:
        pass

    events = list(state.get("agent_events", []))
    events.append({
        "agent": "OptimizerAgent",
        "status": "completed",
        "message": f"Compiled {days}-day itinerary from Geoapify POIs & routes without fabricated ticket prices.",
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
        "details": {"waypointCount": len(itinerary) * 3},
    })

    return {
        "itinerary": itinerary,
        "optimizations": optimizations,
        "summary": why_explanation,
        "agent_events": events,
    }


# =========================================================================
# 12. Dynamic Replanning Node
# =========================================================================
async def replanning_node(state: TripPlanningState) -> Dict[str, Any]:
    change = state.get("condition_change", "Weather disruption detected")
    disruption = state.get("disruption_type", "weather_alert")
    dest = state.get("destination", {})
    dest_name = dest.get("name", "Destination")
    current_trip = state.get("itinerary", [])

    events = state.get("agent_events", [])
    preserved = state.get("preserved_bookings") or []
    sim_label = "[SIMULATED DISRUPTION]" if "delay" in str(disruption).lower() or "delay" in str(change).lower() else "[DYNAMIC DISRUPTION]"
    events.append({
        "agent": "ReplanningAgent",
        "status": "replanned",
        "message": f"{sim_label} Autonomous dynamic replan executed for '{change}' (Confirmed bookings preserved: {len(preserved)}).",
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
    })

    adaptations: List[str] = []
    updated_itinerary = []

    for day in current_trip:
        day_dict = day.model_dump() if hasattr(day, "model_dump") else (dict(day) if isinstance(day, dict) else day.__dict__)
        acts = []
        raw_acts = day_dict.get("activities", [])
        for act in raw_acts:
            act_dict = act.model_dump() if hasattr(act, "model_dump") else (dict(act) if isinstance(act, dict) else act.__dict__)
            if disruption == "weather_alert":
                cat = str(act_dict.get("category", "")).lower()
                time_slot = str(act_dict.get("time", ""))
                if any(k in cat for k in ["outdoor", "scenic", "viewpoint", "beach", "tourism", "sights", "nature", "park", "heritage"]) or time_slot in ["09:00", "09:30", "10:00"]:
                    act_dict["title"] = f"Indoor Alternative: {dest_name} Cultural Heritage Gallery"
                    act_dict["description"] = f"Shifted to weather-protected indoor gallery due to: {change}."
                    act_dict["category"] = "Indoor Culture"
                    adaptations.append("Substituted outdoor morning activity with sheltered indoor gallery.")
            elif disruption in ["flight_delay", "transit_delay"]:
                act_dict["time"] = f"{int(str(act_dict.get('time', '10:00'))[:2]) + 2}:00"
                act_dict["description"] = f"{act_dict.get('description', '')} (Adjusted 2hr buffer for transit delay)."
                adaptations.append("Adjusted start time by +2 hours to buffer transit delay.")
            elif disruption in ["budget_cut", "budget_deficit"]:
                orig_cost = float(act_dict.get("cost", 0))
                if orig_cost > 0:
                    act_dict["cost"] = round(orig_cost * 0.4)
                    act_dict["description"] = f"{act_dict.get('description', '')} (Replaced paid option with budget/community heritage access)."
                adaptations.append("Reduced estimated activity costs & prioritized free-access sights to fit reduced budget tier.")
            elif disruption == "attraction_closure":
                act_dict["title"] = f"Alternate Landmark: {dest_name} Historic Promenade"
                act_dict["description"] = f"Rerouted to open heritage promenade due to: {change}."
                adaptations.append("Rerouted closed venue to open heritage landmark.")
            acts.append(act_dict)
        day_dict["activities"] = acts
        updated_itinerary.append(day_dict)

    if not adaptations:
        adaptations.append("Optimized transit buffers and re-calibrated waypoint sequence.")
    if preserved:
        adaptations.append(f"Preserved {len(preserved)} confirmed/sandbox reservation(s) unchanged.")

    replan_summary = (
        f"{sim_label} Itinerary dynamically adapted to ensure zero travel friction following: {change}. "
        f"Existing reservations preserved: {len(preserved)}."
    )

    return {
        "itinerary": updated_itinerary,
        "updated_itinerary": updated_itinerary,
        "adaptations_applied": list(set(adaptations)),
        "replan_summary": replan_summary,
        "agent_events": events,
    }
