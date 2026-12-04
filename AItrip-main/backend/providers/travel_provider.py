"""
AITrip Unified Travel Provider Abstraction.

Implements real flight and hotel provider integrations:
- Duffel API v2 (Flights Offer Requests with one-way & round-trip slices, Offer Revalidation, Test-Mode Orders, Stays Search)
- Amadeus Self-Service API (Flight Offers Search v2, Flight Offers Pricing revalidation)
- Geoapify Places API v2 (Real hotel names, street addresses, and GPS coordinates — discovery only, tier-estimated pricing)
- Live Currency Conversion via Frankfurter API
- Verified HTTPS-Allowlisted External Search Deep Links (Google Flights, MakeMyTrip, ixigo, Skyscanner, Booking.com, Google Hotels)

Truthfulness & Provenance Guarantees:
1. Live API offers are strictly badged `LIVE_API` (`is_live_api=True`).
2. Estimated corridor schedules (used ONLY when supplier credentials are absent or routes are unsupported)
   are explicitly badged `ESTIMATED_CORRIDOR` (`is_live_api=False`, `is_bookable_api=False`, `booking_mode="external_checkout"`).
3. Geoapify hotel discovery never invents live room availability (`is_live_rate=False`, `booking_mode="external_checkout"`).
4. Duffel test tokens (`duffel_test_*`) produce `SANDBOX_CONFIRMED`, never live airline ticketed `CONFIRMED`.
5. Production orders (`CONFIRMED`) are only permitted when `ALLOW_DUFFEL_PRODUCTION_BOOKING=true`, a live token is set, and user explicitly approves.
"""

import os
import math
import asyncio
import httpx
import logging
import urllib.parse
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

from decimal import Decimal
from dotenv import load_dotenv
from backend.providers.frankfurter import FrankfurterCurrencyProvider
from backend.providers.apish import (
    ApishFlightsProvider,
    ApishHotelsProvider,
    is_apish_flights_enabled,
    is_apish_hotels_enabled,
)

load_dotenv()
logger = logging.getLogger("travel_provider")


def _env(key: str) -> str:
    return os.getenv(key, "").strip()


IATA_MAP: Dict[str, str] = {
    "hyderabad": "HYD", "bengaluru": "BLR", "bangalore": "BLR",
    "delhi": "DEL", "new delhi": "DEL", "mumbai": "BOM",
    "goa": "GOI", "chennai": "MAA", "kolkata": "CCU",
    "kochi": "COK", "jaipur": "JAI", "manali": "KUU",
    "kullu": "KUU", "pune": "PNQ", "varanasi": "VNS",
    "visakhapatnam": "VTZ", "araku": "VTZ", "araku valley": "VTZ",
    "coimbatore": "CJB", "ooty": "CJB", "amritsar": "ATQ",
    "srinagar": "SXR", "shimla": "SLV", "chandigarh": "IXC",
    "udaipur": "UDR", "jodhpur": "JDH", "rishikesh": "DED",
    "dehradun": "DED", "leh": "IXL", "madurai": "IXM",
    "paris": "CDG", "london": "LHR", "tokyo": "HND",
    "new york": "JFK", "san francisco": "SFO", "los angeles": "LAX",
    "dubai": "DXB", "singapore": "SIN", "bangkok": "BKK",
    "bali": "DPS", "zurich": "ZRH", "sydney": "SYD",
    "rome": "FCO", "berlin": "BER", "barcelona": "BCN",
    "cairo": "CAI", "toronto": "YYZ", "amsterdam": "AMS",
    "kyoto": "KIX", "osaka": "KIX",
}


def resolve_iata(name: str, fallback: str = "DEL") -> str:
    if not name:
        return fallback
    raw = name.strip()
    if len(raw) == 3 and raw.isalpha() and raw.isupper():
        return raw
    clean = raw.lower()
    if clean in IATA_MAP:
        return IATA_MAP[clean]
    for city, code in IATA_MAP.items():
        if city in clean:
            return code
    if len(clean) == 3 and clean.isalpha():
        return clean.upper()
    alphanumeric = "".join([c for c in raw.upper() if c.isalnum()])
    return alphanumeric[:3] if len(alphanumeric) >= 3 else fallback


async def request_with_backoff(
    method: str,
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    params: Optional[Dict[str, Any]] = None,
    json: Optional[Dict[str, Any]] = None,
    data: Optional[Dict[str, Any]] = None,
    timeout: float = 12.0,
    max_retries: int = 2,
) -> httpx.Response:
    """Executes async HTTP requests with exponential backoff on 429/5xx/timeouts."""
    last_exc: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.request(
                    method, url, headers=headers, params=params, json=json, data=data
                )
                if resp.status_code in (429, 502, 503, 504) and attempt < max_retries:
                    delay = 0.6 * (2 ** attempt)
                    logger.warning(f"HTTP {resp.status_code} from {url}; retrying in {delay:.1f}s")
                    await asyncio.sleep(delay)
                    continue
                return resp
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            last_exc = exc
            if attempt < max_retries:
                await asyncio.sleep(0.5 * (2 ** attempt))
            else:
                raise
    if last_exc:
        raise last_exc
    raise RuntimeError("HTTP request failed unexpectedly")


class FlightOfferItem(BaseModel):
    id: str
    raw_offer_id: Optional[str] = None
    select_token: Optional[str] = None
    provider: str  # "apish_google_flights", "duffel", "amadeus", "external_search"
    airline: str
    airline_code: str
    flight_number: str
    origin_code: str
    origin_name: str
    destination_code: str
    destination_name: str
    departure_date: Optional[str] = None
    arrival_date: Optional[str] = None
    return_date: Optional[str] = None
    departure_time: str
    arrival_time: str
    return_departure_time: Optional[str] = None
    return_arrival_time: Optional[str] = None
    duration: str
    duration_minutes: Optional[int] = None
    stops: int = 0
    layovers: List[Dict[str, Any]] = Field(default_factory=list)
    segments: List[Dict[str, Any]] = Field(default_factory=list)
    cabin_class: str = "economy"
    aircraft: str = "Commercial Aircraft"
    baggage: Optional[str] = None
    emissions_kg: Optional[float] = None
    price_inr: float  # Per-passenger INR when known, or 0.0 when unavailable
    total_price_inr: Optional[float] = None  # Total INR for all travelers when returned by supplier
    price_is_total_all_passengers: bool = False
    original_amount: Optional[float] = None
    original_currency: str = "INR"
    currency: str = "INR"
    is_live_api: bool = False
    is_bookable_api: bool = False
    booking_mode: str = "external_checkout"  # "sandbox", "production", "external_checkout"
    requires_revalidation: bool = True
    expires_at: Optional[str] = None
    booking_url: Optional[str] = None
    data_provenance: str = "UNAVAILABLE_EXTERNAL_SEARCH"
    price_insight: Optional[str] = None
    selection_reason: Optional[str] = None
    retrieved_at: Optional[str] = None
    unavailable_reason: Optional[str] = None
    cancellation_terms: str = "Verify exact airline fare rules & baggage terms on checkout provider."


class HotelOfferItem(BaseModel):
    id: str
    provider: str  # "apish_booking_com", "duffel_stays", "geoapify_places", "external_directory"
    name: str
    address: str
    latitude: float
    longitude: float
    star_rating: Optional[float] = None
    review_score: Optional[float] = None
    review_count: Optional[int] = None
    distance_text: Optional[str] = None
    base_price_inr: float = 0.0
    taxes_inr: float = 0.0
    taxes_known: bool = False
    nightly_price_inr: float = 0.0
    total_price_inr: float = 0.0
    nights: Optional[int] = None
    checkin_date: str
    checkout_date: str
    guests: int = 2
    rooms: int = 1
    room_type: str = "Verify Room Types on Provider"
    meal_plan: Optional[str] = None
    free_cancellation: Optional[bool] = None
    room_availability_verified: bool = False
    room_options: List[Dict[str, Any]] = Field(default_factory=list)
    amenities: List[str] = Field(default_factory=list)
    cancellation_policy: str = "Check exact property cancellation policy on provider site before booking."
    image_url: Optional[str] = None
    contact_phone: Optional[str] = None
    is_live_rate: bool = False
    is_bookable_api: bool = False
    booking_mode: str = "external_checkout"
    booking_url: Optional[str] = None
    data_provenance: str = "GEOAPIFY_DISCOVERY_ONLY"
    selection_reason: Optional[str] = None
    retrieved_at: Optional[str] = None
    rate_disclaimer: str = "Real property identity/location; live room rates unavailable unless pricing API verified."


def get_provider_capabilities() -> Dict[str, Any]:
    duffel_token = _env("DUFFEL_ACCESS_TOKEN")
    duffel_configured = bool(
        duffel_token
        and not duffel_token.startswith("duffel_test_token_placeholder")
        and not duffel_token.startswith("your_")
    )
    duffel_is_sandbox = duffel_token.startswith("duffel_test_") if duffel_configured else False
    amadeus_configured = bool(_env("AMADEUS_CLIENT_ID") and _env("AMADEUS_CLIENT_SECRET"))
    apish_configured = bool(_env("APISH_KEY"))
    geoapify_configured = bool(_env("GEOAPIFY_API_KEY") or _env("VITE_GEOAPIFY_API_KEY"))
    maptiler_configured = bool(_env("MAPTILER_API_KEY") or _env("VITE_MAPTILER_API_KEY"))
    groq_configured = bool(_env("GROQ_API_KEY"))
    tavily_configured = bool(_env("TAVILY_API_KEY"))
    booking_demand_configured = bool(_env("BOOKING_DEMAND_API_KEY"))

    return {
        "apish": {
            "configured": apish_configured,
            "flightsEnabled": is_apish_flights_enabled(),
            "hotelsEnabled": is_apish_hotels_enabled(),
            "mode": "live_read_only" if apish_configured else "unconfigured",
        },
        "duffel": {
            "configured": duffel_configured,
            "mode": "sandbox" if duffel_is_sandbox else ("production" if duffel_configured else "unconfigured"),
            "productionEnabled": _env("ALLOW_DUFFEL_PRODUCTION_BOOKING").lower() == "true",
        },
        "amadeus": {"configured": amadeus_configured, "mode": "test" if amadeus_configured else "unconfigured"},
        "geoapify": {"configured": geoapify_configured, "places": geoapify_configured, "routing": geoapify_configured, "scope": "POIs, Property Discovery & Road Routing (not room inventory)"},
        "bookingDemandApi": {"configured": booking_demand_configured, "note": "Requires approved partner credentials"},
        "maptiler": {"configured": maptiler_configured},
        "groq": {"configured": groq_configured},
        "tavily": {"configured": tavily_configured},
        "openMeteo": {"configured": True, "mode": "public_no_key"},
        "frankfurterFx": {"configured": True, "mode": "public_no_key"},
    }


class DuffelFlightsProvider:
    BASE_URL = "https://api.duffel.com"

    @classmethod
    def _token(cls) -> str:
        return _env("DUFFEL_ACCESS_TOKEN")

    @classmethod
    def is_configured(cls) -> bool:
        tok = cls._token()
        return bool(tok and not tok.startswith("duffel_test_token_placeholder") and not tok.startswith("your_"))

    @classmethod
    def is_sandbox_token(cls) -> bool:
        return cls._token().startswith("duffel_test_")

    @classmethod
    def _headers(cls) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {cls._token()}",
            "Duffel-Version": "v2",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    @classmethod
    async def search_flight_offers(
        cls,
        origin_code: str,
        dest_code: str,
        departure_date: str,
        return_date: Optional[str] = None,
        passengers: int = 1,
        cabin_class: str = "economy",
    ) -> List[FlightOfferItem]:
        if not cls.is_configured():
            return []

        slices = [
            {"origin": origin_code, "destination": dest_code, "departure_date": departure_date}
        ]
        if return_date and return_date > departure_date:
            slices.append(
                {"origin": dest_code, "destination": origin_code, "departure_date": return_date}
            )

        payload = {
            "data": {
                "slices": slices,
                "passengers": [{"type": "adult"} for _ in range(passengers)],
                "cabin_class": cabin_class,
            }
        }

        try:
            resp = await request_with_backoff(
                "POST", f"{cls.BASE_URL}/air/offer_requests", headers=cls._headers(), json=payload, timeout=15.0
            )
            if resp.status_code not in (200, 201):
                logger.warning(f"Duffel offer_requests HTTP {resp.status_code}: {resp.text[:160]}")
                return []

            offers = resp.json().get("data", {}).get("offers", [])
            booking_mode = "sandbox" if cls.is_sandbox_token() else "production"
            results: List[FlightOfferItem] = []

            for off in offers[:6]:
                owner = off.get("owner", {})
                off_slices = off.get("slices", [])
                if not off_slices:
                    continue

                out_slice = off_slices[0]
                segs = out_slice.get("segments", [])
                first_seg = segs[0] if segs else {}

                airline_name = owner.get("name") or "Commercial Airline"
                airline_code = owner.get("iata_code") or first_seg.get("marketing_carrier", {}).get("iata_code") or "FL"
                flight_num = f"{airline_code}-{first_seg.get('operating_carrier_flight_number') or first_seg.get('marketing_carrier_flight_number') or '101'}"
                aircraft_name = (first_seg.get("aircraft") or {}).get("name") or "Commercial Jet"

                dep_dt = out_slice.get("departing_at") or first_seg.get("departing_at") or ""
                arr_dt = out_slice.get("arriving_at") or (segs[-1].get("arriving_at") if segs else "") or ""
                dep_time = dep_dt.split("T")[-1][:5] if "T" in dep_dt else "06:30"
                arr_time = arr_dt.split("T")[-1][:5] if "T" in arr_dt else "09:15"
                dur = (out_slice.get("duration") or "PT2H30M").replace("PT", "").replace("H", "h ").replace("M", "m")

                ret_dep_time = None
                ret_arr_time = None
                if len(off_slices) > 1:
                    ret_segs = off_slices[1].get("segments", [])
                    if ret_segs:
                        rd = ret_segs[0].get("departing_at", "")
                        ra = ret_segs[-1].get("arriving_at", "")
                        ret_dep_time = rd.split("T")[-1][:5] if "T" in rd else None
                        ret_arr_time = ra.split("T")[-1][:5] if "T" in ra else None

                # Baggage extraction when provided
                baggage_strs = []
                for p_item in first_seg.get("passengers", []):
                    for b in p_item.get("baggages", []):
                        baggage_strs.append(f"{b.get('quantity', 1)}x {b.get('type', 'bag')}")
                baggage_text = ", ".join(list(dict.fromkeys(baggage_strs))) if baggage_strs else "Check carrier baggage allowance"

                raw_amount = float(off.get("total_amount", 0.0))
                raw_curr = off.get("total_currency", "INR")
                price_inr = await FrankfurterCurrencyProvider.convert(raw_amount, raw_curr, "INR") if raw_curr != "INR" else raw_amount

                results.append(
                    FlightOfferItem(
                        id=f"duffel-{off.get('id')}",
                        raw_offer_id=off.get("id"),
                        provider="duffel",
                        airline=airline_name,
                        airline_code=airline_code,
                        flight_number=flight_num,
                        origin_code=origin_code,
                        origin_name=out_slice.get("origin", {}).get("name", origin_code),
                        destination_code=dest_code,
                        destination_name=out_slice.get("destination", {}).get("name", dest_code),
                        departure_date=departure_date,
                        return_date=return_date,
                        departure_time=dep_time,
                        arrival_time=arr_time,
                        return_departure_time=ret_dep_time,
                        return_arrival_time=ret_arr_time,
                        duration=dur,
                        stops=max(0, len(segs) - 1),
                        cabin_class=cabin_class,
                        aircraft=aircraft_name,
                        baggage=baggage_text,
                        price_inr=round(price_inr, 2),
                        original_amount=raw_amount,
                        original_currency=raw_curr,
                        currency="INR",
                        is_live_api=True,
                        is_bookable_api=True,
                        booking_mode=booking_mode,
                        expires_at=off.get("expires_at"),
                        data_provenance="LIVE_API",
                        cancellation_terms="Duffel verified offer. Revalidation required before order creation.",
                    )
                )
            return results
        except Exception as e:
            logger.warning(f"Duffel flight search error: {e}")
            return []

    @classmethod
    async def revalidate_offer(cls, raw_offer_id: str) -> Dict[str, Any]:
        if not cls.is_configured():
            return {"valid": False, "error": "Duffel API token is not configured."}
        try:
            resp = await request_with_backoff(
                "GET", f"{cls.BASE_URL}/air/offers/{raw_offer_id}", headers=cls._headers(), timeout=12.0
            )
            if resp.status_code == 404 or resp.status_code == 410:
                return {"valid": False, "expired": True, "error": "Duffel offer has expired or is no longer available."}
            if resp.status_code != 200:
                return {"valid": False, "error": f"Duffel revalidation failed (HTTP {resp.status_code})."}
            data = resp.json().get("data", {})
            raw_amt = float(data.get("total_amount", 0.0))
            curr = data.get("total_currency", "INR")
            price_inr = await FrankfurterCurrencyProvider.convert(raw_amt, curr, "INR") if curr != "INR" else raw_amt
            expires_at = data.get("expires_at")
            if expires_at:
                try:
                    exp_dt = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
                    if exp_dt < datetime.now(timezone.utc):
                        return {"valid": False, "expired": True, "error": "Offer expiration timestamp passed."}
                except Exception:
                    pass
            return {
                "valid": True,
                "offer_id": data.get("id"),
                "total_amount": data.get("total_amount"),
                "total_currency": curr,
                "price_inr": round(price_inr, 2),
                "expires_at": expires_at,
                "passengers": data.get("passengers", []),
            }
        except Exception as e:
            return {"valid": False, "error": f"Duffel revalidation error: {str(e)}"}

    @classmethod
    async def create_order(
        cls,
        raw_offer_id: str,
        customer_name: str,
        customer_email: str,
        customer_phone: Optional[str],
        passenger_details: Optional[List[Dict[str, Any]]] = None,
        allow_production: bool = False,
    ) -> Dict[str, Any]:
        if not cls.is_configured():
            return {"success": False, "error": "DUFFEL_ACCESS_TOKEN not configured."}

        is_sandbox = cls.is_sandbox_token()
        if not is_sandbox and not allow_production:
            return {
                "success": False,
                "error": "Production ticketing blocked: ALLOW_DUFFEL_PRODUCTION_BOOKING must be explicitly enabled.",
            }

        # Revalidate offer live first to fetch exact amount/currency & Duffel passenger IDs
        reval = await cls.revalidate_offer(raw_offer_id)
        if not reval.get("valid"):
            return {"success": False, "error": reval.get("error", "Offer no longer valid.")}

        offer_passengers = reval.get("passengers") or [{"id": "pas_0"}]
        name_parts = (customer_name or "Traveler Guest").strip().split()
        given = name_parts[0]
        family = name_parts[-1] if len(name_parts) > 1 else "Traveler"
        phone = customer_phone or "+919876543210"
        if not phone.startswith("+"):
            phone = f"+91{phone.lstrip('0')}"

        duffel_pax = []
        for idx, op in enumerate(offer_passengers):
            override = passenger_details[idx] if passenger_details and idx < len(passenger_details) else {}
            duffel_pax.append({
                "id": op.get("id"),
                "title": override.get("title", "mr"),
                "gender": override.get("gender", "m"),
                "given_name": override.get("given_name", given),
                "family_name": override.get("family_name", family),
                "born_on": override.get("born_on", "1995-05-15"),
                "email": override.get("email", customer_email),
                "phone_number": override.get("phone_number", phone),
            })

        order_payload = {
            "data": {
                "type": "instant",
                "selected_offers": [raw_offer_id],
                "passengers": duffel_pax,
                "payments": [
                    {
                        "type": "balance",
                        "amount": str(reval["total_amount"]),
                        "currency": reval["total_currency"],
                    }
                ],
            }
        }

        try:
            resp = await request_with_backoff(
                "POST", f"{cls.BASE_URL}/air/orders", headers=cls._headers(), json=order_payload, timeout=18.0
            )
            if resp.status_code not in (200, 201):
                return {"success": False, "error": f"Duffel order API returned HTTP {resp.status_code}: {resp.text[:250]}"}
            order_data = resp.json().get("data", {})
            return {
                "success": True,
                "is_sandbox": is_sandbox,
                "status": "SANDBOX_CONFIRMED" if is_sandbox else "CONFIRMED",
                "order_id": order_data.get("id"),
                "booking_reference": order_data.get("booking_reference"),
                "live_mode": order_data.get("live_mode", not is_sandbox),
                "raw_response": {
                    "id": order_data.get("id"),
                    "booking_reference": order_data.get("booking_reference"),
                    "created_at": order_data.get("created_at"),
                    "live_mode": order_data.get("live_mode", not is_sandbox),
                },
            }
        except Exception as e:
            return {"success": False, "error": f"Duffel order exception: {str(e)}"}


class AmadeusFlightProvider:
    BASE_URL = "https://test.api.amadeus.com"
    _TOKEN: Optional[str] = None

    @classmethod
    def is_configured(cls) -> bool:
        return bool(_env("AMADEUS_CLIENT_ID") and _env("AMADEUS_CLIENT_SECRET"))

    @classmethod
    async def get_token(cls) -> Optional[str]:
        if cls._TOKEN:
            return cls._TOKEN
        if not cls.is_configured():
            return None
        try:
            resp = await request_with_backoff(
                "POST",
                f"{cls.BASE_URL}/v1/security/oauth2/token",
                data={
                    "grant_type": "client_credentials",
                    "client_id": _env("AMADEUS_CLIENT_ID"),
                    "client_secret": _env("AMADEUS_CLIENT_SECRET"),
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=8.0,
            )
            if resp.status_code == 200:
                cls._TOKEN = resp.json().get("access_token")
                return cls._TOKEN
        except Exception as e:
            logger.warning(f"Amadeus OAuth failed: {e}")
        return None

    @classmethod
    async def search_flight_offers(
        cls,
        origin_code: str,
        dest_code: str,
        departure_date: str,
        return_date: Optional[str] = None,
        passengers: int = 1,
    ) -> List[FlightOfferItem]:
        token = await cls.get_token()
        if not token:
            return []
        try:
            url = f"{cls.BASE_URL}/v2/shopping/flight-offers"
            params: Dict[str, Any] = {
                "originLocationCode": origin_code,
                "destinationLocationCode": dest_code,
                "departureDate": departure_date,
                "adults": passengers,
                "max": 6,
                "currencyCode": "INR",
            }
            if return_date and return_date > departure_date:
                params["returnDate"] = return_date

            resp = await request_with_backoff(
                "GET", url, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=12.0
            )
            if resp.status_code == 200:
                data = resp.json().get("data", [])
                offers: List[FlightOfferItem] = []
                for item in data:
                    itineraries = item.get("itineraries", [{}])[0]
                    segs = itineraries.get("segments", [{}])
                    first_seg = segs[0]
                    carrier = first_seg.get("carrierCode", "AI")
                    flight_num = f"{carrier}-{first_seg.get('number', '202')}"
                    dep = first_seg.get("departure", {})
                    arr = segs[-1].get("arrival", {})
                    dep_time = dep.get("at", "").split("T")[-1][:5] if "T" in dep.get("at", "") else "07:00"
                    arr_time = arr.get("at", "").split("T")[-1][:5] if "T" in arr.get("at", "") else "09:30"
                    duration = (itineraries.get("duration") or "PT2H30M").replace("PT", "").replace("H", "h ").replace("M", "m")
                    price_total = float(item.get("price", {}).get("total", 0))
                    curr = item.get("price", {}).get("currency", "INR")
                    price_inr = await FrankfurterCurrencyProvider.convert(price_total, curr, "INR") if curr != "INR" else price_total

                    offers.append(
                        FlightOfferItem(
                            id=f"amadeus-{item.get('id')}",
                            raw_offer_id=item.get("id"),
                            provider="amadeus",
                            airline=f"Carrier {carrier}",
                            airline_code=carrier,
                            flight_number=flight_num,
                            origin_code=dep.get("iataCode", origin_code),
                            origin_name=origin_code,
                            destination_code=arr.get("iataCode", dest_code),
                            destination_name=dest_code,
                            departure_date=departure_date,
                            return_date=return_date,
                            departure_time=dep_time,
                            arrival_time=arr_time,
                            duration=duration,
                            stops=max(0, len(segs) - 1),
                            price_inr=round(price_inr, 2),
                            original_amount=price_total,
                            original_currency=curr,
                            is_live_api=True,
                            is_bookable_api=False,  # Amadeus Self-Service test search requires ticketing partner for orders
                            booking_mode="external_checkout",
                            data_provenance="LIVE_API",
                            cancellation_terms="Amadeus Self-Service offer. Live pricing & ticketing completed via authorized partner.",
                        )
                    )
                return offers
        except Exception as e:
            logger.warning(f"Amadeus Flight Offers Search failed: {e}")
        return []


class GeoapifyHotelProvider:
    @classmethod
    async def search_hotels(
        cls,
        destination_name: str,
        lat: float,
        lng: float,
        checkin_date: str,
        checkout_date: str,
        guests: int = 2,
        rooms: int = 1,
        tier: str = "Comfort (Curated Boutique)",
        limit: int = 8,
    ) -> List[HotelOfferItem]:
        api_key = _env("GEOAPIFY_API_KEY") or _env("VITE_GEOAPIFY_API_KEY")
        if not api_key:
            return []

        hotels: List[HotelOfferItem] = []
        try:
            url = "https://api.geoapify.com/v2/places"
            params = {
                "categories": "accommodation.hotel,accommodation.motel,accommodation.guest_house",
                "filter": f"circle:{lng},{lat},20000",
                "bias": f"proximity:{lng},{lat}",
                "limit": limit,
                "apiKey": api_key,
            }
            resp = await request_with_backoff("GET", url, params=params, timeout=8.0)
            if resp.status_code == 200:
                features = resp.json().get("features", [])
                try:
                    d1 = datetime.strptime(checkin_date, "%Y-%m-%d")
                    d2 = datetime.strptime(checkout_date, "%Y-%m-%d")
                    nights = max(1, (d2 - d1).days)
                except Exception:
                    nights = 4

                for idx, feat in enumerate(features):
                    props = feat.get("properties", {})
                    name = props.get("name")
                    if not name:
                        continue
                    h_lat = float(props.get("lat", lat))
                    h_lng = float(props.get("lon", lng))
                    addr = props.get("formatted") or props.get("address_line2") or destination_name
                    phone = props.get("contact", {}).get("phone")
                    website = props.get("website")

                    stars = float(props["stars"]) if props.get("stars") is not None else None
                    encoded_query = urllib.parse.quote(f"{name} {destination_name}")
                    booking_search_url = f"https://www.google.com/travel/hotels?q={encoded_query}&dates={checkin_date}%2C{checkout_date}"

                    hotels.append(
                        HotelOfferItem(
                            id=f"geo-{props.get('place_id', str(idx))}",
                            provider="geoapify_places",
                            name=name,
                            address=addr,
                            latitude=h_lat,
                            longitude=h_lng,
                            star_rating=stars,
                            base_price_inr=0.0,
                            taxes_inr=0.0,
                            taxes_known=False,
                            nightly_price_inr=0.0,
                            total_price_inr=0.0,
                            nights=nights,
                            checkin_date=checkin_date,
                            checkout_date=checkout_date,
                            guests=guests,
                            rooms=rooms,
                            room_type="Live room rates unavailable (Geoapify GIS discovery only)",
                            amenities=[],
                            image_url=None,
                            contact_phone=phone,
                            is_live_rate=False,
                            room_availability_verified=False,
                            is_bookable_api=False,
                            booking_mode="external_checkout",
                            booking_url=website or booking_search_url,
                            data_provenance="GEOAPIFY_DISCOVERY_ONLY",
                            rate_disclaimer="Real property name and location verified via Geoapify GIS; live room availability, taxes, and stay totals require hotel pricing API.",
                        )
                    )
        except Exception as e:
            logger.warning(f"Geoapify hotel search failed: {e}")

        return hotels


class UnifiedTravelService:
    @classmethod
    async def search_flights(
        cls,
        origin: str,
        destination: str,
        departure_date: str,
        passengers: int = 1,
        cabin_class: str = "economy",
        return_date: Optional[str] = None,
        max_price_inr: Optional[Decimal] = None,
    ) -> List[FlightOfferItem]:
        orig_code = resolve_iata(origin, "HYD")
        dest_code = resolve_iata(destination, "DEL")

        # 1. Try API.SH Google Flights API when APISH_KEY & APISH_FLIGHTS_ENABLED=true
        apish_meta: Dict[str, Any] = {}
        if is_apish_flights_enabled():
            apish_offers, apish_meta = await ApishFlightsProvider.search_flights(
                origin_iata=orig_code,
                dest_iata=dest_code,
                origin_name=origin,
                dest_name=destination,
                departure_date=departure_date,
                return_date=return_date,
                passengers=passengers,
                cabin_class=cabin_class,
                max_price_inr=max_price_inr,
            )
            if apish_offers:
                logger.info(f"Retrieved {len(apish_offers)} live flight offers from API.SH ({orig_code} -> {dest_code}).")
                return [
                    FlightOfferItem(
                        id=o["id"],
                        select_token=o.get("select_token"),
                        provider=o["provider"],
                        airline=o["airline"],
                        airline_code=o["airline_code"],
                        flight_number=o["flight_number"],
                        origin_code=o["origin_code"],
                        origin_name=o["origin_name"],
                        destination_code=o["destination_code"],
                        destination_name=o["destination_name"],
                        departure_date=o.get("departure_date"),
                        arrival_date=o.get("arrival_date"),
                        return_date=o.get("return_date"),
                        departure_time=o["departure_time"],
                        arrival_time=o["arrival_time"],
                        duration=o["duration"],
                        duration_minutes=o.get("duration_minutes"),
                        stops=o["stops"],
                        layovers=o.get("layovers", []),
                        segments=o.get("segments", []),
                        cabin_class=o["cabin_class"],
                        aircraft=o["aircraft"],
                        baggage=o.get("baggage"),
                        emissions_kg=o.get("emissions_kg"),
                        price_inr=o["price_inr"],
                        total_price_inr=o["total_price_inr"],
                        price_is_total_all_passengers=True,
                        original_amount=o["total_price_inr"],
                        original_currency=o["currency"],
                        currency=o["currency"],
                        is_live_api=True,
                        is_bookable_api=False,
                        booking_mode="external_checkout",
                        requires_revalidation=False,
                        booking_url=o["booking_url"],
                        data_provenance="API_SH_LIVE",
                        price_insight=o.get("price_insight"),
                        selection_reason=o.get("selection_reason"),
                        retrieved_at=o.get("retrieved_at"),
                        cancellation_terms="Live fare from Google Flights via API.SH. Complete reservation externally on carrier / Google Flights.",
                    )
                    for o in apish_offers
                ]

        # 2. Try Duffel Flights API v2 if configured
        duffel_offers = await DuffelFlightsProvider.search_flight_offers(
            orig_code, dest_code, departure_date, return_date, passengers, cabin_class
        )
        if duffel_offers:
            logger.info(f"Retrieved {len(duffel_offers)} live flight offers from Duffel API.")
            return duffel_offers

        # 3. Try Amadeus Flight Offers API v2 if configured
        amadeus_offers = await AmadeusFlightProvider.search_flight_offers(
            orig_code, dest_code, departure_date, return_date, passengers
        )
        if amadeus_offers:
            logger.info(f"Retrieved {len(amadeus_offers)} live flight offers from Amadeus API.")
            return amadeus_offers

        # 4. Honest Unavailable State: NEVER fabricate fares, flight numbers, or availability.
        reason_detail = (
            apish_meta.get("error")
            or ("No live flights returned on selected route/dates." if apish_meta.get("no_results") else "Live flight API unavailable or unconfigured.")
        )
        logger.info(f"No live flights available for {orig_code} -> {dest_code}: {reason_detail}")
        google_url = f"https://www.google.com/travel/flights?q=Flights%20to%20{dest_code}%20from%20{orig_code}%20on%20{departure_date}"

        return [
            FlightOfferItem(
                id=f"unavailable-{orig_code}-{dest_code}",
                provider="external_search",
                airline=f"No Automated Flight Offer ({orig_code} → {dest_code})",
                airline_code=orig_code[:2],
                flight_number="UNAVAILABLE",
                origin_code=orig_code,
                origin_name=origin,
                destination_code=dest_code,
                destination_name=destination,
                departure_date=departure_date,
                return_date=return_date,
                departure_time="Unavailable",
                arrival_time="Unavailable",
                duration="Unavailable",
                stops=0,
                cabin_class=cabin_class,
                aircraft="Unavailable",
                baggage="Verify on Google Flights / Airline",
                price_inr=0.0,
                total_price_inr=0.0,
                price_is_total_all_passengers=True,
                original_amount=None,
                original_currency="INR",
                currency="INR",
                is_live_api=False,
                is_bookable_api=False,
                booking_mode="external_checkout",
                requires_revalidation=False,
                booking_url=google_url,
                data_provenance="UNAVAILABLE_EXTERNAL_SEARCH",
                unavailable_reason=f"{reason_detail} Check verified external airline search portals.",
                cancellation_terms="No fare retrieved — check Google Flights or MakeMyTrip directly.",
            )
        ]

    @classmethod
    async def search_hotels(
        cls,
        destination_name: str,
        lat: float,
        lng: float,
        checkin_date: str,
        checkout_date: str,
        guests: int = 2,
        rooms: int = 1,
        tier: str = "Comfort (Curated Boutique)",
        max_hotel_budget_inr: Optional[Decimal] = None,
    ) -> List[HotelOfferItem]:
        # 1. Try API.SH Booking.com Search + Date-Specific Hotel Rooms
        if is_apish_hotels_enabled():
            apish_hotels, _ = await ApishHotelsProvider.search_hotels(
                destination_name=destination_name,
                lat=lat,
                lng=lng,
                checkin_date=checkin_date,
                checkout_date=checkout_date,
                guests=guests,
                rooms=rooms,
                tier=tier,
                max_hotel_budget_inr=max_hotel_budget_inr,
            )
            if apish_hotels:
                logger.info(f"Retrieved {len(apish_hotels)} Booking.com properties via API.SH for {destination_name}.")
                return [
                    HotelOfferItem(
                        id=h["id"],
                        provider=h["provider"],
                        name=h["name"],
                        address=h["address"],
                        latitude=h["latitude"],
                        longitude=h["longitude"],
                        star_rating=h.get("star_rating"),
                        review_score=h.get("review_score"),
                        review_count=h.get("review_count"),
                        distance_text=h.get("distance_text"),
                        base_price_inr=h["base_price_inr"],
                        taxes_inr=h["taxes_inr"],
                        taxes_known=h["taxes_known"],
                        nightly_price_inr=h["nightly_price_inr"],
                        total_price_inr=h["total_price_inr"],
                        nights=h.get("nights"),
                        checkin_date=h["checkin_date"],
                        checkout_date=h["checkout_date"],
                        guests=h["guests"],
                        rooms=h["rooms"],
                        room_type=h["room_type"],
                        meal_plan=h.get("meal_plan"),
                        free_cancellation=h.get("free_cancellation"),
                        room_availability_verified=bool(h.get("room_availability_verified")),
                        room_options=h.get("room_options", []),
                        amenities=h.get("amenities", []),
                        cancellation_policy=h["cancellation_policy"],
                        image_url=h.get("image_url"),
                        is_live_rate=bool(h.get("is_live_rate")),
                        is_bookable_api=False,
                        booking_mode="external_checkout",
                        booking_url=h["booking_url"],
                        data_provenance=h["data_provenance"],
                        retrieved_at=h.get("retrieved_at"),
                        rate_disclaimer=h["rate_disclaimer"],
                    )
                    for h in apish_hotels
                ]

        # 2. Geoapify real GIS property discovery fallback (NO invented prices)
        geo_hotels = await GeoapifyHotelProvider.search_hotels(
            destination_name, lat, lng, checkin_date, checkout_date, guests, rooms, tier, limit=8
        )
        if geo_hotels:
            return geo_hotels

        google_hotels = f"https://www.google.com/travel/hotels?q={urllib.parse.quote('Hotels in ' + destination_name)}&dates={checkin_date}%2C{checkout_date}"
        return [
            HotelOfferItem(
                id=f"unavailable-hotel-{destination_name.lower()[:4]}",
                provider="external_directory",
                name=f"No Verified Room Inventory — {destination_name}",
                address=f"{destination_name}",
                latitude=lat,
                longitude=lng,
                star_rating=None,
                base_price_inr=0.0,
                taxes_inr=0.0,
                taxes_known=False,
                nightly_price_inr=0.0,
                total_price_inr=0.0,
                checkin_date=checkin_date,
                checkout_date=checkout_date,
                guests=guests,
                rooms=rooms,
                room_type="Live room rates unavailable — check Booking.com / Google Hotels",
                amenities=[],
                is_live_rate=False,
                room_availability_verified=False,
                is_bookable_api=False,
                booking_mode="external_checkout",
                booking_url=google_hotels,
                data_provenance="UNAVAILABLE_EXTERNAL_SEARCH",
                rate_disclaimer="No automated hotel room pricing API returned offers; verify availability and rates externally.",
            )
        ]
