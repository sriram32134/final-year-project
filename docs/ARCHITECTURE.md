# AITrip — System Architecture (`docs/ARCHITECTURE.md`)

## 1. Overview
AITrip (`AItrip-main/`) is an API-first, autonomous multi-agent travel planning platform built on a decoupled client-server architecture:
- **Frontend (`AItrip-main/src/`)**: React 19 + Vite 8 + Tailwind CSS v3 + Three.js 3D Globe + Leaflet (`Esri World Dark Gray` canvas + Geoapify Routing polylines) + Web Speech API voice input + jsPDF vector export (`plan.pdf`) + RFC 5545 `.ics` calendar generator.
- **Backend (`AItrip-main/backend/`)**: FastAPI + LangGraph (`StateGraph`) + Groq Cloud inference + API.SH live flights/hotels adapter (`_ApishClient` TTL cache & single-flight deduplication) + Geoapify Places v2 & Routing v1 + HTTPX async clients with exponential backoff + `Decimal` financial math + SQLAlchemy ORM (PostgreSQL primary, SQLite `aitrip.db` automatic fallback).
- **Removed Prototype Simulators**: Legacy `flightdemo/` and `hoteldemo/` demo apps and local simulator agents have been permanently removed; all search and checkout links target verified external provider domains.

## 2. Database Architecture (14 Tables in `backend/models/db_models.py`)
1. `users` — Registered traveler profiles
2. `user_preferences` — Persistent dietary, transit, hotel tier, pace, budget preferences (`MemoryAgent` + `/api/preferences` CRUD)
3. `trips` — Core trip metadata, coordinates, `start_date`, `end_date`, `plan_payload_json` for zero-loss DB reconstruction
4. `trip_destinations` — Single/multi-city destination sequence
5. `trip_segments` — Origin-to-destination transport corridor metadata
6. `trip_activities` — Day-by-day chronological waypoints & coordinates
7. `saved_destinations` — User-bookmarked explorer destinations
8. `agent_runs` — Top-level LangGraph execution runs per trip
9. `agent_events` — Individual specialized agent execution logs & telemetry
10. `trip_revisions` — Dynamic replanning & conversational edit history with `before_snapshot_json`, `after_snapshot_json`, and `preserved_bookings_json`
11. `provider_references` — External GIS/provider metadata references
12. `search_history` — User location resolution history
13. `weather_records` — Open-Meteo meteorological observations & daily forecasts
14. `booking_records` — Order ledger tracking `SEARCHED` / `EXTERNAL_CHECKOUT` / `SANDBOX_CONFIRMED` / `CONFIRMED` / `FAILED` / `CANCELLED`, `booking_mode`, `idempotency_key`, and `supplier_evidence_json`

## 3. End-to-End Request Flow
```mermaid
flowchart LR
    UI["React Planner (Planner.jsx)"] -->|"POST /api/trips/plan"| API["FastAPI Supervisor (/api/trips)"]
    API -->|"LangGraph StateGraph"| LG["16+ Specialized Agents + Bounded Loop"]
    LG -->|"SQLAlchemy Persistence"| DB[("PostgreSQL / aitrip.db")]
    API -->|"Auto-redirect ?tab=transport"| FT["Flights & Transit View (TransportView.jsx)"]
    FT -->|"Review & Confirm Bookings"| RBM["RealBookingModal (9-State Workflow)"]
    RBM -->|"POST /api/booking/revalidate-offer & /create-order"| BAPI["Booking Router"]
    BAPI -->|"SANDBOX_CONFIRMED / EXTERNAL_CHECKOUT"| DB
    FT -->|"View Complete Itinerary"| IT["DayTimeline + RouteMap + PDF/ICS"]
```
