import os
import sys
import asyncio
import logging
from contextlib import asynccontextmanager

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from typing import Optional
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

from backend.database import init_db
from backend.routers import locations, places, trips, preferences, images, booking
from backend.providers.apish import is_apish_flights_enabled, is_apish_hotels_enabled
from backend.providers.geoapify import GeoapifyPlacesProvider, GeoapifyRoutingProvider
from backend.providers.open_meteo import OpenMeteoWeatherProvider
from backend.providers.travel_provider import UnifiedTravelService

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize database tables on startup
    try:
        init_db()
        logger.info("Database initialized successfully on startup.")
    except Exception as e:
        logger.warning(f"Database initialization warning: {e}")
    yield

app = FastAPI(
    title="AITrip Agentic AI Travel Planner API",
    description="Production-grade FastAPI backend for Location Resolution, LangGraph Multi-Agent Orchestration, and Dynamic Itinerary Synthesis.",
    version="2.0.0",
    lifespan=lifespan,
)

# CORS configuration for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "*",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount Routers
app.include_router(locations.router)
app.include_router(places.router)
app.include_router(trips.router)
app.include_router(preferences.router)
app.include_router(images.router)
app.include_router(booking.router)

@app.get("/")
async def root():
    return {
        "status": "online",
        "service": "AITrip Agentic AI Travel Planner API",
        "version": "2.0.0",
        "docs": "/docs",
    }

@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "database": "active",
        "geocoder": "maptiler",
        "places": "geoapify",
        "routing": "geoapify",
        "flights": "apish" if is_apish_flights_enabled() else "external_search",
        "hotels": "apish_booking" if is_apish_hotels_enabled() else "geoapify_discovery",
        "research": "tavily",
        "weather": "open-meteo",
        "currency": "frankfurter",
        "llm": "groq",
        "agents": [
            "Supervisor", "Planner", "Research", "Weather",
            "Transport", "Hotel", "Experiences", "RouteOptimizer", "Safety",
            "Budget", "ConflictDetector", "Packing", "Optimizer", "Replanning"
        ],
    }


@app.get("/api/flights/search")
async def api_flights_search(
    origin: str = Query(..., min_length=2),
    destination: str = Query(..., min_length=2),
    departure_date: Optional[str] = Query(None),
    return_date: Optional[str] = Query(None),
    passengers: int = Query(1, ge=1, le=9),
    cabin_class: str = Query("economy"),
):
    from datetime import datetime, timedelta, timezone
    dep = departure_date or (datetime.now(timezone.utc) + timedelta(days=14)).strftime("%Y-%m-%d")
    return await UnifiedTravelService.search_flights(
        origin=origin, destination=destination, departure_date=dep,
        return_date=return_date, passengers=passengers, cabin_class=cabin_class,
    )


@app.get("/api/hotels/search")
async def api_hotels_search(
    destination: str = Query(..., min_length=2),
    latitude: float = Query(20.0),
    longitude: float = Query(78.0),
    checkin_date: Optional[str] = Query(None),
    checkout_date: Optional[str] = Query(None),
    guests: int = Query(2, ge=1, le=10),
    rooms: int = Query(1, ge=1, le=5),
):
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    cin = checkin_date or (now + timedelta(days=14)).strftime("%Y-%m-%d")
    cout = checkout_date or (now + timedelta(days=18)).strftime("%Y-%m-%d")
    return await UnifiedTravelService.search_hotels(
        destination_name=destination, lat=latitude, lng=longitude,
        checkin_date=cin, checkout_date=cout, guests=guests, rooms=rooms,
    )


@app.get("/api/places/search")
async def api_places_search(lat: float = Query(...), lng: float = Query(...), limit: int = Query(10, ge=1, le=25)):
    return await GeoapifyPlacesProvider.get_nearby_places(lat=lat, lng=lng, limit=limit)


@app.get("/api/routes")
async def api_routes(
    waypoints: str = Query(..., description="Pipe-separated lat,lng pairs: e.g. 15.29,74.12|15.49,73.82"),
    mode: str = Query("drive"),
):
    parsed = []
    for pair in waypoints.split("|"):
        parts = [p.strip() for p in pair.split(",")]
        if len(parts) == 2:
            try:
                parsed.append((float(parts[0]), float(parts[1])))
            except ValueError:
                pass
    return await GeoapifyRoutingProvider.calculate_route(parsed, mode=mode)


@app.get("/api/weather")
async def api_weather(
    lat: float = Query(...),
    lng: float = Query(...),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
):
    return await OpenMeteoWeatherProvider.get_weather(lat=lat, lng=lng, start_date=start_date, end_date=end_date)

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("backend.main:app", host="0.0.0.0", port=port, reload=True)
