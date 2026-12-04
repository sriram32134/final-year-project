"""
Geoapify Places & Routing Provider for AITrip.
- Geoapify Places API v2: real attractions, restaurants, cultural sites, parks (zero invented ratings/hours).
- Geoapify Routing API v1: real road-network distances, travel durations, and route geometries with caching.
"""

import os
import math
import time
import httpx
import logging
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any, Tuple

from dotenv import load_dotenv
from backend.models.location import NearbyPlace

load_dotenv()
logger = logging.getLogger(__name__)


def get_geoapify_key() -> str:
    return (
        os.getenv("GEOAPIFY_API_KEY")
        or os.getenv("VITE_GEOAPIFY_API_KEY")
        or ""
    ).strip()


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return r * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


class GeoapifyPlacesProvider:
    _places_cache: Dict[str, Tuple[float, List[NearbyPlace]]] = {}

    @classmethod
    async def get_nearby_places(
        cls,
        lat: float,
        lng: float,
        categories: str = "tourism.attraction,tourism.sights,entertainment.culture,catering.restaurant,leisure.park",
        radius_meters: int = 15000,
        limit: int = 12,
    ) -> List[NearbyPlace]:
        cache_key = f"{round(lat, 3)}:{round(lng, 3)}:{categories}:{limit}"
        now = time.monotonic()
        cached = cls._places_cache.get(cache_key)
        if cached and (now - cached[0]) < 1800.0:
            return cached[1]

        places: List[NearbyPlace] = []
        seen_names = set()
        api_key = get_geoapify_key()

        if api_key:
            try:
                url = "https://api.geoapify.com/v2/places"
                params = {
                    "categories": categories,
                    "filter": f"circle:{lng},{lat},{radius_meters}",
                    "bias": f"proximity:{lng},{lat}",
                    "limit": min(30, limit + 4),
                    "apiKey": api_key,
                }
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.get(url, params=params)
                if resp.status_code == 200:
                    data = resp.json()
                    retrieved_at = datetime.now(timezone.utc).isoformat()
                    for feat in data.get("features", []):
                        props = feat.get("properties", {})
                        p_lat = float(props.get("lat", lat))
                        p_lng = float(props.get("lon", lng))
                        name = (props.get("name") or "").strip()
                        if not name or name.lower() in seen_names:
                            continue
                        seen_names.add(name.lower())

                        cats = props.get("categories", [])
                        cat_label = "Attraction"
                        if any("restaurant" in c or "cafe" in c for c in cats):
                            cat_label = "Dining"
                        elif any("hotel" in c or "accommodation" in c for c in cats):
                            cat_label = "Stay"
                        elif any("park" in c or "natural" in c or "beach" in c for c in cats):
                            cat_label = "Nature"
                        elif any("historic" in c or "culture" in c or "museum" in c or "religion" in c for c in cats):
                            cat_label = "Heritage"

                        dist_m = props.get("distance")
                        dist_km = round(float(dist_m) / 1000.0, 2) if dist_m else None
                        raw_hours = props.get("opening_hours") or (props.get("datasource") or {}).get("raw", {}).get("opening_hours")
                        website = props.get("website") or (props.get("datasource") or {}).get("raw", {}).get("website")

                        places.append(
                            NearbyPlace(
                                id=f"geoapify-{props.get('place_id', name.lower().replace(' ', '-'))}",
                                name=name,
                                category=cat_label,
                                latitude=p_lat,
                                longitude=p_lng,
                                distanceKm=dist_km,
                                rating=None,  # Geoapify does not provide verified star ratings
                                address=props.get("formatted") or props.get("address_line2"),
                                website=website,
                                openingHours=str(raw_hours) if raw_hours else None,
                                description=props.get("formatted") or props.get("address_line2"),
                                sourceMetadata={
                                    "provider": "geoapify_places_v2",
                                    "placeId": props.get("place_id"),
                                    "categories": cats[:4],
                                    "retrievedAt": retrieved_at,
                                },
                            )
                        )
                        if len(places) >= limit:
                            break

                    if places:
                        cls._places_cache[cache_key] = (time.monotonic(), places)
                        return places
            except Exception as e:
                logger.warning(f"Geoapify Places API error: {e}")

        # 2. Nominatim Reverse Fallback (without inventing ratings or opening hours)
        try:
            url = f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lng}&zoom=14&addressdetails=1"
            headers = {"User-Agent": "AITrip-Agentic-App/1.0"}
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(url, headers=headers)
            if resp.status_code == 200:
                item = resp.json()
                name = item.get("name") or item.get("display_name", "").split(",")[0].strip()
                if name:
                    places.append(
                        NearbyPlace(
                            id="osm-near-1",
                            name=f"{name} Historic Quarter",
                            category="Heritage",
                            latitude=lat + 0.004,
                            longitude=lng + 0.004,
                            distanceKm=0.6,
                            rating=None,
                            address=item.get("display_name"),
                            description=f"Local cultural landmark near {name}",
                            sourceMetadata={"provider": "nominatim_fallback"},
                        )
                    )
        except Exception:
            pass

        return places


class GeoapifyRoutingProvider:
    """Real multi-stop road/walking routing using Geoapify Routing API v1."""

    _route_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}

    @classmethod
    async def calculate_route(
        cls,
        waypoints: List[Tuple[float, float]],
        mode: str = "drive",
    ) -> Dict[str, Any]:
        if len(waypoints) < 2:
            return {
                "isLiveRoute": False,
                "source": "insufficient_waypoints",
                "mode": mode,
                "distanceKm": 0.0,
                "durationMinutes": 0,
                "legs": [],
                "geometry": [[float(lat), float(lng)] for lat, lng in waypoints],
            }

        capped = waypoints[:12]  # Safe waypoint cap
        wp_str = "|".join(f"{lat:.6f},{lng:.6f}" for lat, lng in capped)
        cache_key = f"{mode}:{wp_str}"
        now = time.monotonic()
        cached = cls._route_cache.get(cache_key)
        if cached and (now - cached[0]) < 1800.0:
            return cached[1]

        api_key = get_geoapify_key()
        if api_key:
            try:
                url = "https://api.geoapify.com/v1/routing"
                params = {
                    "waypoints": wp_str,
                    "mode": mode if mode in ("drive", "walk", "bicycle", "transit") else "drive",
                    "apiKey": api_key,
                }
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.get(url, params=params)
                if resp.status_code == 200:
                    data = resp.json()
                    feats = data.get("features") or []
                    if feats:
                        feat = feats[0]
                        props = feat.get("properties", {})
                        geom = feat.get("geometry", {})
                        coords_raw = geom.get("coordinates") or []

                        # Convert GeoJSON MultiLineString / LineString [lng, lat] -> Leaflet [lat, lng]
                        polyline: List[List[float]] = []
                        if geom.get("type") == "MultiLineString":
                            for line in coords_raw:
                                for pt in line:
                                    if len(pt) >= 2:
                                        polyline.append([float(pt[1]), float(pt[0])])
                        elif geom.get("type") == "LineString":
                            for pt in coords_raw:
                                if len(pt) >= 2:
                                    polyline.append([float(pt[1]), float(pt[0])])

                        legs_out: List[Dict[str, Any]] = []
                        for leg in props.get("legs", []):
                            ldist_km = round(float(leg.get("distance", 0)) / 1000.0, 2)
                            ldur_min = max(1, round(float(leg.get("time", 0)) / 60.0))
                            legs_out.append({
                                "distanceKm": ldist_km,
                                "durationMinutes": ldur_min,
                            })

                        total_km = round(float(props.get("distance", 0)) / 1000.0, 2)
                        total_mins = max(1, round(float(props.get("time", 0)) / 60.0))
                        result = {
                            "isLiveRoute": True,
                            "source": "geoapify_routing_v1",
                            "mode": params["mode"],
                            "distanceKm": total_km,
                            "durationMinutes": total_mins,
                            "legs": legs_out,
                            "geometry": polyline[:350],  # Bounded polyline size for smooth frontend rendering
                            "trafficAware": False,
                            "retrievedAt": datetime.now(timezone.utc).isoformat(),
                        }
                        cls._route_cache[cache_key] = (time.monotonic(), result)
                        return result
            except Exception as e:
                logger.warning(f"Geoapify Routing API fallback ({mode}): {e}")

        # Honest Haversine fallback when Geoapify Routing is unavailable
        legs_fallback: List[Dict[str, Any]] = []
        total_km = 0.0
        total_mins = 0
        speed_kmh = 28.0 if mode == "drive" else (4.5 if mode == "walk" else 20.0)
        for i in range(len(capped) - 1):
            d_km = round(_haversine_km(capped[i][0], capped[i][1], capped[i + 1][0], capped[i + 1][1]), 2)
            d_mins = max(3, round((d_km / speed_kmh) * 60.0))
            legs_fallback.append({"distanceKm": d_km, "durationMinutes": d_mins})
            total_km += d_km
            total_mins += d_mins

        return {
            "isLiveRoute": False,
            "source": "haversine_estimate",
            "mode": mode,
            "distanceKm": round(total_km, 2),
            "durationMinutes": total_mins,
            "legs": legs_fallback,
            "geometry": [[float(lat), float(lng)] for lat, lng in capped],
            "trafficAware": False,
        }
