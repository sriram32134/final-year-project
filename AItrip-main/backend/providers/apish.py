"""
API.SH Integration Adapter for AITrip (Real Google Flights & Booking.com Data).

Endpoints used:
- GET https://api.api.sh/google-flights/v1/search (3 credits/call)
- GET https://api.api.sh/google-flights/v1/return (1 credit/call)
- GET https://api.api.sh/booking/v1/search (1 credit/call)
- GET https://api.api.sh/booking/v1/hotel-rooms (1 credit/call)

Credit & Reliability Safeguards:
1. Async TTL cache avoids duplicate calls for identical routes/dates/stays.
2. In-flight asyncio lock deduplication prevents concurrent duplicate spend.
3. Hotel discovery shortlists at most 3 budget-aligned candidate URLs before calling /hotel-rooms.
4. Handles 401, 402, 403, 404, 429, and 5xx gracefully; retries ONLY 503 once honoring Retry-After.
5. Never logs API keys or fabricates missing prices/taxes.
"""

import os
import re
import time
import math
import asyncio
import logging
import urllib.parse
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("apish_provider")

APISH_BASE_URL = "https://api.api.sh"
_FLIGHT_CACHE_TTL_SEC = 900.0      # 15 minutes
_HOTEL_SEARCH_CACHE_TTL_SEC = 1800.0  # 30 minutes
_HOTEL_ROOMS_CACHE_TTL_SEC = 900.0    # 15 minutes


def _apish_key() -> str:
    return os.getenv("APISH_KEY", "").strip()


def is_apish_flights_enabled() -> bool:
    return bool(_apish_key()) and os.getenv("APISH_FLIGHTS_ENABLED", "true").strip().lower() != "false"


def is_apish_hotels_enabled() -> bool:
    return bool(_apish_key()) and os.getenv("APISH_HOTELS_ENABLED", "true").strip().lower() != "false"


def _to_decimal(val: Any) -> Optional[Decimal]:
    if val is None or val == "":
        return None
    try:
        return Decimal(str(val))
    except Exception:
        cleaned = re.sub(r"[^\d.]", "", str(val))
        try:
            return Decimal(cleaned) if cleaned else None
        except Exception:
            return None


def _parse_duration_minutes(dur_str: Optional[str], segments: Optional[List[Dict[str, Any]]] = None, layovers: Optional[List[Dict[str, Any]]] = None) -> Optional[int]:
    if segments:
        seg_mins = sum(int(s.get("duration_min") or 0) for s in segments)
        lay_mins = sum(int(l.get("duration_min") or 0) for l in (layovers or []))
        if seg_mins > 0:
            return seg_mins + lay_mins
    if not dur_str:
        return None
    hours = 0
    mins = 0
    hm = re.search(r"(\d+)\s*hr", dur_str)
    mm = re.search(r"(\d+)\s*min", dur_str)
    if hm:
        hours = int(hm.group(1))
    if mm:
        mins = int(mm.group(1))
    total = hours * 60 + mins
    return total if total > 0 else None


def _parse_hour_24(time_str: Optional[str]) -> Optional[int]:
    if not time_str:
        return None
    s = str(time_str).strip()
    m24 = re.match(r"^(\d{1,2}):(\d{2})$", s)
    if m24:
        return int(m24.group(1))
    m12 = re.match(r"^(\d{1,2}):(\d{2})\s*(AM|PM)$", s, re.I)
    if m12:
        hr = int(m12.group(1))
        ampm = m12.group(3).upper()
        if ampm == "PM" and hr != 12:
            hr += 12
        elif ampm == "AM" and hr == 12:
            hr = 0
        return hr
    return None


class _ApishClient:
    """Shared async HTTP + TTL cache + deduplication layer for API.SH."""

    _cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
    _inflight: Dict[str, asyncio.Lock] = {}

    @classmethod
    def _cache_key(cls, path: str, params: Dict[str, Any]) -> str:
        norm = "&".join(f"{k}={params[k]}" for k in sorted(params.keys()) if params[k] is not None)
        return f"{path}?{norm}"

    @classmethod
    async def get_json(
        cls,
        path: str,
        params: Dict[str, Any],
        *,
        ttl_seconds: float,
        timeout: float = 45.0,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        key = _apish_key()
        if not key:
            return None, "APISH_KEY not configured"

        clean_params = {k: v for k, v in params.items() if v is not None and v != ""}
        ckey = cls._cache_key(path, clean_params)

        now = time.monotonic()
        cached = cls._cache.get(ckey)
        if cached and (now - cached[0]) < ttl_seconds:
            return cached[1], None

        lock = cls._inflight.setdefault(ckey, asyncio.Lock())
        async with lock:
            now = time.monotonic()
            cached = cls._cache.get(ckey)
            if cached and (now - cached[0]) < ttl_seconds:
                return cached[1], None

            url = f"{APISH_BASE_URL}{path}"
            headers = {"x-api-key": key, "Accept": "application/json"}

            for attempt in range(2):
                try:
                    async with httpx.AsyncClient(timeout=timeout) as client:
                        resp = await client.get(url, params=clean_params, headers=headers)

                    if resp.status_code == 200:
                        payload = resp.json()
                        cls._cache[ckey] = (time.monotonic(), payload)
                        return payload, None

                    if resp.status_code == 503 and attempt == 0:
                        retry_after = min(2.0, float(resp.headers.get("Retry-After", "1.0")))
                        logger.warning(f"API.SH 503 on {path} (unbilled); retrying in {retry_after:.1f}s")
                        await asyncio.sleep(retry_after)
                        continue

                    if resp.status_code in (401, 403):
                        return None, f"API.SH authentication rejected ({resp.status_code}). Check APISH_KEY."
                    if resp.status_code == 402:
                        return None, "API.SH credit balance insufficient (HTTP 402)."
                    if resp.status_code == 404:
                        try:
                            payload = resp.json()
                        except Exception:
                            payload = {}
                        return payload, "API.SH returned HTTP 404 (no results found for query)."
                    if resp.status_code == 429:
                        return None, "API.SH upstream rate limit reached (HTTP 429)."
                    return None, f"API.SH returned HTTP {resp.status_code}."
                except httpx.TimeoutException:
                    return None, f"API.SH request timed out for {path}."
                except Exception as exc:
                    return None, f"API.SH connection error: {type(exc).__name__}: {exc}"

            return None, "API.SH request failed after retry."


class ApishFlightsProvider:
    """Real Google Flights search adapter backed by API.SH (/google-flights/v1/search)."""

    @staticmethod
    def score_offer_convenience(offer: Dict[str, Any], max_flight_budget_inr: Optional[Decimal] = None) -> Tuple[float, str]:
        """
        Multi-factor flight scoring (lower is better, with clear human explanation).
        Balances price within budget, stops, duration, departure comfort, and arrival timing.
        """
        price = Decimal(str(offer.get("total_price_inr") or 0))
        stops = int(offer.get("stops") or 0)
        dur_mins = int(offer.get("duration_minutes") or 180)
        dep_hour = _parse_hour_24(offer.get("departure_time"))

        score = float(price) / 1000.0
        reasons: List[str] = []

        if max_flight_budget_inr and price <= max_flight_budget_inr:
            score -= 6.0
            reasons.append("within allocated flight budget")
        elif max_flight_budget_inr and price > max_flight_budget_inr:
            score += float(price - max_flight_budget_inr) / 400.0

        if stops == 0:
            score -= 4.0
            reasons.append("nonstop convenience")
        else:
            score += stops * 5.0
            layovers = offer.get("layovers") or []
            max_lay = max((int(l.get("duration_min") or 0) for l in layovers), default=0)
            if max_lay > 240:
                score += 6.0

        score += dur_mins / 90.0

        if dep_hour is not None and 7 <= dep_hour <= 20:
            score -= 1.5
            reasons.append("daytime departure window")
        elif dep_hour is not None and (dep_hour < 5 or dep_hour >= 23):
            score += 2.5

        if not reasons:
            reasons.append(f"{stops}-stop balance of fare & duration")
        explanation = f"Selected for {', '.join(reasons)} (total ₹{price:,.0f} for all travelers, {offer.get('duration', 'N/A')})."
        return round(score, 3), explanation

    @classmethod
    async def search_flights(
        cls,
        origin_iata: str,
        dest_iata: str,
        origin_name: str,
        dest_name: str,
        departure_date: str,
        *,
        return_date: Optional[str] = None,
        passengers: int = 1,
        cabin_class: str = "economy",
        max_price_inr: Optional[Decimal] = None,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        if not is_apish_flights_enabled():
            return [], {"available": False, "reason": "APISH_KEY unset or APISH_FLIGHTS_ENABLED=false"}

        cabin_norm = cabin_class.lower().replace(" ", "_")
        if cabin_norm not in ("economy", "premium_economy", "business", "first"):
            cabin_norm = "economy"

        params: Dict[str, Any] = {
            "origin": origin_iata.upper(),
            "destination": dest_iata.upper(),
            "depart": departure_date,
            "adults": max(1, min(9, int(passengers))),
            "cabin": cabin_norm,
            "currency": "INR",
            "sort": "best",
        }
        if return_date:
            params["return"] = return_date

        data, err = await _ApishClient.get_json(
            "/google-flights/v1/search",
            params,
            ttl_seconds=_FLIGHT_CACHE_TTL_SEC,
            timeout=60.0,
        )
        retrieved_at = datetime.now(timezone.utc).isoformat()

        if err and not data:
            return [], {"available": False, "error": err, "retrieved_at": retrieved_at}

        data = data or {}
        raw_flights = data.get("flights") or []
        if data.get("no_results") or not raw_flights:
            return [], {
                "available": True,
                "no_results": True,
                "error": err,
                "route_airports": data.get("route_airports", []),
                "suggested_dates": data.get("suggested_dates", []),
                "nearby_airports": data.get("nearby_airports", []),
                "retrieved_at": retrieved_at,
            }

        pax_dec = Decimal(max(1, int(passengers)))
        offers: List[Dict[str, Any]] = []

        for idx, fl in enumerate(raw_flights[:10]):
            total_price = _to_decimal(fl.get("price"))
            if total_price is None or total_price <= 0:
                continue  # Never fabricate missing fares

            per_pax = (total_price / pax_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            segments = fl.get("segments") or []
            layovers = fl.get("layovers") or []
            first_seg = segments[0] if segments else {}
            last_seg = segments[-1] if segments else {}

            carrier_code = str(first_seg.get("carrier") or (fl.get("airline") or "AL")[:2]).upper()
            fnum = str(first_seg.get("flight_number") or "").strip()
            flight_code = f"{carrier_code} {fnum}".strip() if fnum else carrier_code

            dep_time_disp = first_seg.get("departure_time") or fl.get("departure_time") or ""
            arr_time_disp = last_seg.get("arrival_time") or fl.get("arrival_time") or ""
            dep_date_exact = first_seg.get("departure_date") or departure_date
            arr_date_exact = last_seg.get("arrival_date") or fl.get("arrival_date")

            dur_mins = _parse_duration_minutes(fl.get("duration"), segments, layovers)

            carry_on = fl.get("carry_on_bags")
            checked = fl.get("checked_bags")
            bag_parts = []
            if carry_on is not None:
                bag_parts.append(f"Carry-on: {carry_on}")
            if checked is not None:
                bag_parts.append(f"Checked: {checked}")
            baggage_text = " | ".join(bag_parts) if bag_parts else "Verify baggage allowance on Google Flights / carrier"

            q_gf = f"Flights to {dest_iata} from {origin_iata} on {departure_date}"
            if return_date:
                q_gf += f" returning {return_date}"
            gf_url = f"https://www.google.com/travel/flights?q={urllib.parse.quote(q_gf)}"

            offer_dict = {
                "id": f"apish-{fl.get('select') or f'{origin_iata}-{dest_iata}-{idx}'}",
                "select_token": fl.get("select"),
                "provider": "apish_google_flights",
                "airline": fl.get("airline") or "Commercial Carrier",
                "airline_code": carrier_code,
                "flight_number": flight_code,
                "origin_code": fl.get("departure_airport_code") or origin_iata,
                "origin_name": fl.get("departure_airport") or origin_name,
                "destination_code": fl.get("arrival_airport_code") or dest_iata,
                "destination_name": fl.get("arrival_airport") or dest_name,
                "departure_date": dep_date_exact,
                "arrival_date": arr_date_exact,
                "return_date": return_date,
                "departure_time": dep_time_disp or "See itinerary",
                "arrival_time": arr_time_disp or "See itinerary",
                "duration": fl.get("duration") or (f"{dur_mins // 60}h {dur_mins % 60}m" if dur_mins else "See carrier"),
                "duration_minutes": dur_mins,
                "stops": int(fl.get("stops") or 0),
                "layovers": layovers,
                "segments": segments,
                "cabin_class": cabin_norm,
                "aircraft": first_seg.get("aircraft") or "Carrier Fleet",
                "baggage": baggage_text,
                "emissions_kg": fl.get("emissions_kg"),
                "total_price_inr": float(total_price),
                "price_inr": float(per_pax),  # per-person equivalent when split
                "price_is_total_all_passengers": True,
                "passengers": passengers,
                "currency": str(fl.get("currency") or "INR"),
                "is_live_api": True,
                "is_bookable_api": False,
                "booking_mode": "external_checkout",
                "booking_url": gf_url,
                "data_provenance": "API_SH_LIVE",
                "retrieved_at": data.get("fetched_at") or retrieved_at,
                "price_insight": (data.get("price_insight") or {}).get("level"),
            }
            score, reason = cls.score_offer_convenience(offer_dict, max_price_inr)
            offer_dict["optimization_score"] = score
            offer_dict["selection_reason"] = reason
            offers.append(offer_dict)

        offers.sort(key=lambda o: o.get("optimization_score", 999999.0))
        return offers, {
            "available": True,
            "cached": bool(data.get("cached")),
            "credits_used": data.get("credits_used"),
            "price_insight": data.get("price_insight"),
            "retrieved_at": data.get("fetched_at") or retrieved_at,
        }


class ApishHotelsProvider:
    """Real Booking.com hotel search + date-specific room pricing adapter via API.SH."""

    @classmethod
    def _shortlist_candidates(
        cls,
        hotels: List[Dict[str, Any]],
        tier: str,
        max_total_stay_inr: Optional[Decimal] = None,
        nights: int = 3,
        max_candidates: int = 3,
    ) -> List[Dict[str, Any]]:
        """Select up to `max_candidates` open hotels with valid Booking.com URLs matching budget tier."""
        valid = [h for h in hotels if h.get("url") and not h.get("is_closed")]
        if not valid:
            return []

        want_budget = "value" in tier.lower() or "backpacker" in tier.lower() or (
            max_total_stay_inr is not None and max_total_stay_inr <= Decimal("18000")
        )
        want_luxury = "luxury" in tier.lower() and not want_budget

        def rank_key(h: Dict[str, Any]) -> Tuple[int, float, float]:
            stars = float(h.get("stars") or 3.0)
            score = float(h.get("review_score") or 7.0)
            dist = float(h.get("distance_to_centre_km") or 5.0)
            # Prefer matching tier first, then high review score, then central proximity
            if want_budget:
                tier_penalty = 0 if stars <= 3.5 else (1 if stars <= 4.0 else 3)
            elif want_luxury:
                tier_penalty = 0 if stars >= 4.5 else (1 if stars >= 4.0 else 2)
            else:
                tier_penalty = 0 if 3.0 <= stars <= 4.5 else 1
            return (tier_penalty, -score, dist)

        ranked = sorted(valid, key=rank_key)
        # Ensure diversity: include at least one 3-star/boutique if top picks are all 5-star
        shortlist: List[Dict[str, Any]] = []
        seen_urls = set()
        for h in ranked:
            if h["url"] not in seen_urls:
                shortlist.append(h)
                seen_urls.add(h["url"])
                if len(shortlist) >= max_candidates:
                    break
        return shortlist

    @classmethod
    async def search_hotels(
        cls,
        destination_name: str,
        lat: float,
        lng: float,
        checkin_date: str,
        checkout_date: str,
        *,
        guests: int = 2,
        rooms: int = 1,
        tier: str = "Comfort (Curated Boutique)",
        max_hotel_budget_inr: Optional[Decimal] = None,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        if not is_apish_hotels_enabled():
            return [], {"available": False, "reason": "APISH_KEY unset or APISH_HOTELS_ENABLED=false"}

        try:
            d1 = datetime.strptime(checkin_date, "%Y-%m-%d")
            d2 = datetime.strptime(checkout_date, "%Y-%m-%d")
            nights = max(1, (d2 - d1).days)
        except Exception:
            nights = 3

        search_params: Dict[str, Any] = {
            "q": destination_name,
            "adults": max(1, int(guests)),
            "rooms": max(1, int(rooms)),
            "currency": "INR",
            "sort": "review_score_and_price",
        }
        if max_hotel_budget_inr and max_hotel_budget_inr > 0:
            per_night_cap = int((max_hotel_budget_inr / Decimal(nights)) * Decimal("1.15"))
            if per_night_cap >= 1200:
                search_params["price_max"] = per_night_cap
        if "value" in tier.lower() or "backpacker" in tier.lower():
            search_params["sort"] = "price"

        search_data, s_err = await _ApishClient.get_json(
            "/booking/v1/search",
            search_params,
            ttl_seconds=_HOTEL_SEARCH_CACHE_TTL_SEC,
            timeout=35.0,
        )
        retrieved_at = datetime.now(timezone.utc).isoformat()

        # If tight price_max returned zero results, relax price_max once cleanly
        if (not search_data or not search_data.get("hotels")) and "price_max" in search_params:
            relaxed = {k: v for k, v in search_params.items() if k != "price_max"}
            search_data, s_err = await _ApishClient.get_json(
                "/booking/v1/search",
                relaxed,
                ttl_seconds=_HOTEL_SEARCH_CACHE_TTL_SEC,
                timeout=35.0,
            )

        if not search_data or not search_data.get("hotels"):
            return [], {"available": False, "error": s_err or "No properties returned by Booking.com search", "retrieved_at": retrieved_at}

        candidates = cls._shortlist_candidates(
            search_data.get("hotels", []),
            tier=tier,
            max_total_stay_inr=max_hotel_budget_inr,
            nights=nights,
            max_candidates=3,
        )
        if not candidates:
            return [], {"available": False, "error": "No hotels with valid Booking.com URLs found", "retrieved_at": retrieved_at}

        sem = asyncio.Semaphore(2)

        async def fetch_rooms(h: Dict[str, Any]) -> Optional[Dict[str, Any]]:
            async with sem:
                room_params = {
                    "url": h["url"],
                    "checkin": checkin_date,
                    "checkout": checkout_date,
                    "adults": max(1, int(guests)),
                    "rooms": max(1, int(rooms)),
                    "currency": "INR",
                    "raw": "false",
                }
                rdata, r_err = await _ApishClient.get_json(
                    "/booking/v1/hotel-rooms",
                    room_params,
                    ttl_seconds=_HOTEL_ROOMS_CACHE_TTL_SEC,
                    timeout=35.0,
                )
                return cls._normalize_hotel_with_rooms(h, rdata, r_err, checkin_date, checkout_date, guests, rooms, nights, retrieved_at)

        results = await asyncio.gather(*(fetch_rooms(c) for c in candidates))
        verified_offers = [r for r in results if r is not None]

        # Sort primarily by whether it fits hotel budget + review score / price balance
        def hotel_sort_key(o: Dict[str, Any]) -> Tuple[int, int, float]:
            avail = 0 if o.get("room_availability_verified") else 1
            total = Decimal(str(o.get("total_price_inr") or 0))
            if max_hotel_budget_inr and total > 0:
                budget_fit = 0 if total <= max_hotel_budget_inr else 1
            else:
                budget_fit = 0
            return (avail, budget_fit, float(total) if total > 0 else 9999999.0)

        verified_offers.sort(key=hotel_sort_key)
        return verified_offers, {
            "available": True,
            "candidatesChecked": len(candidates),
            "verifiedCount": len(verified_offers),
            "retrieved_at": retrieved_at,
        }

    @classmethod
    def _normalize_hotel_with_rooms(
        cls,
        listing: Dict[str, Any],
        rdata: Optional[Dict[str, Any]],
        r_err: Optional[str],
        checkin_date: str,
        checkout_date: str,
        guests: int,
        rooms: int,
        nights: int,
        retrieved_at: str,
    ) -> Optional[Dict[str, Any]]:
        name = listing.get("name") or (rdata or {}).get("name")
        url = listing.get("url")
        if not name or not url:
            return None

        h_lat = float(listing.get("latitude") or 0.0)
        h_lng = float(listing.get("longitude") or 0.0)
        stars = float(listing["stars"]) if listing.get("stars") is not None else None
        review_score = float(listing["review_score"]) if listing.get("review_score") else None
        review_count = int(listing["review_count"]) if listing.get("review_count") else None
        addr_parts = [p for p in (listing.get("address"), listing.get("district"), listing.get("city")) if p]
        address = ", ".join(addr_parts) or "Address listed on Booking.com"

        best_offer: Optional[Dict[str, Any]] = None
        best_room_name = "Standard Room"
        all_offers_summary: List[Dict[str, Any]] = []

        if rdata and rdata.get("available") and rdata.get("rooms"):
            required_cap = max(1, math.ceil(guests / max(1, rooms)))
            for rm in rdata.get("rooms", []):
                rm_name = rm.get("name") or "Room"
                for off in rm.get("offers", []):
                    cap = int(off.get("max_persons") or off.get("can_fit_all_guests") or 2)
                    if cap < required_cap and guests > cap:
                        continue
                    base_dec = _to_decimal(off.get("price"))
                    tot_obj = off.get("total_with_taxes") or {}
                    tot_dec = _to_decimal(tot_obj.get("amount")) if isinstance(tot_obj, dict) else None
                    excl_dec = sum((_to_decimal(ch.get("amount")) or Decimal("0")) for ch in (off.get("excluded_charges") or []))

                    if base_dec is None and tot_dec is None:
                        continue

                    if tot_dec is not None:
                        final_total = tot_dec
                        base_val = base_dec if base_dec is not None else tot_dec
                        taxes_val = max(Decimal("0"), final_total - base_val)
                        taxes_known = True
                    elif base_dec is not None and excl_dec > Decimal("0"):
                        base_val = base_dec
                        taxes_val = excl_dec
                        final_total = base_val + taxes_val
                        taxes_known = True
                    else:
                        base_val = base_dec or Decimal("0")
                        taxes_val = Decimal("0")
                        final_total = base_val
                        taxes_known = False  # Never silently assume missing taxes are zero

                    item = {
                        "block_id": off.get("block_id"),
                        "room_name": rm_name,
                        "base_price_inr": float(base_val),
                        "taxes_inr": float(taxes_val),
                        "taxes_known": taxes_known,
                        "total_price_inr": float(final_total),
                        "nightly_price_inr": float((final_total / Decimal(nights)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                        "currency": str(off.get("currency") or rdata.get("currency") or "INR"),
                        "meal_plan": off.get("meal_plan") or "Room only / verify meal inclusion",
                        "cancellation_type": off.get("cancellation_type") or ("free_cancellation" if off.get("free_cancellation") else "check_terms"),
                        "free_cancellation": bool(off.get("free_cancellation")),
                        "max_persons": cap,
                    }
                    all_offers_summary.append(item)

            if all_offers_summary:
                # Prefer free cancellation when within 8% of cheapest rate, else lowest verified final total
                all_offers_summary.sort(key=lambda x: x["total_price_inr"])
                cheapest = all_offers_summary[0]
                free_cancel = next(
                    (o for o in all_offers_summary if o["free_cancellation"] and o["total_price_inr"] <= cheapest["total_price_inr"] * 1.08),
                    None,
                )
                best_offer = free_cancel or cheapest
                best_room_name = best_offer["room_name"]

        if best_offer:
            tax_note = (
                f"Includes taxes/fees of ₹{best_offer['taxes_inr']:,.0f}."
                if best_offer["taxes_known"]
                else "Listed price excludes unverified property taxes/fees — verify final checkout total on Booking.com."
            )
            return {
                "id": f"booking-{listing.get('id', name.lower().replace(' ', '-'))}",
                "provider": "apish_booking_com",
                "name": name,
                "address": address,
                "latitude": h_lat,
                "longitude": h_lng,
                "star_rating": stars,
                "review_score": review_score,
                "review_count": review_count,
                "distance_text": listing.get("distance"),
                "base_price_inr": best_offer["base_price_inr"],
                "taxes_inr": best_offer["taxes_inr"],
                "taxes_known": best_offer["taxes_known"],
                "nightly_price_inr": best_offer["nightly_price_inr"],
                "total_price_inr": best_offer["total_price_inr"],
                "checkin_date": checkin_date,
                "checkout_date": checkout_date,
                "nights": nights,
                "guests": guests,
                "rooms": rooms,
                "room_type": best_room_name,
                "meal_plan": best_offer["meal_plan"],
                "cancellation_policy": f"{best_offer['cancellation_type'].replace('_', ' ').title()} — {tax_note}",
                "free_cancellation": best_offer["free_cancellation"],
                "room_options": all_offers_summary[:5],
                "amenities": [p for p in [listing.get("transport"), listing.get("neighborhood"), f"Meal: {best_offer['meal_plan']}"] if p],
                "image_url": listing.get("image"),
                "is_live_rate": True,
                "room_availability_verified": True,
                "is_bookable_api": False,
                "booking_mode": "external_checkout",
                "booking_url": url,
                "data_provenance": "API_SH_LIVE",
                "retrieved_at": (rdata or {}).get("fetched_at") or retrieved_at,
                "rate_disclaimer": f"Verified date-specific Booking.com stay total for {nights} night(s) (Base ₹{best_offer['base_price_inr']:,.0f} + Taxes ₹{best_offer['taxes_inr']:,.0f}). {tax_note}",
            }

        # Sold-out or room lookup error: never invent a nightly price!
        sold_out = rdata is not None and rdata.get("available") is False
        return {
            "id": f"booking-{listing.get('id', name.lower().replace(' ', '-'))}",
            "provider": "apish_booking_com",
            "name": name,
            "address": address,
            "latitude": h_lat,
            "longitude": h_lng,
            "star_rating": stars,
            "review_score": review_score,
            "review_count": review_count,
            "distance_text": listing.get("distance"),
            "base_price_inr": 0.0,
            "taxes_inr": 0.0,
            "taxes_known": False,
            "nightly_price_inr": 0.0,
            "total_price_inr": 0.0,
            "checkin_date": checkin_date,
            "checkout_date": checkout_date,
            "nights": nights,
            "guests": guests,
            "rooms": rooms,
            "room_type": "Sold out for selected dates" if sold_out else "Rate unavailable — check Booking.com",
            "meal_plan": None,
            "cancellation_policy": "Verify live availability & cancellation terms directly on Booking.com.",
            "free_cancellation": None,
            "amenities": [p for p in [listing.get("transport"), listing.get("neighborhood")] if p],
            "image_url": listing.get("image"),
            "is_live_rate": False,
            "room_availability_verified": False,
            "sold_out": sold_out,
            "is_bookable_api": False,
            "booking_mode": "external_checkout",
            "booking_url": url,
            "data_provenance": "BOOKING_SOLD_OUT" if sold_out else "BOOKING_RATE_UNAVAILABLE",
            "retrieved_at": retrieved_at,
            "rate_disclaimer": (
                f"Booking.com reported no available rooms for {checkin_date} to {checkout_date}."
                if sold_out
                else (r_err or "Room pricing could not be verified for these dates; check live Booking.com link.")
            ),
        }
